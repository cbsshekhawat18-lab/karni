"""``karni add admin-simple``: the simple admin's one settings dict (site report 4, item 11)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from karni_cli.commands.admin_simple import END, with_admin_simple, without_admin_simple

SITE = 'INSTALLED_APPS += [\n    "website",\n    "karni_site",\n]  # karni:apps\n'
APP = 'INSTALLED_APPS += [\n    "shop",\n]  # karni:apps\n'


def test_a_site_starts_from_karni_sites_preset_and_an_app_from_the_defaults() -> None:
    site = with_admin_simple(SITE)
    app = with_admin_simple(APP)
    assert site is not None and app is not None
    assert "**KARNI_SITE_ADMIN_SIMPLE" in site and "KARNI_SITE_ADMIN_SIMPLE" not in app
    for text in (site, app):
        ast.parse(text)  # valid Python
        assert text.startswith(SITE if text is site else APP) and text.endswith(f"{END}\n")


def test_adding_twice_changes_nothing_and_remove_gives_the_file_back() -> None:
    once = with_admin_simple(SITE)
    assert once is not None and with_admin_simple(once) is None
    assert without_admin_simple(once) == SITE
    assert without_admin_simple(SITE) is None
    own = SITE + "KARNI_ADMIN_SIMPLE = True\n"
    assert with_admin_simple(own) is None  # a dict of the project's own is left alone


def test_the_command_writes_and_takes_out_the_block(
    runner, generated_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from karni_cli.main import app

    monkeypatch.chdir(generated_project)
    settings = generated_project / "config" / "settings.py"
    before = settings.read_text()
    added = runner.invoke(app, ["add", "admin-simple"])
    assert added.exit_code == 0, added.output
    assert "KARNI_ADMIN_SIMPLE = {" in settings.read_text()
    assert len(added.output.strip().splitlines()) <= 3  # short: it costs an agent tokens
    again = runner.invoke(app, ["add", "admin-simple"])
    assert "already in" in again.output
    written = settings.read_text()
    dry = runner.invoke(app, ["remove", "admin-simple", "--dry-run"])
    assert dry.exit_code == 0 and settings.read_text() == written  # a dry run writes nothing
    removed = runner.invoke(app, ["remove", "admin-simple"])
    assert removed.exit_code == 0, removed.output
    assert settings.read_text() == before
