"""Явный вход в Sheets: штатный OAuth каркаса, без инструментов Google у модели."""

from __future__ import annotations

import argparse

from jericho.core import McpAccess, McpUnavailable

from nordwaren.skills.nordwaren.settings import SHEETS_READ


class SheetsLogin:
    name = "sheets-login"
    help = "войти в Google для чтения склада Sheets; ключи остаются в штатной связке ключей"

    def __init__(self, access: McpAccess) -> None:
        self._access = access

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--client-file", help="путь к OAuth JSON из Google Cloud для штатного входа Jericho")

    def run(self, args: argparse.Namespace) -> None:
        try:
            granted = self._access.sign_in(args.client_file)
        except McpUnavailable as error:
            raise SystemExit(f"Sheets: {error}") from error
        if SHEETS_READ not in granted:
            raise SystemExit("Вход сохранён, но Google не дал право чтения Sheets. Повторите вход с разрешением чтения таблиц.")
        print("Вход Google для чтения Sheets сохранён в связке ключей. Таблица ещё не проверена.")
