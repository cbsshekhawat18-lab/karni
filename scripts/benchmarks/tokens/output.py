#!/usr/bin/env python3
"""Measure what ``karni --quiet`` saves: the same commands with and without it.

    python scripts/benchmarks/tokens/output.py                       # measure, write data and page
    python scripts/benchmarks/tokens/output.py --before <karni-cli>  # and a column for another
                                                                     # karni-cli source folder
    python scripts/benchmarks/tokens/output.py --report-only         # the page from the data
    python scripts/benchmarks/tokens/output.py --report-only --check # fail when the page is stale

For each design fixture of karni-cli's tests (invented sites), in a fresh folder per mode, it runs
:data:`SEQUENCE`: ``karni new --design`` and the commands an agent runs next. It counts the
characters each command prints (stdout and stderr) and estimates the tokens as Karni does
everywhere (``karni context --max-tokens``, the rules budget): one token per 4 characters,
rounded up. The modes are the default output and ``--quiet``, and with ``--before`` the default
output of another karni-cli source (the release before the change). The numbers go to
``data/output.json`` and between the ``bench:output`` markers of docs/benchmarks/tokens.md.

No agent runs: the commands are fixed, so the output differs only by the mode. A command that
needs the project's Django (``karni check``, ``karni test``, ``karni load``) is not in the
sequence: the new projects have no interpreter of their own.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
DESIGNS = ROOT / "packages" / "karni-cli" / "tests" / "fixtures" / "designs"
DATA = Path(__file__).resolve().parent / "data" / "output.json"
PAGE = ROOT / "docs" / "benchmarks" / "tokens.md"
START = "<!-- bench:output:start -->"
END = "<!-- bench:output:end -->"
FIXTURES = ("bakery", "clinic", "practice", "school")
CHARS_PER_TOKEN = 4
#: A Karni code in the output (as karni_cli.output.CODE).
CODE = re.compile(r"\b[A-Z]{1,6}\d{3}\b")
#: The commands, in order. The first runs in the work folder, the rest in the new project.
SEQUENCE: tuple[tuple[str, ...], ...] = (
    ("new", "Fixture Site", "--kind", "site", "--design", "design", "--no-staff-app", "--no-git"),
    ("design", "analyze", "../design"),
    ("import", "design", "../design", "--diff"),
    ("make", "model", "Note", "title:str:80", "body:text", "--app", "website"),
    ("make", "form", "contact", "name:str", "email:email", "message:text", "--app", "website"),
    (
        "design",
        "extract",
        "../design",
        "--map",
        "content/design-map.json",
        "-o",
        "content/site.json",
    ),
    ("rules", "--check", "website/models.py"),
    ("rules", "--procedure", "site-from-design"),
)
PROJECT = "fixture_site"


def tokens(chars: int) -> int:
    return math.ceil(chars / CHARS_PER_TOKEN)


def run_sequence(fixture: str, flags: list[str], source: Path | None) -> list[dict[str, Any]]:
    """Run :data:`SEQUENCE` on a copy of ``fixture``: one record per command."""
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["KARNI_TEMPLATES"] = str(ROOT / "templates" / "project")
    if source is not None:
        env["PYTHONPATH"] = str(source)
    out: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="karni-output-") as tmp:
        work = Path(tmp)
        shutil.copytree(DESIGNS / fixture, work / "design")
        for index, command in enumerate(SEQUENCE):
            cwd = work if index == 0 else work / PROJECT
            done = subprocess.run(
                [sys.executable, "-m", "karni_cli.main", *flags, *command],
                cwd=cwd,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            chars = len(done.stdout) + len(done.stderr)
            codes = CODE.findall(done.stdout + done.stderr)
            out.append(
                {
                    "command": "new --design" if index == 0 else " ".join(command[:2]),
                    "exit_code": done.returncode,
                    "codes": list(dict.fromkeys(codes)),
                    "chars": chars,
                    "tokens": tokens(chars),
                }
            )
    return out


def measure(before: Path | None) -> dict[str, Any]:
    modes: list[tuple[str, list[str], Path | None]] = []
    if before is not None:
        modes.append(("before", [], before))
    modes += [("default", [], None), ("quiet", ["--quiet"], None)]
    version = subprocess.run(
        [sys.executable, "-m", "karni_cli.main", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    runs = {
        name: {fixture: run_sequence(fixture, flags, source) for fixture in FIXTURES}
        for name, flags, source in modes
    }
    return {
        "version": version,
        "sequence": [" ".join(command) for command in SEQUENCE],
        "chars_per_token": CHARS_PER_TOKEN,
        "runs": runs,
    }


def _total(records: list[dict[str, Any]], key: str) -> int:
    return sum(int(record[key]) for record in records)


def _saving(was: int, now: int) -> str:
    return f"{round(100 * (was - now) / was)}%" if was else "none"


def render(data: dict[str, Any]) -> str:
    """The markdown between the markers."""
    runs = data["runs"]
    modes = [m for m in ("before", "default", "quiet") if m in runs]
    titles = {"before": "0.8.0 before", "default": "now", "quiet": "now, --quiet"}
    savings = [("default", "quiet")] + ([("before", "quiet")] if "before" in runs else [])
    failed = sorted(
        {
            f"{fixture}: `karni {record['command']}` (exit {record['exit_code']}, "
            f"{', '.join(record.get('codes') or ['no code'])})"
            for mode in modes
            for fixture, records in runs[mode].items()
            for record in records
            if record["exit_code"] != 0
        }
    )

    def head(first: str) -> list[str]:
        cells = [f"{titles[m]}" for m in modes]
        cells += [f"--quiet saves against {titles[a]}" for a, _ in savings]
        return [f"| {first} | " + " | ".join(cells) + " |", "|---|" + "---:|" * len(cells)]

    def row(label: str, tokens_of: dict[str, int], bold: bool = False) -> str:
        cells = [f"{tokens_of[m]:,}" for m in modes]
        cells += [_saving(tokens_of[a], tokens_of[b]) for a, b in savings]
        if bold:
            label, cells = f"**{label}**", [f"**{c}**" for c in cells]
        return f"| {label} | " + " | ".join(cells) + " |"

    lines = [
        f"Measured with {data['version']} (this change): {len(FIXTURES)} design fixtures "
        f"({', '.join(FIXTURES)}), {len(data['sequence'])} commands each. The figures are "
        f"tokens: the characters printed divided by {data['chars_per_token']}, rounded up.",
        "",
        "Per command, summed over the fixtures:",
        "",
        *head("Command"),
    ]
    names = [record["command"] for record in next(iter(runs["default"].values()))]
    for position, name in enumerate(names):
        lines.append(
            row(
                f"`karni {name}`",
                {
                    m: sum(records[position]["tokens"] for records in runs[m].values())
                    for m in modes
                },
            )
        )
    lines.append(
        row(
            "All commands",
            {m: sum(_total(records, "tokens") for records in runs[m].values()) for m in modes},
            bold=True,
        )
    )
    lines += ["", "Per fixture, all commands:", "", *head("Fixture")]
    for fixture in FIXTURES:
        lines.append(row(fixture, {m: _total(runs[m][fixture], "tokens") for m in modes}))
    chars = {m: sum(_total(records, "chars") for records in runs[m].values()) for m in modes}
    lines += [
        "",
        "Characters, all fixtures and commands: "
        + ", ".join(f"{titles[m]} {chars[m]:,}" for m in modes)
        + ".",
    ]
    if failed:
        lines += [
            "",
            "Exited with an error, and counted (the same code under --quiet as without):",
            "",
            *(f"- {line}" for line in failed),
        ]
    return "\n".join(lines)


def write_page(text: str, *, check: bool) -> int:
    page = PAGE.read_text(encoding="utf-8")
    if page.count(START) != 1 or page.count(END) != 1:
        raise SystemExit(f"{PAGE} needs {START} and {END} once each")
    before, rest = page.split(START)
    _, after = rest.split(END)
    new = f"{before}{START}\n{text}\n{END}{after}"
    if check:
        if new != page:
            print(
                f"{PAGE.relative_to(ROOT)} is out of date: run {Path(__file__).name} --report-only"
            )
            return 1
        return 0
    PAGE.write_text(new, encoding="utf-8")
    print(f"wrote {PAGE.relative_to(ROOT)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--before", type=Path, help="Another karni-cli source folder to compare.")
    parser.add_argument("--report-only", action="store_true", help="Write the page from the data.")
    parser.add_argument("--check", action="store_true", help="With --report-only: compare only.")
    args = parser.parse_args(argv)
    if args.report_only:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    else:
        data = measure(args.before.resolve() if args.before else None)
        DATA.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {DATA.relative_to(ROOT)}")
    return write_page(render(data), check=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
