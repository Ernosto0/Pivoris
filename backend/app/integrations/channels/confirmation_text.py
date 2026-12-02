"""What an owner command is waiting to confirm, as an owner-channel message (Wave 1, S3 / B4).

A mutating command ("pause until tomorrow", "change the price", "reschedule") needs a human
decision, and the decision card in the app is built from the approval's stored ``summary``. The
Telegram message used to read ``resolution["summary"]``, which that card never has, so the owner
saw only "Onayınız bekleniyor". Here the same stored summary is described in words, with a button
that opens that approval in the app (a decision itself is still taken in the app).

The summary's values are already formatted for the requester (dates in the workspace timezone, money
as text), so nothing is computed here (INV-02, INV-19).
"""

from __future__ import annotations

import html
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.channels.base import ChannelRecipient

MAX_VALUE_CHARS = 200


def load_confirmation(session: Session, command: Any) -> dict[str, Any] | None:
    """The approval behind a command awaiting confirmation: ``{id, action, summary}``.

    ``None`` when the command has no approval, or when it is not this workspace's own approval
    for this command (a foreign id never leaks its summary).
    """
    from app.approvals.models import Approval

    approval_id = getattr(command, "approval_id", None)
    if approval_id is None:
        return None
    approval = session.get(Approval, approval_id)
    if (
        approval is None
        or approval.workspace_id != command.workspace_id
        or approval.subject_type != "owner_command"
        or approval.subject_id != command.id
    ):
        return None
    return {
        "id": approval.id,
        "action": approval.action,
        "summary": approval.summary if isinstance(approval.summary, dict) else {},
    }


def approval_url(workspace_id: uuid.UUID | str, approval_id: uuid.UUID | str) -> str:
    """Absolute, workspace-prefixed link to one approval in the app (Telegram rejects a button
    whose URL is relative)."""
    origin = get_settings().frontend_origin.rstrip("/")
    return f"{origin}/w/{workspace_id}/approvals?approval={approval_id}"


def _text(summary: dict[str, Any], key: str) -> str:
    value = summary.get(key)
    if value is None:
        return ""
    text = str(value).strip()
    return text if len(text) <= MAX_VALUE_CHARS else text[:MAX_VALUE_CHARS] + "…"


def describe(action: str, summary: dict[str, Any], is_tr: bool) -> str | None:
    """One or two plain sentences about what the command will do, or ``None`` if the summary has
    nothing to say (an unknown action, an empty summary)."""
    label = html.escape(_text(summary, "label"))
    old = html.escape(_text(summary, "old_formatted"))
    new = html.escape(_text(summary, "new_formatted"))
    when = html.escape(_text(summary, "when"))
    resume = html.escape(_text(summary, "resume_at"))

    if action == "command.pause_agent" and resume:
        return (
            f"Asistan <b>{resume}</b> tarihine kadar duraklatılacak."
            if is_tr
            else f"The assistant will be paused until <b>{resume}</b>."
        )
    if action == "command.reschedule_content" and label and new:
        change = f"{old} → <b>{new}</b>" if old else f"<b>{new}</b>"
        return (
            f"“{label}” yeniden zamanlanacak:\n{change}"
            if is_tr
            else f"“{label}” will be rescheduled:\n{change}"
        )
    if action in ("command.update_fact", "command.update_brand_voice") and label:
        change = f"{old} → <b>{new}</b>" if old and new else (f"<b>{new}</b>" if new else "")
        head = f"“{label}” güncellenecek" if is_tr else f"“{label}” will be updated"
        return f"{head}:\n{change}" if change else f"{head}."
    if action == "command.cancel_content" and label:
        slot = f" ({when})" if when else ""
        return (
            f"“{label}”{slot} iptal edilecek; yayınlanmayacak."
            if is_tr
            else f"“{label}”{slot} will be cancelled and will not be published."
        )
    if action == "command.make_price_card" and label:
        price = html.escape(_text(summary, "price_formatted"))
        shown = f" ({price})" if price else ""
        return (
            f"“{label}”{shown} için fiyat kartı taslağı hazırlanacak. Hiçbir şey yayınlanmaz."
            if is_tr
            else f"A price card draft will be made for “{label}”{shown}. Nothing is published."
        )
    if label:
        return label
    return None


def render_confirmation(
    command: Any,
    recipient: ChannelRecipient,
    confirmation: dict[str, Any] | None,
) -> tuple[str, dict[str, Any] | None]:
    """The "Onay Gerekiyor" message and, when the approval is known, its open-in-app button."""
    is_tr = (recipient.ui_locale or "tr").lower().startswith("tr")
    heading = "Onay Gerekiyor" if is_tr else "Confirmation Needed"
    summary = (confirmation or {}).get("summary") or {}
    action = str((confirmation or {}).get("action") or "")
    body = describe(action, summary, is_tr) if confirmation else None
    if body is None:
        legacy = (getattr(command, "resolution", None) or {}).get("summary")
        body = html.escape(str(legacy)) if legacy else None
    if body is None:
        body = "Onayınız bekleniyor." if is_tr else "Approval required."
    # A confirmation is decided in the app (it sends no approval notification).
    where = (
        "Onaylamak için Pivoris uygulamasını açın." if is_tr else "Open the Pivoris app to confirm."
    )
    text = f"⚠️ <b>{heading}</b>\n\n{body}\n\n{where}"
    markup: dict[str, Any] | None = None
    if confirmation is not None and confirmation.get("id") is not None:
        label = "Uygulamada aç" if is_tr else "Open in app"
        markup = {
            "inline_keyboard": [
                [{"text": label, "url": approval_url(recipient.workspace_id, confirmation["id"])}]
            ]
        }
    return text, markup
