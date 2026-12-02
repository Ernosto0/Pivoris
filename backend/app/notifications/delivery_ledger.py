"""The delivery ledger entry point: policy decision, ``notification_deliveries`` row, job.

Split from ``jobs`` so that ``notifications.service`` can record a delivery without importing the
channel registry (and with it every channel adapter). Nothing here sends anything; the
``deliver_channel_notification`` job in ``jobs`` does, outside any transaction.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.integrations.channels.base import ChannelRecipient
from app.jobs.queue import enqueue
from app.notifications.delivery_policy import (
    DeliveryDecision,
    evaluate_delivery_policy,
    resolve_timezone,
)
from app.notifications.models import Notification, NotificationDelivery


class DeliverChannelNotificationPayload(BaseModel):
    """Payload for external owner channel notification delivery."""

    delivery_id: uuid.UUID


class QuietHoursDigestPayload(BaseModel):
    """Payload for the one morning digest of what quiet hours held back (Telegram)."""

    workspace_id: uuid.UUID
    recipient_user_id: uuid.UUID
    local_date: date  # the local date on which quiet hours end


def _digest_date(digest_at: datetime, recipient: ChannelRecipient) -> date:
    return digest_at.astimezone(resolve_timezone(recipient.timezone)).date()


def _hold_metadata(decision: DeliveryDecision, recipient: ChannelRecipient) -> dict[str, str]:
    if decision.deliver_at is not None:
        return {"deferred_until": decision.deliver_at.isoformat()}
    if decision.digest_at is not None:
        return {"digest_date": _digest_date(decision.digest_at, recipient).isoformat()}
    return {}


def dispatch_channel_notification(
    session: Session,
    clock: Clock,
    *,
    workspace_id: uuid.UUID,
    notification: Notification,
    recipient: ChannelRecipient,
    channel: str = "telegram",
    channel_link_id: uuid.UUID | None = None,
    correlation_id: uuid.UUID | None = None,
) -> NotificationDelivery:
    """Evaluate delivery policy, record a delivery ledger entry, and enqueue if eligible.

    Idempotent per ``(workspace_id, notification_id, recipient_user_id, channel)`` so repeated
    calls for the same notification, recipient, and channel never create duplicate ledger rows or
    jobs.
    """
    existing = session.scalar(
        select(NotificationDelivery)
        .where(
            NotificationDelivery.workspace_id == workspace_id,
            NotificationDelivery.notification_id == notification.id,
            NotificationDelivery.recipient_user_id == recipient.user_id,
            NotificationDelivery.channel == channel,
        )
        .limit(1)
    )
    if existing is not None:
        return existing

    decision = evaluate_delivery_policy(notification, recipient, clock, channel=channel)

    delivery = NotificationDelivery(
        workspace_id=workspace_id,
        notification_id=notification.id,
        recipient_user_id=recipient.user_id,
        channel=channel,
        channel_link_id=channel_link_id,
        status=decision.status,
        attempt_count=0,
        # A held send records when it was meant to go, so the worker can tell "held overnight"
        # from "sent at once" and a stale one is reported as skipped, not as a failure. A
        # skipped row records the local morning whose digest will carry it: the digest job takes
        # only rows tagged with its own date, so older skipped rows are never swept up.
        delivery_metadata=_hold_metadata(decision, recipient),
    )
    session.add(delivery)
    session.flush()

    if decision.should_deliver:
        enqueue(
            session,
            "deliver_channel_notification",
            DeliverChannelNotificationPayload(delivery_id=delivery.id),
            workspace_id=workspace_id,
            correlation_id=correlation_id,
            run_at=decision.deliver_at,
            dedup_key=f"deliver_channel_notification:{delivery.id}",
            clock=clock,
        )
    elif decision.digest_at is not None:
        # One job per recipient and night, however many notifications were held.
        local_date = _digest_date(decision.digest_at, recipient)
        enqueue(
            session,
            "send_quiet_hours_digest",
            QuietHoursDigestPayload(
                workspace_id=workspace_id,
                recipient_user_id=recipient.user_id,
                local_date=local_date,
            ),
            workspace_id=workspace_id,
            correlation_id=correlation_id,
            run_at=decision.digest_at,
            dedup_key=f"quiet_digest:{workspace_id}:{recipient.user_id}:{local_date.isoformat()}",
            clock=clock,
        )

    return delivery
