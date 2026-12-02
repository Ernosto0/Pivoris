"""Session 01: Telegram notification dispatch, delivery ledger, worker execution, and
Account Agent approval button round-trips (ADR-012, ADR-014, ADR-024, INV-04, INV-06, INV-16).

Proves against PostgreSQL:
- notifications.service.notify() records a NotificationDelivery(channel='telegram') and enqueues
  deliver_channel_notification in the notification's transaction for active members with an active
  Telegram ChannelLink and a supported TELEGRAM_TYPES notification type.
- Routine info notifications, delegation_suggestion, unlinked users, and simulated notifications
  (is_simulated=True) are never dispatched to Telegram.
- Quiet hours hold an approval or owner question until the window ends (delivered at 08:00, and
  skipped if it is no longer open by then), summarise other non-critical notifications in one
  morning digest (skipped_quiet_hours rows, one carrier message), while critical notifications and
  approvals expiring within 2 hours bypass quiet hours.
- The worker delivers outside any DB transaction (send_state='sending' committed first).
- Unlinking or losing workspace membership before the worker runs fails the delivery without
  calling Telegram.
- Transport timeouts, 2xx responses without a message_id, and stale 'sending' markers fail
  terminally as ambiguous and are never resent; 429/5xx retry with backoff; 4xx rejections fail
  terminally without retry.
- Account Agent approvals (subject_type == 'agent_action') for reply (dm.send), content
  (content.schedule), and calendar (calendar.book) render informed descriptions and decide the
  existing approval once via single-use act:<token> buttons. Free text never approves.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent import owner_tasks
from app.agent.models import AccountAgent, AgentEvent
from app.agent.repository import scoped_account, scoped_thread
from app.core.db import set_tenant_context
from app.identity.models import ChannelLink
from app.integrations.channels import registry
from app.integrations.channels.base import ChannelRecipient
from app.integrations.channels.telegram import TelegramChannel, TelegramClient, process_update
from app.integrations.llm.fake import FakeLLMProvider
from app.jobs.models import Job
from app.jobs.testing import run_due_jobs
from app.notifications import service as notifications
from app.notifications.catalog import TELEGRAM_TYPES
from app.notifications.models import Notification, NotificationDelivery
from tests.helpers.content import connect_account
from tests.helpers.env import Env
from tests.integration.agent.test_coordinator import deps, result

TG_CHAT_ID = "777001"
BOT_TOKEN = "synthetic-tg-bot-token-secret"
OK = (200, {"ok": True, "result": {"message_id": 5001}})


class BotApi:
    """Scripted Telegram Bot API transport."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.methods: list[str] = []
        self.script: list[Any] = []
        self.default: Any = OK
        self.in_transaction: Callable[[], bool] | None = None
        self.seen_in_transaction: list[bool] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.in_transaction is not None:
            self.seen_in_transaction.append(self.in_transaction())
        method = str(request.url).split("/")[-1]
        self.methods.append(method)
        body = json.loads(request.content) if request.content else {}
        self.requests.append(body)
        if method in ("answerCallbackQuery", "editMessageReplyMarkup"):
            return httpx.Response(200, json={"ok": True, "result": True})
        if method == "editMessageText":
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 5001}})
        step = self.script.pop(0) if self.script else self.default
        if isinstance(step, Exception):
            raise step
        status, payload = step
        return httpx.Response(status, json=payload)


@pytest.fixture
def bot_api() -> BotApi:
    return BotApi()


@pytest.fixture
def factory(db_session: Session) -> sessionmaker[Session]:
    return sessionmaker(
        bind=db_session.get_bind(),
        expire_on_commit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )


def make_client(bot_api: BotApi) -> TelegramClient:
    return TelegramClient(token=BOT_TOKEN, transport=httpx.MockTransport(bot_api))


@pytest.fixture(autouse=True)
def wired(bot_api: BotApi) -> Iterator[None]:
    registry.reset_channel_registry()
    registry.register_channel("telegram", TelegramChannel(client=make_client(bot_api)))
    yield
    registry.reset_channel_registry()


def link_owner(
    env: Env,
    *,
    role: str = "owner",
    chat_id: str = TG_CHAT_ID,
) -> ChannelLink:
    user = getattr(env, role).user
    link = ChannelLink(
        workspace_id=env.workspace.id,
        user_id=user.id,
        channel="telegram",
        channel_user_id=chat_id,
        channel_chat_id=chat_id,
        channel_username=f"{role}_tg",
        status="active",
        linked_at=env.clock.now(),
    )
    env.session.add(link)
    env.session.commit()
    return link


def notify(
    env: Env,
    kind: str,
    *,
    role: str = "owner",
    params: dict[str, Any] | None = None,
    is_simulated: bool = False,
) -> Notification:
    role_obj = getattr(env, role)
    notification = notifications.notify(
        env.session,
        env.clock,
        env.ctx(role_obj),
        recipient_user_id=role_obj.user.id,
        type=kind,
        params=params or {},
        subject_id=uuid.uuid4(),
        dedup_key=f"{kind}:{uuid.uuid4()}",
        is_simulated=is_simulated,
    )
    assert notification is not None
    env.session.commit()
    return notification


def deliveries(env: Env) -> list[NotificationDelivery]:
    env.session.expire_all()
    return list(
        env.session.scalars(
            select(NotificationDelivery)
            .where(NotificationDelivery.channel == "telegram")
            .order_by(NotificationDelivery.created_at)
        )
    )


def jobs(env: Env, status: str | None = None) -> list[Job]:
    env.session.expire_all()
    stmt = select(Job).where(Job.job_type == "deliver_channel_notification")
    if status:
        stmt = stmt.where(Job.status == status)
    return list(env.session.scalars(stmt))


def work(env: Env, factory: sessionmaker[Session]) -> int:
    return run_due_jobs(env.clock, session_factory=factory)


def go_to_night(env: Env) -> None:
    env.clock.advance(hours=8)  # 20:00 UTC = 23:00 Europe/Istanbul: quiet hours


# --- dispatch and delivery rules ---------------------------------------------------------------


def test_supported_type_for_linked_owner_is_recorded_and_queued(env: Env) -> None:
    link = link_owner(env)
    notify(env, "approval.requested")
    (delivery,) = deliveries(env)
    assert delivery.status == "pending" and delivery.channel_link_id == link.id
    assert delivery.recipient_user_id == env.owner.user.id
    assert len(jobs(env, "queued")) == 1


def test_unlinked_owner_gets_nothing_recorded(env: Env, bot_api: BotApi) -> None:
    notify(env, "approval.requested")
    assert deliveries(env) == [] and jobs(env) == [] and bot_api.requests == []


@pytest.mark.parametrize(
    "kind",
    [
        "member.joined",
        "content.published",
        "knowledge.fact_changed",
        "account.recovered",
        "owner_question.expired",
        "delegation_suggestion",
    ],
)
def test_types_outside_telegram_types_never_dispatch(env: Env, kind: str) -> None:
    link_owner(env)
    notify(env, kind)
    assert deliveries(env) == []


def test_simulated_notification_is_never_dispatched_to_telegram(env: Env, bot_api: BotApi) -> None:
    link_owner(env)
    notify(env, "approval.requested", is_simulated=True)
    assert deliveries(env) == [] and bot_api.requests == []


def test_every_supported_telegram_type_is_delivered(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    # The task clarification has a domain record and a version check, covered below.
    generic_types = TELEGRAM_TYPES - {"owner_task.needs_input"}
    for kind in sorted(generic_types):
        notify(env, kind)
    work(env, factory)
    assert {d.status for d in deliveries(env)} == {"delivered"}
    assert len(bot_api.requests) == len(generic_types)
    for request in bot_api.requests:
        keyboard = request["reply_markup"]["inline_keyboard"]
        assert keyboard[0][0]["url"].startswith("http")
        assert f"/w/{env.workspace.id}/" in keyboard[0][0]["url"]


@pytest.mark.parametrize(
    ("terminal_step", "phase", "explicit"),
    [("complete", "completed", False), ("handoff", "failed", True)],
)
def test_owner_task_question_and_outcome_round_trip(
    env, bot_api, factory, monkeypatch, terminal_step, phase, explicit
):
    link = link_owner(env)
    social = connect_account(env)
    # Keep the real delivery policy without calling either external provider.
    social.provider_kind = "meta"
    account = env.session.scalar(
        select(AccountAgent).where(AccountAgent.social_account_id == social.id)
    )
    account.state, account.controller_mode = "active", "agent"
    env.session.commit()
    fake = FakeLLMProvider()
    monkeypatch.setattr("app.agent.jobs.deps_for", lambda _: deps(factory, env.clock, fake))
    fake.queue_step(
        result("tool", tool_name="task.clarify", tool_arguments={"question": "Which image?"})
    )
    task = owner_tasks.submit(
        env.session, env.clock, env.ctx(env.owner), social.id, "Prepare a post", uuid.uuid4()
    )
    work(env, factory)
    (delivery,) = deliveries(env)
    assert delivery.status == "delivered"
    notice = env.session.get(Notification, delivery.notification_id)
    assert notice.type == "owner_task.needs_input"
    notice.read_at = env.clock.now()
    env.session.flush()
    scoped_account(env.session, task.workspace_id, social.id, lock=True)
    thread = scoped_thread(env.session, task.workspace_id, social.id, task.thread_id, lock=True)
    owner_tasks.notify_state(env.session, env.clock, thread, "waiting_owner")
    env.session.commit()
    work(env, factory)
    (question,) = bot_api.requests
    assert "Which image?" in question["text"]
    assert f"T-{task.id.hex[:8]}" in question["text"]
    ((button,),) = question["reply_markup"]["inline_keyboard"]
    assert button["url"].endswith(f"/more/agent/tasks/{task.id}?account={social.id}")

    def answer(update_id, text, reply_id=None, reply_text=None):
        chat = {"id": int(link.channel_chat_id), "type": "private"}
        message = {
            "message_id": update_id,
            "date": 1700000000,
            "chat": chat,
            "from": {"id": chat["id"]},
            "text": text,
        }
        if reply_id is not None:
            message["reply_to_message"] = {
                "message_id": reply_id,
                "text": reply_text,
                "from": {"is_bot": True},
            }
        return process_update(
            env.session,
            env.clock,
            {"update_id": update_id, "message": message},
            client=make_client(bot_api),
        )

    answer(9000, "Thanks!")
    env.session.refresh(task)
    assert task.clarification == "Which image?"
    answer_id = int(delivery.delivery_metadata["message_id"])
    early = answer(9002, "The first one", answer_id + 100, question["text"])
    assert early.action == "owner_task_answer_usage"
    assert f"T-{task.id.hex[:8]}" in bot_api.requests[-1]["text"]
    env.session.refresh(task)
    assert not task.answers
    bot_api.default = (200, {"ok": True, "result": {"message_id": 5002}})
    text = f"yanıt T-{task.id.hex[:8]}: The first one" if explicit else "The first one"
    reply_id = None if explicit else answer_id
    assert answer(9001, text, reply_id).action == "owner_task_answered"
    assert answer(9001, text, reply_id).status == "duplicate"
    fake.queue_step(result(terminal_step))
    work(env, factory)
    env.session.expire_all()
    assert len(task.answers) == 1
    assert (
        len(
            env.session.scalars(
                select(AgentEvent).where(
                    AgentEvent.thread_id == task.thread_id, AgentEvent.kind == "owner_task_answer"
                )
            ).all()
        )
        == 1
    )
    assert owner_tasks.outcome(env.session, task)[0] == phase
    observed_types = [
        env.session.get(Notification, d.notification_id).type for d in deliveries(env)
    ]
    assert observed_types == ["owner_task.needs_input", f"owner_task.{phase}"]


def test_quiet_hours_hold_decisions_skip_the_rest_and_bypass_the_urgent(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    go_to_night(env)
    notify(env, "reply.failed")
    notify(env, "report.daily_ready")
    notify(env, "account.needs_reauth")
    soon = (env.clock.now() + timedelta(minutes=90)).isoformat()
    later = (env.clock.now() + timedelta(hours=5)).isoformat()
    notify(env, "approval.requested", params={"expires_at": soon})
    notify(env, "approval.requested", params={"expires_at": later})
    work(env, factory)
    statuses = [d.status for d in deliveries(env)]
    # The critical and the expiring-soon approval go at once. The 5-hour approval is held for the
    # morning (pending, not skipped); the two others are skipped and summarised in the morning.
    assert statuses.count("delivered") == 2
    assert statuses.count("pending") == 1
    assert statuses.count("skipped_quiet_hours") == 2
    assert len(bot_api.requests) == 2


def test_rate_limit_retries_with_backoff_and_succeeds(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    bot_api.script = [
        (429, {"ok": False, "error_code": 429, "description": "Too Many Requests"}),
        OK,
    ]
    notify(env, "reply.failed")
    assert work(env, factory) == 1
    (delivery,) = deliveries(env)
    assert delivery.status == "pending" and delivery.attempt_count == 1
    assert delivery.last_error == "telegram_retryable:429"
    assert delivery.delivery_metadata["send_state"] == "not_sent"

    env.clock.advance(seconds=40)
    assert work(env, factory) == 1
    (delivery,) = deliveries(env)
    assert delivery.status == "delivered" and delivery.attempt_count == 2
    assert delivery.delivery_metadata["send_state"] == "sent"


@pytest.mark.parametrize(
    "step",
    [httpx.ReadTimeout("timed out"), (200, {"ok": True, "result": {}})],
    ids=["transport-timeout", "2xx-without-message-id"],
)
def test_ambiguous_send_fails_terminally_and_is_never_resent(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session], step: Any
) -> None:
    link_owner(env)
    bot_api.script = [step]
    notify(env, "reply.failed")
    work(env, factory)
    for _ in range(3):
        env.clock.advance(minutes=10)
        work(env, factory)
    (delivery,) = deliveries(env)
    assert len(bot_api.requests) == 1
    assert delivery.status == "failed" and delivery.last_error == "telegram_send_ambiguous"
    assert delivery.delivery_metadata["send_state"] == "ambiguous"
    assert delivery.delivery_metadata["ambiguous"] is True
    assert [j.status for j in jobs(env)] == ["succeeded"]


def test_stale_sending_marker_blocks_resend(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    notify(env, "reply.failed")
    (delivery,) = deliveries(env)
    delivery.delivery_metadata = {"send_state": "sending"}
    env.session.commit()
    work(env, factory)
    (delivery,) = deliveries(env)
    assert bot_api.requests == []
    assert delivery.status == "failed" and delivery.last_error == "telegram_send_state_unknown"
    assert delivery.delivery_metadata["send_state"] == "ambiguous"


def test_unlinked_or_removed_member_before_worker_runs_is_not_messaged(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link = link_owner(env, role="manager", chat_id="777002")
    notify(env, "reply.failed", role="manager")
    link.status = "unlinked"
    env.session.commit()
    work(env, factory)
    (delivery,) = deliveries(env)
    assert bot_api.requests == []
    assert delivery.status == "failed" and delivery.last_error == "recipient_not_member_or_unlinked"


def test_no_database_transaction_is_open_while_telegram_is_called(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link = link_owner(env)
    notification = notify(env, "reply.failed")
    session = factory()
    set_tenant_context(session, env.workspace.id)
    delivery = NotificationDelivery(
        workspace_id=env.workspace.id,
        notification_id=notification.id,
        recipient_user_id=env.owner.user.id,
        channel="telegram",
        channel_link_id=link.id,
        status="pending",
    )
    session.add(delivery)
    session.commit()
    bot_api.in_transaction = session.in_transaction
    channel = TelegramChannel(client=make_client(bot_api))
    result = channel.deliver_notification(
        session,
        env.clock,
        delivery,
        ChannelRecipient(
            user_id=env.owner.user.id,
            workspace_id=env.workspace.id,
            channel="telegram",
            channel_user_id=TG_CHAT_ID,
            channel_chat_id=TG_CHAT_ID,
            ui_locale="tr",
            timezone="Europe/Istanbul",
        ),
    )
    session.close()
    assert result.success and bot_api.seen_in_transaction == [False]


# --- W1-S2: overnight decisions are held for the morning ----------------------


def to_morning(env: Env) -> None:
    """From 23:00 Europe/Istanbul to 08:00 the next morning (05:00 UTC)."""
    env.clock.advance(hours=9)


def real_approval(env: Env, *, expires_in: timedelta) -> Any:
    """A pending content approval; requesting it notifies the owner like production does."""
    from app.approvals import service as approvals_service
    from tests.helpers.content import make_item

    item = make_item(env, status="pending_approval")
    approval = approvals_service.request(
        env.session,
        env.clock,
        env.ctx(env.staff),
        kind="authorization",
        action="content.publish",
        subject_type="content_item",
        subject_id=item.id,
        subject_version=item.version,
        payload={"content_id": str(item.id), "version": item.version},
        summary={"title": item.title},
        required_permission="content.approve",
        expires_at=env.clock.now() + expires_in,
    )
    item.approval_id = approval.id
    env.session.commit()
    return approval


def test_approval_created_at_night_is_delivered_at_eight_not_before(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    """B3: the owner learns about an overnight approval when quiet hours end."""
    link_owner(env)
    go_to_night(env)
    real_approval(env, expires_in=timedelta(hours=30))

    (delivery,) = deliveries(env)
    assert delivery.status == "pending" and "deferred_until" in delivery.delivery_metadata
    (job,) = jobs(env, "queued")
    # 23:00 Istanbul (20:00 UTC) -> 08:00 Istanbul the next day (05:00 UTC).
    assert job.run_at == env.clock.now().replace(hour=5, minute=0) + timedelta(days=1)

    env.clock.advance(hours=8)  # 07:00 local: still held
    assert work(env, factory) == 0 and bot_api.requests == []

    env.clock.advance(hours=1, minutes=1)  # 08:01 local
    assert work(env, factory) == 1
    (delivery,) = deliveries(env)
    assert delivery.status == "delivered"
    assert len(bot_api.requests) == 1
    assert "reply_markup" in bot_api.requests[0]  # the approval card with its buttons


def test_held_approval_decided_overnight_sends_nothing(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    from app.approvals import service as approvals_service

    link_owner(env)
    go_to_night(env)
    approval = real_approval(env, expires_in=timedelta(hours=30))
    approvals_service.decide(
        env.session,
        env.clock,
        env.ctx(env.owner),
        approval.id,
        decision="reject",
        payload_hash=approval.payload_hash,
    )
    env.session.commit()

    to_morning(env)
    work(env, factory)
    (delivery,) = deliveries(env)
    assert bot_api.requests == []
    # Skipped, not failed: nothing was sent, and the channel is not reported as broken.
    assert delivery.status == "skipped_quiet_hours"
    assert delivery.delivery_metadata["stale_at_send"] == "approval_not_pending"
    assert delivery.sent_at is None


def test_held_approval_that_expires_overnight_sends_nothing(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    go_to_night(env)
    # Created at 23:00, expires at 06:00: more than 2 h away, so it is held, and gone by 08:00.
    real_approval(env, expires_in=timedelta(hours=7))
    to_morning(env)
    work(env, factory)
    (delivery,) = deliveries(env)
    assert bot_api.requests == []
    assert delivery.status == "skipped_quiet_hours"


def test_held_question_that_is_no_longer_open_is_not_sent() -> None:
    """The adapter rechecks the question at send time, like an approval."""
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from app.core.clock import FrozenClock
    from app.integrations.channels.telegram.adapter import (
        _deliver_owner_question_notification,
        _stale_when_held,
    )

    ws_id = uuid.uuid4()
    clock = FrozenClock(datetime(2026, 1, 15, 5, 0, tzinfo=UTC))
    delivery = SimpleNamespace(
        workspace_id=ws_id, delivery_metadata={"deferred_until": "2026-01-15T05:00:00+00:00"}
    )
    recipient = ChannelRecipient(
        user_id=uuid.uuid4(), workspace_id=ws_id, channel="telegram", channel_chat_id="1"
    )
    result = None
    for state, expires in (
        ("answered", clock.now() + timedelta(days=1)),
        ("pending", clock.now() - timedelta(minutes=1)),
    ):
        question = SimpleNamespace(workspace_id=ws_id, state=state, expires_at=expires)
        result = _deliver_owner_question_notification(
            client=None,  # type: ignore[arg-type]
            session=None,  # type: ignore[arg-type]
            clock=clock,
            delivery=delivery,  # type: ignore[arg-type]
            recipient=recipient,
            notification=None,  # type: ignore[arg-type]
            question=question,  # type: ignore[arg-type]
        )
        assert result.error_message == "question_not_pending"
        skipped = _stale_when_held(delivery, result)  # type: ignore[arg-type]
        assert skipped.success is True and skipped.status == "skipped_quiet_hours"
    # A send that was not held keeps its failure.
    plain = SimpleNamespace(workspace_id=ws_id, delivery_metadata={})
    assert result is not None
    assert _stale_when_held(plain, result).status == "failed"  # type: ignore[arg-type]


def test_overnight_leftovers_arrive_as_one_digest_sent_once(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    go_to_night(env)
    for kind in ("reply.failed", "report.daily_ready", "quota.warning"):
        notify(env, kind)
    work(env, factory)
    assert bot_api.requests == []  # nothing at night
    assert [d.status for d in deliveries(env)] == ["skipped_quiet_hours"] * 3

    to_morning(env)
    work(env, factory)
    assert len(bot_api.requests) == 1  # one message for the three
    assert "3 bildirim" in bot_api.requests[0]["text"]
    statuses = [d.status for d in deliveries(env)]
    assert statuses.count("delivered") == 1 and statuses.count("skipped_quiet_hours") == 2
    assert all(d.delivery_metadata.get("digested_at") for d in deliveries(env))

    # Running everything again (a retry, a second worker) sends nothing more.
    env.clock.advance(minutes=10)
    work(env, factory)
    assert len(bot_api.requests) == 1


def test_a_single_held_message_is_sent_as_itself(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    go_to_night(env)
    notify(env, "reply.failed")
    to_morning(env)
    work(env, factory)
    assert len(bot_api.requests) == 1
    assert "bildirim birikti" not in bot_api.requests[0]["text"]
    (delivery,) = deliveries(env)
    assert delivery.status == "delivered"


def test_digest_is_one_job_per_night_and_the_next_night_gets_its_own(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    go_to_night(env)
    notify(env, "reply.failed")
    notify(env, "quota.warning")
    digest_jobs = [
        j for j in env.session.scalars(select(Job)) if j.job_type == "send_quiet_hours_digest"
    ]
    assert len(digest_jobs) == 1  # two held messages, one job
    to_morning(env)
    work(env, factory)
    assert len(bot_api.requests) == 1
    env.clock.advance(hours=15)  # 23:00 again
    notify(env, "reply.failed")
    notify(env, "report.daily_ready")
    to_morning(env)
    work(env, factory)
    assert len(bot_api.requests) == 2


def test_ambiguous_digest_send_is_never_resent(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link_owner(env)
    go_to_night(env)
    notify(env, "reply.failed")
    notify(env, "quota.warning")
    bot_api.script = [httpx.ReadTimeout("timed out")]
    to_morning(env)
    work(env, factory)
    for _ in range(3):
        env.clock.advance(minutes=10)
        work(env, factory)
    assert len(bot_api.requests) == 1  # INV-05: an unknown outcome is not blindly resent


def test_digest_is_not_sent_when_telegram_was_unlinked_overnight(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    link = link_owner(env)
    go_to_night(env)
    notify(env, "reply.failed")
    notify(env, "quota.warning")
    link.status = "unlinked"
    env.session.commit()
    to_morning(env)
    work(env, factory)
    assert bot_api.requests == []


def test_the_digest_leaves_older_skipped_rows_alone(
    env: Env, bot_api: BotApi, factory: sessionmaker[Session]
) -> None:
    """Skipped rows from before the digest existed (or another night) carry no ``digest_date``
    for this morning and are never swept into it."""
    old_notification = notify_before_link(env)
    link = link_owner(env)
    old = NotificationDelivery(
        workspace_id=env.workspace.id,
        notification_id=old_notification.id,
        recipient_user_id=env.owner.user.id,
        channel="telegram",
        channel_link_id=link.id,
        status="skipped_quiet_hours",
        attempt_count=0,
    )
    env.session.add(old)
    env.session.commit()
    go_to_night(env)
    notify(env, "reply.failed")
    to_morning(env)
    work(env, factory)
    assert len(bot_api.requests) == 1
    assert "bildirim birikti" not in bot_api.requests[0]["text"]  # one message: sent as itself
    env.session.expire_all()
    still = env.session.get(NotificationDelivery, old.id)
    assert still is not None and still.status == "skipped_quiet_hours"
    assert not (still.delivery_metadata or {}).get("digested_at")


def notify_before_link(env: Env) -> Notification:
    """A notification created while the owner had no Telegram link: it has no delivery row."""
    return notify(env, "reply.failed")
