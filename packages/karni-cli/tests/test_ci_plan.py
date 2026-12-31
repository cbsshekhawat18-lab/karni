"""CI's Python shards: which versions a run takes (.github/ci/ci_plan.py), that the
workflow runs every suite in some shard, that the required checks report, and that
the scaffold's pyproject.toml parses as it is (GitHub's dependency graph reads it).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from jinja2 import Environment, StrictUndefined
from packaging.requirements import Requirement

REPO_ROOT = Path(__file__).resolve().parents[3]
CI = REPO_ROOT / ".github" / "workflows" / "ci.yml"


def _plan() -> ModuleType:
    path = REPO_ROOT / ".github" / "ci" / "ci_plan.py"
    spec = importlib.util.spec_from_file_location("ci_plan", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _jobs() -> dict[str, Any]:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]


@pytest.mark.parametrize(
    "path",
    [
        "pyproject.toml",
        "packages/karni/pyproject.toml",
        "modules/karni-ai/pyproject.toml",
        "packages/karni-cli/hatch_build.py",
        ".github/workflows/security.yml",
        ".github/ci/ci_plan.py",
        "Makefile",
    ],
)
def test_a_pull_request_touching_packaging_or_workflows_takes_every_version(path: str) -> None:
    plan = _plan()
    assert plan.is_full("pull_request", ["docs/index.md", path])


def test_other_pull_requests_take_one_version_and_other_events_all() -> None:
    plan = _plan()
    changed = ["packages/karni/karni/models.py", "packages/karni-ui/package.json", "Makefile.md"]
    assert not plan.is_full("pull_request", changed)
    assert plan.versions(False) == ["3.12"]
    for event in ("push", "schedule", "workflow_dispatch"):  # a release tag is a push
        assert plan.is_full(event, [])
    shards = {(job["python"], job["shard"]) for job in plan.matrix(True)}
    assert len(shards) == len(plan.matrix(True))
    for python in ("3.12", "3.13", "3.14"):
        assert {(python, shard) for shard in plan.SHARDS} <= shards
    assert {("3.12", shard) for shard in plan.INTEGER_KEY_SHARDS} <= shards
    assert {job["shard"] for job in plan.matrix(False)} == {
        *plan.SHARDS,
        *plan.INTEGER_KEY_SHARDS,
    }


def test_the_outputs_are_the_lines_of_github_output() -> None:
    run = subprocess.run(
        [sys.executable, str(REPO_ROOT / ".github/ci/ci_plan.py"), "--event", "pull_request"],
        input="docs/index.md\n",
        capture_output=True,
        text=True,
        check=True,
    )
    outputs = dict(line.split("=", 1) for line in run.stdout.splitlines())
    assert json.loads(outputs["versions"]) == ["3.12"]
    assert all(job["timeout"] < 60 for job in json.loads(outputs["matrix"])["include"])


def test_every_shard_runs_tests_and_every_package_is_tested() -> None:
    plan = _plan()
    job = _jobs()["python"]
    assert job["timeout-minutes"] == "${{ matrix.timeout }}"
    assert "faulthandler_timeout=" in job["env"]["PYTEST_ADDOPTS"]
    shards = {*plan.SHARDS, *plan.INTEGER_KEY_SHARDS}
    tests = [step for step in job["steps"] if step.get("name", "").startswith("Test ")]
    conditions = " ".join(step["if"] for step in tests)
    named = set(re.findall(r"matrix\.shard == '([a-z-]+)'", conditions))
    assert named == shards
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    packages = set(re.findall(r"^\t((?:packages|modules)/[a-z-]+):\w+", makefile, re.MULTILINE))
    sqlite = [step["run"] for step in tests if step.get("run", "").startswith("make test-py")]
    assert sorted(sqlite) == [
        "make test-py MODULES_ONLY=1",
        "make test-py PY_PACKAGES=packages/karni-cli:karni_cli",
        "make test-py PY_PACKAGES=packages/karni:karni",
    ]
    assert {p for p in packages if p.startswith("packages/")} == {
        "packages/karni",
        "packages/karni-cli",
    }
    postgres = next(
        step["run"] for step in tests if step["name"] == "Test the modules on PostgreSQL 16"
    )
    assert {p for p in packages if p.startswith("modules/")} == set(
        re.findall(r"modules/karni-[a-z]+", postgres)
    )


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make on PATH")
def test_modules_only_tests_the_modules() -> None:
    # CI runs this test inside `make test-py PY_PACKAGES=...` or `CORE_ONLY=1`: the outer make passes its
    # command-line variables down through MAKEFLAGS: a clean environment keeps them out.
    hidden = {
        "MAKEFLAGS",
        "MFLAGS",
        "MAKEOVERRIDES",
        "MAKELEVEL",
        "PY_PACKAGES",
        "CORE_ONLY",
        "MODULES_ONLY",
    }
    env = {key: value for key, value in os.environ.items() if key not in hidden}
    run = subprocess.run(
        ["make", "-n", "test-py", "MODULES_ONLY=1"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "modules/karni-game:karni_game" in run.stdout
    assert "packages/karni:karni" not in run.stdout


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash on PATH")
@pytest.mark.parametrize(
    ("version", "versions", "plan_result", "shards", "passes"),
    [
        ("3.12", ["3.12"], "success", "success", True),
        ("3.12", ["3.12"], "success", "failure", False),
        ("3.13", ["3.12"], "success", "failure", True),  # not run here
        ("3.13", ["3.12", "3.13", "3.14"], "success", "failure", False),
        ("3.14", ["3.12", "3.13", "3.14"], "success", "cancelled", False),
        ("3.13", [], "failure", "skipped", False),
    ],
)
def test_the_required_checks(
    tmp_path: Path, version: str, versions: list[str], plan_result: str, shards: str, passes: bool
) -> None:
    gate = _jobs()["python-gate"]
    # The names branch protection on main requires.
    assert gate["name"] == "Python ${{ matrix.python }} / Django 5.2.*"
    assert gate["strategy"]["matrix"]["python"] == list(_plan().VERSIONS)
    assert gate["if"] == "always()"
    run = subprocess.run(
        ["bash", "-c", gate["steps"][0]["run"]],
        env={
            "PATH": os.environ["PATH"],
            "VERSION": version,
            "VERSIONS": json.dumps(versions),
            "PLAN": plan_result,
            "SHARDS": shards,
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert (run.returncode == 0) is passes, run.stdout + run.stderr


@pytest.mark.parametrize("karni_range", ["", ">=0.8,<0.9"])
def test_the_scaffold_pyproject_parses_as_it_is_and_renders_one_karni(karni_range: str) -> None:
    path = REPO_ROOT / "templates/project/{{cookiecutter.project_slug}}/pyproject.toml"
    raw = path.read_text(encoding="utf-8")
    # What GitHub's dependency graph reads: valid TOML, valid requirements.
    names = [Requirement(each).name for each in tomllib.loads(raw)["project"]["dependencies"]]
    assert names[0] == "karni"
    context = {
        "project_slug": "p",
        "project_name": "P",
        "karni_range": karni_range,
        "karni_baseline": "0.8.1",
        "kind": "app",
    }
    rendered = Environment(undefined=StrictUndefined).from_string(raw).render(cookiecutter=context)
    dependencies = tomllib.loads(rendered)["project"]["dependencies"]
    assert dependencies[0] == f"karni{karni_range}"
    assert [Requirement(each).name for each in dependencies].count("karni") == 1
    assert "{" not in rendered.split("[build-system]")[0]
