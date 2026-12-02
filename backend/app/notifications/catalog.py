"""The notification catalog: the single source of every notification type (plan H8).

Each type has a severity, a recipient rule and the pattern of its ``dedup_key``. ``notify`` and
``notify_permission_holders`` refuse a type that is not listed here. The same list is written to
``frontend/src/features/notifications/catalog.json`` (``uv run python -m
app.notifications.catalog``) so a frontend test fails when ``describe.ts`` lacks a type; a backend
test fails when the file is out of date. The table for people is observability.md section 4.4.

Types of later sessions are added by the session that produces them.
"""

import json
from dataclasses import dataclass
from pathlib import Path

INFO = "info"
ATTENTION = "attention"
CRITICAL = "critical"
SEVERITIES = (INFO, ATTENTION, CRITICAL)


@dataclass(frozen=True)
class NotificationSpec:
    type: str
    severity: str
    recipients: str  # the permission that selects the recipients, or a rule in words
    dedup: str  # the shape of the dedup key (an unread duplicate per recipient is never created)


_SPECS = (
    NotificationSpec("quota.warning", ATTENTION, "system_health.view", "quota.warning:{period_id}"),
    NotificationSpec("quota.grace", ATTENTION, "system_health.view", "quota.grace:{period_id}"),
    NotificationSpec("quota.paused", ATTENTION, "system_health.view", "quota.paused:{period_id}"),
    NotificationSpec(
        "billing.trial_ending",
        ATTENTION,
        "system_health.view",
        "billing.trial_ending:{workspace_id}:{trial_ends_at}",
    ),
    NotificationSpec(
        "billing.payment_failed",
        ATTENTION,
        "system_health.view",
        "billing.payment_failed:{subscription_id}:{past_due_ends_at}",
    ),
    NotificationSpec(
        "billing.paused",
        CRITICAL,
        "system_health.view",
        "billing.paused:{workspace_id}:{episode}",
    ),
    NotificationSpec(
        "billing.activated",
        INFO,
        "system_health.view",
        "billing.activated:{subscription_id}",
    ),
    NotificationSpec(
        "owner_question.requested",
        ATTENTION,
        "owner_questions.answer",
        "owner_question.requested:{question_id}",
    ),
    NotificationSpec(
        "owner_question.expired",
        INFO,
        "owner_questions.answer",
        "owner_question.expired:{question_id}",
    ),
    NotificationSpec(
        "owner_question.window_closed",
        ATTENTION,
        "owner_questions.answer",
        "owner_question.window_closed:{question_id}",
    ),
    NotificationSpec(
        "owner_task.failed",
        ATTENTION,
        "requester with commands.use",
        "owner_task.failed:{task_id}",
    ),
    NotificationSpec(
        "owner_task.completed",
        INFO,
        "requester with commands.use",
        "owner_task.completed:{task_id}",
    ),
    NotificationSpec(
        "owner_task.needs_input",
        ATTENTION,
        "requester with commands.use",
        "owner_task.needs_input:{task_id}:{answers_count}",
    ),
    NotificationSpec(
        "approval.requested", ATTENTION, "approval's required permission", "approval:{approval_id}"
    ),
    NotificationSpec(
        "approval.expired", INFO, "the requesting user", "approval-expired:{approval_id}"
    ),
    NotificationSpec(
        "content.on_hold",
        ATTENTION,
        "content.approve + author",
        "content.on_hold:{content_id}:v{version}",
    ),
    NotificationSpec(
        "content.published",
        INFO,
        "content.approve + author",
        "content.published:{content_id}:v{version}",
    ),
    NotificationSpec(
        "content.failed",
        ATTENTION,
        "content.approve + author",
        "content.failed:{content_id}:v{version}",
    ),
    NotificationSpec(
        "conversation.needs_human", ATTENTION, "reply.approve", "needs-human:{conversation_id}"
    ),
    NotificationSpec("reply.failed", ATTENTION, "reply.approve", "reply-failed:{draft_id}"),
    NotificationSpec(
        "knowledge.fact_changed",
        INFO,
        "knowledge.verify (not the changer)",
        "fact:{fact_id}:v{version}",
    ),
    NotificationSpec(
        "knowledge.promotion_expired",
        ATTENTION,
        "knowledge.verify",
        "promotion-expired:{fact_id}:{valid_until}",
    ),
    NotificationSpec(
        "account.needs_reauth", CRITICAL, "integrations.manage", "account:{account_id}:needs_reauth"
    ),
    NotificationSpec(
        "account.degraded", ATTENTION, "integrations.manage", "account:{account_id}:degraded"
    ),
    NotificationSpec(
        "account.recovered", INFO, "integrations.manage", "account:{account_id}:connected"
    ),
    NotificationSpec(
        "account.permission_missing",
        ATTENTION,
        "integrations.manage",
        "account:{account_id}:permission_missing:{capability}",
    ),
    NotificationSpec("report.daily_ready", INFO, "reports.view", "report:{local_date}"),
    NotificationSpec(
        "report.morning_briefing_ready",
        INFO,
        "reports.view",
        "morning-briefing:{local_date}",
    ),
    NotificationSpec(
        "report.missed_customers_ready", INFO, "reports.view", "missed-customers:{week_start}"
    ),
    NotificationSpec("member.joined", INFO, "owners", "member.joined:{user_id}"),
    NotificationSpec(
        "delegation_suggestion",
        INFO,
        "owners (agent.delegation.manage)",
        "delegation_suggestion:{workspace_id}:{week}",
    ),
)

CATALOG: dict[str, NotificationSpec] = {spec.type: spec for spec in _SPECS}

# Web Push (F-01): the notification types a phone is pushed for, and the preference category each
# belongs to. A user opts in per category (Settings), never per message. A type that is not listed
# here is never pushed, however its severity reads. The push payload is built from a fixed template
# per type (``integrations/channels/web_push/payloads.py``) and never from ``params``.
PUSH_CATEGORIES = ("approvals", "questions", "failures")
PUSH_TYPES: dict[str, str] = {
    "quota.warning": "failures",
    "quota.grace": "failures",
    "quota.paused": "failures",
    "billing.trial_ending": "failures",
    "billing.payment_failed": "failures",
    "billing.paused": "failures",
    "approval.requested": "approvals",
    "owner_question.requested": "questions",
    "owner_question.window_closed": "questions",
    "content.failed": "failures",
    "reply.failed": "failures",
    "account.needs_reauth": "failures",
}

# Owner-task notifications are Telegram and in-app only. Web Push and WhatsApp omit all
# three types from their supported catalog and fixed payload/template allowlists.

# WhatsApp (F-06, ADR-027): the same types as Web Push (excluding hosted billing, whose utility
# templates require separate Meta approval) plus the daily summary. Linking the number is
# the opt-in (there is no per-category preference yet). The text is fixed per type, in
# ``integrations/channels/whatsapp/templates.py``; customer text is never included.
WHATSAPP_TYPES: frozenset[str] = frozenset(
    k for k in PUSH_TYPES if not k.startswith("billing.")
) | {
    "report.daily_ready",
    "report.morning_briefing_ready",
}

# Telegram (ADR-012): approvals, owner questions, owner task notifications, quota/billing
# and operational warnings, and report-ready notifications. Routine info and weekly
# delegation suggestions stay in-app.
TELEGRAM_TYPES: frozenset[str] = frozenset(
    {
        "approval.requested",
        "approval.expired",
        "owner_question.requested",
        "owner_question.window_closed",
        "owner_task.needs_input",
        "owner_task.completed",
        "owner_task.failed",
        "content.failed",
        "content.on_hold",
        "reply.failed",
        "conversation.needs_human",
        "account.needs_reauth",
        "account.degraded",
        "account.permission_missing",
        "quota.warning",
        "quota.grace",
        "quota.paused",
        "billing.trial_ending",
        "billing.payment_failed",
        "billing.paused",
        "billing.activated",
        "report.daily_ready",
        "report.morning_briefing_ready",
        "report.missed_customers_ready",
    }
)

FRONTEND_FILE = (
    Path(__file__).resolve().parents[3]
    / "frontend"
    / "src"
    / "features"
    / "notifications"
    / "catalog.json"
)


def spec_for(type: str) -> NotificationSpec:
    """The catalog entry of ``type``; an unknown type is a programming error."""
    try:
        return CATALOG[type]
    except KeyError:
        raise ValueError(f"unknown notification type: {type}") from None


def frontend_document() -> dict[str, list[dict[str, str]]]:
    """What the frontend needs of the catalog: the types and their severities."""
    return {"types": [{"type": s.type, "severity": s.severity} for s in _SPECS]}


if __name__ == "__main__":
    text = json.dumps(frontend_document(), indent=2, ensure_ascii=False) + "\n"
    with FRONTEND_FILE.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
