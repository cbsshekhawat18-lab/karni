"""``karni design analyze``, ``models`` and ``extract``: a design's content as models and rows.

``analyze`` reads a folder of static pages (the one ``karni import design``
imports) and proposes the models its repeated content needs, with ready-to-run
``karni make model`` commands, and the relations the markup cannot settle as
decisions for the agent. ``--map FILE`` writes a draft content map.

``models`` creates or updates the map's models from the map, through the
``karni make model`` generator, then makes and runs the migration (see
:mod:`karni_cli.design.models`).

``extract`` reads the pages with that map and writes their content in the
``karni load`` format, with the images it names copied next to the output
file (``files/``), so ``karni load`` fills the models with the designer's
real content and the project holds every file it reads. See
:mod:`karni_cli.design.analyze` and :mod:`karni_cli.design.extract`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import typer

from karni_cli import output
from karni_cli.design import single
from karni_cli.design.analyze import MIN_CONFIDENCE, Analysis
from karni_cli.design.analyze import analyze as run_analysis
from karni_cli.design.extract import MapError, read_map
from karni_cli.design.extract import extract as run_extract
from karni_cli.design.models import plan_models
from karni_cli.design.site import DESIGN_RECORD
from karni_cli.generators.core import Workspace, resolve_app
from karni_cli.project import CliError, require_project, run_manage

design_app = typer.Typer(
    help="Read a designer's pages: the models their content needs, and the content itself.",
    no_args_is_help=True,
    add_completion=False,
)


def _design_dir(directory: Path) -> Path:
    if not directory.is_dir():
        raise CliError(
            f"{directory} is not a directory. Pass the folder that holds the design's HTML "
            "pages (index.html, about.html, ...).",
            code="C111",
        )
    return directory.resolve()


def _record() -> dict[str, Any]:
    """What ``karni import design`` recorded (``.karni/design.json``), or nothing."""
    for folder in (Path.cwd(), *Path.cwd().parents):
        record = folder / DESIGN_RECORD
        if record.is_file():
            try:
                found = json.loads(record.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return {}
            return found if isinstance(found, dict) else {}
        if (folder / "manage.py").is_file():
            break
    return {}


def _app_label(app: str | None, record: dict[str, Any]) -> str:
    """``--app``, else the app ``karni import design`` recorded, else ``website``."""
    return app or str(record.get("app") or "") or "website"


def _recorded_highlight(record: dict[str, Any]) -> str | None:
    """The markup ``karni import design --editable`` wrote to KARNI_SITE_HIGHLIGHT
    (``span.accent``), or ``None``."""
    found = (record.get("editable") or {}).get("highlight")
    if not isinstance(found, dict) or not found.get("tag"):
        return None
    classes = str(found.get("class") or "").split()
    return str(found["tag"]) + "".join(f".{name}" for name in classes)


def _label(path: Path) -> str:
    try:
        return os.path.relpath(path, Path.cwd())
    except ValueError:
        return str(path)


def _project_root(start: Path | None = None) -> Path:
    """The project ``start`` (the current folder by default) is in: the folder with
    manage.py or .karni/, else ``start``."""
    start = start or Path.cwd()
    for folder in (start, *start.parents):
        if (folder / "manage.py").is_file() or (folder / ".karni").is_dir():
            return folder
    return start


def _map_design(source: Path, map_file: Path, project: Path | None) -> str:
    """The map's ``design``: relative to the map inside the project (``../design``), else the
    folder's absolute path, which stays right when a temporary folder's neighbours change."""
    here = map_file.parent.resolve()
    root = (project or _project_root(here)).resolve()
    if source.resolve().is_relative_to(root):
        return Path(os.path.relpath(source, here)).as_posix()
    return source.resolve().as_posix()


def analyze_design(
    source: Path,
    app: str,
    *,
    map_file: Path | None = None,
    force: bool = False,
    label: str | None = None,
    highlight: str | None = None,
    min_confidence: float = MIN_CONFIDENCE,
    project: Path | None = None,
) -> Analysis:
    """The analysis of the design folder ``source``, with its draft map written to ``map_file``.

    The command's work without the printing: ``karni new --design`` calls it.
    ``highlight`` is the markup ``karni import design --editable`` recorded, if any.
    Models scored below ``min_confidence`` stay out of the commands and the map.
    """
    try:
        analysis = run_analysis(
            source,
            app,
            label=label or str(source),
            highlight=highlight,
            min_confidence=min_confidence,
        )
    except ValueError as exc:
        raise CliError(str(exc), code="C111") from None
    if map_file is not None:
        if map_file.exists() and not force:
            raise CliError(
                f"{map_file} is there already, and it may hold your edits. Pass --force to "
                "replace it, or write the draft to another file.",
                code="C123",
            )
        map_file.parent.mkdir(parents=True, exist_ok=True)
        design_label = _map_design(source, map_file, project)
        data = analysis.draft_map(design_label)
        map_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return analysis


@design_app.command("analyze")
def analyze(
    directory: Path = typer.Argument(
        ...,
        help=(
            "The folder with the design's HTML pages, or a single-file design (pages switched "
            "by #hash), split into the project's design/ folder first."
        ),
    ),
    app: str | None = typer.Option(
        None,
        "--app",
        help="The app the models go in (default: the app karni import design used, else website).",
    ),
    as_json: bool = typer.Option(False, "--json", help="Print the analysis as JSON."),
    map_file: Path | None = typer.Option(
        None,
        "--map",
        help="Write a draft content map to this file, for karni design extract.",
    ),
    force: bool = typer.Option(False, "--force", help="Replace a map file that is there."),
    min_confidence: float = typer.Option(
        MIN_CONFIDENCE,
        "--min-confidence",
        min=0.0,
        max=1.0,
        help="Leave out the models scored below this (0 to 1), named on one line instead.",
    ),
) -> None:
    """Find the content that repeats in a design and propose models for it.

    Reads every page, sets aside what every page shares (the header, the
    footer), and finds the structures that repeat within and across pages:
    cards, list items, a gallery inside each project, a page per doctor. For
    each it infers the fields from the markup (a heading with its highlighted
    words kept as ==words==, text, an image with its alt text, a link to
    another page, a list of tags, a date, a price, a number) and the
    relations between them (a card that links to a detail page is that
    page's model, a list of links to other items is a relation). Names come
    from the design's classes, headings and pages. It prints ready-to-run
    `karni make model` commands, models others point at first, the decisions
    the markup cannot settle (a hand-picked list, or one a query derives),
    and the KARNI_SITE_HIGHLIGHT that renders the highlighted words with
    `{{ value|highlight }}`.

    Pages a list or a folder groups that share only a layout (a page hero,
    section heads) and hold different sections are named on one line: a page
    each on one base template, no model. A model needs rows whose element
    trees are alike. Each model gets a confidence from 0 to 1 with its
    reasons on one line (how alike its rows are, how many rows, how many
    fields vary). --min-confidence (default 0.5) leaves the lower ones out
    of the commands and the map and names them on one line.

    --map writes a draft content map: which structure is which model and
    which element is which field. Edit it, answer its decisions, then run
    `karni design extract`.

    Example: karni design analyze ../design --map content/design-map.json
    """
    if directory.is_file():
        project = _project_root()
        try:
            with single.folder_for(directory, project) as (folder, split):
                assert split is not None
                typer.echo(split.summary(_label(folder)))
                directory = folder
        except single.SplitError as exc:
            raise CliError(str(exc), code="C150") from None
    source = _design_dir(directory)
    record = _record()
    analysis = analyze_design(
        source,
        _app_label(app, record),
        map_file=map_file,
        force=force,
        label=_label(source),
        highlight=_recorded_highlight(record),
        min_confidence=min_confidence,
    )
    if as_json:
        typer.echo(json.dumps(analysis.to_dict(), indent=2, ensure_ascii=False))
        return
    typer.echo(analysis.render(quiet=output.is_quiet()))
    if map_file is not None:
        typer.echo("")
        typer.echo(f"wrote the draft map {map_file}.")
    typer.echo("")
    typer.echo(
        "next: answer the decisions in the map, then karni design models --apply, "
        "karni design extract <design> --map <map> and karni load <content file>."
    )


def _read_map_for_models(map_file: Path) -> dict[str, Any]:
    """The map, checked the way extract checks it, open decisions allowed."""
    try:
        return read_map(map_file)
    except MapError as exc:
        if exc.pending:
            return dict(json.loads(map_file.read_text(encoding="utf-8")))
        raise CliError(str(exc), code=exc.code or "C121") from None


@design_app.command("models")
def models(
    map_file: Path = typer.Option(
        Path("content/design-map.json"), "--map", help="The content map the models come from."
    ),
    apply: bool = typer.Option(
        False, "--apply", help="Write the models, then make and run the migration."
    ),
    migrate: bool = typer.Option(
        True, "--migrate/--no-migrate", help="With --apply: make and run the migration."
    ),
    allow_remove: bool = typer.Option(
        False,
        "--allow-remove",
        help="Remove a field the map no longer has (its column and data go too).",
    ),
    app: str | None = typer.Option(
        None, "--app", help="The app the models go in (default: the map's app, else website)."
    ),
) -> None:
    """Create or update the map's models from the content map, without retyping them.

    Prints one line per model and field change, and writes nothing. --apply
    writes them through the karni make model generator (a top-level model's
    key as Karni.natural_key, a child's as Karni.import_key with a unique
    parent and position), then runs karni make migration and karni migrate
    (--no-migrate skips both). A second run changes nothing. A field the map
    no longer has is removed only with --allow-remove. A statement changed by
    hand since it was generated (.karni/design-models.json keeps a sha256 of
    each) is reported and kept. A field whose decision is open in the map is
    left out until it is answered.

    Example: karni design models --apply
    """
    root = require_project()
    spec = _read_map_for_models(map_file)
    ws = Workspace(root, force=True)
    target = resolve_app(ws, app or str(spec.get("app") or "") or _app_label(None, _record()))
    changes = plan_models(ws, target, spec, allow_remove=allow_remove)
    for change in changes:
        typer.echo(change.line())
    if not any(change.changes_code for change in changes):
        typer.echo("Nothing to change: the models match the map.")
        return
    if not apply:
        typer.echo("next: karni design models --apply (nothing written).")
        return
    ws.commit(dry_run=False)
    if not migrate:
        typer.echo(f"next: karni make migration --app {target.label} && karni migrate")
        return
    for args in (["makemigrations", target.label, "--noinput"], ["migrate", "--noinput"]):
        proc = run_manage(
            root, args, capture=False, database="connect" if args[0] == "migrate" else "load"
        )
        if proc.returncode != 0:
            raise typer.Exit(proc.returncode)
    typer.echo(f"next: karni design extract <design> --map {map_file} -o content/site.json")


@design_app.command("extract")
def extract(
    directory: Path = typer.Argument(..., help="The folder with the design's HTML pages."),
    map_file: Path = typer.Option(
        ..., "--map", help="The content map (karni design analyze --map writes a draft)."
    ),
    output: Path = typer.Option(
        Path("content/site.json"),
        "--output",
        "-o",
        help="The content file to write, in the karni load format.",
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Print what would be written and write nothing."
    ),
    keep_paths: bool = typer.Option(
        False,
        "--keep-paths",
        help="Point image paths into the design folder instead of copying the images next "
        "to the output file (files/).",
    ),
) -> None:
    """Write the design's content as a `karni load` file, read with a content map.

    Each model's rows come from the pages the map names: a row per item (or
    per detail page), keyed so the same item read on several pages is one
    row, its fields read from the elements the map gives and parsed by the
    field's type. Relations name their rows by key, child rows (a gallery)
    nest under their parent, and the images are copied next to the output
    file (files/ beside it, at their path in the design), so `karni load`
    uploads the designer's own images and the project needs nothing outside
    it. --keep-paths points into the design folder instead. The map's open
    decisions must be answered first.

    Example: karni design extract ../design --map content/design-map.json -o content/site.json
    """
    source = _design_dir(directory)
    try:
        spec: dict[str, Any] = read_map(map_file)
        result = run_extract(source, spec, output, copy_files=not keep_paths)
    except MapError as exc:
        if exc.pending:
            raise CliError(str(exc), code="C122") from None
        if exc.code == "C124":
            raise CliError(str(exc), code="C124") from None
        raise CliError(str(exc), code="C121") from None
    text = json.dumps(result.content, indent=2, ensure_ascii=False) + "\n"
    if dry_run:
        typer.echo(text)
        typer.echo(result.render(f"{output} (--dry-run: nothing written)"))
        if result.files:
            typer.echo(f"would copy {len(result.files)} image(s) to {output.parent / 'files'}/")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    previous = output.read_text(encoding="utf-8") if output.is_file() else None
    output.write_text(text, encoding="utf-8")
    copied = result.copy_files(output)
    typer.echo(result.render(str(output)))
    if result.files:
        typer.echo(
            f"images: {len(result.files)} under {output.parent / 'files'}/ "
            f"({len(copied)} copied, {len(result.files) - len(copied)} unchanged). Commit them "
            "with the content file."
        )
    if previous == text:
        typer.echo("The content is unchanged since the last extract.")
    typer.echo("")
    typer.echo(f"next: karni load {output} --dry-run, then karni load {output}.")
