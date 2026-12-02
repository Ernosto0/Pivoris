"""Telegram update processing pipeline and dispatcher (ADR-012, Phase 9 Session 04)."""

from __future__ import annotations

import html
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.errors import AppError
from app.core.logging import get_logger
from app.identity.channels import LINK_CODE_EXPIRY_MINUTES, ChannelLinkService
from app.identity.models import ChannelLink, User, Workspace
from app.integrations.channels.telegram.client import TelegramClient
from app.integrations.channels.telegram.models import TelegramUpdate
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

    def get_file(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return dict(self._inner.get_file(*args, **kwargs))

    def download_file(self, *args: Any, **kwargs: Any) -> bytes:
        return bytes(self._inner.download_file(*args, **kwargs))

    def flush(self) -> None:
        pending, self._pending = self._pending, []
        for method, args, kwargs in pending:
            getattr(self._inner, method)(*args, **kwargs)


# Bot replies about linking. Before linking the bot only knows the Telegram app language
# (Turkish unless it is English); once linked, replies follow the user's Pivoris locale.
_SETTINGS_PATH = {
    "tr": "Ayarlar → Instagram bağlantısı",
    "en": "Settings → Instagram connection",
}
_TEXTS: dict[str, dict[str, str]] = {
    "tr": {
        "start": (
            "👋 <b>Pivoris'e hoş geldiniz!</b>\n\n"
            "İşletmenizin Instagram asistanıyım.\n\n"
            "<b>Burada şunları yapabilirsiniz:</b>\n"
            "• Bildirimleri ve onay isteklerini anında alın\n"
            "• İçerik ve yanıt taslaklarını inceleyip onaylayın\n"
            "• İşletmenizin durumunu sorun\n\n"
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
            "• Ask about your business status\n\n"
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


def process_update(
    session: Session,
    clock: Clock,
    update_data: dict[str, Any] | Update,
    client: TelegramClient | None = None,
    on_linked_message: LinkedMessageHook | None = None,
) -> ProcessResult:
    """Process one incoming Telegram update with deduplication and command routing."""
    tg_client = client or TelegramClient()

    update = update_data if isinstance(update_data, Update) else Update.model_validate(update_data)

    update_id = update.update_id

    # 1. Deduplication against telegram_updates global table (INV-06)
    existing = session.get(TelegramUpdate, update_id)
    if existing is not None:
        _log.info("duplicate_telegram_update_rejected", update_id=update_id)
        return ProcessResult(
            status="duplicate",
            update_id=update_id,
            channel_user_id=existing.channel_user_id,
            action="duplicate",
        )

    # 2. Extract sender and payload
    channel_user_id: str | None = None
    username: str | None = None
    chat_id: str | None = None
    message: TelegramMessage | None = update.message or update.edited_message

    if message and message.from_:
        channel_user_id = str(message.from_.id)
        username = message.from_.username
        chat_id = str(message.chat.id)
    elif update.callback_query and update.callback_query.from_:
        channel_user_id = str(update.callback_query.from_.id)
        username = update.callback_query.from_.username
        if update.callback_query.message:
            chat_id = str(update.callback_query.message.chat.id)

    # Record update in global table
    record = TelegramUpdate(
        update_id=update_id,
        received_at=clock.now(),
        status="processed",
        channel_user_id=channel_user_id,
        error=None,
    )
    session.add(record)
    session.flush()

    deferred_client = _DeferredTelegramClient(tg_client)

    def _finalize(res: ProcessResult) -> ProcessResult:
        # Commit DB work before outbound Telegram HTTP calls (no HTTP inside open DB TX).
        session.commit()
        deferred_client.flush()
        return res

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
                _log.exception("telegram_callback_processing_failed", update_id=update_id)
                session.rollback()
                rec = session.get(TelegramUpdate, update_id)
                if rec is not None:
                    rec.status = "failed"
                    rec.error = str(exc)
                    session.commit()
                return ProcessResult(
                    status="failed",
                    update_id=update_id,
                    channel_user_id=channel_user_id,
                    error=str(exc),
                )

        session.commit()
        try:
            tg_client.answer_callback_query(update.callback_query.id)
        except Exception as exc:
            _log.warning("failed_answering_callback_query", error=str(exc))
        return ProcessResult(
            status="processed",
            update_id=update_id,
            channel_user_id=channel_user_id,
            action="callback_query",
        )

    # 4. If no message or chat_id, mark ignored
    if not message or not chat_id or not channel_user_id:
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
            )

        return _finalize(
            ProcessResult(
                status="processed",
                update_id=update_id,
                channel_user_id=channel_user_id,
                action=action_name or "linked_message",
            )
        )

    except Exception as exc:
        _log.exception("telegram_update_processing_failed", update_id=update_id)
        session.rollback()
        rec = session.get(TelegramUpdate, update_id)
        if rec is not None:
            rec.status = "failed"
            rec.error = str(exc)
            session.commit()
        return ProcessResult(
            status="failed",
            update_id=update_id,
            channel_user_id=channel_user_id,
            error=str(exc),
        )
