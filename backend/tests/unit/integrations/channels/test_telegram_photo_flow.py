"""Telegram photo flow (Wave 1, S1): buttons instead of guessing, and a true outcome every time.

Covers the production bugs B1 (false "Onay Bekliyor", every captioned story failing), B2 (the photo
lost by the next message), B5 (an invariant id shown to the owner), the single-use button
reference (replay, expiry, wrong user, foreign workspace) and INV-04 (nothing is published
without an approval).
"""

from __future__ import annotations

import contextlib
import io
import json
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

import httpx
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.models import Approval
from app.content.models import ContentItem
from app.core.clock import FrozenClock
from app.core.context import ActorRef, WorkspaceContext
from app.core.db import set_tenant_context
from app.identity.channels import ChannelLinkService
from app.identity.models import ChannelLink
from app.integrations.channels.telegram import TelegramClient, process_update
from app.integrations.channels.telegram.models import TelegramPendingMedia
from app.integrations.channels.telegram.photo_flow import available_slots
from app.integrations.instagram.models import SocialAccount
from app.jobs.models import Job
from tests.factories import workspace_with_members
from tests.helpers.content import MOCK_CAPABILITIES

# 15:00 in Europe/Istanbul (the factory workspace timezone): "Bugün 19:00" is still ahead.
CAPTION_STORY = "bu story'yi 19:00'da paylaş"


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 120), color="purple").save(buf, format="JPEG")
    return buf.getvalue()


class _Telegram:
    """Mock Bot API: records every call; every sendMessage succeeds."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.photo = _jpeg()

    def handle(self, request: httpx.Request) -> httpx.Response:
        method = urlparse(str(request.url)).path.split("/")[-1]
        body: dict[str, Any] = {}
        if request.headers.get("content-type", "").startswith("application/json"):
            body = json.loads(request.content.decode("utf-8"))
        self.calls.append({"api_method": method, "body": body})
        if method == "sendMessage":
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "result": {
                        "message_id": 500 + len(self.calls),
                        "chat": {"id": 1, "type": "private"},
                        "date": 1700000000,
                    },
                },
            )
        if method == "getFile":
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "result": {
                        "file_id": "f",
                        "file_unique_id": "u",
                        "file_size": len(self.photo),
                        "file_path": "photos/p.jpg",
                    },
                },
            )
        if "file/bot" in str(request.url):
            return httpx.Response(200, content=self.photo)
        return httpx.Response(200, json={"ok": True, "result": True})

    def client(self) -> TelegramClient:
        return TelegramClient(token="TEST_BOT_TOKEN", transport=httpx.MockTransport(self.handle))

    def of(self, api_method: str) -> list[dict[str, Any]]:
        return [c["body"] for c in self.calls if c["api_method"] == api_method]

    def shown(self) -> list[dict[str, Any]]:
        """Every message the bot sent or edited, in order."""
        return [
            c["body"] for c in self.calls if c["api_method"] in ("sendMessage", "editMessageText")
        ]

    def last_text(self) -> str:
        return str(self.shown()[-1]["text"])


class _Flow:
    """One linked owner with a connected account, driving updates through ``process_update``."""

    def __init__(
        self,
        db: Session,
        clock: FrozenClock,
        *,
        channel_user_id: str,
        connect_account: bool = True,
        provider_kind: str = "mock",
        name: str = "Photo Salon",
    ) -> None:
        self.db, self.clock = db, clock
        self.tg = _Telegram()
        self.client = self.tg.client()
        self.uid = int(channel_user_id)
        self.update_id = int(channel_user_id) * 1000
        self.ws, users = workspace_with_members(db, name=name)
        self.owner = users["owner"]
        set_tenant_context(db, self.ws.id)
        ctx = WorkspaceContext(
            workspace_id=self.ws.id,
            actor=ActorRef.user(self.owner.id),
            role="owner",
            timezone=self.ws.timezone,
            locale="tr",
            is_demo=False,
        )
        code, _ = ChannelLinkService.generate_link_code(db, clock, ctx, channel="telegram")
        self.link: ChannelLink = ChannelLinkService.redeem_link_code(
            db,
            clock,
            channel="telegram",
            channel_user_id=channel_user_id,
            channel_chat_id=channel_user_id,
            raw_code=code,
            channel_username="photo_owner",
        )
        if connect_account:
            db.add(
                SocialAccount(
                    workspace_id=self.ws.id,
                    platform="instagram",
                    provider_kind=provider_kind,
                    external_account_id=f"mock-{channel_user_id}",
                    username=f"photo.{channel_user_id}",
                    status="connected",
                    capabilities=dict(MOCK_CAPABILITIES),
                    connected_at=clock.now(),
                )
            )
        # A webhook arrives after identity setup has committed in a separate request.
        db.commit()

    def _next(self) -> int:
        self.update_id += 1
        return self.update_id

    def photo(self, caption: str | None = None) -> Any:
        uid = self._next()
        return process_update(
            self.db,
            self.clock,
            {
                "update_id": uid,
                "message": {
                    "message_id": uid,
                    "date": 1700000000,
                    "chat": {"id": self.uid, "type": "private"},
                    "from": {"id": self.uid, "is_bot": False, "first_name": "T"},
                    "photo": [
                        {
                            "file_id": f"ph{uid}",
                            "file_unique_id": f"u{uid}",
                            "width": 800,
                            "height": 600,
                            "file_size": len(self.tg.photo),
                        }
                    ],
                    "caption": caption,
                },
            },
            client=self.client,
        )

    def text(self, text: str, *, reply_to_text: str | None = None) -> Any:
        uid = self._next()
        message: dict[str, Any] = {
            "message_id": uid,
            "date": 1700000000,
            "chat": {"id": self.uid, "type": "private"},
            "from": {"id": self.uid, "is_bot": False, "first_name": "T"},
            "text": text,
        }
        if reply_to_text is not None:
            message["reply_to_message"] = {
                "message_id": 1,
                "date": 1700000000,
                "chat": {"id": self.uid, "type": "private"},
                "text": reply_to_text,
            }
        return process_update(
            self.db, self.clock, {"update_id": uid, "message": message}, client=self.client
        )

    def tap(self, data: str, *, from_user: int | None = None) -> Any:
        uid = self._next()
        sender = from_user or self.uid
        return process_update(
            self.db,
            self.clock,
            {
                "update_id": uid,
                "callback_query": {
                    "id": f"cb{uid}",
                    "from": {"id": sender, "is_bot": False, "first_name": "T"},
                    "message": {
                        "message_id": 77,
                        "date": 1700000000,
                        "chat": {"id": sender, "type": "private"},
                        "text": "Fotoğraf Alındı",
                    },
                    "data": data,
                },
            },
            client=self.client,
        )

    # --- inspection -----------------------------------------------------------------------

    def last_text(self) -> str:
        return self.tg.last_text()

    def buttons(self) -> dict[str, str]:
        """``{label: callback_data}`` of the last keyboard the bot showed."""
        for body in reversed(self.tg.shown()):
            markup = body.get("reply_markup")
            if markup and markup.get("inline_keyboard"):
                return {
                    b["text"]: b["callback_data"] for row in markup["inline_keyboard"] for b in row
                }
        return {}

    def row(self) -> TelegramPendingMedia | None:
        self.db.expire_all()
        return self.db.scalar(
            select(TelegramPendingMedia).where(TelegramPendingMedia.workspace_id == self.ws.id)
        )

    def items(self) -> list[ContentItem]:
        self.db.expire_all()
        return list(
            self.db.scalars(select(ContentItem).where(ContentItem.workspace_id == self.ws.id))
        )

    def approvals(self) -> list[Approval]:
        self.db.expire_all()
        return list(self.db.scalars(select(Approval).where(Approval.workspace_id == self.ws.id)))

    def publish_jobs(self) -> list[Job]:
        self.db.expire_all()
        return list(self.db.scalars(select(Job).where(Job.job_type == "publish_content")))


def _flow(db: Session, clock: FrozenClock, uid: str, **kw: Any) -> _Flow:
    return _Flow(db, clock, channel_user_id=uid, **kw)


# --- the buttons ----------------------------------------


def test_photo_without_caption_shows_buttons_and_stores_it(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81001")
    res = f.photo()
    assert res.action == "photo_cached"
    buttons = f.buttons()
    assert set(buttons) == {"Story olarak planla", "Post oluştur", "İptal"}
    assert all(len(v.encode()) <= 64 and v.startswith("pmd:") for v in buttons.values())
    row = f.row()
    assert row is not None and row.caption is None
    assert f.items() == [] and f.approvals() == []  # nothing is drafted before a tap


def test_photo_with_caption_does_not_report_a_false_success(
    db_session: Session, clock: FrozenClock
) -> None:
    """B1/B5: no "Onay Bekliyor", no invariant id, no draft until the owner chooses."""
    f = _flow(db_session, clock, "81002")
    f.photo(CAPTION_STORY)
    text = f.last_text()
    assert "Onay Bekliyor" not in text and "INV-" not in text and "Taslağı" not in text
    assert CAPTION_STORY in text.replace("&#x27;", "'")
    row = f.row()
    assert row is not None and row.caption == CAPTION_STORY
    assert f.items() == [] and f.approvals() == []


def test_story_with_caption_is_scheduled_without_the_caption(
    db_session: Session, clock: FrozenClock
) -> None:
    """B1: a story never carries the caption, so it no longer fails; the outcome is a real,
    pending approval and nothing is published (INV-04)."""
    f = _flow(db_session, clock, "81003")
    f.photo(CAPTION_STORY)
    b = f.buttons()
    f.tap(b["Story olarak planla"])
    assert "Hikâyeler açıklamasız" in f.last_text()
    f.tap(f.buttons()["Bugün 19:00"])

    (item,) = f.items()
    assert item.content_type == "story_image" and item.caption is None
    assert item.status == "pending_approval"
    (approval,) = f.approvals()
    assert approval.status == "pending" and approval.subject_id == item.id
    assert f.publish_jobs() == []  # INV-04
    text = f.last_text()
    assert "onayınıza gönderildi" in text and "Bugün 19:00" in text
    assert "INV-" not in text
    assert f.row() is None  # single use: the photo is spent


def test_post_with_clean_caption_carries_it(db_session: Session, clock: FrozenClock) -> None:
    f = _flow(db_session, clock, "81004")
    f.photo("Yeni sezon geldi")
    f.tap(f.buttons()["Post oluştur"])
    f.tap(f.buttons()["Yarın 10:00"])
    (item,) = f.items()
    assert item.content_type == "feed_image" and item.caption == "Yeni sezon geldi"
    assert item.status == "pending_approval" and len(f.approvals()) == 1


def test_post_with_unverified_time_in_caption_is_refused_and_says_how_to_fix_it(
    db_session: Session, clock: FrozenClock
) -> None:
    """B1: a time in a post caption is an unverified claim. The owner is told, no approval exists,
    and nothing claims to be waiting for approval."""
    f = _flow(db_session, clock, "81005")
    f.photo("Cuma 23:00'te bekleriz")
    f.tap(f.buttons()["Post oluştur"])
    res = f.tap(f.buttons()["Yarın 10:00"])
    assert res.action == "photo_submit_refused"
    text = f.last_text()
    assert "Onaya gönderilemedi" in text and "hiçbir şey yayınlanmadı" in text
    assert "doğrulanmış bilgiden gelmiyor" in text
    assert "Onay Bekliyor" not in text and "INV-" not in text
    assert f.approvals() == []
    assert f.row() is not None  # still chosen: the owner may pick another time
    assert [i.status for i in f.items()] == ["draft"]  # visible and editable in the app


def test_post_without_caption_asks_for_one_instead_of_failing(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81019")
    f.photo()
    res = f.tap(f.buttons()["Post oluştur"])
    assert res.action == "photo_choice_caption_needed"
    assert "açıklama gerekir" in f.last_text()
    assert set(f.buttons()) == {"Story olarak planla", "İptal"}
    assert f.items() == [] and f.approvals() == []
    f.tap(f.buttons()["Story olarak planla"])
    f.tap(f.buttons()["Yarın 10:00"])
    assert len(f.approvals()) == 1


def test_no_connected_account_is_reported_not_swallowed(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81006", connect_account=False)
    f.photo()
    f.tap(f.buttons()["Story olarak planla"])
    f.tap(f.buttons()["Yarın 10:00"])
    text = f.last_text()
    assert "Onaya gönderilemedi" in text and "Instagram" in text
    assert "Onay Bekliyor" not in text and f.approvals() == []


# --- B2: the photo is not lost ----------------------------------------


def test_a_message_in_between_does_not_lose_the_photo(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81007")
    f.photo()
    buttons = f.buttons()
    f.text("bugünkü özet")
    assert f.row() is not None
    f.tap(buttons["Story olarak planla"])
    f.tap(f.buttons()["Yarın 19:00"])
    assert len(f.approvals()) == 1


def test_posting_text_without_reply_shows_the_buttons_again(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81008")
    f.photo()
    res = f.text("bu story'yi yarın 19:00'da paylaş")
    assert res.action == "photo_prompt_repeated"
    assert "Story olarak planla" in f.buttons()
    assert f.row() is not None and f.approvals() == []


def test_typed_reply_to_the_prompt_with_type_and_time_is_accepted(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81009")
    f.photo()
    res = f.text("bu story'yi yarın 19:00'da paylaş", reply_to_text="📷 Fotoğraf Alındı ...")
    assert res.action == "photo_submitted"
    (item,) = f.items()
    assert item.content_type == "story_image" and item.status == "pending_approval"
    assert "Yarın 19:00" in f.last_text()


def test_typed_reply_without_a_time_gets_the_buttons_not_a_guess(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81010")
    f.photo()
    res = f.text("story olsun", reply_to_text="📷 Fotoğraf Alındı ...")
    assert res.action == "photo_prompt_repeated"
    assert f.items() == [] and f.row() is not None


# --- single use, expiry, ownership ----------------------------------------


def test_replayed_button_is_refused_and_creates_nothing_more(
    db_session: Session, clock: FrozenClock
) -> None:
    f = _flow(db_session, clock, "81011")
    f.photo()
    f.tap(f.buttons()["Story olarak planla"])
    slot = f.buttons()["Yarın 10:00"]
    f.tap(slot)
    assert len(f.approvals()) == 1
    res = f.tap(slot)
    assert res.action == "photo_choice_already_used"
    assert len(f.approvals()) == 1 and len(f.items()) == 1


def test_photo_download_failure_retries_without_an_open_transaction(
    db_session: Session, clock: FrozenClock, monkeypatch: Any
) -> None:
    f = _flow(db_session, clock, "81025")
    get_file = f.client.get_file
    download_file = f.client.download_file
    downloads = 0

    def fetch_metadata(file_id: str) -> dict[str, Any]:
        assert not db_session.in_transaction()
        return get_file(file_id)

    def fetch_photo(file_path: str) -> bytes:
        nonlocal downloads
        assert not db_session.in_transaction()
        downloads += 1
        if downloads == 1:
            raise RuntimeError("photo download failed")
        return download_file(file_path)

    monkeypatch.setattr(f.client, "get_file", fetch_metadata)
    monkeypatch.setattr(f.client, "download_file", fetch_photo)
    result = f.photo()
    assert result.status == "failed"
    assert not f.tg.shown()
    db_session.rollback()
    monkeypatch.setattr(f, "_next", lambda: result.update_id)
    retry = f.photo()
    assert retry.action == "photo_cached"
    assert f.row() is not None
    assert f.photo().status == "duplicate"
    assert len(f.tg.shown()) == 1
    assert downloads == 2


def test_concurrent_photo_delivery_discards_unused_staged_bytes(
    db_session: Session, clock: FrozenClock, monkeypatch: Any
) -> None:
    from app.integrations.channels.telegram import photo_download

    f = _flow(db_session, clock, "81026")
    update_id = f.update_id + 1
    monkeypatch.setattr(f, "_next", lambda: update_id)
    keys: set[str] = set()

    class Storage:
        backend = "local"

        def put(self, key: str, file: Any, mime: str) -> None:
            assert not db_session.in_transaction()
            assert file.read()
            keys.add(key)
            if len(keys) == 1:
                assert f.photo().action == "photo_cached"

        def delete(self, key: str) -> None:
            assert not db_session.in_transaction()
            keys.remove(key)

    monkeypatch.setattr(photo_download, "get_media_storage", lambda *_: Storage())
    assert f.photo().status == "duplicate"
    assert len(keys) == 1
    assert f.row() is not None
    assert len(f.tg.shown()) == 1


def test_expired_button_is_refused(db_session: Session, clock: FrozenClock) -> None:
    f = _flow(db_session, clock, "81012")
    f.photo()
    buttons = f.buttons()
    clock.advance(hours=2)
    res = f.tap(buttons["Story olarak planla"])
    assert res.action == "photo_choice_expired"
    assert f.items() == [] and f.row() is None


def test_cancel_discards_the_photo(db_session: Session, clock: FrozenClock) -> None:
    f = _flow(db_session, clock, "81013")
    f.photo()
    res = f.tap(f.buttons()["İptal"])
    assert res.action == "photo_choice_cancelled"
    assert f.row() is None and f.items() == [] and f.approvals() == []


def test_another_user_cannot_use_my_button(db_session: Session, clock: FrozenClock) -> None:
    mine = _flow(db_session, clock, "81014", name="Salon A")
    other = _flow(db_session, clock, "81015", name="Salon B")
    mine.photo()
    data = mine.buttons()["Story olarak planla"]
    res = other.tap(data)  # another linked owner, another workspace
    assert res.action == "photo_choice_already_used"
    assert mine.row() is not None  # untouched
    assert other.items() == [] and other.approvals() == []
    stranger = mine.tap(data, from_user=99999)  # not linked at all
    assert stranger.action == "photo_choice_unauthorized"
    assert mine.row() is not None and mine.items() == []


def test_a_new_photo_replaces_the_old_buttons(db_session: Session, clock: FrozenClock) -> None:
    f = _flow(db_session, clock, "81016")
    f.photo()
    old = f.buttons()["Story olarak planla"]
    f.photo()
    res = f.tap(old)
    assert res.action == "photo_choice_already_used"
    assert f.items() == []


def test_forged_button_data_is_invalid(db_session: Session, clock: FrozenClock) -> None:
    f = _flow(db_session, clock, "81017")
    f.photo()
    ref = f.buttons()["Story olarak planla"].split(":")[1]
    assert f.tap("pmd:not-a-uuid:ts").action == "photo_choice_invalid"
    assert f.tap(f"pmd:{ref}:zz").action == "photo_choice_invalid"
    assert f.tap(f"pmd:{ref}:s9").action == "photo_choice_invalid"
    assert f.items() == []


# --- time buttons ----------------------------------------


def test_a_slot_less_than_fifteen_minutes_away_is_not_offered(clock: FrozenClock) -> None:
    # 15:00 Istanbul: today 19:00 is offered.
    assert ("1", 0, "19:00") in available_slots(clock.now(), "Europe/Istanbul")
    # 18:50 Istanbul: today 19:00 is too close for an approval.
    clock.advance(hours=3, minutes=50)
    slots = available_slots(clock.now(), "Europe/Istanbul")
    assert ("1", 0, "19:00") not in slots and ("3", 1, "19:00") in slots


def test_timezone_decides_the_day_of_a_slot(clock: FrozenClock) -> None:
    # 12:00 UTC is 07:00 in New York: "Bugün 19:00" is still offered there.
    assert ("1", 0, "19:00") in available_slots(clock.now(), "America/New_York")
    # 21:00 UTC is 16:00 in New York but already 00:00 the next day in Istanbul.
    clock.advance(hours=9)
    assert ("1", 0, "19:00") in available_slots(clock.now(), "America/New_York")
    assert ("1", 0, "19:00") in available_slots(clock.now(), "Europe/Istanbul")


def test_failed_rows_never_leave_a_pending_approval_without_the_owner_knowing(
    db_session: Session, clock: FrozenClock
) -> None:
    """Whatever the owner did, every approval row has a content item awaiting approval."""
    f = _flow(db_session, clock, "81018")
    f.photo("Fiyat 500 TL")
    f.tap(f.buttons()["Post oluştur"])
    with contextlib.suppress(Exception):
        f.tap(f.buttons()["Yarın 19:00"])
    for approval in f.approvals():
        item = next(i for i in f.items() if i.id == approval.subject_id)
        assert item.status == "pending_approval"
    assert f.publish_jobs() == []


def test_submitted_photo_queues_the_approval_card_for_telegram(
    db_session: Session, clock: FrozenClock
) -> None:
    """The chain ends in the approval card: an approval row, its notification and a pending
    Telegram delivery (daytime, so not held)."""
    from app.notifications.models import Notification, NotificationDelivery

    f = _flow(db_session, clock, "81020", provider_kind="meta")
    f.photo()
    f.tap(f.buttons()["Story olarak planla"])
    f.tap(f.buttons()["Yarın 10:00"])
    (approval,) = f.approvals()
    db_session.expire_all()
    notification = db_session.scalar(
        select(Notification).where(
            Notification.workspace_id == f.ws.id,
            Notification.type == "approval.requested",
            Notification.subject_id == approval.id,
        )
    )
    assert notification is not None and notification.is_simulated is False
    delivery = db_session.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.notification_id == notification.id,
            NotificationDelivery.channel == "telegram",
        )
    )
    assert delivery is not None and delivery.status == "pending"


# --- a waiting photo does not change how other messages are routed ------------


def _pending_question(f: _Flow) -> Any:
    """One open owner question in the workspace (the smallest graph the table accepts)."""
    from app.agent.models import AgentSession, AgentThread
    from app.core.ids import new_id
    from app.inbox.models import Conversation, Message
    from app.memory.models import CustomerIdentity
    from app.owner_requests.models import OwnerQuestion

    db, now = f.db, f.clock.now()
    social = db.scalar(select(SocialAccount).where(SocialAccount.workspace_id == f.ws.id))
    assert social is not None
    conv = Conversation(
        id=new_id(),
        workspace_id=f.ws.id,
        social_account_id=social.id,
        customer_external_id="cust_route",
        customer_handle="emre_k",
        handling_mode="automatic",
        attention="none",
        last_inbound_at=now,
        is_simulated=True,
    )
    db.add(conv)
    db.flush()
    ident = CustomerIdentity(
        id=new_id(),
        workspace_id=f.ws.id,
        social_account_id=social.id,
        provider_subject_hash="hash_route",
        evidence_kind="inbound",
        created_at=now,
    )
    db.add(ident)
    db.flush()
    thread = AgentThread(
        id=new_id(),
        workspace_id=f.ws.id,
        social_account_id=social.id,
        surface="dm",
        source_ref=str(conv.id),
        dm_conversation_id=conv.id,
        customer_identity_id=ident.id,
        state="waiting_owner",
        handling_mode="agent",
        event_cursor=1,
        thread_version=1,
        ownership_generation=1,
        deletion_generation=0,
        last_activity_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(thread)
    db.flush()
    session = AgentSession(
        id=new_id(),
        workspace_id=f.ws.id,
        thread_id=thread.id,
        initiating_event_cursor=1,
        goal_key="event:1",
        status="waiting_owner",
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    db.flush()
    msg = Message(
        id=new_id(),
        workspace_id=f.ws.id,
        social_account_id=social.id,
        conversation_id=conv.id,
        direction="inbound",
        sender_kind="customer",
        external_message_id="msg_route",
        text="Yarın müsait misiniz?",
        provider_timestamp=now,
        is_simulated=True,
    )
    db.add(msg)
    db.flush()
    question = OwnerQuestion(
        id=new_id(),
        workspace_id=f.ws.id,
        social_account_id=social.id,
        thread_id=thread.id,
        session_id=session.id,
        customer_identity_id=ident.id,
        source_message_id=msg.id,
        source_cursor=1,
        source_hash="route_hash",
        knowledge_fence="kf_route",
        ownership_generation=1,
        deletion_generation=0,
        required_info="availability",
        visibility="customer_reply",
        continuation_key=f"cont_{new_id()}",
        body="Yarın 14:00 müsait mi?",
        state="pending",
        version=1,
        created_at=now,
        expires_at=now + timedelta(days=2),
    )
    db.add(question)
    db.commit()
    return question


def test_chatter_does_not_answer_or_wake_pending_questions(
    db_session: Session, clock: FrozenClock
) -> None:
    from app.owner_requests.models import OwnerAnswer, OwnerQuestion

    f = _flow(db_session, clock, "81024")
    question = _pending_question(f)
    original_jobs = set(db_session.scalars(select(Job.id).where(Job.job_type == "agent_wake")))
    for text in ("teşekkürler", "merhaba", "tamam"):
        assert f.text(text).action == "owner_command"

    # A second pending question should not turn a greeting into an ambiguity prompt.
    other = OwnerQuestion(
        **{
            column.name: getattr(question, column.name)
            for column in OwnerQuestion.__table__.columns
            if column.name not in {"id", "continuation_key"}
        },
        continuation_key=question.continuation_key + "_other",
    )
    db_session.add(other)
    db_session.flush()
    assert f.text("merhaba").action == "owner_command"
    for pending in (question, other):
        db_session.refresh(pending)
        assert pending.state == "pending" and pending.answer_id is None
    assert db_session.scalar(select(OwnerAnswer.id).limit(1)) is None
    assert set(db_session.scalars(select(Job.id).where(Job.job_type == "agent_wake"))) == (
        original_jobs
    )


def test_an_explicit_answer_reaches_the_pending_question_while_a_photo_waits(
    db_session: Session, clock: FrozenClock, monkeypatch: Any
) -> None:
    from app.integrations.channels.telegram import handlers

    f = _flow(db_session, clock, "81021")
    f.photo()
    question = _pending_question(f)
    seen: list[str] = []

    def fake_answer(**kwargs: Any) -> str:
        seen.append(kwargs["raw_text"])
        return "owner_question_answered"

    monkeypatch.setattr(handlers, "_handle_owner_question_answer", fake_answer)
    assert f.text("teşekkürler").action == "owner_command"
    assert f.text(f"cevap Q-{str(question.id)[:8]}:").action == "owner_question_usage"
    assert not seen
    answer = "Bugünkü özet saat 18:00'de hazır."
    assert f.text(f"cevap: {answer}").action == "owner_question_answered"
    card = f"Asistanınız Bilgi Bekliyor\nQ-{str(question.id)[:8]}"
    assert f.text(answer, reply_to_text=card).action == "owner_question_answered"
    assert seen == [answer, answer]
    assert f.row() is not None  # and the photo is still there


def test_a_message_about_another_story_is_not_taken_for_the_photo(
    db_session: Session, clock: FrozenClock
) -> None:
    """ "Move tomorrow's story to 19:00" reaches the command interpreter, not the photo buttons."""
    f = _flow(db_session, clock, "81022")
    f.photo()
    res = f.text("yarınki story'yi 19:00'a taşı")
    assert res.action == "owner_command"
    res = f.text("story'yi iptal et")
    assert res.action == "owner_command"
    assert f.row() is not None and f.items() == []


def test_an_agent_task_only_takes_the_photo_when_it_mentions_it(
    db_session: Session, clock: FrozenClock
) -> None:
    from app.agent.models import AccountAgent

    f = _flow(db_session, clock, "81023")
    social = db_session.scalar(select(SocialAccount).where(SocialAccount.workspace_id == f.ws.id))
    assert social is not None
    agent = db_session.scalar(
        select(AccountAgent).where(AccountAgent.social_account_id == social.id)
    )
    assert agent is not None
    agent.controller_mode, agent.state, agent.controller_epoch = "agent", "active", 1
    db_session.commit()
    f.photo()
    assert f.text("görev:").action == "agent_task_usage"
    assert f.text("Yaz dönemi üyelik fiyatı ne kadar").action == "owner_command"
    assert f.text("görev: Ahmet Bey'e randevu için dönüş yap").action == "agent_task"
    assert f.row() is not None
    assert f.text("görev: bu fotoğrafla Ahmet Bey'e dönüş yap").action == "agent_task"
    assert f.row() is None
