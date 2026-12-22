"""The error code registry, the exception hierarchy and the code hygiene of the source.

Errors are API for AI agents: every Karni error carries a registered code, a
message that names the fix, and a docs link built from the code. These tests
keep it that way as the code base grows.
"""

from __future__ import annotations

import ast
import os
import pickle
import re
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured
from rest_framework.exceptions import ValidationError

from karni import errorcodes
from karni.changelog import DOCS_BASE_URL as CHANGELOG_DOCS_BASE_URL
from karni.exceptions import (
    KarniAssertionError,
    KarniImproperlyConfigured,
    KarniValueError,
    api_error,
    check_error,
)

PACKAGE = Path(errorcodes.__file__).resolve().parents[1]
REPO = PACKAGE.parents[2]


@dataclass(frozen=True)
class Module:
    """An optional module: its codes register through the ``karni.errorcodes`` entry point."""

    entry_point: str
    prefix: str
    source: Path

    @property
    def project(self) -> str:
        return self.source.parent.name


MODULES = [
    Module("payments", "PAY", REPO / "modules" / "karni-payments" / "karni_payments"),
    Module("approvals", "APR", REPO / "modules" / "karni-approvals" / "karni_approvals"),
    Module(
        "impersonation", "IMP", REPO / "modules" / "karni-impersonation" / "karni_impersonation"
    ),
    Module("site", "SITE", REPO / "modules" / "karni-site" / "karni_site"),
    Module("charts", "CHART", REPO / "modules" / "karni-charts" / "karni_charts"),
    Module("reports", "REPORT", REPO / "modules" / "karni-reports" / "karni_reports"),
    Module("ai", "AI", REPO / "modules" / "karni-ai" / "karni_ai"),
    Module("storage", "STORE", REPO / "modules" / "karni-storage" / "karni_storage"),
    Module("commerce", "COM", REPO / "modules" / "karni-commerce" / "karni_commerce"),
    Module("game", "GAME", REPO / "modules" / "karni-game" / "karni_game"),
]
SOURCES = [PACKAGE, *(module.source for module in MODULES)]
#: Set where every module is installed (CI's Python jobs): a missing module
#: fails its checks instead of skipping them, so the coverage cannot drop out.
REQUIRE_MODULES = os.environ.get("KARNI_REQUIRE_MODULES") == "1"

#: Constructing these directly would let an uncoded error escape Karni code.
BARE = {
    "Exception",
    "ValueError",
    "TypeError",
    "AssertionError",
    "RuntimeError",
    "KeyError",
    "LookupError",
    "IndexError",
    "ImportError",
    "ImproperlyConfigured",
    "CommandError",
}
#: Python protocols and stdlib-only modules (loaded by path in karni-cli).
ALLOWED_FILES = {"errorcodes/__init__.py"}
MARKER = "karni: bare-raise-ok"


#: Folders of a package that are not its code: a game starter's files are a new project's
#: own (its tests assert as pytest does), written by karni new --genre (karni_game/starters/).
NOT_PACKAGE_CODE = {"migrations", "__pycache__", "starters"}


def _python_files(roots: Iterable[Path] = SOURCES) -> list[Path]:
    return [
        path
        for root in roots
        for path in sorted(root.rglob("*.py"))
        if not NOT_PACKAGE_CODE & set(path.parts)
    ]


def _rel(path: Path) -> str:
    for root in SOURCES:
        if path.is_relative_to(root):
            return path.relative_to(root).as_posix()
    return path.as_posix()


# the registry


def test_registry_entries_are_complete_and_well_formed() -> None:
    entries = errorcodes.registry()
    assert errorcodes.problems(entries.values()) == []
    assert len(entries) == len(errorcodes.CODES) + sum(
        1 for code in entries if not re.match(r"^(?:[EW]\d{3}|SUG\d{3})$", code)
    )


def _module_codes(module: Module) -> list[errorcodes.ErrorCode]:
    """The codes ``module`` registers; skips, naming what to install, when it is not installed."""
    for entry_point in entry_points(group="karni.errorcodes", name=module.entry_point):
        return list(entry_point.load())
    reason = (
        f"{module.project} is not installed, so its {module.prefix} codes are not registered. "
        f"Install it with: pip install -e modules/{module.project} (make install installs "
        "every module)"
    )
    if REQUIRE_MODULES:
        pytest.fail(f"{reason}. KARNI_REQUIRE_MODULES=1 requires every module.")
    pytest.skip(reason)


def _project(module: Module | None) -> str:
    return module.project if module else "karni"


def test_core_codes_use_the_e_and_w_prefixes() -> None:
    """Errors and warnings are E and W, and the suggestions (never failures) are SUG."""
    core = {entry.code for entry in errorcodes.CODES if entry.kind != "suggestion"}
    assert all(re.match(r"^[EW]\d{3}$", code) for code in core)
    suggestions = {entry.code for entry in errorcodes.CODES if entry.kind == "suggestion"}
    assert suggestions and all(re.match(r"^SUG\d{3}$", code) for code in suggestions)


@pytest.mark.parametrize("module", MODULES, ids=_project)
def test_module_codes_use_their_own_prefix(module: Module) -> None:
    codes = [entry.code for entry in _module_codes(module)]
    assert codes, f"{module.project} registers no codes (karni.errorcodes entry point)"
    assert all(re.match(rf"^{module.prefix}\d{{3}}$", code) for code in codes), codes
    assert set(codes) <= set(errorcodes.registry())


def test_a_code_registered_twice_is_refused() -> None:
    twin = errorcodes.CODES[0]
    with pytest.raises(errorcodes.KarniError, match="registered twice"):
        errorcodes.registry([twin])


def test_docs_links_share_the_changelog_base_url() -> None:
    assert errorcodes.DOCS_BASE_URL == CHANGELOG_DOCS_BASE_URL
    assert errorcodes.docs_url("E104") == f"{CHANGELOG_DOCS_BASE_URL}errors/#e104"


def test_lookup_is_case_insensitive() -> None:
    entry = errorcodes.get(" e104 ")
    assert entry is not None and entry.code == "E104"
    assert errorcodes.get("E999") is None


# the exception hierarchy


def test_an_error_reads_code_message_link() -> None:
    error = KarniImproperlyConfigured("Owned() needs a field.", code="E104")
    assert str(error) == f"E104: Owned() needs a field. See {errorcodes.docs_url('E104')}"
    assert error.message == "Owned() needs a field."
    assert isinstance(error, ImproperlyConfigured)


def test_a_multi_line_report_keeps_the_link_on_its_own_line() -> None:
    error = KarniAssertionError("2 problems:\n  - one\n  - two", code="E602")
    assert str(error).endswith(f"\n  - two\nSee {errorcodes.docs_url('E602')}")
    assert isinstance(error, AssertionError)


def test_errors_survive_pickling_with_their_code() -> None:
    error = KarniValueError("bad value", code="E203")
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is KarniValueError
    assert (copy.code, copy.message, str(copy)) == (error.code, error.message, str(error))


def test_api_error_carries_the_code_in_error_detail() -> None:
    error = api_error("E126", "Unknown expand key 'venu'.", field="expand")
    assert isinstance(error, ValidationError)
    (detail,) = error.detail["expand"]
    assert detail.code == "E126"
    assert str(detail).startswith("E126: Unknown expand key 'venu'. See ")


def test_check_messages_use_the_code_as_their_id() -> None:
    message = check_error("E101", "X declares no access.", hint="Declare one.")
    assert message.id == "karni.E101"
    assert message.hint == f"Declare one. See {errorcodes.docs_url('E101')}"


# the source


def _codes_in_source(roots: Iterable[Path]) -> dict[str, list[str]]:
    """Every code literal the source passes as ``code=``, a class ``code``, or a helper arg."""
    used: dict[str, list[str]] = {}
    helpers = {"api_error", "check_error", "check_warning", "docs_url", "_fix"}
    for path in _python_files(roots):
        if _rel(path) in ALLOWED_FILES or path.name == "errorcodes.py":
            continue
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            found: str | None = None
            if isinstance(node, ast.keyword) and node.arg == "code":
                found = _literal(node.value)
            elif isinstance(node, ast.Call) and node.args:
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                if name in helpers:
                    found = _literal(node.args[0])
            elif isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "code" for t in node.targets
            ):
                found = _literal(node.value)
            if found and re.match(
                r"^(?:[EW]\d{3}|PAY\d{3}|APR\d{3}|IMP\d{3}|SITE\d{3}|REPORT\d{3}|AI\d{3})$", found
            ):
                used.setdefault(found, []).append(f"{_rel(path)}:{node.lineno}")  # type: ignore[attr-defined]
    return used


def _literal(node: ast.expr) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


@pytest.mark.parametrize("module", [None, *MODULES], ids=_project)
def test_every_code_the_source_uses_is_registered(module: Module | None) -> None:
    if module is not None:
        _module_codes(module)
    root = module.source if module else PACKAGE
    registered = set(errorcodes.registry())
    used = _codes_in_source([root])
    unknown = {code: where for code, where in used.items() if code not in registered}
    assert not unknown, f"register these codes in karni/errorcodes (or the module's): {unknown}"


def _ui_sources() -> list[Path]:
    """A module's browser package source, where a code its React hooks raise lives (not tests)."""
    return [
        path
        for module in MODULES
        for path in sorted((module.source.parent / "ui" / "src").rglob("*.ts*"))
        if ".test." not in path.name and path.suffix in {".ts", ".tsx"}
    ]


def test_every_registered_code_is_used_somewhere() -> None:
    text = "\n".join(
        path.read_text()
        for path in [*_python_files(), *_ui_sources()]
        if _rel(path) not in ALLOWED_FILES and path.name != "errorcodes.py"
    )
    unused = [code for code in errorcodes.registry() if f'"{code}"' not in text]
    assert not unused, f"registered but never raised or checked (retire or use them): {unused}"


def test_no_bare_builtin_exception_or_assert_escapes_karni_code() -> None:
    offenders: list[str] = []
    for path in _python_files():
        rel = _rel(path)
        if rel in ALLOWED_FILES:
            continue
        lines = path.read_text().splitlines()
        tree = ast.parse("\n".join(lines))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assert):
                offenders.append(f"{rel}:{node.lineno}: assert (stripped under -O; raise instead)")
            if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)):
                continue
            func = node.exc.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name not in BARE or MARKER in lines[node.lineno - 1]:
                continue
            offenders.append(f"{rel}:{node.lineno}: raise {name}(...)")
    offenders += _getattr_violations()
    assert not offenders, (
        "Raise a coded karni.exceptions class (KarniImproperlyConfigured, KarniValueError, ...) "
        "with code=..., registered in karni/errorcodes:\n  " + "\n  ".join(offenders)
    )


def _getattr_violations() -> list[str]:
    """AttributeError is allowed only as the module ``__getattr__`` protocol."""
    found = []
    for path in _python_files():
        tree = ast.parse(path.read_text())
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            for node in ast.walk(function):
                if (
                    isinstance(node, ast.Raise)
                    and isinstance(node.exc, ast.Call)
                    and getattr(node.exc.func, "id", "") == "AttributeError"
                    and function.name != "__getattr__"
                ):
                    found.append(f"{_rel(path)}:{node.lineno}: AttributeError outside __getattr__")
    return found
