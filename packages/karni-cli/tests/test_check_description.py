"""scripts/check_description.py signs its GitHub call with the job's token when there is one."""

from __future__ import annotations

import importlib.util
import sys
from types import ModuleType

import pytest

from .conftest import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "check_description.py"
pytestmark = pytest.mark.skipif(not SCRIPT.is_file(), reason="needs the Karni checkout")
URL = "https://api.github.com/repos/example/example"


@pytest.fixture(scope="module")
def checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_description", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up while it loads
    spec.loader.exec_module(module)
    return module


def test_the_call_is_signed_with_the_token(checker, monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "test-value")
    request = checker.github_request(URL)
    assert request.get_header("Authorization") == "Bearer test-value"
    # never sent on to another host when GitHub redirects
    assert "Authorization" not in request.headers


def test_the_call_is_anonymous_without_a_token(checker, monkeypatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert checker.github_request(URL).get_header("Authorization") is None


def test_the_about_is_read_from_the_answer(checker) -> None:
    assert checker.github_about(lambda url: b'{"description": "What it is"}') == "What it is"
    assert checker.github_about(lambda url: b'{"description": null}') == ""
