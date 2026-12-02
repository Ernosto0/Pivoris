"""Channel-agnostic formatters for OwnerCommand outcomes (Telegram, WhatsApp, etc.).

Ensures consistent conversational formatting across messaging channels.
"""

from __future__ import annotations

import html
from typing import Any

from app.core.config import get_settings
from app.core.narrator import narrate_fallback
from app.integrations.channels.base import ChannelRecipient
from app.integrations.channels.confirmation_text import render_confirmation

_CLARIFICATION_QUESTIONS = {
    "command.clarify.which_fact": (
        "Hangi işletme bilgisini kastettiniz?",
        "Which business fact did you mean?",
    ),
    "command.clarify.which_value": ("Hangi tutarı kastettiniz?", "Which amount did you mean?"),
    "command.clarify.which_content": ("Hangi paylaşımı kastettiniz?", "Which post did you mean?"),
}
_CLARIFICATION_TTL = (
    "Açıklama isteği 30 dakika geçerlidir.",
    "This request is valid for 30 minutes.",
)


def _clarification_question(clarification: dict[str, Any], is_tr: bool) -> str:
    fallback = ("Detay vermeniz gerekiyor.", "Please provide more detail.")
    question = _CLARIFICATION_QUESTIONS.get(clarification.get("question_key") or "", fallback)
    return str(clarification.get("question") or question[0 if is_tr else 1])


def _clarification_options(clarification: dict[str, Any], is_tr: bool, *, escape: bool) -> str:
    labels = [option["label"] for option in clarification.get("options", [])]
    if not labels:
        return ""
    heading = "Seçenekler" if is_tr else "Options"
    return "\n".join(
        [heading, *(f"• {html.escape(label) if escape else label}" for label in labels)]
    )


def format_command_for_telegram(
    command: Any,
    recipient: ChannelRecipient,
    confirmation: dict[str, Any] | None = None,
) -> tuple[str | None, dict[str, Any] | None]:
    """Format an OwnerCommand for Telegram HTML message and inline keyboard.

    The text is ``None`` while there is no outcome yet: nothing should be sent. ``confirmation``
    is the approval behind a command awaiting confirmation (``load_confirmation``).
    """
    is_tr = (recipient.ui_locale or "tr").lower().startswith("tr")
    status = getattr(command, "status", None)
    result = getattr(command, "result", None) or {}
    params = result.get("params", {})
    message_key = result.get("message_key", "")
    links = result.get("links", [])

    # Prefer conversational reply_text
    reply_text = result.get("reply_text") or params.get("reply_text")
    if not reply_text and message_key:
        reply_text = narrate_fallback(
            message_key=message_key,
            params=params,
            user_locale="tr" if is_tr else "en",
            user_query=getattr(command, "raw_text", ""),
        )

    if status == "needs_clarification":
        clarification = getattr(command, "clarification", {}) or {}
        q_text = _clarification_question(clarification, is_tr)
        heading = "Açıklama Gerekiyor" if is_tr else "Clarification Needed"
        options = _clarification_options(clarification, is_tr, escape=True)
        how = (
            "Mesajınızı daha ayrıntılı yazın veya Pivoris uygulamasından yanıtlayın."
            if is_tr
            else "Send a more detailed message, or answer in the Pivoris app."
        )
        if options:
            how = (
                "İsteğinizi seçeneklerden birini belirterek yeniden yazın "
                "veya Pivoris uygulamasından yanıtlayın."
                if is_tr
                else "Repeat your full request with one of these options, "
                "or answer in the Pivoris app."
            )
        ttl = _CLARIFICATION_TTL[0 if is_tr else 1]
        text = "\n\n".join(
            part
            for part in (f"❓ <b>{heading}</b>", html.escape(q_text), options, how, ttl)
            if part
        )
        return text, None

    if status == "awaiting_confirmation":
        # What is being confirmed comes from the approval's stored summary (the card in the app
        # shows the same), with a button that opens it; see confirmation_text.
        return render_confirmation(command, recipient, confirmation)

    if status == "completed":
        content = reply_text or str(params or "İşlem tamamlandı" if is_tr else "Completed")
        text = f"💬 {html.escape(content)}"

        # Build reply markup if report link exists
        reply_markup = None
        report_link = next((lnk for lnk in links if lnk.get("target") == "report"), None)
        if report_link:
            btn_text = "📊 Raporu Aç" if is_tr else "📊 Open Report"
            # Telegram rejects the whole message if a button URL is not absolute.
            origin = get_settings().frontend_origin.rstrip("/")
            web_url = f"{origin}/w/{recipient.workspace_id}/more/reports"
            if report_link.get("date"):
                web_url += f"?date={report_link['date']}"
            reply_markup = {"inline_keyboard": [[{"text": btn_text, "url": web_url}]]}
        return text, reply_markup

    if status == "unsupported":
        content = reply_text or (
            "Bu işlemi şu anda gerçekleştiremiyorum." if is_tr else "I cannot do that right now."
        )
        return f"💬 {html.escape(content)}", None

    if status == "failed":
        err_msg = (
            "Komut işlenirken bir sorun oluştu."
            if is_tr
            else "An error occurred while executing the command."
        )
        return f"❌ {html.escape(err_msg)}", None

    # Still being worked on, or withdrawn: nothing to tell the owner.
    return None, None


def format_command_for_whatsapp(command: Any, recipient: ChannelRecipient) -> str:
    """Format an OwnerCommand for WhatsApp using WhatsApp markdown (*bold*, _italic_)."""
    is_tr = (recipient.ui_locale or "tr").lower().startswith("tr")
    status = getattr(command, "status", None)
    result = getattr(command, "result", None) or {}
    params = result.get("params", {})
    message_key = result.get("message_key", "")

    reply_text = result.get("reply_text") or params.get("reply_text")
    if not reply_text and message_key:
        reply_text = narrate_fallback(
            message_key=message_key,
            params=params,
            user_locale="tr" if is_tr else "en",
            user_query=getattr(command, "raw_text", ""),
        )

    if status == "completed":
        content = reply_text or ("İşlem tamamlandı." if is_tr else "Operation completed.")
        return f"💬 {content}"

    if status == "unsupported":
        content = reply_text or (
            "Bu işlemi şu anda gerçekleştiremiyorum." if is_tr else "I cannot do that right now."
        )
        return f"💬 {content}"

    if status == "needs_clarification":
        clarification = getattr(command, "clarification", {}) or {}
        q_text = _clarification_question(clarification, is_tr)
        heading = "Açıklama Gerekiyor" if is_tr else "Clarification Needed"
        options = _clarification_options(clarification, is_tr, escape=False)
        ttl = _CLARIFICATION_TTL[0 if is_tr else 1]
        how = "Pivoris uygulamasından yanıtlayın." if is_tr else "Answer in the Pivoris app."
        return "\n\n".join(part for part in (f"*❓ {heading}*", q_text, options, how, ttl) if part)

    if status == "awaiting_confirmation":
        resolution = getattr(command, "resolution", {}) or {}
        summary = resolution.get("summary") or (
            "Onayınız bekleniyor." if is_tr else "Approval required."
        )
        return f"*⚠️ {'Onay Gerekiyor' if is_tr else 'Confirmation Needed'}*\n\n{summary}"

    if status == "failed":
        return "❌ " + ("Komut tamamlanamadı." if is_tr else "Command could not be completed.")

    raw_text = getattr(command, "raw_text", "")
    return f"⚡ *{'Komut Alındı' if is_tr else 'Command Received'}*\n_{raw_text}_\n\n" + (
        "İşleniyor..." if is_tr else "Processing..."
    )
