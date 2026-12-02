"""Telegram message routing, reporting queries, owner tasks, and photo ingestion handlers.

(Phase 9 Session 05, ADR-012, ADR-014, ADR-024, ADR-025, AC-2, AC-3, INV-04, INV-11).
"""

from __future__ import annotations

import contextlib
import html
import re
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import String, cast, delete, select
from sqlalchemy.orm import Session

from app.agent import owner_tasks
from app.agent.models import AccountAgent, AgentThread, OwnerTask
from app.agent.repository import AgentScopeError
from app.approvals.action_tokens import ActionTokenService
from app.approvals.service import ApprovalService
from app.audit import service as audit
from app.commands import service as command_service
from app.content import media
from app.core.clock import Clock
from app.core.context import ActorRef, WorkspaceContext
from app.core.db import get_session_factory
from app.core.errors import AppError
from app.core.logging import get_logger
from app.identity.models import ChannelLink, User, Workspace, WorkspaceMember
from app.identity.service import workspace_context
from app.integrations.channels.telegram import photo_flow
from app.integrations.channels.telegram.client import TelegramClient
from app.integrations.channels.telegram.models import TelegramPendingMedia
from app.integrations.channels.telegram.photo_download import (
    FILENAME,
    MAX_PHOTO_BYTES,
    InvalidPhoto,
    PhotoData,
    PhotoDownloadRequired,
)
from app.integrations.channels.telegram.webhook_format import (
    PhotoSize,
    TelegramMessage,
)
from app.notifications.models import Notification, NotificationDelivery
from app.owner_requests import service as owner_requests_service
from app.owner_requests.models import OwnerQuestion
from app.owner_requests.service import AnswerRequest
from app.reporting import service as reporting_service

_log = get_logger("app.integrations.channels.telegram.handlers")

PENDING_MEDIA_TTL = timedelta(hours=1)  # the photo buttons stay valid this long

_QUESTION_REF_RE = re.compile(r"\bQ-([0-9a-f]{8})\b", re.IGNORECASE)
_QUESTION_HEADINGS = (
    "Asistanınız Bilgi Bekliyor",
    "Your Assistant Needs Information",
)
_TASK_ANSWER_HINT = re.compile(r"(?:yanıt|answer) (T-[0-9a-f]{8}): …", re.IGNORECASE)
_TASK_ANSWER_PREFIX = re.compile(
    r"^(?:cevap|yanıt|answer|bilgi)\s+T-([0-9a-f]{8})\s*:\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_AGENT_TASK_PREFIX = re.compile(r"^\s*(?:görev|task|agent)\s*:", re.IGNORECASE)


def _resolve_workspace_for_pending_media(
    session: Session,
    user_id: uuid.UUID,
) -> uuid.UUID | None:
    link = session.scalar(
        select(ChannelLink)
        .where(
            ChannelLink.user_id == user_id,
            ChannelLink.channel == "telegram",
            ChannelLink.status == "active",
        )
        .limit(1)
    )
    if link is not None:
        return link.workspace_id
    row = session.scalar(
        select(TelegramPendingMedia).where(TelegramPendingMedia.user_id == user_id).limit(1)
    )
    return row.workspace_id if row is not None else None


def set_pending_media(
    user_id: uuid.UUID,
    asset_id: uuid.UUID,
    now: datetime,
    *,
    session: Session | None = None,
    workspace_id: uuid.UUID | None = None,
    caption: str | None = None,
) -> uuid.UUID:
    """Persist the pending photo in PostgreSQL across API workers; returns the row id, which is
    the single-use reference in the photo buttons (a new photo replaces the older one)."""
    row_id = uuid.uuid4()

    def _write(db: Session) -> None:
        ws_id = workspace_id or _resolve_workspace_for_pending_media(db, user_id)
        if ws_id is None:
            raise AppError("WORKSPACE_NOT_FOUND")
        db.execute(
            delete(TelegramPendingMedia).where(
                TelegramPendingMedia.workspace_id == ws_id,
                TelegramPendingMedia.user_id == user_id,
            )
        )
        db.add(
            TelegramPendingMedia(
                id=row_id,
                workspace_id=ws_id,
                user_id=user_id,
                media_asset_id=asset_id,
                caption=caption,
                expires_at=now + PENDING_MEDIA_TTL,
                created_at=now,
            )
        )
        db.flush()

    if session is not None:
        _write(session)
        return row_id

    with get_session_factory()() as own_session:
        _write(own_session)
        own_session.commit()
    return row_id


def get_pending_media(
    user_id: uuid.UUID,
    now: datetime,
    *,
    session: Session | None = None,
    workspace_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """Retrieve and clear pending media intake reference if not expired."""

    def _pop(db: Session) -> uuid.UUID | None:
        stmt = select(TelegramPendingMedia).where(TelegramPendingMedia.user_id == user_id)
        if workspace_id is not None:
            stmt = stmt.where(TelegramPendingMedia.workspace_id == workspace_id)
        entry = db.scalar(stmt.order_by(TelegramPendingMedia.created_at.desc()).limit(1))
        if entry is None:
            return None
        asset_id = entry.media_asset_id
        expired = entry.expires_at <= now
        db.delete(entry)
        db.flush()
        return None if expired else asset_id

    if session is not None:
        return _pop(session)

    with get_session_factory()() as own_session:
        res = _pop(own_session)
        own_session.commit()
        return res


def _find_question_by_ref(
    session: Session,
    workspace_id: uuid.UUID,
    ref_prefix: str,
) -> OwnerQuestion | None:
    """Find workspace OwnerQuestion whose UUID starts with ``ref_prefix`` (8 hex chars)."""
    prefix = ref_prefix.lower()
    questions = session.scalars(
        select(OwnerQuestion)
        .where(OwnerQuestion.workspace_id == workspace_id)
        .order_by((OwnerQuestion.state == "pending").desc(), OwnerQuestion.created_at.desc())
    ).all()
    for q in questions:
        if str(q.id).lower().startswith(prefix):
            return q
    return None


def _resolve_replied_owner_question(
    session: Session,
    workspace_id: uuid.UUID,
    reply_msg: Any,
) -> tuple[OwnerQuestion | None, bool]:
    """Resolve the specific OwnerQuestion referenced by a Telegram ``reply_to_message``."""
    reply_text = (
        reply_msg.get("text") or reply_msg.get("caption")
        if isinstance(reply_msg, dict)
        else getattr(reply_msg, "text", None) or getattr(reply_msg, "caption", None)
    ) or ""
    if not reply_text:
        return None, False

    if not any(heading in reply_text for heading in _QUESTION_HEADINGS):
        return None, False

    ref_match = _QUESTION_REF_RE.search(reply_text)
    if ref_match is not None:
        return _find_question_by_ref(session, workspace_id, ref_match.group(1)), True

    questions = session.scalars(
        select(OwnerQuestion)
        .where(OwnerQuestion.workspace_id == workspace_id)
        .order_by((OwnerQuestion.state == "pending").desc(), OwnerQuestion.created_at.desc())
    ).all()
    plain_reply = html.unescape(reply_text)
    for q in questions:
        body = (q.body or "").strip()
        if body and (body in reply_text or body in plain_reply):
            return q, True
    return None, True


def _send_ambiguous_questions_prompt(
    tg_client: TelegramClient,
    chat_id: str,
    is_tr: bool,
    pending_questions: list[OwnerQuestion],
) -> str:
    """Ask the owner to reply to the specific question instead of guessing."""
    items = "\n".join(
        f"• <code>Q-{str(q.id)[:8]}</code> — {html.escape((q.body or '')[:80])}"
        for q in pending_questions[:5]
    )
    if is_tr:
        msg = (
            f"⚠️ <b>Birden fazla bekleyen müşteri sorusu var ({len(pending_questions)}).</b>\n\n"
            f"{items}\n\n"
            "Lütfen yanıtlamak istediğiniz soruya Telegram'da <b>Yanıtla (Reply)</b> yapın "
            "veya mesajınıza <code>Q-xxxxxxxx</code> referans kodunu ekleyin."
        )
    else:
        msg = (
            f"⚠️ <b>Multiple pending customer questions ({len(pending_questions)}).</b>\n\n"
            f"{items}\n\n"
            "Please use Telegram <b>Reply</b> on the specific question you want to answer "
            "or include its <code>Q-xxxxxxxx</code> ref code."
        )
    tg_client.send_message(chat_id=chat_id, text=msg, parse_mode="HTML")
    return "owner_question_ambiguous"


def is_reporting_query(text: str) -> bool:
    """Check if the text is a reporting or daily summary query (AC-2)."""
    cleaned = re.sub(r"[?!.,]", "", text.strip().lower())
    patterns = [
        r"bugün.*kaç.*(?:dm|mesaj)",
        r"kaç.*(?:dm|mesaj).*geldi",
        r"kaç.*(?:dm|mesaj).*aldık",
        r"bugün(?:kü)?\s*(?:özet|durum|rapor|istatistik)",
        r"günlük\s*(?:özet|rapor)",
        r"today'?s?\s*(?:summary|report|metrics|status)",
        r"how\s+many\s+(?:dms|messages|dm)\s+(?:today|received)",
        r"daily\s+summary",
    ]
    return any(re.search(pat, cleaned) for pat in patterns)


def is_agent_task(text: str) -> bool:
    """Check if the text is an instruction or task for the account agent."""
    return _AGENT_TASK_PREFIX.match(text) is not None


def _handle_task_answer(
    session: Session,
    clock: Clock,
    ctx: WorkspaceContext,
    link: ChannelLink,
    message: TelegramMessage,
    raw_text: str,
    tg_client: TelegramClient,
    is_tr: bool,
    update_id: int | None,
) -> str | None:
    chat_id = str(message.chat.id)
    prefix = _TASK_ANSWER_PREFIX.match(raw_text)
    version: int | None = None
    scoped_tasks = select(OwnerTask).where(
        OwnerTask.workspace_id == ctx.workspace_id,
        OwnerTask.requester_user_id == link.user_id,
    )
    if prefix is not None:
        candidates = session.scalars(
            scoped_tasks.where(cast(OwnerTask.id, String).startswith(prefix[1].lower())).limit(2)
        ).all()
        task = candidates[0] if len(candidates) == 1 else None
        body = prefix[2].strip()
    else:
        reply = message.reply_to_message
        if (
            chat_id != (link.channel_chat_id or link.channel_user_id)
            or not isinstance(reply, dict)
            or not isinstance(reply.get("message_id"), int)
        ):
            return None
        notification = session.scalar(
            select(Notification)
            .join(NotificationDelivery, NotificationDelivery.notification_id == Notification.id)
            .where(
                Notification.workspace_id == ctx.workspace_id,
                Notification.recipient_user_id == link.user_id,
                Notification.type == "owner_task.needs_input",
                NotificationDelivery.workspace_id == ctx.workspace_id,
                NotificationDelivery.recipient_user_id == link.user_id,
                NotificationDelivery.channel == "telegram",
                NotificationDelivery.channel_link_id == link.id,
                NotificationDelivery.status == "delivered",
                NotificationDelivery.delivery_metadata["message_id"].astext
                == str(reply["message_id"]),
            )
        )
        if notification is None:
            sender = reply.get("from")
            card_text = reply.get("text")
            hint = (
                _TASK_ANSWER_HINT.search(card_text)
                if isinstance(sender, dict)
                and sender.get("is_bot") is True
                and isinstance(card_text, str)
                else None
            )
            if hint is None:
                return None
            ref = hint[1]
            text = (
                f"Yanıtınızı yanıt {ref}: … biçiminde yazın."
                if is_tr
                else f"Type your answer as answer {ref}: …"
            )
            tg_client.send_message(chat_id=chat_id, text=text)
            return "owner_task_answer_usage"
        task = session.scalar(scoped_tasks.where(OwnerTask.id == notification.subject_id))
        version = int(notification.params["answer_version"])
        body = raw_text

    if not body:
        reply_text = (
            "Yanıtınızı yanıt T-xxxxxxxx: … biçiminde yazın."
            if is_tr
            else "Type your answer as answer T-xxxxxxxx: …"
        )
        action = "owner_task_answer_usage"
    elif task is None or task.clarification is None:
        reply_text = (
            "Bu görev artık yanıt beklemiyor."
            if is_tr
            else "This task is no longer awaiting an answer."
        )
        action = "owner_task_answer_stale"
    else:
        request_id = uuid.uuid5(
            uuid.NAMESPACE_OID,
            f"tg:task-answer:{update_id or message.message_id}:{link.id}",
        )
        try:
            with session.begin_nested():
                owner_tasks.answer(
                    session,
                    clock,
                    ctx,
                    task.social_account_id,
                    task.id,
                    body,
                    request_id,
                    expected_version=version if version is not None else len(task.answers) + 1,
                    commit=False,
                )
        except (AgentScopeError, AppError) as exc:
            if isinstance(exc, AppError) and exc.code not in {"VERSION_CONFLICT", "CONFLICT_STATE"}:
                raise
            reply_text = (
                "Bu görev sorusu artık güncel değil. Son bildirime yanıt verin."
                if is_tr
                else "This task question is out of date. Reply to the latest notification."
            )
            action = "owner_task_answer_stale"
        else:
            reply_text = (
                "Yanıt kaydedildi. Sonucu buraya göndereceğim."
                if is_tr
                else "Answer saved. I’ll send the result here."
            )
            action = "owner_task_answered"

    tg_client.send_message(chat_id=chat_id, text=reply_text)
    return action


def handle_linked_message(
    session: Session,
    clock: Clock,
    user: User,
    workspace: Workspace,
    link: ChannelLink,
    message: TelegramMessage,
    tg_client: TelegramClient,
    *,
    update_id: int | None = None,
    photo_data: PhotoData | None = None,
) -> str:
    """Route an incoming message from an authenticated, linked owner."""
    chat_id = str(message.chat.id)
    locale = (getattr(user, "ui_locale", None) or workspace.default_locale or "tr").lower()
    is_tr = locale.startswith("tr")

    member = session.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if member is None:
        msg = (
            "Bu çalışma alanına erişim yetkiniz kaldırıldı."
            if is_tr
            else "Your access to this workspace has been revoked."
        )
        tg_client.send_message(chat_id=chat_id, text=msg)
        return "forbidden"
    role = member.role
    actor = ActorRef(type="user", id=str(user.id))
    ctx = workspace_context(workspace, actor, role)
    now = clock.now()

    # -------------------------------------------------------------------------
    # 1. Inbound Photo Ingestion (AC-3, INV-11, INV-04)
    # -------------------------------------------------------------------------
    if message.photo:
        return _handle_photo(
            session=session,
            clock=clock,
            user=user,
            ctx=ctx,
            message=message,
            tg_client=tg_client,
            chat_id=chat_id,
            is_tr=is_tr,
            photo_data=photo_data,
        )

    raw_text = (message.text or "").strip()
    if not raw_text:
        return "empty"

    # A photo waiting for the owner's choice is only looked at here, never consumed: a message in
    # between (a question, a report request) must not lose it. It is used by a button tap, by a
    # reply to its prompt, or by an agent task below.
    pending_row = photo_flow.current_row(session, user.id, ctx.workspace_id, now)
    if (
        pending_row is not None
        and message.reply_to_message
        and photo_flow.is_prompt_reply(message.reply_to_message)
    ):
        return photo_flow.handle_prompt_reply(
            session=session,
            clock=clock,
            ctx=ctx,
            user=user,
            row=pending_row,
            raw_text=raw_text,
            tg_client=tg_client,
            chat_id=chat_id,
            is_tr=is_tr,
        )

    # -------------------------------------------------------------------------
    # 2. Reporting Queries (AC-2)
    # -------------------------------------------------------------------------
    # -------------------------------------------------------------------------
    # 2.5 Owner Question Reply (Phase 7.5 / ADR-024)
    # -------------------------------------------------------------------------
    task_answer = _handle_task_answer(
        session, clock, ctx, link, message, raw_text, tg_client, is_tr, update_id
    )
    if task_answer is not None:
        return task_answer

    matched_question: OwnerQuestion | None = None
    if message.reply_to_message:
        matched_question, is_question_reply = _resolve_replied_owner_question(
            session, ctx.workspace_id, message.reply_to_message
        )
        if is_question_reply and matched_question is None:
            not_found_msg = (
                "⚠️ <b>Yanıtladığınız soru bulunamadı.</b>\n\n"
                "Lütfen güncel bir soru bildirimine yanıt verin."
                if is_tr
                else "⚠️ <b>The question you replied to could not be found.</b>\n\n"
                "Please reply to an active question notification."
            )
            tg_client.send_message(chat_id=chat_id, text=not_found_msg, parse_mode="HTML")
            return "owner_question_not_found"

    prefix_match = re.match(
        r"^(?:cevap|yanıt|answer|bilgi)(?:\s+(Q-[0-9a-f]{8}))?:\s*(.*)$",
        raw_text,
        re.IGNORECASE | re.DOTALL,
    )
    if prefix_match:
        ref_code = prefix_match.group(1)
        body_text = (prefix_match.group(2) or "").strip()
        if not body_text:
            hint = (
                "Yanıtınızı <code>cevap Q-xxxxxxxx: …</code> biçiminde yazın."
                if is_tr
                else "Use <code>answer Q-xxxxxxxx: …</code> to enter your answer."
            )
            tg_client.send_message(chat_id=chat_id, text=hint, parse_mode="HTML")
            return "owner_question_usage"
        if ref_code:
            matched_question = _find_question_by_ref(session, ctx.workspace_id, ref_code[2:])
            if matched_question is None:
                not_found_msg = (
                    f"⚠️ <code>{html.escape(ref_code)}</code> kodlu soru bulunamadı."
                    if is_tr
                    else f"⚠️ Question <code>{html.escape(ref_code)}</code> was not found."
                )
                tg_client.send_message(chat_id=chat_id, text=not_found_msg, parse_mode="HTML")
                return "owner_question_not_found"
        if matched_question is None:
            pending_questions = list(
                session.scalars(
                    select(OwnerQuestion)
                    .where(
                        OwnerQuestion.workspace_id == ctx.workspace_id,
                        OwnerQuestion.state == "pending",
                        OwnerQuestion.expires_at > now,
                    )
                    .order_by(OwnerQuestion.created_at.desc())
                ).all()
            )
            if len(pending_questions) == 1:
                matched_question = pending_questions[0]
            elif len(pending_questions) > 1:
                return _send_ambiguous_questions_prompt(
                    tg_client, chat_id, is_tr, pending_questions
                )
            else:
                matched_question = session.scalar(
                    select(OwnerQuestion)
                    .where(OwnerQuestion.workspace_id == ctx.workspace_id)
                    .order_by(OwnerQuestion.created_at.desc())
                )
        if matched_question is not None:
            return _handle_owner_question_answer(
                session=session,
                clock=clock,
                ctx=ctx,
                user=user,
                raw_text=body_text,
                tg_client=tg_client,
                chat_id=chat_id,
                is_tr=is_tr,
                question=matched_question,
            )

    if matched_question is not None:
        return _handle_owner_question_answer(
            session=session,
            clock=clock,
            ctx=ctx,
            user=user,
            raw_text=raw_text,
            tg_client=tg_client,
            chat_id=chat_id,
            is_tr=is_tr,
            question=matched_question,
        )

    # -------------------------------------------------------------------------
    # 3. Account Agent Routing (ADR-024)
    # -------------------------------------------------------------------------
    active_agent = None
    if is_agent_task(raw_text):
        active_agent = session.scalar(
            select(AccountAgent)
            .where(
                AccountAgent.workspace_id == ctx.workspace_id,
                AccountAgent.controller_mode == "agent",
                AccountAgent.state == "active",
            )
            .limit(1)
        )

    if active_agent is None and is_reporting_query(raw_text):
        # Queries specifying other periods like 'dün' or 'son 7 gün' go through CommandService
        cleaned = raw_text.lower()
        if any(
            term in cleaned for term in ("dün", "yesterday", "son 7", "last 7", "hafta", "week")
        ):
            return _handle_general_command(
                session=session,
                clock=clock,
                ctx=ctx,
                raw_text=raw_text,
                tg_client=tg_client,
                chat_id=chat_id,
                is_tr=is_tr,
                update_id=update_id,
            )
        return _handle_reporting_query(
            session=session,
            clock=clock,
            ctx=ctx,
            raw_text=raw_text,
            tg_client=tg_client,
            chat_id=chat_id,
            is_tr=is_tr,
        )

    if active_agent is not None:
        task_text = _AGENT_TASK_PREFIX.sub("", raw_text, count=1).strip()
        if not task_text:
            hint = (
                "Asistana görev vermek için <code>görev: …</code> yazın."
                if is_tr
                else "Use <code>task: …</code> to assign a task."
            )
            tg_client.send_message(chat_id=chat_id, text=hint, parse_mode="HTML")
            return "agent_task_usage"
        # The agent task takes the photo with it (it is consumed only here).
        pending_asset_id = (
            get_pending_media(user.id, now, session=session, workspace_id=ctx.workspace_id)
            if pending_row is not None and photo_flow.has_photo_intent(task_text)
            else None
        )
        return _handle_agent_task(
            session=session,
            clock=clock,
            ctx=ctx,
            user=user,
            active_agent=active_agent,
            raw_text=task_text,
            pending_asset_id=pending_asset_id,
            tg_client=tg_client,
            chat_id=chat_id,
            is_tr=is_tr,
            update_id=update_id,
        )

    # A message about posting or sharing while a photo waits is not sent to the command
    # interpreter (it cannot schedule a photo); the buttons are shown again instead.
    if pending_row is not None and photo_flow.has_photo_intent(raw_text):
        photo_flow.send_prompt(tg_client, chat_id, is_tr, pending_row.id, pending_row.caption)
        return "photo_prompt_repeated"

    # -------------------------------------------------------------------------
    # 4. General Commands (CommandService.submit)
    # -------------------------------------------------------------------------
    return _handle_general_command(
        session=session,
        clock=clock,
        ctx=ctx,
        raw_text=raw_text,
        tg_client=tg_client,
        chat_id=chat_id,
        is_tr=is_tr,
        update_id=update_id,
    )


def _handle_photo(
    session: Session,
    clock: Clock,
    user: User,
    ctx: WorkspaceContext,
    message: TelegramMessage,
    tg_client: TelegramClient,
    chat_id: str,
    is_tr: bool,
    photo_data: PhotoData | None,
) -> str:
    """Validate and ingest a Telegram photo into the pending-media flow."""
    photos = message.photo or []
    best_photo: PhotoSize = max(photos, key=lambda p: (p.width * p.height, p.file_size or 0))
    too_large = best_photo.file_size if (best_photo.file_size or 0) > MAX_PHOTO_BYTES else None
    if too_large is None:
        if photo_data is None:
            raise PhotoDownloadRequired(best_photo.file_id, ctx)
        if isinstance(photo_data, Exception):
            raise photo_data
        if isinstance(photo_data, int):
            too_large = photo_data

    if too_large is not None:
        audit.record(
            session,
            ctx,
            "media.rejected",
            "media_asset",
            None,
            {
                "reason": "too_large",
                "original_filename": FILENAME,
                "byte_size": too_large,
            },
            clock=clock,
        )
        reject_msg = (
            "❌ Fotoğraf 20 MB'tan büyük olamaz." if is_tr else "❌ Photo exceeds 20 MB limit."
        )
        tg_client.send_message(chat_id=chat_id, text=reject_msg, parse_mode="HTML")
        return "photo_rejected_size"

    if isinstance(photo_data, InvalidPhoto):
        audit.record(
            session,
            ctx,
            "media.rejected",
            "media_asset",
            None,
            {
                "reason": photo_data.reason,
                "original_filename": FILENAME,
                "byte_size": photo_data.byte_size,
            },
            clock=clock,
        )
        reject_msg = "❌ Fotoğraf geçersiz." if is_tr else "❌ The photo is invalid."
        tg_client.send_message(chat_id=chat_id, text=reject_msg, parse_mode="HTML")
        return "photo_rejected"

    if photo_data is None or isinstance(photo_data, (int, Exception)):
        raise RuntimeError("Telegram photo asset is missing")

    media_asset = photo_data.asset
    if media_asset.workspace_id != ctx.workspace_id or media_asset.created_by_user_id != user.id:
        raise AppError("FORBIDDEN")
    media.record_image_upload(session, clock, ctx, media_asset)

    # The photo is never guessed at: it waits as a pending row and the owner is shown buttons
    # (story / post / cancel, then a time). A caption is kept to be used as the caption of a post
    # and dropped for a story (INV-04: nothing is drafted or published without a tap).
    caption = (message.caption or "").strip() or None
    ref = set_pending_media(
        user.id,
        media_asset.id,
        clock.now(),
        session=session,
        workspace_id=ctx.workspace_id,
        caption=caption,
    )
    photo_flow.send_prompt(tg_client, chat_id, is_tr, ref, caption)
    return "photo_cached"


def _guarantee_lines(summary: dict[str, Any], is_tr: bool) -> str:
    """ "Replies sent" and "Unverified values sent" (D-01), from the daily report's metrics. Both
    are shown even when they are zero; nothing is shown if the report has no such number."""
    unverified = summary.get("unverified_values_sent")
    if unverified is None:
        return ""
    sent = int(summary.get("replies_sent") or 0)
    if is_tr:
        lines = [
            f"• <b>Gönderilen yanıtlar:</b> {sent}",
            f"• <b>Doğrulanmamış değer gönderilen yanıt:</b> {unverified}",
        ]
    else:
        lines = [
            f"• <b>Replies sent:</b> {sent}",
            f"• <b>Replies with unverified values sent:</b> {unverified}",
        ]
    return "\n".join(lines)


def _handle_reporting_query(
    session: Session,
    clock: Clock,
    ctx: Any,
    raw_text: str,
    tg_client: TelegramClient,
    chat_id: str,
    is_tr: bool,
) -> str:
    """Fetch daily metrics from reporting service and respond to Telegram (AC-2)."""
    summary = reporting_service.get_daily_summary(session, clock, ctx)
    inbound = summary["inbound_messages"]
    conversations = summary["conversations"]
    new_convs = summary["new_conversations"]
    approvals = summary["pending_approvals"]

    is_dm_count_question = bool(
        re.search(r"kaç.*(?:dm|mesaj)", raw_text.lower())
        or re.search(r"how\s+many\s+(?:dms|messages|dm)", raw_text.lower())
    )

    from app.core.narrator import narrate_fallback

    natural_sentence = narrate_fallback(
        message_key="command.activity_summary",
        params={
            "period": "today",
            "inbound_messages": inbound,
            "conversations": conversations,
            "replies_sent": summary.get("replies_sent", 0),
            "replies_auto": summary.get("replies_auto", 0),
            "replies_approved": summary.get("replies_approved", 0),
            "replies_by_owner": summary.get("replies_by_owner", 0),
            "escalations": summary.get("escalations", 0),
            "attention_now": summary.get("attention_now", 0),
        },
        user_locale="tr" if is_tr else "en",
        user_query=raw_text,
    )

    guarantee = _guarantee_lines(summary, is_tr)

    if is_tr:
        if is_dm_count_question:
            text = (
                "📬 <b>Gelen Mesajlar</b>\n\n"
                f"{html.escape(natural_sentence)}\n\n"
                f"• <b>Toplam Gelen:</b> {inbound}\n"
                f"• <b>Yeni Konuşma:</b> {new_convs}\n"
                f"• <b>Aktif Konuşmalar:</b> {conversations}\n"
                f"• <b>Bekleyen Onaylar:</b> {approvals}"
            )
        else:
            text = (
                "📊 <b>Bugünkü Özet</b>\n\n"
                f"{html.escape(natural_sentence)}\n\n"
                f"• <b>Gelen DM / Mesaj:</b> {inbound}\n"
                f"• <b>Yeni Konuşma:</b> {new_convs}\n"
                f"• <b>Aktif Konuşmalar:</b> {conversations}\n"
                f"• <b>Bekleyen Onaylar:</b> {approvals}"
            )
    else:
        if is_dm_count_question:
            text = (
                "📬 <b>Inbound Messages</b>\n\n"
                f"{html.escape(natural_sentence)}\n\n"
                f"• <b>Total Inbound:</b> {inbound}\n"
                f"• <b>New Conversations:</b> {new_convs}\n"
                f"• <b>Active Conversations:</b> {conversations}\n"
                f"• <b>Pending Approvals:</b> {approvals}"
            )
        else:
            text = (
                "📊 <b>Today's Summary</b>\n\n"
                f"{html.escape(natural_sentence)}\n\n"
                f"• <b>Inbound DMs / Messages:</b> {inbound}\n"
                f"• <b>New Conversations:</b> {new_convs}\n"
                f"• <b>Active Conversations:</b> {conversations}\n"
                f"• <b>Pending Approvals:</b> {approvals}"
            )

    if guarantee and not is_dm_count_question:
        text += "\n\n" + guarantee
    tg_client.send_message(chat_id=chat_id, text=text, parse_mode="HTML")
    return "reporting_query"


def _handle_agent_task(
    session: Session,
    clock: Clock,
    ctx: Any,
    user: User,
    active_agent: AccountAgent,
    raw_text: str,
    pending_asset_id: uuid.UUID | None,
    tg_client: TelegramClient,
    chat_id: str,
    is_tr: bool,
    update_id: int | None,
) -> str:
    """Route instruction to active AccountAgent via owner_tasks.submit (ADR-024)."""
    client_req_id = uuid.uuid5(
        uuid.NAMESPACE_OID,
        f"tg:{update_id or clock.now().isoformat()}:{user.id}",
    )
    owner_tasks.submit(
        session,
        clock,
        ctx,
        account_id=active_agent.social_account_id,
        request_text=raw_text,
        client_request_id=client_req_id,
        media_asset_id=pending_asset_id,
        source_channel="telegram",
    )

    if is_tr:
        reply = (
            "🤖 <b>Talimat Alındı</b>\n\n"
            "Talimatınız yapay zeka asistanına iletildi:\n"
            f'<i>"{html.escape(raw_text)}"</i>\n\n'
            "Sonucu buraya göndereceğim. Yeni bir görev için "
            "mesajı <code>görev:</code> ile başlatın."
        )
    else:
        reply = (
            "🤖 <b>Task Received</b>\n\n"
            "Your instruction has been submitted to the account agent:\n"
            f'<i>"{html.escape(raw_text)}"</i>\n\n'
            "I’ll send the result here. "
            "Start a new message with <code>task:</code> to assign another task."
        )
    tg_client.send_message(chat_id=chat_id, text=reply, parse_mode="HTML")
    return "agent_task"


def _handle_general_command(
    session: Session,
    clock: Clock,
    ctx: Any,
    raw_text: str,
    tg_client: TelegramClient,
    chat_id: str,
    is_tr: bool,
    update_id: int | None,
) -> str:
    """Route general command to CommandService.submit and render result."""
    client_req_id = f"tg:{update_id or clock.now().timestamp()}"
    cmd = command_service.submit(
        session,
        clock,
        ctx,
        text=raw_text,
        client_request_id=client_req_id,
        channel="telegram",
    )

    from app.integrations.channels.base import ChannelRecipient
    from app.integrations.channels.confirmation_text import load_confirmation
    from app.integrations.channels.formatting import format_command_for_telegram

    recipient = ChannelRecipient(
        user_id=uuid.UUID(str(ctx.actor.id)),
        workspace_id=ctx.workspace_id,
        channel="telegram",
        channel_chat_id=chat_id,
        ui_locale="tr" if is_tr else "en",
        timezone=ctx.timezone,
    )
    # A new command has no outcome yet and gets no acknowledgement: the worker sends the
    # answer. Only a command that is already resolved is answered here.
    confirmation = (
        load_confirmation(session, cmd)
        if getattr(cmd, "status", None) == "awaiting_confirmation"
        else None
    )
    msg, reply_markup = format_command_for_telegram(cmd, recipient, confirmation)
    if msg is not None:
        tg_client.send_message(
            chat_id=chat_id, text=msg, parse_mode="HTML", reply_markup=reply_markup
        )
    return "owner_command"


_QUESTION_STATES = {
    "answered": ("Yanıtlandı", "Answered"),
    "cancelled": ("İptal edildi", "Cancelled"),
    "expired": ("Süresi doldu", "Expired"),
}


def _stale_question_text(state: str, is_tr: bool) -> str:
    heading = (
        "⚠️ <b>Bu soru artık yanıt beklememektedir.</b>"
        if is_tr
        else "⚠️ <b>This question is no longer awaiting an answer.</b>"
    )
    label = _QUESTION_STATES.get(state)
    if label is None:
        return heading
    status = "Mevcut durum" if is_tr else "Current status"
    return f"{heading}\n\n{status}: {label[0 if is_tr else 1]}"


def _handle_owner_question_answer(
    session: Session,
    clock: Clock,
    ctx: WorkspaceContext,
    user: User,
    raw_text: str,
    tg_client: TelegramClient,
    chat_id: str,
    is_tr: bool,
    question: OwnerQuestion,
) -> str:
    """Submit informational response to pending OwnerQuestion (ADR-024, Phase 7.5)."""
    now = clock.now()
    if question.state != "pending" or question.expires_at <= now:
        state = question.state if question.state != "pending" else "expired"
        msg = _stale_question_text(state, is_tr)
        tg_client.send_message(chat_id=chat_id, text=msg, parse_mode="HTML")
        return "owner_question_stale"

    request = AnswerRequest(
        expected_version=question.version,
        client_request_id=uuid.uuid4(),
        body=raw_text,
        kind="answer",
    )

    try:
        with session.begin_nested():
            answer = owner_requests_service.decide(
                db=session,
                clock=clock,
                ctx=ctx,
                account=question.social_account_id,
                question=question.id,
                request=request,
            )
        offer = _fact_save_offer(session, clock, ctx, answer, is_tr)
        msg = (
            "✅ <b>Bilgi kaydedildi ve asistana iletildi.</b>\n\n"
            "Müşteriye yanıt hazırlanırken bu bilgi dikkate alınacaktır."
            if is_tr
            else (
                "✅ <b>Information recorded and forwarded to the assistant.</b>\n\n"
                "This information will be used to generate a response for the customer."
            )
        )
        thread = session.scalar(
            select(AgentThread).where(
                AgentThread.id == question.thread_id,
                AgentThread.workspace_id == ctx.workspace_id,
                AgentThread.social_account_id == question.social_account_id,
            )
        )
        if thread and owner_requests_service.dm_window_closed(session, clock, thread):
            msg = (
                "✅ <b>Yanıtınız kaydedildi.</b> Müşteri tekrar yazana kadar yanıt gönderilemez."
                if is_tr
                else "✅ <b>Your answer was saved.</b> "
                "A reply can be sent once the customer messages again."
            )
        if offer is None:
            tg_client.send_message(chat_id=chat_id, text=msg, parse_mode="HTML")
        elif offer[1] is None:
            tg_client.send_message(chat_id=chat_id, text=f"{msg}\n\n{offer[0]}", parse_mode="HTML")
        else:
            tg_client.send_message(
                chat_id=chat_id,
                text=f"{msg}\n\n{offer[0]}",
                parse_mode="HTML",
                reply_markup=offer[1],
            )
        return "owner_question_answered"
    except AppError as exc:
        if exc.code == "FORBIDDEN":
            msg = (
                "Bu işlem için yetkiniz yok."
                if is_tr
                else "You do not have permission for this action."
            )
            tg_client.send_message(chat_id=chat_id, text=msg)
            return "owner_question_forbidden"
        if exc.code in ("OWNER_QUESTION_CLOSED", "VERSION_CONFLICT"):
            msg = _stale_question_text(question.state, is_tr)
            tg_client.send_message(chat_id=chat_id, text=msg, parse_mode="HTML")
            return "owner_question_stale"
        raise


def _fact_save_offer(
    session: Session,
    clock: Clock,
    ctx: WorkspaceContext,
    answer: Any,
    is_tr: bool,
) -> tuple[str, dict[str, Any] | None] | None:
    """The "save as verified fact" offer shown under the confirmation (D-05).

    A one-tap button (single-use token) when the answer is plain text. An answer that carries a
    price, hours or a contact gets a note instead: those go through the typed editor in the app.
    """
    from app.identity.permissions import has_permission
    from app.knowledge.learning import editor_type
    from app.knowledge.models import FactCandidate
    from app.owner_requests import save_tokens

    words = re.findall(r"\w+", (answer.body or "").casefold())
    courtesy = " ".join(words) in {
        "çok teşekkür ederim",
        "teşekkür ederim",
        "çok sağ olun",
        "thank you very much",
        "thanks a lot",
        "thanks so much",
        "you are welcome",
    }
    if len(words) < 3 or courtesy or answer.candidate_id is None or ctx.actor.id is None:
        return None
    candidate = session.get(FactCandidate, answer.candidate_id)
    if (
        candidate is None
        or candidate.status != "pending"
        or not has_permission(ctx.role, "knowledge.verify")
    ):
        return None
    if editor_type(candidate) is not None:
        note = (
            "ℹ️ Bu yanıt fiyat, saat veya iletişim bilgisi içeriyor. Doğrulanmış bilgi "
            "olarak kaydetmek için uygulamada İşletme bilgisi bölümünden onaylayın."
            if is_tr
            else (
                "ℹ️ This answer contains a price, hours or contact details. To save it "
                "as a verified fact, confirm it in Business knowledge in the app."
            )
        )
        return note, None
    token = save_tokens.create(session, clock, ctx, candidate.id, uuid.UUID(ctx.actor.id))
    label = "💾 Doğrulanmış bilgi olarak kaydet" if is_tr else "💾 Save as verified fact"
    prompt = (
        "Bu yanıtı doğrulanmış bilgi olarak kaydedelim mi? Asistan sonraki yanıtlarda kullanır."
        if is_tr
        else "Save this as a verified fact? The assistant will use it in future replies."
    )
    keyboard = {
        "inline_keyboard": [[{"text": label, "callback_data": save_tokens.CALLBACK_PREFIX + token}]]
    }
    return prompt, keyboard


def handle_fact_save_callback(
    session: Session,
    clock: Clock,
    callback_query: Any,
    token_str: str,
    tg_client: TelegramClient,
) -> str:
    """Consume a single-use "save as verified fact" token and accept its candidate (D-05).

    The accept is the ordinary ``knowledge.accept_candidate`` as the linked user: the token only
    proves which candidate and which person the button was meant for.
    """
    from app.knowledge import service as knowledge_service
    from app.owner_requests import save_tokens

    channel_user_id = str(callback_query.from_.id) if callback_query.from_ else ""
    chat_id = str(callback_query.message.chat.id) if callback_query.message else None
    message_id = callback_query.message.message_id if callback_query.message else None

    def finish(text: str, action: str) -> str:
        tg_client.answer_callback_query(callback_query.id, text=text, show_alert=True)
        if chat_id and message_id:
            with contextlib.suppress(Exception):
                tg_client.edit_message_reply_markup(
                    chat_id=chat_id, message_id=message_id, reply_markup={"inline_keyboard": []}
                )
        return action

    try:
        token = save_tokens.consume(session, clock, token_str, channel_user_id)
    except AppError as exc:
        if exc.code == "APPROVAL_ALREADY_DECIDED":
            return finish("Bu bilgi zaten kaydedildi / Already saved", "fact_save_already_used")
        if exc.code == "APPROVAL_EXPIRED":
            return finish("Düğmenin süresi doldu / Button expired", "fact_save_expired")
        if exc.code == "FORBIDDEN":
            return finish("Bu işlem için yetkiniz yok / Unauthorized", "fact_save_unauthorized")
        return finish("Bu düğme geçerli değil / Invalid button", "fact_save_failed")

    user = session.get(User, token.user_id)
    workspace = session.get(Workspace, token.workspace_id)
    member = (
        session.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == token.workspace_id,
                WorkspaceMember.user_id == token.user_id,
            )
        )
        if user is not None and workspace is not None
        else None
    )
    if user is None or workspace is None or member is None:
        return finish("Çalışma alanı erişimi yok / Workspace access revoked", "fact_save_failed")
    ctx = workspace_context(workspace, ActorRef.user(user.id), member.role)
    try:
        knowledge_service.accept_candidate(session, clock, ctx, token.candidate_id)
    except AppError as exc:
        # The token stays spent: a failed accept changed nothing else.
        session.commit()
        if exc.code == "CONFLICT_STATE":
            return finish("Bu öneri zaten karara bağlandı / Already handled", "fact_save_conflict")
        if exc.code == "FORBIDDEN":
            return finish("Bu işlem için yetkiniz yok / Unauthorized", "fact_save_unauthorized")
        if exc.code == "VALIDATION_FAILED":
            return finish(
                "Bu yanıt uygulamada onaylanmalı / Confirm it in the app", "fact_save_needs_editor"
            )
        return finish("Kaydedilemedi / Could not save", "fact_save_failed")

    tg_client.answer_callback_query(
        callback_query.id, text="✅ Kaydedildi / Saved", show_alert=False
    )
    if chat_id and message_id and callback_query.message:
        orig = callback_query.message.text or ""
        name = user.display_name or user.email or "Owner"
        try:
            tg_client.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=f"{orig}\n\n✅ Doğrulanmış bilgi olarak kaydedildi / Saved as a fact — {name}",
                reply_markup={"inline_keyboard": []},
            )
        except Exception:
            with contextlib.suppress(Exception):
                tg_client.edit_message_reply_markup(
                    chat_id=chat_id, message_id=message_id, reply_markup={"inline_keyboard": []}
                )
    return "fact_saved"


def handle_approval_callback(
    session: Session,
    clock: Clock,
    callback_query: Any,
    token_str: str,
    tg_client: TelegramClient,
) -> str:
    """Consume single-use action token and invoke ApprovalService.decide."""
    channel_user_id = str(callback_query.from_.id) if callback_query.from_ else ""
    chat_id = str(callback_query.message.chat.id) if callback_query.message else None
    message_id = callback_query.message.message_id if callback_query.message else None

    is_tr = (
        not (getattr(callback_query.from_, "language_code", None) or "").lower().startswith("en")
    )

    def unavailable(action: str = "approval_unavailable") -> str:
        tg_client.answer_callback_query(
            callback_query.id,
            text=(
                "Bu onay artık geçerli değil (uygulamada değiştirildi veya iptal edildi)."
                if is_tr
                else "This approval is no longer available (changed or cancelled in the app)."
            ),
            show_alert=True,
        )
        if chat_id and message_id:
            with contextlib.suppress(Exception):
                tg_client.edit_message_reply_markup(
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup={"inline_keyboard": []},
                )
        return action

    def failed() -> str:
        tg_client.answer_callback_query(
            callback_query.id,
            text=(
                "Onay işlemi gerçekleştirilemedi. Tekrar deneyin."
                if is_tr
                else "Could not process this approval. Please try again."
            ),
            show_alert=True,
        )
        return "approval_failed"

    try:
        approval, token_record = ActionTokenService.consume_action_token(
            db=session,
            clock=clock,
            token_str=token_str,
            channel_user_id=channel_user_id,
        )
    except AppError as exc:
        if exc.code in ("CONFLICT_STATE", "NOT_FOUND"):
            action = (
                "approval_failed"
                if exc.params.get("reason") == "action_token_not_found"
                else "approval_unavailable"
            )
            return unavailable(action)
        if exc.code == "APPROVAL_ALREADY_DECIDED":
            tg_client.answer_callback_query(
                callback_query.id,
                text="Bu onay zaten karara bağlandı / Already decided",
                show_alert=True,
            )
            if chat_id and message_id:
                with contextlib.suppress(Exception):
                    tg_client.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=message_id,
                        reply_markup={"inline_keyboard": []},
                    )
            return "approval_already_decided"
        elif exc.code == "APPROVAL_EXPIRED":
            tg_client.answer_callback_query(
                callback_query.id,
                text="Onay süresi doldu / Approval expired",
                show_alert=True,
            )
            if chat_id and message_id:
                with contextlib.suppress(Exception):
                    tg_client.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=message_id,
                        reply_markup={"inline_keyboard": []},
                    )
            return "approval_expired"
        elif exc.code == "FORBIDDEN":
            tg_client.answer_callback_query(
                callback_query.id,
                text="Bu onay için yetkiniz yok / Unauthorized",
                show_alert=True,
            )
            return "approval_unauthorized"
        return failed()

    # Resolve workspace, user and member context for ApprovalService.decide
    user = session.get(User, token_record.user_id)
    workspace = session.get(Workspace, token_record.workspace_id)
    if user is None or workspace is None:
        tg_client.answer_callback_query(
            callback_query.id,
            text="Kullanıcı veya çalışma alanı bulunamadı",
            show_alert=True,
        )
        return "approval_failed"

    member = session.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if member is None:
        tg_client.answer_callback_query(
            callback_query.id,
            text="Çalışma alanı erişiminiz kaldırıldı / Workspace access revoked",
            show_alert=True,
        )
        return "approval_failed"
    is_tr = not (user.ui_locale or "").lower().startswith("en")
    role = member.role
    ctx = workspace_context(workspace, ActorRef.user(user.id), role)

    decision_val = "approve" if token_record.decision == "approved" else "reject"

    try:
        ApprovalService.decide(
            session=session,
            clock=clock,
            ctx=ctx,
            approval_id=approval.id,
            decision=decision_val,
            payload_hash=token_record.payload_hash,
            channel="telegram",
        )
    except AppError as exc:
        if exc.code in ("CONFLICT_STATE", "NOT_FOUND"):
            return unavailable()
        if exc.code == "APPROVAL_ALREADY_DECIDED":
            tg_client.answer_callback_query(
                callback_query.id,
                text="Bu onay zaten karara bağlandı / Already decided",
                show_alert=True,
            )
            if chat_id and message_id:
                with contextlib.suppress(Exception):
                    tg_client.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=message_id,
                        reply_markup={"inline_keyboard": []},
                    )
            return "approval_already_decided"
        elif exc.code == "APPROVAL_EXPIRED":
            tg_client.answer_callback_query(
                callback_query.id,
                text="Onay süresi doldu / Approval expired",
                show_alert=True,
            )
            if chat_id and message_id:
                with contextlib.suppress(Exception):
                    tg_client.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=message_id,
                        reply_markup={"inline_keyboard": []},
                    )
            return "approval_expired"
        elif exc.code == "APPROVAL_STALE":
            tg_client.answer_callback_query(
                callback_query.id,
                text="Onay içeriği değişti / Approval stale",
                show_alert=True,
            )
            if chat_id and message_id:
                with contextlib.suppress(Exception):
                    tg_client.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=message_id,
                        reply_markup={"inline_keyboard": []},
                    )
            return "approval_stale"
        elif exc.code == "FORBIDDEN":
            tg_client.answer_callback_query(
                callback_query.id,
                text="Bu onay için yetkiniz yok / Unauthorized",
                show_alert=True,
            )
            return "approval_unauthorized"
        raise

    is_approved = token_record.decision == "approved"
    decision_text = "Onaylandı" if is_approved else "Reddedildi"
    badge_icon = "✅" if is_approved else "❌"

    tg_client.answer_callback_query(
        callback_query.id,
        text=f"{badge_icon} {decision_text}",
        show_alert=False,
    )

    if chat_id and message_id and callback_query.message:
        orig_text = callback_query.message.text or ""
        user_name = user.display_name or user.email or "Owner"
        new_text = orig_text + f"\n\n{badge_icon} {decision_text} — {user_name}"
        try:
            tg_client.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=new_text,
                reply_markup={"inline_keyboard": []},
            )
        except Exception:
            with contextlib.suppress(Exception):
                tg_client.edit_message_reply_markup(
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup={"inline_keyboard": []},
                )

    return "approval_decided"
