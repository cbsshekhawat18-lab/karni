"""Which Python suites a CI run runs (the ``plan`` job of .github/workflows/ci.yml).

A pull request runs one Python version, so its answer comes sooner. Every
Python version runs on a push to main, on the nightly schedule, on a release
tag, on "Run workflow", and on a pull request that touches packaging or the
workflows.

Each version's suites are split into shards, one job each. What a shard runs
is in the workflow; packages/karni-cli/tests/test_ci_plan.py checks that the
two name the same shards. Docs: docs/releasing.md, "What CI runs when".

    git diff --name-only HEAD^1 HEAD | python .github/ci/ci_plan.py --event pull_request
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections.abc import Iterable

VERSIONS = ("3.12", "3.13", "3.14")
#: The one a pull request runs: the oldest Karni supports, and the one the
#: integer-key suites run on.
PULL_REQUEST_VERSION = "3.12"

#: Shard name -> timeout-minutes, about twice what it takes on a slow runner.
SHARDS = {
    "core-sqlite": 35,
    "cli": 40,
    "core-postgres": 50,
    "modules": 35,
}
#: Integer keys: one Python is enough, the key type is what changes.
INTEGER_KEY_SHARDS = {
    "bigint-sqlite": 35,
    "bigint-postgres": 50,
}

#: A pull request touching one of these runs every Python version. ``*`` also
#: matches "/", so each pattern covers any depth.
EVERY_VERSION_PATHS = (
    ".github/*",
    "Makefile",
    "pyproject.toml",
    "*/pyproject.toml",
    "*/hatch_build.py",
    "*/setup.py",
    "*/MANIFEST.in",
)


def is_full(event: str, changed: Iterable[str]) -> bool:
    """Whether the run takes every Python version. Only a pull request may not."""
    if event != "pull_request":
        return True
    return any(
        fnmatch.fnmatchcase(path, pattern) for path in changed for pattern in EVERY_VERSION_PATHS
    )


def versions(full: bool) -> list[str]:
    return list(VERSIONS) if full else [PULL_REQUEST_VERSION]


def matrix(full: bool) -> list[dict[str, object]]:
    """The ``include`` list of the python job's matrix."""
    jobs: list[dict[str, object]] = []
    for python in versions(full):
        shards = dict(SHARDS)
        if python == PULL_REQUEST_VERSION:
            shards.update(INTEGER_KEY_SHARDS)
        jobs.extend(
            {"python": python, "django": "5.2.*", "shard": shard, "timeout": timeout}
            for shard, timeout in shards.items()
        )
    return jobs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event", required=True, help="github.event_name")
    args = parser.parse_args(argv)
    changed = [line.strip() for line in sys.stdin if line.strip()]
    full = is_full(args.event, changed)
    # The lines of $GITHUB_OUTPUT.
    print(f"versions={json.dumps(versions(full))}")
    print(f"matrix={json.dumps({'include': matrix(full)})}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
