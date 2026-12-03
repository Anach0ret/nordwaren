import argparse

import pytest
from jericho.bootstrap import build_commands
from jericho.core.assembly.installation import Installation


class TestProject:
    def test_assistant_is_assembled_and_passes_the_structure_checks(self, installation: Installation) -> None:
        """То же, что `nordwaren check`: настройки собираются, правила структуры соблюдены."""
        commands = {command.name: command for command in build_commands(installation)}

        commands["check"].run(argparse.Namespace())      # при замечаниях команда завершается с ошибкой

    def test_assistant_answers_a_task_without_a_model(
        self, installation: Installation, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Бэкенд «сценарий» отвечает по `settings/script.yaml` — ключ и сеть не нужны."""
        commands = {command.name: command for command in build_commands(installation)}

        commands["ask"].run(argparse.Namespace(phrase="сколько у вас электрочайников"))

        assert capsys.readouterr().out.startswith("[done] Чайник электрический 1.7л: на складе 27 штук.")
