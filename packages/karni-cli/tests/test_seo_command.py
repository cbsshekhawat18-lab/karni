"""``karni seo seed`` wraps ``manage.py karni_site_seo_seed``."""

from __future__ import annotations

from typer.testing import CliRunner

from karni_cli.main import app


def test_seo_seed_is_a_command_with_a_dry_run() -> None:
    result = CliRunner().invoke(app, ["seo", "seed", "--help-all"])
    assert result.exit_code == 0
    assert "--dry-run" in result.output and "karni_site_seo_seed" in result.output
