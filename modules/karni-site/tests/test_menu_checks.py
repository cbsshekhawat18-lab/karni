"""SITE027: a migration or seeds file that creates a menu item its seed template has."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from karni_site import menu_checks

TEMPLATES = Path(__file__).parent / "templates"

MIGRATION = """
from django.db import migrations


def add_link(apps, schema_editor):
    MenuItem = apps.get_model("karni_site", "MenuItem")
    MenuItem.objects.create(title="About", url="/about/")


class Migration(migrations.Migration):
    operations = [migrations.RunPython(add_link)]
"""


@pytest.fixture
def seeded_site(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    # base.html asks for seed="seed/menu.html", which links Home and About.
    monkeypatch.setattr(menu_checks, "template_dirs", lambda: [TEMPLATES])
    folder = tmp_path / "migrations"
    folder.mkdir()
    monkeypatch.setattr(menu_checks, "_app_files", lambda names: sorted(folder.glob("*.py")))
    return folder


def test_a_migration_creating_a_seeded_link_is_named(seeded_site: Path) -> None:
    (seeded_site / "0002_terms.py").write_text(MIGRATION)
    text = menu_checks.warning()
    assert text is not None
    assert text.startswith("SITE027: migrations/0002_terms.py creates menu item(s) 'About'")
    assert "seed/menu.html" in text and "never in a migration" in text


def test_a_link_the_seed_does_not_have_is_fine(seeded_site: Path) -> None:
    (seeded_site / "0002_terms.py").write_text(MIGRATION.replace("About", "Terms"))
    assert menu_checks.warning() is None


def test_a_migration_without_a_menu_item_is_fine(seeded_site: Path) -> None:
    (seeded_site / "0002_other.py").write_text('print("About")\n')
    assert menu_checks.warning() is None


def test_karni_check_prints_it_and_does_not_fail(
    seeded_site: Path, capsys: Any, settings: Any
) -> None:
    from karni_site import checks

    (seeded_site / "0002_terms.py").write_text(MIGRATION)
    failures = checks.run_checks()
    assert not any("SITE027" in line for line in failures)
    assert "SITE027" in capsys.readouterr().out


def test_the_real_project_scan_runs_without_a_finding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(menu_checks, "template_dirs", lambda: [TEMPLATES])
    assert menu_checks.duplicates() == []
