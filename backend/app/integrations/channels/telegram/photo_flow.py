"""Telegram photo flow: a photo is answered with buttons, never guessed at (Wave 1, S1).

An owner sends a photo (with or without a caption). The bot stores it as a
``telegram_pending_media`` row and replies with ``Story olarak planla / Post oluştur / İptal``,
then time buttons. The row's id is the single-use reference in every button's callback data
(``pmd:<id>:<code>``); only the linked owner it was made for can use it, it expires, and it is
deleted once the owner submits or cancels, so a replay finds nothing (INV-16 spirit).

Nothing here publishes (INV-04): a tap on a time submits the draft through
``content_service.submit(self_approve=False)``, which either creates a pending approval or raises
``CONTENT_VALIDATION_FAILED``. The reply states which of the two actually happened (INV-18).
"""

from __future__ import annotations

import contextlib
import html
import re
import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.content import service as content_service
from app.content.scheduling import MIN_LEAD_FOR_APPROVAL
from app.content.service import ScheduleRequest
from app.core.clock import Clock
from app.core.config import get_settings
from app.core.context import ActorRef, WorkspaceContext
from app.core.errors import AppError
from app.core.logging import get_logger
from app.identity.channels import ChannelLinkService
from app.identity.models import User, WorkspaceMember
from app.identity.service import workspace_context
from app.integrations.channels.telegram.client import TelegramClient
from app.integrations.channels.telegram.models import TelegramPendingMedia
from app.notifications.delivery_policy import (
    EXPIRY_BYPASS_THRESHOLD_SECONDS,
    is_in_quiet_hours,
)

_log = get_logger("app.integrations.channels.telegram.photo_flow")

CALLBACK_PREFIX = "pmd:"
PROMPT_HEADINGS = ("Fotoğraf Alındı", "Photo Received")
CAPTION_PREVIEW_CHARS = 120

# Button codes after ``pmd:<id>:``.
CODE_STORY = "ts"
CODE_POST = "tp"
CODE_BACK = "b"
CODE_CANCEL = "x"
# ``s1..s3`` (story) and ``p1..p3`` (post): the three time slots.
SLOTS: dict[str, tuple[int, str]] = {"1": (0, "19:00"), "2": (1, "10:00"), "3": (1, "19:00")}

_KIND_BY_PREFIX = {"s": "story", "p": "post"}
_CONTENT_TYPE = {"story": "story_image", "post": "feed_image"}

_TIME_RE = re.compile(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b")
_STORY_WORDS = ("story", "hikaye", "hikâye")
_POST_WORDS = ("post", "gönderi", "gonderi")
# Phrases that point at the photo itself. A message about another story or post ("yarınki story'yi
# 19:00'a taşı") must reach the command interpreter even while a photo waits.
_PHOTO_PHRASES = (
    "bu story",
    "bu hikaye",
    "bu hikâye",
    "bu post",
    "bu gönderi",
    "bu gonderi",
    "bu foto",
    "bu görsel",
    "bu resim",
    "fotoğraf",
    "fotograf",
    "this photo",
    "this story",
    "this post",
    "this image",
    "this picture",
)


# --- wording ----------------------------------------


def _lang(is_tr: bool) -> str:
    return "tr" if is_tr else "en"


def _slot_label(is_tr: bool, day_offset: int, hhmm: str) -> str:
    if is_tr:
        return f"{'Bugün' if day_offset == 0 else 'Yarın'} {hhmm}"
    return f"{'Today' if day_offset == 0 else 'Tomorrow'} {hhmm}"


def _kind_label(kind: str, is_tr: bool) -> str:
    if kind == "story":
        return "Story"
    return "Post"


# --- keyboards ----------------------------------------


def _data(ref: uuid.UUID, code: str) -> str:
    # ``pmd:`` (4) + 32 hex + ``:`` + code (<= 2) stays far under Telegram's 64-byte limit.
    return f"{CALLBACK_PREFIX}{ref.hex}:{code}"


def type_keyboard(ref: uuid.UUID, is_tr: bool) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {
                    "text": "Story olarak planla" if is_tr else "Schedule as story",
                    "callback_data": _data(ref, CODE_STORY),
                },
                {
                    "text": "Post oluştur" if is_tr else "Create post",
                    "callback_data": _data(ref, CODE_POST),
                },
            ],
            [{"text": "İptal" if is_tr else "Cancel", "callback_data": _data(ref, CODE_CANCEL)}],
        ]
    }


def story_keyboard(ref: uuid.UUID, is_tr: bool) -> dict[str, Any]:
    """Shown when a post was chosen for a photo without a caption."""
    keyboard = type_keyboard(ref, is_tr)
    story = keyboard["inline_keyboard"][0][0]
    cancel = keyboard["inline_keyboard"][1][0]
    return {"inline_keyboard": [[story], [cancel]]}


def available_slots(now: datetime, timezone: str) -> list[tuple[str, int, str]]:
    """The time buttons that are still at least the approval lead (15 min) ahead, in the
    workspace timezone (INV-19): ``[(slot_id, day_offset, "HH:MM")]``."""
    zone = ZoneInfo(timezone)
    local_now = now.astimezone(zone)
    out: list[tuple[str, int, str]] = []
    for slot_id, (offset, hhmm) in SLOTS.items():
        hour, minute = (int(part) for part in hhmm.split(":"))
        target = (local_now + timedelta(days=offset)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        if target - local_now >= MIN_LEAD_FOR_APPROVAL + timedelta(minutes=1):
            out.append((slot_id, offset, hhmm))
    return out


def time_keyboard(
    ref: uuid.UUID,
    kind: str,
    is_tr: bool,
    now: datetime,
    timezone: str,
) -> dict[str, Any]:
    prefix = "s" if kind == "story" else "p"
    slots = [
        {
            "text": _slot_label(is_tr, offset, hhmm),
            "callback_data": _data(ref, f"{prefix}{slot_id}"),
        }
        for slot_id, offset, hhmm in available_slots(now, timezone)
    ]
    rows: list[list[dict[str, str]]] = [slots] if slots else []
    rows.append(
        [
            {"text": "Geri" if is_tr else "Back", "callback_data": _data(ref, CODE_BACK)},
            {"text": "İptal" if is_tr else "Cancel", "callback_data": _data(ref, CODE_CANCEL)},
        ]
    )
    return {"inline_keyboard": rows}


# --- the prompt ----------------------------------------


def prompt_text(is_tr: bool, caption: str | None) -> str:
    preview = ""
    if caption:
        shown = (
            caption
            if len(caption) <= CAPTION_PREVIEW_CHARS
            else caption[:CAPTION_PREVIEW_CHARS] + "…"
        )
        preview = (
            f"\n\nYazdığınız metin: <i>{html.escape(shown)}</i>"
            if is_tr
            else f"\n\nYour text: <i>{html.escape(shown)}</i>"
        )
    if is_tr:
        return (
            "📷 <b>Fotoğraf Alındı</b>\n\n"
            "Bu fotoğrafla ne yapmak istersiniz? Aşağıdan seçin; hiçbir şey sizin onayınız "
            "olmadan yayınlanmaz." + preview
        )
    return (
        "📷 <b>Photo Received</b>\n\n"
        "What would you like to do with this photo? Choose below; nothing is published "
        "without your approval." + preview
    )


def send_prompt(
    tg_client: TelegramClient, chat_id: str, is_tr: bool, ref: uuid.UUID, caption: str | None
) -> None:
    tg_client.send_message(
        chat_id=chat_id,
        text=prompt_text(is_tr, caption),
        parse_mode="HTML",
        reply_markup=type_keyboard(ref, is_tr),
    )


def is_prompt_reply(reply_to_message: Any) -> bool:
    """Whether a message is a reply to the photo prompt (matched by its heading, like the owner
    question prompt: the prompt is sent through a deferred client, so its id is not known)."""
    text = getattr(reply_to_message, "text", None)
    if text is None and isinstance(reply_to_message, dict):
        text = reply_to_message.get("text")
    return isinstance(text, str) and any(heading in text for heading in PROMPT_HEADINGS)


def has_photo_intent(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in _PHOTO_PHRASES)


# --- free-text fallback (a reply to the prompt) ---------------------------------------------------


def parse_followup(text: str, today_local: Any) -> tuple[str | None, Any, str | None]:
    """``(kind, local_date, "HH:MM")`` read from a reply to the photo prompt; each part is
    ``None`` when the text does not say it. Only used for a message that replies to the prompt."""
    lowered = text.lower()
    kind: str | None = None
    if any(word in lowered for word in _STORY_WORDS):
        kind = "story"
    elif any(word in lowered for word in _POST_WORDS):
        kind = "post"
    match = _TIME_RE.search(lowered)
    hhmm = f"{int(match.group(1)):02d}:{match.group(2)}" if match else None
    target = None
    if hhmm is not None:
        target = (
            today_local + timedelta(days=1)
            if ("yarın" in lowered or "tomorrow" in lowered)
            else today_local
        )
    return kind, target, hhmm


# --- state ----------------------------------------


def _row_for(
    session: Session, ref: uuid.UUID, user_id: uuid.UUID, workspace_id: uuid.UUID
) -> TelegramPendingMedia | None:
    return session.scalar(
        select(TelegramPendingMedia)
        .where(
            TelegramPendingMedia.id == ref,
            TelegramPendingMedia.user_id == user_id,
            TelegramPendingMedia.workspace_id == workspace_id,
        )
        .with_for_update()
    )


def _client_request_id(row_id: uuid.UUID, kind: str, with_caption: bool) -> str:
    return f"tg:pm:{row_id.hex}:{kind}:{'c' if with_caption else 'n'}"


def _cancel_drafts(session: Session, clock: Clock, ctx: WorkspaceContext, row: Any) -> None:
    """Cancel the drafts a failed attempt left behind (best effort: a draft the owner already
    submitted elsewhere is not a draft any more and is left alone)."""
    for kind in ("story", "post"):
        for with_caption in (True, False):
            item = content_service.existing_for_request(
                session,
                ctx,
                content_service.author_id(ctx),
                _client_request_id(row.id, kind, with_caption),
            )
            if item is not None and item.status == "draft":
                with contextlib.suppress(AppError):
                    content_service.cancel(session, clock, ctx, item.id)


# --- the reply to a tap or a typed follow-up ---------------------------------


def _issue_lines(errors: list[dict[str, Any]], is_tr: bool) -> str:
    seen: list[str] = []
    for error in errors:
        message = str(error.get("message") or error.get("code") or "")
        if message and message not in seen:
            seen.append(message)
    return "\n".join(f"• {html.escape(m)}" for m in seen)


def submit_choice(
    session: Session,
    clock: Clock,
    ctx: WorkspaceContext,
    row_id: uuid.UUID,
    *,
    kind: str,
    slot_date: Any,
    slot_time: str,
    is_tr: bool,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Draft and submit the photo for approval. Returns ``(ok, html_text, keyboard)``.

    ``ok`` is true only when a pending approval exists. On a validation failure nothing is said
    to be waiting for approval, the photo stays chosen (row kept) and the owner is told why.
    """
    row = session.get(TelegramPendingMedia, row_id)
    if row is None:
        return False, _gone_text(is_tr), None
    caption = None if kind == "story" else (row.caption or None)
    ref = row.id
    media_asset_id = row.media_asset_id
    discarded_caption = bool(row.caption) and kind == "story"
    display = _kind_label(kind, is_tr)
    settings = get_settings()
    try:
        item, _ = content_service.create_draft(
            session,
            clock,
            ctx,
            content_type=_CONTENT_TYPE[kind],
            title=f"Telegram {display} Draft",
            caption=caption,
            media_asset_id=media_asset_id,
            client_request_id=_client_request_id(ref, kind, caption is not None),
        )
        if item.status != "draft":
            return False, _gone_text(is_tr), None
        content_service.submit(
            session,
            clock,
            settings,
            ctx,
            item.id,
            schedule=ScheduleRequest(local_date=slot_date, local_time=slot_time),
            self_approve=False,
            expected_version=item.version,
        )
    except AppError as exc:
        session.rollback()
        return False, *_failure(exc, ref, kind, caption, clock, ctx, is_tr)

    session.execute(delete(TelegramPendingMedia).where(TelegramPendingMedia.id == ref))
    session.commit()
    zone = ZoneInfo(ctx.timezone)
    local_today = clock.now().astimezone(zone).date()
    when = _when_label(slot_date, slot_time, local_today, is_tr)
    hour, minute = (int(part) for part in slot_time.split(":"))
    scheduled_at = datetime.combine(slot_date, datetime.min.time(), tzinfo=zone).replace(
        hour=hour, minute=minute
    )
    # The approval card is held until morning only when it is not about to expire (the same
    # two-hour rule as the delivery policy).
    held = (
        is_in_quiet_hours(clock.now(), ctx.timezone)
        and (scheduled_at - clock.now()).total_seconds() >= EXPIRY_BYPASS_THRESHOLD_SECONDS
    )
    if is_tr:
        text = (
            f"✅ <b>{display} onayınıza gönderildi</b>\n\n"
            f"• <b>Planlanan zaman:</b> {when}\n"
            "• <b>Durum:</b> Onay bekliyor. Siz onaylamadan yayınlanmaz.\n"
        )
        if discarded_caption:
            text += "\nℹ️ Hikâyeler açıklamasız yayınlanır, yazdığınız metin kullanılmadı.\n"
        text += (
            "\n🌙 Gece saatleri olduğu için onay kartı sabah 08:00'de gelir; "
            "isterseniz uygulamadan hemen onaylayabilirsiniz."
            if held
            else "\nOnay kartı birazdan gelecek."
        )
    else:
        text = (
            f"✅ <b>{display} sent for your approval</b>\n\n"
            f"• <b>Scheduled for:</b> {when}\n"
            "• <b>Status:</b> Waiting for approval. Nothing is published until you approve.\n"
        )
        if discarded_caption:
            text += "\nℹ️ Stories are published without a caption; your text was not used.\n"
        text += (
            "\n🌙 It is quiet hours, so the approval card arrives at 08:00; you can approve in the "
            "app right away."
            if held
            else "\nThe approval card will arrive shortly."
        )
    return True, text, None


def _when_label(slot_date: Any, slot_time: str, local_today: Any, is_tr: bool) -> str:
    if slot_date == local_today:
        return f"{'Bugün' if is_tr else 'Today'} {slot_time}"
    if slot_date == local_today + timedelta(days=1):
        return f"{'Yarın' if is_tr else 'Tomorrow'} {slot_time}"
    return f"{slot_date.strftime('%d.%m.%Y')} {slot_time}"


def _gone_text(is_tr: bool) -> str:
    return (
        "Bu düğme artık geçerli değil. Fotoğrafı yeniden gönderin."
        if is_tr
        else "This button is no longer valid. Send the photo again."
    )


def _failure(
    exc: AppError,
    ref: uuid.UUID,
    kind: str,
    caption: str | None,
    clock: Clock,
    ctx: WorkspaceContext,
    is_tr: bool,
) -> tuple[str, dict[str, Any] | None]:
    """The owner-facing explanation of a submit that did not create an approval."""
    keyboard = time_keyboard(ref, kind, is_tr, clock.now(), ctx.timezone)
    errors = exc.params.get("errors") if exc.code == "CONTENT_VALIDATION_FAILED" else None
    if isinstance(errors, list) and errors:
        codes = {str(e.get("code")) for e in errors}
        head = (
            "⚠️ <b>Onaya gönderilemedi</b> (hiçbir şey yayınlanmadı):"
            if is_tr
            else "⚠️ <b>Could not be sent for approval</b> (nothing was published):"
        )
        body = _issue_lines(errors, is_tr)
        tail = ""
        if "ACCOUNT_NOT_CONNECTED" in codes:
            tail = (
                "\n\nÖnce Instagram hesabınızı uygulamadan bağlayın."
                if is_tr
                else "\n\nConnect your Instagram account in the app first."
            )
            keyboard = {"inline_keyboard": [keyboard["inline_keyboard"][-1]]}
        elif "CLAIM_VALIDATION_FAILED" in codes and caption:
            tail = (
                "\n\nMetindeki saat, fiyat veya tarih doğrulanmış bilgiden gelmiyor. "
                "Fotoğrafı düzeltilmiş açıklamayla yeniden gönderin veya taslağı uygulamadan "
                "düzenleyin."
                if is_tr
                else "\n\nA time, price or date in the text is not from verified information. "
                "Send the photo again with a corrected caption, or edit the draft in the app."
            )
        elif codes & {"SCHEDULE_IN_PAST", "SCHEDULE_TOO_SOON_FOR_APPROVAL"}:
            tail = "\n\nBaşka bir zaman seçin." if is_tr else "\n\nPick another time."
        return f"{head}\n{body}{tail}", keyboard
    _log.info("telegram_photo_submit_refused", code=exc.code)
    text = (
        "⚠️ Bu içerik şu anda onaya gönderilemedi (hiçbir şey yayınlanmadı). "
        "Lütfen uygulamadan deneyin."
        if is_tr
        else "⚠️ This could not be sent for approval right now (nothing was published). "
        "Please try in the app."
    )
    return text, keyboard


# --- the tap ----------------------------------------


def handle_photo_callback(
    session: Session,
    clock: Clock,
    callback_query: Any,
    token_str: str,
    tg_client: TelegramClient,
) -> str:
    """Handle a ``pmd:<id>:<code>`` tap: choose the type, choose the time, go back or cancel."""
    channel_user_id = str(callback_query.from_.id) if callback_query.from_ else ""
    chat_id = str(callback_query.message.chat.id) if callback_query.message else None
    message_id = callback_query.message.message_id if callback_query.message else None

    def alert(text: str, action: str, *, strip: bool = True) -> str:
        tg_client.answer_callback_query(callback_query.id, text=text, show_alert=True)
        if strip and chat_id and message_id:
            with contextlib.suppress(Exception):
                tg_client.edit_message_reply_markup(
                    chat_id=chat_id, message_id=message_id, reply_markup={"inline_keyboard": []}
                )
        return action

    def show(text: str, keyboard: dict[str, Any] | None) -> None:
        tg_client.answer_callback_query(callback_query.id)
        if chat_id and message_id:
            with contextlib.suppress(Exception):
                tg_client.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    parse_mode="HTML",
                    reply_markup=keyboard if keyboard is not None else {"inline_keyboard": []},
                )

    ref_hex, _, code = token_str.partition(":")
    try:
        ref = uuid.UUID(hex=ref_hex)
    except ValueError:
        return alert("Bu düğme geçerli değil / Invalid button", "photo_choice_invalid")

    resolved = ChannelLinkService.resolve_channel_user(
        session, channel="telegram", channel_user_id=channel_user_id
    )
    if resolved is None:
        return alert("Bu işlem için yetkiniz yok / Unauthorized", "photo_choice_unauthorized")
    user, workspace, _link = resolved
    is_tr = (
        (getattr(user, "ui_locale", None) or workspace.default_locale or "tr")
        .lower()
        .startswith("tr")
    )

    row = _row_for(session, ref, user.id, workspace.id)
    if row is None:
        return alert(
            "Bu düğme zaten kullanıldı veya geçersiz / Already used or invalid",
            "photo_choice_already_used",
        )
    if row.expires_at <= clock.now():
        session.delete(row)
        session.commit()
        return alert(
            "Düğmenin süresi doldu, fotoğrafı yeniden gönderin / Expired, send the photo again",
            "photo_choice_expired",
        )

    member = session.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if member is None:
        return alert(
            "Çalışma alanı erişimi yok / Workspace access revoked", "photo_choice_forbidden"
        )
    ctx = workspace_context(workspace, ActorRef.user(user.id), member.role)

    if code == CODE_CANCEL:
        _cancel_drafts(session, clock, ctx, row)
        session.execute(delete(TelegramPendingMedia).where(TelegramPendingMedia.id == ref))
        session.commit()
        show(
            "İptal edildi. Hiçbir şey planlanmadı."
            if is_tr
            else "Cancelled. Nothing was scheduled.",
            None,
        )
        return "photo_choice_cancelled"

    if code == CODE_BACK:
        show(prompt_text(is_tr, row.caption), type_keyboard(ref, is_tr))
        return "photo_choice_back"

    if code in (CODE_STORY, CODE_POST):
        kind = "story" if code == CODE_STORY else "post"
        if kind == "post" and not row.caption:
            # A feed post needs a caption (a story must not have one): say so instead of letting
            # the submit fail, and keep the photo for a story.
            show(
                (
                    "Post için bir açıklama gerekir. Fotoğrafı açıklamasıyla birlikte yeniden "
                    "gönderin veya bu fotoğrafı story olarak planlayın."
                    if is_tr
                    else "A post needs a caption. Send the photo again with a caption, or "
                    "schedule this photo as a story."
                ),
                story_keyboard(ref, is_tr),
            )
            return "photo_choice_caption_needed"
        label = _kind_label(kind, is_tr)
        question = (
            f"<b>{label}</b> seçildi. Ne zaman paylaşılsın? (Onayınıza gelir.)"
            if is_tr
            else f"<b>{label}</b> chosen. When should it go out? (It comes to you for approval.)"
        )
        if kind == "story" and row.caption:
            question += (
                "\n\nℹ️ Hikâyeler açıklamasız yayınlanır, yazdığınız metin kullanılmayacak."
                if is_tr
                else "\n\nℹ️ Stories are published without a caption; your text will not be used."
            )
        show(question, time_keyboard(ref, kind, is_tr, clock.now(), ctx.timezone))
        return "photo_choice_type"

    prefix, slot_id = code[:1], code[1:]
    kind_for_slot = _KIND_BY_PREFIX.get(prefix)
    slot = SLOTS.get(slot_id)
    if kind_for_slot is None or slot is None or len(code) != 2:
        return alert("Bu düğme geçerli değil / Invalid button", "photo_choice_invalid")

    day_offset, hhmm = slot
    local_today = clock.now().astimezone(ZoneInfo(ctx.timezone)).date()
    ok, text, keyboard = submit_choice(
        session,
        clock,
        ctx,
        ref,
        kind=kind_for_slot,
        slot_date=local_today + timedelta(days=day_offset),
        slot_time=hhmm,
        is_tr=is_tr,
    )
    show(text, keyboard)
    return "photo_submitted" if ok else "photo_submit_refused"


# --- a typed reply to the prompt ----------------------------------------


def handle_prompt_reply(
    session: Session,
    clock: Clock,
    ctx: WorkspaceContext,
    user: User,
    row: TelegramPendingMedia,
    raw_text: str,
    tg_client: TelegramClient,
    chat_id: str,
    is_tr: bool,
) -> str:
    """The text fallback for an owner who replies to the photo prompt: type and time are read
    only when both are stated; anything else gets the buttons again (never a guess)."""
    today_local = clock.now().astimezone(ZoneInfo(ctx.timezone)).date()
    kind, slot_date, slot_time = parse_followup(raw_text, today_local)
    if kind is None or slot_date is None or slot_time is None:
        tg_client.send_message(
            chat_id=chat_id,
            text=prompt_text(is_tr, row.caption),
            parse_mode="HTML",
            reply_markup=type_keyboard(row.id, is_tr),
        )
        return "photo_prompt_repeated"
    ok, text, keyboard = submit_choice(
        session,
        clock,
        ctx,
        row.id,
        kind=kind,
        slot_date=slot_date,
        slot_time=slot_time,
        is_tr=is_tr,
    )
    tg_client.send_message(chat_id=chat_id, text=text, parse_mode="HTML", reply_markup=keyboard)
    return "photo_submitted" if ok else "photo_submit_refused"


def current_row(
    session: Session, user_id: uuid.UUID, workspace_id: uuid.UUID, now: datetime
) -> TelegramPendingMedia | None:
    """The owner's live (unexpired) pending photo, without consuming it."""
    row = session.scalar(
        select(TelegramPendingMedia)
        .where(
            TelegramPendingMedia.user_id == user_id,
            TelegramPendingMedia.workspace_id == workspace_id,
        )
        .order_by(TelegramPendingMedia.created_at.desc())
        .limit(1)
    )
    if row is None or row.expires_at <= now:
        return None
    return row


__all__ = [
    "CALLBACK_PREFIX",
    "current_row",
    "handle_photo_callback",
    "handle_prompt_reply",
    "has_photo_intent",
    "is_prompt_reply",
    "send_prompt",
]
