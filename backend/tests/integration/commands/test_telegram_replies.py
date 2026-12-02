"""A command sent from Telegram gets one reply, its outcome, and no "received" message."""

from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import get_settings
from app.core.ids import new_id
from app.identity.models import ChannelLink
from app.integrations.channels import registry
from app.integrations.channels.base import ChannelRecipient
from app.integrations.channels.formatting import format_command_for_telegram
from app.integrations.channels.telegram import TelegramChannel, process_update
from app.integrations.llm.errors import LLMRefusal, LLMTransientError
from tests.integration.commands.conftest import CommandEnv

CHAT = 555001


class RecordingTelegram:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def send_message(self, **kwargs: Any) -> dict[str, Any]:
        self.sent.append(kwargs)
        return {}


@pytest.fixture
def telegram(cmd: CommandEnv, monkeypatch: pytest.MonkeyPatch) -> RecordingTelegram:
    """A linked owner, with every outbound Telegram message recorded."""
    recorder = RecordingTelegram()
    monkeypatch.setitem(
        registry._REGISTRY,
        "telegram",
        TelegramChannel(client=recorder),  # type: ignore[arg-type]
    )
    cmd.env.session.add(
        ChannelLink(
            id=new_id(),
            workspace_id=cmd.env.workspace.id,
            user_id=cmd.env.owner.user.id,
            channel="telegram",
            channel_user_id=str(CHAT),
            channel_chat_id=str(CHAT),
            status="active",
            linked_at=cmd.env.clock.now(),
        )
    )
    cmd.env.session.commit()
    return recorder


def _ask(cmd: CommandEnv, telegram: RecordingTelegram, text: str) -> None:
    update = {
        "update_id": 70001,
        "message": {
            "message_id": 1,
            "date": 1700000000,
            "chat": {"id": CHAT, "type": "private"},
            "from": {"id": CHAT, "is_bot": False, "first_name": "Test"},
            "text": text,
        },
    }
    result = process_update(
        cmd.env.session,
        cmd.env.clock,
        update,
        client=telegram,  # type: ignore[arg-type]
    )
    assert result.action == "owner_command", result


def test_the_answer_is_the_only_message_and_its_report_button_is_absolute(
    cmd: CommandEnv, telegram: RecordingTelegram
) -> None:
    cmd.provider.queue(
        "interpret_command",
        {"interpretation": {"type": "query.activity_summary", "period": "today"}},
    )
    _ask(cmd, telegram, "Bugun hic dm geldi mi?")
    assert telegram.sent == []  # no acknowledgement

    cmd.process()

    (reply,) = telegram.sent
    assert reply["text"].startswith("💬 ")
    ((button,),) = reply["reply_markup"]["inline_keyboard"]
    origin = get_settings().frontend_origin.rstrip("/")
    assert origin.startswith("http")
    assert button["url"] == f"{origin}/w/{cmd.env.workspace.id}/more/reports?date=2026-01-15"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("fiyat artık 7000", "Pivoris uygulamasından yanıtlayın"),
        ("Aylık üyelik artık 7.000 TL", "Pivoris uygulamasını açın"),
    ],
)
def test_a_command_waiting_for_the_owner_is_answered(
    cmd: CommandEnv, telegram: RecordingTelegram, text: str, expected: str
) -> None:
    _ask(cmd, telegram, text)
    cmd.process()

    (reply,) = telegram.sent
    assert expected in reply["text"]


@pytest.mark.parametrize("locale", ["en", "tr"])
def test_clarification_offers_stored_options_and_expiry(locale: str) -> None:
    command = SimpleNamespace(
        status="needs_clarification",
        clarification={
            "question_key": "command.clarify.which_fact",
            "options": [
                {"id": "a", "label": "Reformer Pilates <4 sessions>"},
                {"id": "b", "label": "Reformer Pilates 8 sessions"},
            ],
        },
    )
    recipient = ChannelRecipient(
        user_id=new_id(), workspace_id=new_id(), channel="telegram", ui_locale=locale
    )
    text, markup = format_command_for_telegram(command, recipient)
    assert text and markup is None
    assert "Reformer Pilates &lt;4 sessions&gt;" in text
    assert "Reformer Pilates 8 sessions" in text
    instructions = (
        "İsteğinizi seçeneklerden birini belirterek yeniden yazın"
        if locale == "tr"
        else "Repeat your full request with one of these options"
    )
    assert instructions in text
    assert ("30 dakika" if locale == "tr" else "30 minutes") in text


def test_a_refused_interpretation_is_answered(cmd: CommandEnv, telegram: RecordingTelegram) -> None:
    cmd.provider.queue("interpret_command", LLMRefusal("no"))
    _ask(cmd, telegram, "Aylık üyelik artık 7.000 TL")
    cmd.process()

    (reply,) = telegram.sent
    assert reply["text"].startswith("❌ ")


def test_a_command_that_runs_out_of_attempts_is_answered_once(
    cmd: CommandEnv, telegram: RecordingTelegram
) -> None:
    for _ in range(3):
        cmd.provider.queue("interpret_command", LLMTransientError("down"))
    _ask(cmd, telegram, "Aylık üyelik artık 7.000 TL")

    cmd.process()
    cmd.env.clock.advance(minutes=1)
    cmd.process()
    assert telegram.sent == []  # still retrying
    cmd.env.clock.advance(minutes=6)
    cmd.process()

    (reply,) = telegram.sent
    assert reply["text"].startswith("❌ ")


def test_a_web_command_sends_nothing_to_telegram(
    cmd: CommandEnv, telegram: RecordingTelegram
) -> None:
    cmd.run(cmd.env.owner, "fiyat artık 7000")

    assert telegram.sent == []


# --- W1-S3 (B4): a confirmation says what is being confirmed, and links to it ------------------


def _confirmation_reply(
    cmd: CommandEnv, telegram: RecordingTelegram, text: str
) -> tuple[dict[str, Any], str]:
    """Send ``text``, run the worker and return the one reply and the pending approval's id."""
    from sqlalchemy import select

    from app.approvals.models import Approval

    _ask(cmd, telegram, text)
    cmd.process()
    (reply,) = telegram.sent
    approval = cmd.env.session.scalar(
        select(Approval).where(
            Approval.workspace_id == cmd.env.workspace.id,
            Approval.subject_type == "owner_command",
            Approval.status == "pending",
        )
    )
    assert approval is not None
    return reply, str(approval.id)


def _open_button_url(reply: dict[str, Any]) -> str:
    ((button,),) = reply["reply_markup"]["inline_keyboard"]
    assert button["text"] in ("Uygulamada aç", "Open in app")
    return str(button["url"])


def _approval_link(cmd: CommandEnv, approval_id: str) -> str:
    origin = get_settings().frontend_origin.rstrip("/")
    return f"{origin}/w/{cmd.env.workspace.id}/approvals?approval={approval_id}"


def test_a_price_change_confirmation_names_the_change_and_links_to_it(
    cmd: CommandEnv, telegram: RecordingTelegram
) -> None:
    reply, approval_id = _confirmation_reply(cmd, telegram, "Aylık üyelik artık 7.000 TL")
    text = reply["text"]
    assert "Onayınız bekleniyor" not in text
    assert "güncellenecek" in text
    assert "6.000" in text and "7.000" in text  # old and new value, as the app card shows them
    assert _open_button_url(reply) == _approval_link(cmd, approval_id)


def test_a_pause_confirmation_says_until_when(cmd: CommandEnv, telegram: RecordingTelegram) -> None:
    from tests.integration.commands.test_manage_by_chat import PAUSE, agent

    agent(cmd)
    reply, approval_id = _confirmation_reply(cmd, telegram, PAUSE)
    text = reply["text"]
    assert "Onayınız bekleniyor" not in text
    assert "duraklatılacak" in text and "Approval required" not in text
    assert _open_button_url(reply) == _approval_link(cmd, approval_id)


def test_a_reschedule_confirmation_names_the_post_and_the_new_time(
    cmd: CommandEnv, telegram: RecordingTelegram
) -> None:
    from datetime import timedelta

    from tests.integration.commands.test_content_commands import post
    from tests.integration.commands.test_manage_by_chat import MOVE

    post(cmd, "Cuma Story", kind="story_image", when=cmd.env.clock.now() + timedelta(days=1))
    reply, approval_id = _confirmation_reply(cmd, telegram, MOVE)
    text = reply["text"]
    assert "Onayınız bekleniyor" not in text
    assert "Cuma Story" in text and "yeniden zamanlanacak" in text and "19:00" in text
    assert _open_button_url(reply) == _approval_link(cmd, approval_id)


def test_a_confirmation_without_a_known_approval_keeps_the_generic_text(
    cmd: CommandEnv,
) -> None:
    """A command whose approval cannot be read (or is another workspace's) gets no link and no
    details: the old generic wording, never a foreign summary."""
    from types import SimpleNamespace

    from app.integrations.channels.base import ChannelRecipient
    from app.integrations.channels.confirmation_text import load_confirmation
    from app.integrations.channels.formatting import format_command_for_telegram

    command = SimpleNamespace(
        id=new_id(),
        workspace_id=cmd.env.workspace.id,
        approval_id=None,
        status="awaiting_confirmation",
        resolution={},
    )
    assert load_confirmation(cmd.env.session, command) is None
    recipient = ChannelRecipient(
        user_id=cmd.env.owner.user.id,
        workspace_id=cmd.env.workspace.id,
        channel="telegram",
        ui_locale="tr",
    )
    text, markup = format_command_for_telegram(command, recipient, None)
    assert text is not None and "Onayınız bekleniyor" in text and markup is None


@pytest.mark.parametrize("transient", [False, True])
def test_failed_update_retries_once(cmd, telegram, monkeypatch, transient):
    attempts = 0
    from app.integrations.channels.telegram import handlers
    from app.integrations.channels.telegram.models import TelegramUpdate

    def handle(session, clock, user, workspace, link, message, tg_client, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1 or not transient:
            raise RuntimeError("private detail")
        tg_client.send_message(chat_id=str(CHAT), text="Retried")
        return "owner_command"

    monkeypatch.setattr(handlers, "handle_linked_message", handle)
    update = {
        "update_id": 70002,
        "message": {
            "message_id": 1,
            "date": 1700000000,
            "chat": {"id": CHAT, "type": "private"},
            "from": {"id": CHAT, "is_bot": False, "first_name": "Test"},
            "text": "merhaba",
        },
    }
    session = cmd.env.session
    clock = cmd.env.clock
    first = process_update(session, clock, update, client=telegram)
    assert first.status == "failed"
    assert session.get(TelegramUpdate, 70002).status == "failed"
    assert telegram.sent == []
    assert process_update(session, clock, update, client=telegram).status == "processed"
    row = session.get(TelegramUpdate, 70002)
    assert (row.status, row.error) == ("processed", None if transient else "gave_up")
    assert len(telegram.sent) == 1
    assert "private detail" not in telegram.sent[0]["text"]
    assert process_update(session, clock, update, client=telegram).status == "duplicate"
    assert attempts == 2


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Yaz dönemi üyelik fiyatı ne kadar", False),
        ("para iadesi", False),
        ("karar verdik", False),
        ("aralık ayı fiyatı", False),
        ("Ayşe Hanım'a dönüş yap", False),
        ("görev: Ayşe Hanım'a dönüş yap", True),
        ("Task : reply to Mehmet", True),
        ("agent: follow up", True),
        ("görev:", True),
    ],
)
def test_only_an_explicit_prefix_identifies_a_task(message, expected):
    from app.integrations.channels.telegram.handlers import is_agent_task

    assert is_agent_task(message) is expected


def test_edited_command_is_ignored(cmd, telegram, monkeypatch):
    from app.integrations.channels.telegram import handlers
    from app.integrations.channels.telegram.models import TelegramUpdate

    routed = []

    def handle(*args, **kwargs):
        routed.append("command")
        return "owner_command"

    monkeypatch.setattr(handlers, "handle_linked_message", handle)
    message = {
        "message_id": 1,
        "date": 1700000000,
        "chat": {"id": CHAT, "type": "private"},
        "from": {"id": CHAT, "is_bot": False, "first_name": "Test"},
        "text": "merhaba",
    }
    session = cmd.env.session
    clock = cmd.env.clock
    assert (
        process_update(
            session, clock, {"update_id": 70003, "message": message}, client=telegram
        ).status
        == "processed"
    )
    assert (
        process_update(
            session, clock, {"update_id": 70004, "edited_message": message}, client=telegram
        ).status
        == "ignored"
    )
    assert session.get(TelegramUpdate, 70004).status == "ignored"
    assert routed == ["command"]
    assert telegram.sent == []
