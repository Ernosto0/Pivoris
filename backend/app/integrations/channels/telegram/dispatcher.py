"""Telegram update processing pipeline and dispatcher (ADR-012, Phase 9 Session 04)."""

from __future__ import annotations

import html
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.content.models import MediaAsset
from app.core.clock import Clock
from app.core.db import set_tenant_context
from app.core.errors import AppError
from app.core.logging import get_logger
from app.identity.channels import LINK_CODE_EXPIRY_MINUTES, ChannelLinkService
from app.identity.models import ChannelLink, User, Workspace
from app.integrations.channels.telegram.client import TelegramClient
from app.integrations.channels.telegram.models import TelegramUpdate
from app.integrations.channels.telegram.photo_download import (
    PhotoData,
    PhotoDownloadRequired,
    StoredPhoto,
    prepare_photo,
)
from app.integrations.channels.telegram.webhook_format import (
    TelegramMessage,
    Update,
)
from app.notifications.models import Notification

_log = get_logger("app.integrations.channels.telegram.dispatcher")

LinkedMessageHook = Callable[
    [Session, Clock, User, Workspace, ChannelLink, TelegramMessage, TelegramClient],
    None,
]


@dataclass(frozen=True)
class ProcessResult:
    """Outcome of processing an incoming Telegram update."""

    status: Literal["processed", "ignored", "duplicate", "failed"]
    update_id: int
    channel_user_id: str | None = None
    action: str | None = None
    error: str | None = None


class _DeferredTelegramClient:
    """Queues outbound Telegram HTTP replies until after the DB transaction commits."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self._pending: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def _queue(self, method: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self._pending.append((method, args, kwargs))
        return {}

    def send_message(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return self._queue("send_message", *args, **kwargs)

    def answer_callback_query(self, *args: Any, **kwargs: Any) -> Any:
        return self._queue("answer_callback_query", *args, **kwargs)

    def edit_message_text(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return self._queue("edit_message_text", *args, **kwargs)

    def edit_message_reply_markup(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return self._queue("edit_message_reply_markup", *args, **kwargs)

    def flush(self) -> None:
        pending, self._pending = self._pending, []
        for method, args, kwargs in pending:
            try:
                getattr(self._inner, method)(*args, **kwargs)
            except Exception as exc:
                _log.warning(
                    "telegram_reply_failed", method=method, exception_class=type(exc).__name__
                )


# Bot replies about linking. Before linking the bot only knows the Telegram app language
# (Turkish unless it is English); once linked, replies follow the user's Pivoris locale.
_SETTINGS_PATH = {
    "tr": "Çalışma alanı → Instagram bağlantısı",
    "en": "Workspace → Instagram connection",
}
_TEXTS: dict[str, dict[str, str]] = {
    "tr": {
        "start": (
            "👋 <b>Pivoris'e hoş geldiniz!</b>\n\n"
            "İşletmenizin Instagram asistanıyım.\n\n"
            "<b>Burada şunları yapabilirsiniz:</b>\n"
            "• Bildirimleri ve onay isteklerini anında alın\n"
            "• İçerik ve yanıt taslaklarını inceleyip onaylayın\n"
            "• İşletmenizin durumunu sorun\n"
            "• Asistana görev vermek için mesajı <code>görev:</code> ile başlatın\n\n"
            "<b>Hesabınızı bağlamak için:</b>\n"
            "1. Pivoris'i açın ve <i>{path}</i> sayfasına gidin\n"
            "2. <b>Telegram'ı bağla</b> düğmesine dokunun\n"
            "3. Açılan bağlantıyla buraya dönün ya da gösterilen kodu "
            "<code>/link KOD</code> olarak gönderin"
        ),
        "link_missing_code": (
            "⚠️ Lütfen 8 karakterli bağlantı kodunuzu gönderin: <code>/link KOD</code>"
        ),
        "LINK_CODE_INVALID": (
            "❌ <b>Bağlantı kodu geçersiz.</b> Kodu Pivoris'te <i>{path}</i> "
            "sayfasından kontrol edip tekrar deneyin."
        ),
        "LINK_CODE_USED": (
            "❌ <b>Bu kod zaten kullanılmış.</b> Pivoris'te <i>{path}</i> "
            "sayfasından yeni bir kod oluşturun."
        ),
        "LINK_CODE_EXPIRED": (
            "❌ <b>Bu kodun süresi doldu.</b> Kodlar {minutes} dakika geçerlidir. "
            "Pivoris'te <i>{path}</i> sayfasından yeni bir kod oluşturun."
        ),
        "link_failed": "❌ <b>Bağlantı kurulamadı:</b> {code}",
        "linked": (
            "✅ <b>Bağlantı kuruldu!</b>\n\n"
            "Hoş geldiniz, <b>{user}</b>! <b>{workspace}</b> çalışma alanına bağlandınız. "
            "Bildirimler ve onay istekleri artık buraya da gelecek."
        ),
        "unlinked": "🔌 Telegram hesabınızın Pivoris bağlantısı kaldırıldı.",
        "status_unlinked": (
            "ℹ️ <b>Hesap durumu</b>\n\n"
            "Telegram hesabınız henüz bir Pivoris çalışma alanına bağlı değil.\n\n"
            "Bağlamak için <code>/link KOD</code> gönderin."
        ),
        "status_linked": (
            "✅ <b>Pivoris'e bağlı</b>\n\n"
            "• <b>Çalışma alanı:</b> {workspace}\n"
            "• <b>Kullanıcı:</b> {user}\n"
            "• <b>Okunmamış bildirim:</b> {unread}\n"
            "• <b>Bağlantı tarihi:</b> {linked_at}\n\n"
            "Bağlantıyı kaldırmak için <code>/unlink</code> gönderin."
        ),
        "unlinked_prompt": (
            "ℹ️ Telegram hesabınız henüz bağlı değil.\n\n"
            "Pivoris'te <i>{path}</i> sayfasından bir kod oluşturup buraya "
            "<code>/link KOD</code> olarak gönderin."
        ),
    },
    "en": {
        "start": (
            "👋 <b>Welcome to Pivoris!</b>\n\n"
            "I am your business's Instagram assistant.\n\n"
            "<b>With Pivoris you can:</b>\n"
            "• Receive instant notifications and approval requests\n"
            "• Review and approve content and reply drafts\n"
            "• Ask about your business status\n"
            "• Start a message with <code>task:</code> to assign a task\n\n"
            "<b>To connect your account:</b>\n"
            "1. Open Pivoris and go to <i>{path}</i>\n"
            "2. Tap <b>Connect Telegram</b>\n"
            "3. Follow the link back here, or send the code shown as "
            "<code>/link &lt;CODE&gt;</code>"
        ),
        "link_missing_code": (
            "⚠️ Please provide your 8-character link code: <code>/link &lt;CODE&gt;</code>"
        ),
        "LINK_CODE_INVALID": (
            "❌ <b>Invalid link code.</b> Please check the code in Pivoris under "
            "<i>{path}</i> and try again."
        ),
        "LINK_CODE_USED": (
            "❌ <b>This link code has already been used.</b> Please generate a new code "
            "in Pivoris under <i>{path}</i>."
        ),
        "LINK_CODE_EXPIRED": (
            "❌ <b>This link code has expired.</b> Link codes are valid for {minutes} "
            "minutes. Please generate a new code in Pivoris under <i>{path}</i>."
        ),
        "link_failed": "❌ <b>Link failed:</b> {code}",
        "linked": (
            "✅ <b>Successfully linked!</b>\n\n"
            "Welcome, <b>{user}</b>! You are connected to workspace: <b>{workspace}</b>. "
            "Notifications and approval requests will now also arrive here."
        ),
        "unlinked": "🔌 Your Telegram account has been unlinked from Pivoris.",
        "status_unlinked": (
            "ℹ️ <b>Account Status</b>\n\n"
            "Your Telegram account is not linked to any Pivoris workspace.\n\n"
            "Use <code>/link &lt;CODE&gt;</code> to connect your account."
        ),
        "status_linked": (
            "✅ <b>Linked to Pivoris</b>\n\n"
            "• <b>Workspace:</b> {workspace}\n"
            "• <b>User:</b> {user}\n"
            "• <b>Active notifications:</b> {unread}\n"
            "• <b>Linked at:</b> {linked_at}\n\n"
            "Send <code>/unlink</code> to disconnect."
        ),
        "unlinked_prompt": (
            "ℹ️ You have not linked your Telegram account yet.\n\n"
            "Please link your account first using <code>/link &lt;CODE&gt;</code>.\n"
            "You can generate a link code in Pivoris under <i>{path}</i>."
        ),
    },
}


def _lang(locale: str | None) -> str:
    """Turkish-first: English only when the locale is explicitly English."""
    return "en" if (locale or "").lower().startswith("en") else "tr"


def _text(lang: str, key: str, **values: object) -> str:
    return _TEXTS[lang][key].format(
        path=_SETTINGS_PATH[lang], minutes=LINK_CODE_EXPIRY_MINUTES, **values
    )


def _parse_command(text: str) -> tuple[str, str]:
    """Parse text into (command, argument).

    Strips '@botname' from command if present.
    """
    parts = text.strip().split(None, 1)
    if not parts:
        return "", ""
    raw_cmd = parts[0]
    arg = parts[1].strip() if len(parts) > 1 else ""
    cmd = raw_cmd.split("@")[0].lower()
    return cmd, arg


_ERROR_REPLIES = {
    "FORBIDDEN": ("Bu işlem için yetkiniz yok.", "You do not have permission for this action."),
    "NOT_FOUND": ("Bu öğe artık geçerli değil.", "This item is no longer available."),
    "CONFLICT_STATE": ("Bu öğe artık geçerli değil.", "This item is no longer available."),
    "VALIDATION_FAILED": (
        "Mesajı kontrol edip tekrar deneyin.",
        "Check your message and try again.",
    ),
    "RATE_LIMITED": ("Biraz bekleyip tekrar deneyin.", "Wait a moment and try again."),
    "gave_up": (
        "Bir sorun oluştu, işlem yapılamadı. Tekrar deneyin.",
        "Something went wrong. Please try again.",
    ),
}


def process_update(
    session: Session,
    clock: Clock,
    update_data: dict[str, Any] | Update,
    client: TelegramClient | None = None,
    on_linked_message: LinkedMessageHook | None = None,
) -> ProcessResult:
    """Process one incoming Telegram update with deduplication and command routing."""
    update = update_data if isinstance(update_data, Update) else Update.model_validate(update_data)
    return _process_update(session, clock, update, client or TelegramClient(), on_linked_message)


def _process_update(
    session: Session,
    clock: Clock,
    update: Update,
    tg_client: TelegramClient,
    on_linked_message: LinkedMessageHook | None,
    *,
    photo_data: PhotoData | None = None,
) -> ProcessResult:
    update_id = update.update_id

    # 2. Extract sender and payload
    channel_user_id: str | None = None
    username: str | None = None
    chat_id: str | None = None
    message: TelegramMessage | None = update.message

    if message and message.from_:
        channel_user_id = str(message.from_.id)
        username = message.from_.username
        chat_id = str(message.chat.id)
    elif update.callback_query and update.callback_query.from_:
        channel_user_id = str(update.callback_query.from_.id)
        username = update.callback_query.from_.username
        if update.callback_query.message:
            chat_id = str(update.callback_query.message.chat.id)

    # A concurrent delivery waits for the initial insert or the retry's row lock.
    update_insert = insert(TelegramUpdate).values(
        update_id=update_id,
        received_at=clock.now(),
        channel_user_id=channel_user_id,
        status="processed",
    )
    inserted = session.scalar(
        update_insert.on_conflict_do_nothing().returning(TelegramUpdate.update_id)
    )
    record = session.get(TelegramUpdate, update_id, with_for_update=True)
    if record is None:
        raise RuntimeError("Telegram update ledger row is missing")
    retry = inserted is None and record.status == "failed"
    if inserted is None and not retry:
        duplicate = ProcessResult(
            status="duplicate",
            update_id=update_id,
            channel_user_id=record.channel_user_id,
            action="duplicate",
        )
        session.commit()
        return duplicate

    record.status = "processed"
    record.error = None
    work = session.begin_nested()
    deferred_client = _DeferredTelegramClient(tg_client)
    sender = (
        message.from_ if message else update.callback_query.from_ if update.callback_query else None
    )
    reply_lang = _lang(sender.language_code if sender else None)

    def _finalize(res: ProcessResult) -> ProcessResult:
        # Some media handlers roll back their own work before returning a handled result.
        if work.is_active:
            work.commit()
        else:
            session.execute(
                update_insert.on_conflict_do_update(
                    index_elements=[TelegramUpdate.update_id],
                    set_={"status": "processed", "error": None},
                    where=TelegramUpdate.status == "failed",
                )
            )
        session.commit()
        deferred_client.flush()
        return res

    def _fail(exc: Exception) -> ProcessResult:
        code = exc.code if isinstance(exc, AppError) else None
        key = "VALIDATION_FAILED" if code and code.startswith("VALIDATION_") else code
        business_error = key is not None and key in _ERROR_REPLIES
        error = code if business_error else "gave_up" if retry else "unexpected"
        status: Literal["processed", "failed"] = (
            "processed" if business_error or retry else "failed"
        )
        stored: int | None
        if work.is_active or session.get_nested_transaction() is work:
            work.rollback()
            record.status = status
            record.error = error
            stored = update_id
        else:
            # A handler that commits or rolls back its own transaction closes the
            # savepoint. Preserve a terminal result if one is already committed.
            session.rollback()
            failure = (
                update_insert.values(status=status, error=error)
                .on_conflict_do_update(
                    index_elements=[TelegramUpdate.update_id],
                    set_={"status": status, "error": error},
                    where=TelegramUpdate.status == "failed",
                )
                .returning(TelegramUpdate.update_id)
            )
            stored = session.scalar(failure)
        session.commit()
        if stored is None:
            if update.callback_query:
                fallback = _DeferredTelegramClient(tg_client)
                fallback.answer_callback_query(update.callback_query.id)
                fallback.flush()
            return ProcessResult(status="processed", update_id=update_id, action="handled")

        exception_class = type(exc).__name__
        if business_error:
            _log.info("telegram_business_error", update_id=update_id, code=code)
        elif retry:
            _log.error(
                "telegram_update_gave_up", update_id=update_id, exception_class=exception_class
            )
        else:
            _log.warning(
                "telegram_update_retry", update_id=update_id, exception_class=exception_class
            )

        reply = _DeferredTelegramClient(tg_client)
        reply_text = None
        reply_key = key if business_error else "gave_up" if retry else None
        if reply_key is not None:
            reply_text = _ERROR_REPLIES[reply_key][int(reply_lang == "en")]
        if update.callback_query:
            reply.answer_callback_query(
                update.callback_query.id, text=reply_text, show_alert=reply_text is not None
            )
        elif chat_id and reply_text:
            reply.send_message(chat_id=chat_id, text=reply_text)
        reply.flush()
        return ProcessResult(
            status=status,
            update_id=update_id,
            channel_user_id=channel_user_id,
            action="handled_error" if status == "processed" else None,
            error=error,
        )

    # 3. Handle Callback Query
    if update.callback_query:
        cb_data = (update.callback_query.data or "").strip()
        if cb_data.startswith(("act:", "fsv:", "pmd:")):
            token_str = cb_data[4:]
            from app.integrations.channels.telegram.handlers import (
                handle_approval_callback,
                handle_fact_save_callback,
            )
            from app.integrations.channels.telegram.photo_flow import handle_photo_callback

            callback = {
                "fsv:": handle_fact_save_callback,
                "pmd:": handle_photo_callback,
            }.get(cb_data[:4], handle_approval_callback)
            try:
                action_name = callback(
                    session=session,
                    clock=clock,
                    callback_query=update.callback_query,
                    token_str=token_str,
                    tg_client=deferred_client,  # type: ignore[arg-type]
                )
                return _finalize(
                    ProcessResult(
                        status="processed",
                        update_id=update_id,
                        channel_user_id=channel_user_id,
                        action=action_name,
                    )
                )
            except Exception as exc:
                return _fail(exc)

        session.commit()
        deferred_client.answer_callback_query(update.callback_query.id)
        deferred_client.flush()
        return ProcessResult(
            status="processed",
            update_id=update_id,
            channel_user_id=channel_user_id,
            action="callback_query",
        )

    # 4. If no message or chat_id, mark ignored
    if update.edited_message is not None or not message or not chat_id or not channel_user_id:
        record.status = "ignored"
        session.commit()
        return ProcessResult(
            status="ignored",
            update_id=update_id,
            channel_user_id=channel_user_id,
            action="ignored",
        )

    text = (message.text or message.caption or "").strip()
    cmd, arg = _parse_command(text)
    # Language for replies to a sender the bot cannot resolve to a Pivoris user yet.
    tg_lang = _lang(message.from_.language_code if message.from_ else None)

    # The web app's "Connect Telegram" deep link (t.me/<bot>?start=<code>) arrives as
    # "/start <code>"; redeem it exactly like "/link <code>".
    if cmd == "/start" and arg:
        cmd = "/link"

    try:
        # Route: /start
        if cmd == "/start":
            deferred_client.send_message(
                chat_id=chat_id, text=_text(tg_lang, "start"), parse_mode="HTML"
            )
            return _finalize(
                ProcessResult(
                    status="processed",
                    update_id=update_id,
                    channel_user_id=channel_user_id,
                    action="start",
                )
            )

        # Route: /link <code>
        if cmd == "/link":
            if not arg:
                deferred_client.send_message(
                    chat_id=chat_id,
                    text=_text(tg_lang, "link_missing_code"),
                    parse_mode="HTML",
                )
                return _finalize(
                    ProcessResult(
                        status="processed",
                        update_id=update_id,
                        channel_user_id=channel_user_id,
                        action="link_missing_code",
                    )
                )

            try:
                ChannelLinkService.redeem_link_code(
                    session,
                    clock,
                    channel="telegram",
                    channel_user_id=channel_user_id,
                    channel_chat_id=chat_id,
                    raw_code=arg,
                    channel_username=username,
                )
                resolved = ChannelLinkService.resolve_channel_user(
                    session, channel="telegram", channel_user_id=channel_user_id
                )
                link_lang = tg_lang
                if resolved:
                    user, workspace, _ = resolved
                    user_name = user.display_name or user.email
                    ws_name = workspace.name
                    link_lang = _lang(user.ui_locale)
                else:
                    user_name = "Pivoris"
                    ws_name = "Pivoris"

                deferred_client.send_message(
                    chat_id=chat_id,
                    text=_text(
                        link_lang,
                        "linked",
                        user=html.escape(user_name),
                        workspace=html.escape(ws_name),
                    ),
                    parse_mode="HTML",
                )
                return _finalize(
                    ProcessResult(
                        status="processed",
                        update_id=update_id,
                        channel_user_id=channel_user_id,
                        action="link_success",
                    )
                )
            except AppError as exc:
                if exc.code in ("LINK_CODE_INVALID", "LINK_CODE_USED", "LINK_CODE_EXPIRED"):
                    msg = _text(tg_lang, exc.code)
                else:
                    msg = _text(tg_lang, "link_failed", code=html.escape(exc.code))

                deferred_client.send_message(chat_id=chat_id, text=msg, parse_mode="HTML")
                return _finalize(
                    ProcessResult(
                        status="processed",
                        update_id=update_id,
                        channel_user_id=channel_user_id,
                        action=f"link_failed_{exc.code}",
                    )
                )

        # Route: /unlink
        if cmd == "/unlink":
            ChannelLinkService.unlink_by_channel(
                session,
                clock,
                channel="telegram",
                channel_user_id=channel_user_id,
            )
            deferred_client.send_message(
                chat_id=chat_id,
                text=_text(tg_lang, "unlinked"),
                parse_mode="HTML",
            )
            return _finalize(
                ProcessResult(
                    status="processed",
                    update_id=update_id,
                    channel_user_id=channel_user_id,
                    action="unlink",
                )
            )

        # Route: /status
        if cmd == "/status":
            resolved = ChannelLinkService.resolve_channel_user(
                session,
                channel="telegram",
                channel_user_id=channel_user_id,
            )
            if resolved is None:
                deferred_client.send_message(
                    chat_id=chat_id,
                    text=_text(tg_lang, "status_unlinked"),
                    parse_mode="HTML",
                )
            else:
                user, workspace, link = resolved
                user_name = user.display_name or user.email
                unread_count = (
                    session.scalar(
                        select(func.count(Notification.id)).where(
                            Notification.workspace_id == workspace.id,
                            Notification.recipient_user_id == user.id,
                            Notification.read_at.is_(None),
                        )
                    )
                    or 0
                )
                linked_time_str = link.linked_at.strftime("%Y-%m-%d %H:%M UTC")
                deferred_client.send_message(
                    chat_id=chat_id,
                    text=_text(
                        _lang(user.ui_locale),
                        "status_linked",
                        workspace=html.escape(workspace.name),
                        user=html.escape(user_name),
                        unread=unread_count,
                        linked_at=linked_time_str,
                    ),
                    parse_mode="HTML",
                )
            return _finalize(
                ProcessResult(
                    status="processed",
                    update_id=update_id,
                    channel_user_id=channel_user_id,
                    action="status",
                )
            )

        # Non-command or unhandled text
        resolved = ChannelLinkService.resolve_channel_user(
            session,
            channel="telegram",
            channel_user_id=channel_user_id,
        )

        if resolved is None:
            # Unlinked user
            deferred_client.send_message(
                chat_id=chat_id,
                text=_text(tg_lang, "unlinked_prompt"),
                parse_mode="HTML",
            )
            return _finalize(
                ProcessResult(
                    status="processed",
                    update_id=update_id,
                    channel_user_id=channel_user_id,
                    action="unlinked_prompt",
                )
            )

        # Linked user non-command message: execute custom hook or Session 05 handlers
        user, workspace, link = resolved
        reply_lang = _lang(user.ui_locale)
        action_name = "linked_message"
        if on_linked_message is not None:
            on_linked_message(
                session,
                clock,
                user,
                workspace,
                link,
                message,
                deferred_client,  # type: ignore[arg-type]
            )
        else:
            from app.integrations.channels.telegram.handlers import handle_linked_message

            action_name = handle_linked_message(
                session,
                clock,
                user,
                workspace,
                link,
                message,
                deferred_client,  # type: ignore[arg-type]
                update_id=update_id,
                photo_data=photo_data,
            )

        error = "FORBIDDEN" if action_name == "owner_question_forbidden" else None
        if error:
            record.error = error
            _log.info("telegram_business_error", update_id=update_id, code=error)
        return _finalize(
            ProcessResult(
                status="processed",
                update_id=update_id,
                channel_user_id=channel_user_id,
                action=action_name or "linked_message",
                error=error,
            )
        )

    except PhotoDownloadRequired as request:
        # The linked-user check is read-only. Release the provisional ledger claim before
        # Telegram I/O. On re-entry, lock the latest ledger row and recheck the link before
        # ingesting bytes or recording a failure. Concurrent reads cannot duplicate ingestion.
        session.rollback()
        try:
            fetched = prepare_photo(tg_client, clock, request)
        except Exception as exc:
            fetched = exc
        if not isinstance(fetched, StoredPhoto):
            return _process_update(
                session, clock, update, tg_client, on_linked_message, photo_data=fetched
            )

        staged_asset = fetched.asset
        asset_id, workspace_id, key = (
            staged_asset.id,
            staged_asset.workspace_id,
            staged_asset.storage_key,
        )
        try:
            result = _process_update(
                session, clock, update, tg_client, on_linked_message, photo_data=fetched
            )
        except Exception:
            # A database error can happen before the inner dispatcher starts, or after an
            # uncertain commit. Delete only if a fresh read confirms no asset was recorded.
            try:
                session.rollback()
                set_tenant_context(session, workspace_id)
                persisted = session.get(MediaAsset, asset_id, populate_existing=True)
                session.rollback()
                if persisted is None:
                    fetched.storage.delete(key)
            except Exception as cleanup_error:
                _log.warning(
                    "telegram_photo_cleanup_failed",
                    update_id=update_id,
                    exception_class=type(cleanup_error).__name__,
                )
            raise
        if result.action != "photo_cached":
            # A concurrent delivery or a revoked link can make the staged bytes unnecessary.
            try:
                fetched.storage.delete(key)
            except Exception as exc:
                _log.warning(
                    "telegram_photo_cleanup_failed",
                    update_id=update_id,
                    exception_class=type(exc).__name__,
                )
        return result
    except Exception as exc:
        return _fail(exc)
