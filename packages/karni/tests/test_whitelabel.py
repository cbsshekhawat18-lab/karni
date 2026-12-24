"""karni.whitelabel: KARNI_WHITE_LABEL's core part (the admin title and logo, the alias finder)."""

from __future__ import annotations

from typing import Any

import pytest
from django.apps import apps
from django.contrib.staticfiles import finders
from pytest_django import Settings

from karni import whitelabel
from karni.conf import admin_logo


def test_the_admin_title_without_a_project_name(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("KARNI_ADMIN_TITLE", raising=False)
    monkeypatch.setattr("karni.conf.base._ADMIN_TITLE", "karni-project admin")
    settings.KARNI_WHITE_LABEL = False
    assert whitelabel.site_title() == "karni-project admin"
    settings.KARNI_WHITE_LABEL = True
    assert whitelabel.site_title() == "Admin"
    monkeypatch.setattr("karni.conf.base._ADMIN_TITLE", "harbour_notes admin")
    assert whitelabel.site_title(None) == "harbour_notes admin"


def test_unfold_reads_the_title_through_it(settings: Settings) -> None:
    assert settings.UNFOLD["SITE_TITLE"] == "karni.whitelabel.site_title"
    assert "karni.whitelabel.AliasFinder" in settings.STATICFILES_FINDERS


def test_the_tools_mark_is_left_out(settings: Settings) -> None:
    settings.KARNI_WHITE_LABEL = False
    assert admin_logo.logo_paths("karni") is not None
    settings.KARNI_WHITE_LABEL = True
    assert admin_logo.logo_paths("karni") is None
    assert admin_logo.logo_paths({"light": "site/logo.svg"}) is not None


def test_the_finder_serves_an_apps_aliases(monkeypatch: pytest.MonkeyPatch) -> None:
    config: Any = apps.get_app_config("karni")
    monkeypatch.setattr(
        config, "static_aliases", lambda: {"site/tokens.css": "karni/tokens.css"}, raising=False
    )
    found = finders.find("site/tokens.css")
    assert found and str(found) == str(finders.find("karni/tokens.css"))
    listed = dict(whitelabel.AliasFinder().list(None))
    assert set(listed) == {"site/tokens.css"}
    assert whitelabel.AliasFinder().find("site/other.css") == []
