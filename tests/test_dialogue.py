"""История в настоящей сборке и inbox answer: без Telegram, Google и вызовов модели."""

import argparse
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from jericho.backends.scripted.backend import Scripted
from jericho.bootstrap import build_commands
from jericho.core.assembly.installation import Installation
from jericho.core.testing import FakeBackend


@pytest.fixture
def dialogue_backend(
    installation: Installation, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> FakeBackend:
    # AnswerCommand пишет только в пробный ящик. Файлы машины/живой бот не участвуют.
    config = installation.config_dir
    config.mkdir(parents=True, mode=0o700, exist_ok=True)
    local = config / "local.toml"
    local.write_text(f"[inbox]\ndirectory = {json.dumps(str(tmp_path / 'exchange'))}\n", encoding="utf-8")
    local.chmod(0o600)
    backend = FakeBackend({"status": "done", "message": "На складе 27 штук."})
    monkeypatch.setattr(Scripted, "backend", lambda self: backend)
    return backend


def answer(installation: Installation, tmp_path: Path, user: str, phrase: str, request_id: str) -> None:
    child = replace(installation, environment={**installation.environment, Installation.USER_VARIABLE: user})
    request = tmp_path / f"{request_id}.json"
    request.write_text(json.dumps({
        "id": request_id, "user": user, "chat": user, "text": phrase,
    }, ensure_ascii=False), encoding="utf-8")
    # Новая сборка на каждый запрос, как у отдельных процессов inbox; память не остаётся в FakeBackend.
    commands = {command.name: command for command in build_commands(child)}
    commands["answer"].run(argparse.Namespace(request=request, wait=False))


def conversation(installation: Installation, user: str) -> Path:
    return Path(installation.environment["XDG_RUNTIME_DIR"]) / installation.settings().state_name / "users" / user / "conversation.json"


def test_followup_receives_own_history_after_rebuilding_the_assistant(
    installation: Installation, tmp_path: Path, dialogue_backend: FakeBackend,
) -> None:
    first = "Сколько электрочайников для проекта АЛЬФА?"
    answer(installation, tmp_path, "1001", first, "a1")
    answer(installation, tmp_path, "1001", "А на тридцать хватит?", "a2")
    system, message = dialogue_backend.asked[-1]
    assert first in system and first in message
    assert "На складе 27 штук." in system and "На складе 27 штук." in message
    assert "А на тридцать хватит?" in message
    stored = json.loads(conversation(installation, "1001").read_text(encoding="utf-8"))
    assert [row["phrase"] for row in stored] == [first, "А на тридцать хватит?"]


def test_other_telegram_user_cannot_see_or_change_the_first_users_history(
    installation: Installation, tmp_path: Path, dialogue_backend: FakeBackend,
) -> None:
    first = "Проверь чайники для закрытого проекта АЛЬФА"
    second = "Проверь лампы для закрытого проекта БЕТА"
    answer(installation, tmp_path, "1001", first, "a1")
    owner_file = conversation(installation, "1001")
    before = owner_file.read_bytes()
    answer(installation, tmp_path, "2002", second, "b1")
    system, message = dialogue_backend.asked[-1]
    assert first not in system and first not in message
    assert owner_file.read_bytes() == before
    guest_file = conversation(installation, "2002")
    assert guest_file != owner_file and second in guest_file.read_text(encoding="utf-8")
    answer(installation, tmp_path, "1001", "А тридцать хватит?", "a2")
    system, message = dialogue_backend.asked[-1]
    assert first in system and second not in system and second not in message


@pytest.mark.parametrize(("age_minutes", "visible"), [(5, True), (11, False)])
def test_history_window_is_ten_minutes(
    installation: Installation, tmp_path: Path, dialogue_backend: FakeBackend, age_minutes: int, visible: bool,
) -> None:
    first = "Электрочайники для проекта АЛЬФА"
    answer(installation, tmp_path, "1001", first, "a1")
    path = conversation(installation, "1001")
    stored = json.loads(path.read_text(encoding="utf-8"))
    stored[0]["time"] = (datetime.now(UTC) - timedelta(minutes=age_minutes)).isoformat()
    path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
    answer(installation, tmp_path, "1001", "А тридцать хватит?", "a2")
    system, message = dialogue_backend.asked[-1]
    assert (first in system) is visible
    assert (first in message) is visible


def test_answer_to_clarification_keeps_the_original_question(
    installation: Installation, tmp_path: Path, dialogue_backend: FakeBackend,
) -> None:
    assert dialogue_backend._structured is not None
    dialogue_backend._structured.update(status="clarify", message="Коврик для ванной или для йоги?")
    answer(installation, tmp_path, "1001", "Сколько ковриков есть?", "a1")
    dialogue_backend._structured.update(status="done", message="Проверю коврик для йоги.")
    answer(installation, tmp_path, "1001", "Для йоги", "a2")
    _, message = dialogue_backend.asked[-1]
    assert "Сколько ковриков есть?" in message
    assert "Коврик для ванной или для йоги?" in message
    assert "Для йоги" in message
