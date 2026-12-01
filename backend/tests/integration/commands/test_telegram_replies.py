"""A command sent from Telegram gets one reply, its outcome, and no "received" message."""

from typing import Any

import pytest

from app.core.config import get_settings
from app.core.ids import new_id
from app.identity.models import ChannelLink
from app.integrations.channels import registry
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
