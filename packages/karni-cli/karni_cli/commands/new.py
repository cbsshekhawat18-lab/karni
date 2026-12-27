"""``karni new <name>``: scaffold a project of a kind from templates/project.

The kind (:mod:`karni_cli.kinds`) is what the project is: ``site`` (a public
website the client edits in the admin), ``app`` (an API and a React app),
``site+app``, ``game`` (a game first) or ``app+game`` (an app
with a game in it). ``--kind`` names it, an interactive run
asks, and a run nobody can answer makes an app (a site with ``--design``). It
is recorded as ``kind`` under ``[tool.karni]`` in pyproject.toml. A kind with
a site gets the site app (``karni make site``'s code, karni-site wired), and
the template's settings for a site: registration off, the roles staff and
editor. ``--no-staff-app`` leaves ``frontend/`` out of a site. A game has no
staff app unless ``--staff-app`` asks for one: its game is in
``game/<slug>/`` (:func:`karni_cli.generators.game.plan_game_first`), served at
``/play/<slug>/``.

``--design <dir>`` builds the site from a designer's pages, as an agent
would by hand: ``karni design analyze --map content/design-map.json`` (the
content that repeats, as proposed models and a draft content map), then
``karni import design --editable --map`` (the site app, everything the
client sees editable except what becomes rows, the staff app and the admin
themed from the design's CSS). It prints the rest of the site-from-design
procedure as the next steps.

``--recipe <name>`` starts the app from a recipe
(:mod:`karni_cli.recipes`): the project as above, the recipe's karni.yaml
with this project's name, the recipe named in ``.karni/build.json``, then
``karni build``, which writes the recipe's own files (its domain code, seeds
and tests) over its stubs and runs the migrations, the seed, the tests and
``karni check``. Without an interpreter that has Django and karni for the
project, or without its database, it stops after karni.yaml and says to run
``karni build``.

The template carries no agent guidance files: AGENTS.md is generated
afterwards by the same code as ``karni rules sync``, and it states the kind
and its stack. No tool-specific agent file is written (they are deprecated
since 0.5.0). The production stack
(docker-compose.prod.yml, the Caddyfile, .env.prod.example) is written the
same way, by ``karni make deploy compose``'s code.

@karni/ui is resolved like the template: ``KARNI_UI_SRC`` > the monorepo
checkout's ``packages/karni-ui`` (only for a project inside that checkout, where the path
is relative) > the npm release. A local source becomes
``"@karni/ui": "file:<path>"`` in frontend/package.json (installed as a
packed copy via the scaffold's ``.npmrc``), and its ``dist/`` is built here
when missing — package.json ``exports`` point into dist/. The build writes only
git-ignored paths (``npm ci`` never rewrites package-lock.json), so scaffolding
from a checkout leaves its working tree clean. A project without a staff app
needs none of it.

When no PostgreSQL answers on this machine, the project's ``.env`` names a
SQLite file and ``KARNI_SINGLE_PROCESS`` (:mod:`karni_cli.localdb`;
``--database`` decides instead). The output is short: ``--verbose`` adds the
details.

``--here`` writes the project into the current folder instead of a new
``<slug>/`` under it. The folder must be empty, but for version control and
editor files (:data:`HERE_ALLOWED`): a folder made for the project, or one
just cloned from an empty repository.

Then the project becomes a git repository with one commit of everything
``karni new`` wrote (:func:`init_repository`), so the procedures' "commit
content/" and ``karni upgrade``'s clean-tree rule work from the start.
``--no-git`` skips it, and a project made inside an existing repository is
left to that repository, as before.

Last, ``karni new`` makes the project's ``.venv`` and installs the project into
it (:mod:`karni_cli.venv`), with the interpreter ``--python`` names, so
``karni`` and ``.venv/bin/karni`` work in the project at once. The Dockerfile's
``PYTHON_VERSION`` is that interpreter's version. ``--no-venv`` (or
``KARNI_NEW_VENV=0``) skips the step, and a step that fails leaves no
``.venv`` and says what to run once the network is back.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

import typer

from karni_cli import agent_data, kinds, localdb, output, scaffold, starters
from karni_cli import venv as venv_mod
from karni_cli.adapters import MODULES_DIR, sync
from karni_cli.brand import print_mark
from karni_cli.design.folder import copy_design as copy_design_folder
from karni_cli.design.folder import design_label
from karni_cli.generators import deploy
from karni_cli.generators.naming import require_snake
from karni_cli.project import CliError
from karni_cli.scaffold import resolve_template, validate_name

if TYPE_CHECKING:
    from karni_cli.recipes import Recipe

#: The site app a kind with a site gets (``--site-app`` names another).
SITE_APP = "website"
#: Where ``--design`` writes the draft content map, relative to the project.
CONTENT_MAP = Path("content") / "design-map.json"
PROCEDURE = "site-from-design"
#: The step that makes the admin's first account. A site has no sign-up: nobody else can.
ADMIN_ACCOUNT = "  karni createsuperuser  # the first admin account"
SITE_ADMIN_ACCOUNT = (
    f"{ADMIN_ACCOUNT}: nobody signs up on the site, so nobody can sign in before it. The "
    "client's own account is a user the admin gives the staff role (or editor, for the "
    "content only)"
)
#: The procedure's steps ``karni new --design`` runs itself (1-based).
DONE_STEPS = (2, 3)


#: The message of the commit ``karni new`` makes.
FIRST_COMMIT = "Create the project with karni new"

#: What the current folder may already hold for ``karni new --here``: version control and
#: an editor's or the system's own files, nothing the scaffold would write.
HERE_ALLOWED = frozenset({".git", ".hg", ".svn", ".DS_Store", ".idea", ".vscode"})


def check_here(folder: Path) -> None:
    """Refuse ``--here`` in a folder that holds anything but :data:`HERE_ALLOWED`."""
    found = sorted(entry.name for entry in folder.iterdir() if entry.name not in HERE_ALLOWED)
    if found:
        shown = ", ".join(found[:5]) + (" ..." if len(found) > 5 else "")
        raise CliError(
            f"--here writes the project into {folder}, which is not empty: {shown}. Run it in "
            "an empty folder (version control and editor files may be there), or leave out "
            "--here to create a new folder for the project.",
            code="C850",
        )


def move_up(rendered: Path, folder: Path) -> None:
    """Move what cookiecutter rendered into ``rendered`` up into ``folder``, then remove it."""
    for entry in sorted(rendered.iterdir()):
        shutil.move(str(entry), str(folder / entry.name))
    rendered.rmdir()


def _git(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(project), *args], capture_output=True, text=True, check=False
    )


def init_repository(project: Path) -> str:
    """Make ``project`` a git repository with a first commit, and say what happened.

    Nothing is done inside an existing repository (the project is part of
    it), or without git on PATH. When the commit cannot be made (no
    ``user.name`` or ``user.email``, a hook refusing it), the repository
    stays, with the files unstaged, and the message says how to finish.
    """
    if shutil.which("git") is None:
        return (
            "git is not installed, so the project is not a git repository. Install git, then "
            f"run `git init && git add -A && git commit -m {FIRST_COMMIT!r}` in it."
        )
    outer = _git(project, "rev-parse", "--show-toplevel")
    if outer.returncode == 0:
        return (
            f"The project is inside the git repository at {outer.stdout.strip()}: no new "
            "repository. Commit it there."
        )
    init = _git(project, "init", "-q")
    if init.returncode != 0:
        return f"git init failed in {project}: {init.stderr.strip()}"
    _git(project, "add", "-A")
    commit = _git(project, "commit", "-q", "-m", FIRST_COMMIT)
    if commit.returncode != 0:
        _git(project, "reset", "-q")
        reason = (commit.stderr or commit.stdout).strip().splitlines()
        return (
            f"Made {project} a git repository, but the first commit failed ("
            f"{reason[-1] if reason else 'no reason given'}). Set your name and email "
            "(`git config --global user.name ...` and `user.email ...`), then run "
            f"`git add -A && git commit -m {FIRST_COMMIT!r}` there."
        )
    sha = _git(project, "rev-parse", "--short", "HEAD").stdout.strip()
    return (
        f"Made {project} a git repository with a first commit ({sha}) of everything karni new "
        "wrote. --no-git skips it."
    )


def write_agent_adapters(project: Path) -> int:
    """Generate AGENTS.md into a freshly rendered project. Returns the count of files."""
    result = sync(project, agent_data.load(project))
    return len(result.written) + len(result.unchanged)


def record_site_guidance(project: Path) -> None:
    """karni-site's agent guidance, recorded quietly when this interpreter can read it.

    ``karni add site`` records it through the project's interpreter, which a
    project ``karni new`` just made does not have yet. The next steps say to
    run ``karni add site`` once it is installed when this finds nothing.
    """
    from karni_cli.commands.add import _read_agents_fragment, record_module_fragment

    fragment = _read_agents_fragment(project, "karni_site")
    if fragment is not None:
        record_module_fragment(project, "site", fragment)


def prepare_ui_source(source: Path) -> None:
    """Make sure a local @karni/ui has the dist/ a ``file:`` install ships."""
    install = " ".join(scaffold.ui_install_command(source)[:2])
    rebuild = f"(cd {source} && {install} && npm run build)"
    if not scaffold.ui_dist_missing(source):
        if scaffold.ui_dist_stale(source):
            typer.echo(
                f"warning: {source}/dist is older than its sources. Rebuild it with "
                f"{rebuild} before `npm install` in frontend/.",
                err=True,
            )
        return
    steps = " && ".join(" ".join(argv) for argv in scaffold.ui_build_commands(source))
    typer.echo(
        f"Building @karni/ui in {source} (dist/ is missing and file: installs ship dist/): "
        f"{steps}. This writes node_modules/ and dist/ there, both git-ignored. Files git "
        "tracks, package-lock.json included, are left as they are."
    )
    failure = scaffold.build_ui_dist(source)
    if failure is not None:
        typer.echo(
            f"warning: could not build @karni/ui: {failure}\n"
            f"Build it yourself before `npm install` in frontend/: {rebuild}",
            err=True,
        )


def _karni_range() -> str:
    """The range ``karni`` is held at in a new project: this karni-cli's own line, else none."""
    from karni_cli import pins

    line = pins.cli_line()
    return line.range() if line is not None else ""


def _baseline_release() -> str:
    """The newest release this karni-cli's changelog knows: what the scaffold is written for."""
    from karni_cli.upgrades import changelog

    try:
        return changelog.newest_release(changelog.load())
    except Exception:  # noqa: BLE001 - a missing changelog never blocks `karni new`
        from karni_cli import __version__

        return __version__


def interactive() -> bool:
    """Whether someone can answer a question here (both ends are a terminal)."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _ask_kind(design: bool) -> str:
    choices = ["site", "site+app"] if design else list(kinds.KINDS)
    default = "site" if design else kinds.DEFAULT
    typer.echo("What kind of project is it?")
    for kind in choices:
        typer.echo(f"  {kind:<9} {kinds.summary(kind)}")
    # Checked here, not with click.Choice: typer 0.29 vendors click and refuses the
    # separate click package's types in typer.prompt (an AssertionError, not a prompt).
    while True:
        answer = str(typer.prompt("Kind", default=default)).strip()
        if answer in choices:
            return answer
        typer.echo(f"Error: {answer!r} is not one of {', '.join(choices)}.", err=True)


def choose_kind(kind: str | None, design: Path | None, *, ask: bool) -> str:
    """``--kind``, else the answer to the question, else app (site with ``--design``)."""
    if kind is None:
        if ask:
            return _ask_kind(design is not None)
        return "site" if design is not None else kinds.DEFAULT
    if kind not in kinds.KINDS:
        raise CliError(
            f"--kind {kind!r} is not a kind. Use one of {', '.join(kinds.KINDS)}: site for a "
            "public website, app for an API and a React app, site+app for both, game for a "
            "game first, app+game for an app with a game in it.",
            code="C106",
        )
    if design is not None and not kinds.has_site(kind):
        raise CliError(
            f"--design builds a public website from a designer's pages, and kind {kind!r} has "
            "none. Pass --kind site or --kind site+app (or leave --kind out: --design makes a "
            "site).",
            code="C106",
        )
    return kind


def choose_genre(
    genre: str | None, *, kind: str | None, recipe: bool, design: bool
) -> starters.Starter | None:
    """The starter ``--genre`` names, checked before anything is written.

    ``None`` without ``--genre`` and for ``blank``: the game ``--kind game``
    writes on its own.

    :raises CliError: ``C481`` for a kind or option a starter cannot go with,
        ``C480`` for a genre that is not there.
    """
    if genre is None:
        return None
    clash = (
        "--recipe makes an app from a recipe's karni.yaml"
        if recipe
        else "--design builds a public site"
        if design
        else f"--kind {kind or kinds.DEFAULT} is not a game first"
        if kind != "game"
        else None
    )
    if clash is not None:
        raise CliError(
            f"--genre {genre} writes a game in game/<slug>/, and {clash}. Use --kind game with "
            "--genre (an app with a game in it is --kind app+game, without --genre).",
            code="C481",
        )
    found = starters.load().require(genre)
    return None if found.name == starters.BLANK else found


def choose_staff_app(kind: str, staff_app: bool | None, *, ask: bool) -> bool:
    """Whether ``frontend/`` is made: always for an app, a choice for a site (default yes).

    A game (``--kind game``) has none unless ``--staff-app`` asks: staff work
    in the admin, which has the game's screens.
    """
    if kind == "game":
        return bool(staff_app)
    if kind != "site":
        if staff_app is False:
            raise CliError(
                f"--no-staff-app leaves frontend/ out, and kind {kind!r} is an app whose screens "
                "live there. Use --kind site for a website without one.",
                code="C106",
            )
        return True
    if staff_app is not None:
        return staff_app
    if ask:
        return bool(
            typer.confirm(
                "Add the staff app too (frontend/: a React app where staff work with what the "
                "site's forms collect)? Without it, staff work in the admin",
                default=True,
            )
        )
    return True


def _design_folder(design: Path) -> Path:
    from karni_cli.design import single

    if design.is_file() and single.is_single_file(design):
        return design.resolve()  # split into the project's design/ once it is there
    if not design.is_dir():
        raise CliError(
            f"{design} is not a directory or a single-file design. Pass the folder that holds "
            "the design's HTML pages "
            "(index.html, about.html, ...).",
            code="C111",
        )
    if not any(path.suffix.lower() in (".html", ".htm") for path in design.rglob("*")):
        raise CliError(f"{design} has no .html page.", code="C111")
    return design.resolve()


def _copy_design(source: Path, project: Path) -> Path:
    """The design copied into ``project/design/`` (:mod:`karni_cli.design.folder`)."""
    try:
        copied = copy_design_folder(source, project)
    except ValueError as exc:
        raise CliError(str(exc), code="C111") from None
    typer.echo("")
    for line in copied.lines():
        typer.echo(line)
    return copied.folder


def _check_copy(source: Path, project: Path) -> None:
    """Stop before writing anything when the design cannot be copied into the project."""
    try:
        copy_design_folder(source, project, dry_run=True)
    except ValueError as exc:
        raise CliError(str(exc), code="C111") from None


def _split_design(project: Path, design: Path) -> Path:
    """A single-file design split into the project's design/ folder (a folder is as it is)."""
    from karni_cli.design import single

    if not design.is_file():
        return design
    try:
        found = single.split_into(design, project)
    except single.SplitError as exc:
        raise CliError(str(exc), code="C150") from None
    typer.echo(found.summary("design"))
    for note in found.notes:
        typer.echo(f"  - {note}")
    return found.folder


def _relative(path: Path, start: Path) -> str:
    return Path(os.path.relpath(path, start)).as_posix()


def _make_site(project: Path, site_app: str) -> None:
    """The site app, as ``karni make site <site_app>`` writes it."""
    from karni_cli.generators import site as site_gen
    from karni_cli.generators.core import Workspace

    ws = Workspace(project)
    site_gen.plan(ws, site_app, next_step=False)
    ws.commit(dry_run=False)
    record_site_guidance(project)


def game_slug(slug: str) -> str:
    """The game's slug from the project's (``block_hopper`` is ``block-hopper``)."""
    return slug.replace("_", "-")


def _make_game(
    project: Path, name: str, slug: str, kind: str, starter: starters.Starter | None = None
) -> list[str]:
    """A game kind's files: karni-game, the games app, the content file, and the game itself.

    ``game``: the game in ``game/<slug>/``, from ``starter`` when ``--genre``
    names one. ``app+game``: the game inside the staff app, on a page.
    """
    from karni_cli.commands.add import record_guidance
    from karni_cli.generators import game as game_gen
    from karni_cli.generators.core import Workspace

    ws = Workspace(project)
    if kind == "game":
        lines = game_gen.plan_game_first(ws, title=name, slug=game_slug(slug), starter=starter)
    else:
        lines = game_gen.plan(ws, title=name, slug=game_slug(slug))
    ws.commit(dry_run=False)
    record_guidance(project, "game", "karni_game")
    return lines


def _site_from_design(project: Path, design: Path, site_app: str) -> None:
    """Steps 2 and 3 of the site-from-design procedure, on the new project."""
    from karni_cli.commands import import_design
    from karni_cli.commands.design import analyze_design
    from karni_cli.generators.core import Workspace

    label = design_label(design, project)
    typer.echo("")
    typer.echo(f"$ karni design analyze {label} --app {site_app} --map {CONTENT_MAP.as_posix()}")
    analysis = analyze_design(
        design, site_app, map_file=project / CONTENT_MAP, label=label, project=project
    )
    typer.echo("")
    typer.echo(
        f"$ karni import design {label} --app {site_app} --editable --map {CONTENT_MAP.as_posix()}"
    )
    import_design.run(
        Workspace(project),
        design,
        site_app,
        editable=True,
        content_map=project / CONTENT_MAP,
        guidance=False,
        copy_design=False,  # new copied it already, or was told not to
    )
    record_site_guidance(project)
    typer.echo("")
    typer.echo(analysis.render(quiet=output.is_quiet()))
    typer.echo("")
    typer.echo(f"wrote the draft map {CONTENT_MAP.as_posix()}.")


def _brand(project: Path) -> None:
    """The staff app's brand from the design."""
    from karni_cli import staffbrand

    for line in staffbrand.apply(project):
        typer.echo(line)


def _lock_and_venv(
    project: Path, *, staff_app: bool, python: str | None, uv: str | None
) -> tuple[str, venv_mod.Outcome | None]:
    """The frontend's lock and the project's ``.venv`` (``python``: ``None`` makes none).

    Both wait on a package index and neither reads what the other writes, so they run
    at the same time. Both are done when this returns.
    """
    with ThreadPoolExecutor(max_workers=1) as pool:
        venv_job = (
            pool.submit(
                venv_mod.make_venv,
                project,
                python=python,
                uv=uv,
                checkout=venv_mod.checkout_root(),
            )
            if python is not None
            else None
        )
        lock_note = lock_line(project / "frontend") if staff_app else ""
    return lock_note, venv_job.result() if venv_job is not None else None


def lock_line(frontend: Path) -> str:
    """Complete ``frontend``'s lock (:func:`scaffold.lock_frontend`); the line that says so."""
    failure = scaffold.lock_frontend(frontend)
    if failure is None:
        return "frontend/package-lock.json: complete, so `npm ci` installs from it."
    return (
        f"frontend/package-lock.json: not completed ({failure.rstrip('.')}). Run `npm install` in "
        "frontend/ once and commit the lock it writes: `npm ci` refuses it until then."
    )


def _setup_lines(
    slug: str,
    project: Path,
    staff_app: bool,
    site: bool,
    *,
    here: bool = False,
    game_first: bool = False,
    venv_ready: bool = False,
    local: bool = False,
    built: bool = False,
    migrates: bool = False,
    verbose: bool = False,
) -> list[str]:
    """The next steps up to the project running. ``local``: the .env karni new wrote
    (SQLite, no Docker). ``built``: karni build ran, so the frontend's packages are in."""
    without_docker = (
        '  # Without Docker: .venv is ready, see README.md, "Using a local Karni checkout" '
        "(`karni doctor` for the database)"
        if venv_ready
        else '  # Without Docker: README.md, "Using a local Karni checkout" (a virtualenv with '
        "`pip install -e . pytest pytest-django`, and `karni doctor` for the database)"
    )
    lines = [] if here else [f"  cd {slug}"]
    if local:
        if not (built or migrates):
            lines.append("  karni migrate")
        lines.append("  karni serve --local  # Django on http://localhost:8000")
    else:
        lines += ["  cp .env.example .env", "  docker compose up -d"]
        if verbose:
            lines.append(without_docker)
    if staff_app and local:
        install = "" if built else "npm install && "
        lines.append(f"  (cd frontend && {install}npm run dev)  # the app on http://localhost:5173")
    elif staff_app and not built:
        lines.append("  (cd frontend && npm install)  # or karni build, which does it")
    if game_first:
        folder = f"game/{game_slug(slug)}"
        lines.append(
            f"  (cd {folder} && npm install)  # editor, type-check and the rules' tests on the host"
        )
    if site and not (project / MODULES_DIR / "site.md").is_file():
        lines.append(
            "  karni add site  # once karni-site is installed: records its agent guidance in "
            "AGENTS.md"
        )
    return lines


def _new_app_lines() -> list[str]:
    """The last lines of ``karni new``: build the app with an agent, /new-app."""
    return [
        "Then build the app with your agent: describe it in one line, and give the line to",
        "  /new-app <the app in one line>",
        (
            "  (if your tool does not pass that line on, the prompt: Run `karni rules "
            "--procedure new-app` and follow every step for: <the app in one line>)"
        ),
    ]


def _new_game_lines(game: str, starter: starters.Starter | None = None) -> list[str]:
    """The last lines of ``karni new --kind game``: where the game's own code goes."""
    folder = f"game/{game}"
    if starter is not None:
        changed = "; ".join(starter.usually_changed) or "the game's own code"
        return [
            (
                f"  (cd {folder} && npm test && npm run check-rules)  # the rules, determinism, "
                "fuzz and replay tests, and the rules' purity"
            ),
            (
                f"  (cd {folder} && npx playwright install chromium && npm run smoke)  # played "
                "in a headless browser within its frame budget"
            ),
            "  karni test  # the server tests: the boards, the shop, the continue, players kept apart",
            (
                f"The {starter.name} starter is the project's own code now, on @karni/game. "
                f"What people usually change: {changed}. docs/game-starters.md walks through it."
            ),
        ]
    return [
        (
            "Then build the game with your agent. Its own code is its rules in "
            f"{folder}/src/rules/ (plain functions of a seed and the inputs, tested in "
            f"{folder}/tests/), its drawing in {folder}/src/play.ts, and what the server "
            "declares (boards, coins, rewards, items) in content/game.yaml. docs/game.md and "
            "docs/game-client.md describe both sides."
        ),
    ]


def _procedure_lines(project: Path, design: Path, site_app: str) -> list[str]:
    """The site-from-design step ``karni new`` stops at, with this project's names.

    Only that step: ``karni rules --procedure site-from-design`` prints every
    step, so the rest is printed once, there, when the agent gets to it.
    """
    found = agent_data.load(project).procedure(PROCEDURE)
    if found is None:  # an older karni in the project: point at the command instead
        return [f"  karni rules --procedure {PROCEDURE}"]
    label = design_label(design, project)
    steps = list(enumerate(found["steps"], start=1))
    for number, step in steps:
        if number == 1 or number in DONE_STEPS:
            continue
        text = str(step).replace("<design folder>", label).replace("<site app>", site_app)
        lines = [f"  {number}. {text}"]
        if number < len(steps):
            lines.append(
                f"Steps {number + 1} to {len(steps)}: `karni rules --procedure {PROCEDURE}` "
                f"(design folder {label}, site app {site_app})."
            )
        return lines
    return []


def _admin_account(kind: str) -> str:
    """The first-account step: why a site needs it, unless ``karni --quiet``."""
    return SITE_ADMIN_ACCOUNT if kind == "site" and not output.is_quiet() else ADMIN_ACCOUNT


def choose_recipe(
    recipe: str | None, *, kind: str | None, design: Path | None, staff_app: bool | None
) -> tuple[Recipe | None, str | None]:
    """The recipe ``--recipe`` names and the kind it gives, checked before anything is written.

    ``(None, None)`` without ``--recipe``, and ``(None, kind)`` for the blank
    start, which goes with any kind and option.

    :raises CliError: ``C420`` (with the closest names) or ``C421`` for a
        recipe that is not there or cannot be used, ``C440`` for an option a
        recipe cannot go with.
    """
    if recipe is None:
        return None, None
    from karni_cli import recipes
    from karni_cli.spec.source import load

    if recipe == recipes.BLANK:
        return None, kind
    found = recipes.load().require(recipe) if design is None else None
    data = load(found.spec()).data if found is not None else {}
    app = data.get("app") if isinstance(data, dict) else None
    given = str(app.get("kind") or "") if isinstance(app, dict) else ""
    # A site recipe (app.kind site, its pages Django templates) needs no React app.
    site_recipe = given == "site" and found is not None and not found.routes
    clash = (
        "--design builds a public site from a designer's pages"
        if design is not None
        else "--kind site has no React app for the recipe's pages"
        if kind == "site" and not site_recipe
        else f"--kind {kind} makes a game on karni-game, without a karni.yaml"
        if kind is not None and kinds.has_game(kind)
        else "--no-staff-app leaves out the React app the recipe's pages live in"
        if staff_app is False and not site_recipe
        else None
    )
    if clash is not None:
        raise CliError(
            f"--recipe {recipe} makes an app from the recipe's karni.yaml, and {clash}. Leave "
            "that option out (--kind app or site+app go with a recipe).",
            code="C440",
        )
    if found is None:  # pragma: no cover - require returns None only for the blank start
        return None, kind
    return found, kind or (given or kinds.DEFAULT)


def more_recipes(names: list[str]) -> list[Recipe]:
    """The recipes after the first ``--recipe``, checked before anything is written.

    :raises CliError: ``C420``/``C421`` for one that is not there, ``C440`` for the
        blank start among several or a recipe named twice.
    """
    if len(names) < 2:
        return []
    from karni_cli import recipes

    if recipes.BLANK in names or len(set(names)) != len(names):
        raise CliError(
            f"--recipe {' --recipe '.join(names)}: several recipes go together, each once, and "
            "the blank start goes alone.",
            code="C440",
        )
    loaded = recipes.load()
    found = [loaded.require(name) for name in names[1:]]
    return [recipe for recipe in found if recipe is not None]


def write_recipe_spec(project: Path, name: str, kind: str, recipe: Recipe | None) -> Path:
    """karni.yaml from ``recipe`` (the blank start when ``None``) with this project's name and kind.

    A recipe is also named in ``.karni/build.json``, so the first ``karni
    build`` writes its own files (:mod:`karni_cli.recipes.apply`), and its
    fragment is kept in ``.karni/recipes/<name>/`` (:mod:`karni_cli.recipes.parts`).
    """
    from karni_cli import recipes
    from karni_cli.recipes import parts

    path = project / recipes.SPEC_FILE
    if recipe is None:
        path.write_text(recipes.blank_spec(name), encoding="utf-8")
        return path
    parts.start(project, path, recipe, name=name, kind=kind)
    record_scaffold(project, recipe)
    return path


def record_scaffold(project: Path, recipe: Recipe) -> None:
    """Record the sha256 of each file ``karni new`` wrote where ``recipe`` has its own, and
    of the layout and home the family's replace (:mod:`karni_cli.builder.family`).

    The first build then writes over such a file only while it is still
    exactly what ``karni new`` wrote (:func:`karni_cli.recipes.apply.scaffold_digests`).
    A file an earlier recipe of the same ``karni new`` recorded keeps its digest.
    """
    from karni_cli.builder import family, layout, record
    from karni_cli.recipes import apply

    rec = record.load(project)
    found = apply.scaffold_digests(project, recipe)
    for rel in (family.SCAFFOLD_LAYOUT, family.SCAFFOLD_HOME):
        path = project.joinpath(*rel.split("/"))
        if path.is_file():
            found.setdefault(rel, record.digest(path.read_text(encoding="utf-8")))
    rec.scaffold = {**found, **rec.scaffold}
    path = project / layout.RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rec.text(), encoding="utf-8")


def add_more_recipes(project: Path, more: list[Recipe]) -> list[str]:
    """Merge each recipe after the first into karni.yaml, as karni recipes add does (no build)."""
    from karni_cli import recipes
    from karni_cli.recipes import parts

    lines: list[str] = []
    loaded = recipes.load()
    for recipe in more:
        merged = parts.add(project, project / recipes.SPEC_FILE, recipe, loaded)
        record_scaffold(project, recipe)
        lines.append(f"Recipe {recipe.name} ({recipe.title}): merged into karni.yaml.")
        lines += [f"  {note}" for note in merged.notes]
    return lines


def build_blocker(project: Path) -> str | None:
    """Why ``karni build`` cannot run in the new project now (``None``: it can).

    It needs an interpreter with Django and karni for the project (its
    ``.venv``, the active virtualenv, or the one running karni-cli) and a
    database it can open (the probe of :mod:`karni_cli.database`).
    """
    from karni_cli import database
    from karni_cli import project as project_mod

    python = project_mod.venv_python(project)
    if python is None:
        return (
            "no interpreter here has Django and karni for the project (no .venv in it, no "
            "active virtualenv)"
        )
    if not database.enabled():
        return None
    finding = database.probe(project, python, "connect")
    if finding is None:
        return None
    if finding.problem == "driver":
        return f"the database driver for {finding.engine} does not load ({finding.error})"
    where = f" ({finding.address})" if finding.address else ""
    return f"the database{where} cannot be reached ({finding.error})"


def _recipe_line(recipe: Recipe | None, spec: Path, *, verbose: bool = False) -> str:
    if recipe is None:
        return f"Blank start: wrote {spec.name} with the version and the app's name, nothing else."
    from karni_cli.builder import layout

    wrote = (
        f"Recipe {recipe.name} ({recipe.title}): wrote {spec.name} (app.recipes: [{recipe.name}])"
    )
    if not verbose:
        return f"{wrote}."
    return (
        f"{wrote} and named the recipe in {layout.RECORD}. The first karni build writes its own files "
        f"over its stubs: {', '.join(recipe.files) or 'none'}."
    )


def _run_build(project: Path) -> None:
    """``karni build`` in the new project, as if run there. Raises ``typer.Exit(1)`` when it stops."""
    from karni_cli.commands.build import build as build_command

    typer.echo("")
    typer.echo("$ karni build")
    with contextlib.chdir(project):
        build_command(
            spec=None,
            dry_run=False,
            allow_destructive=False,
            force=False,
            adopt=None,
            verbose=False,
            as_json=False,
            docker=None,
            service="django",
        )


def _recipe_next(
    picked: Recipe | None, blocker: str | None, setup: list[str], *, verbose: bool = False
) -> None:
    typer.echo("Next steps:")
    for line in setup:
        typer.echo(line)
    if picked is None:
        typer.echo(
            "  # write in karni.yaml what the app needs, then karni plan --questions and karni build"
        )
    elif blocker is not None:
        typer.echo(
            "  karni build  # karni.yaml and the recipe's own files, the migrations, demo data, "
            "the tests and karni check"
        )
        typer.echo(f"karni build did not run here: {blocker}.")
        typer.echo("next: karni build")
    else:
        changed = "; ".join(picked.usually_changed) or "what the app needs"
        typer.echo(
            f"  # change karni.yaml ({changed}), then karni build. karni recipes show "
            f"{picked.name} says what each one is."
            if verbose
            else "  # change karni.yaml, then karni build"
        )


def new(
    name: str = typer.Argument(..., help="Project name (slug is derived from it)"),
    output_dir: Path = typer.Option(Path("."), "--output-dir", "-o"),
    domain: str = typer.Option("example.com", "--domain", help="Production domain for Caddy"),
    kind: str | None = typer.Option(
        None,
        "--kind",
        metavar="[site|app|site+app|game|app+game]",
        help=(
            "What the project is: site (a public website the client edits in the admin), app "
            "(an API and a React app for signed-in users), site+app, game (a game "
            "first, in game/<slug>/ and served at /play/<slug>/, on karni-game and "
            "@karni/game, with the admin and no staff app), or app+game (an app "
            "with a game on one of its pages). Asked when run in a terminal, else app (site "
            "with --design)."
        ),
        show_default=False,
    ),
    design: Path | None = typer.Option(
        None,
        "--design",
        help=(
            "A designer's folder of static pages (index.html, css/, img/), or a single-file "
            "design (pages switched by #hash, split into the project's design/ first): the "
            "site is built from it (karni design analyze, karni import design --editable), and "
            "the next steps are the rest of the site-from-design procedure. Implies a kind with "
            "a site."
        ),
    ),
    copy_design: bool = typer.Option(
        True,
        "--copy-design/--no-copy-design",
        help=(
            "With --design: copy the design into the project's design/ folder and record "
            "design, so the project keeps it (no .git, node_modules or file over 20 MB). "
            "--no-copy-design leaves it where it is and records its absolute path."
        ),
    ),
    staff_app: bool | None = typer.Option(
        None,
        "--staff-app/--no-staff-app",
        help=(
            "The React staff app in frontend/. An app always has it. A site has it unless "
            "--no-staff-app, and then staff work in the admin. A game has it only with "
            "--staff-app."
        ),
        show_default=False,
    ),
    site_app: str = typer.Option(
        SITE_APP, "--site-app", help="The label of the site app a kind with a site gets."
    ),
    here: bool = typer.Option(
        False,
        "--here",
        help="Write the project into the current folder, which must be empty (version "
        "control and editor files may be there), instead of a new folder under it.",
    ),
    git: bool = typer.Option(
        True,
        "--git/--no-git",
        help="Make the project a git repository with a first commit of what karni new wrote. "
        "Skipped inside an existing repository and when git is not installed.",
    ),
    genre: str | None = typer.Option(
        None,
        "--genre",
        help=(
            "With --kind game: start the game from a starter (karni starters "
            "list): runner, a one-tap endless runner with a daily run, a cosmetics shop and an "
            "ad continue, from karni-game. blank (the default) is the small game --kind game "
            "writes on its own."
        ),
        show_default=False,
    ),
    recipe: list[str] | None = typer.Option(
        None,
        "--recipe",
        help=(
            "Start the app from a recipe (karni recipes list, or blank): its "
            "karni.yaml with this name, then karni build, which also writes the recipe's own "
            "domain code, seeds and tests and runs the tests and karni check. Repeat it for "
            "several recipes in one project (--recipe booking --recipe crm): each one after "
            "the first is merged as karni recipes add does. Without the project's interpreter "
            "or database it stops after karni.yaml: run karni build next."
        ),
        show_default=False,
    ),
    venv: bool | None = typer.Option(
        None,
        "--venv/--no-venv",
        help=(
            "Make the project's .venv and install the project, its dev group and karni-cli "
            "into it (uv when it is on PATH, else venv and pip), so karni and .venv/bin/karni "
            "work in it. On unless --no-venv or KARNI_NEW_VENV=0."
        ),
        show_default=False,
    ),
    python: str | None = typer.Option(
        None,
        "--python",
        help=(
            "The interpreter of the .venv and the Dockerfile's PYTHON_VERSION: a path, or a "
            "version such as 3.14 (python3.14 on PATH, or uv finds it). Default: the Python "
            "running karni."
        ),
        show_default=False,
    ),
    database: str | None = typer.Option(
        None,
        "--database",
        metavar="[auto|sqlite|postgres]",
        help=(
            "The database of runs on this machine. auto (the default): sqlite "
            "when no PostgreSQL answers on 127.0.0.1:5432. sqlite: .env with a SQLite file and "
            "KARNI_SINGLE_PROCESS (no Redis, no Celery). postgres: no .env, as the docker "
            "compose stack expects. KARNI_NEW_DATABASE sets the default."
        ),
        show_default=False,
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Print every detail of what was made."
    ),
) -> None:
    """Create a project: a public website, an app, both, or a game.

    Every kind has the API, the admin, PostgreSQL, Redis, Celery, the
    security defaults and the production stack. A site (--kind site) also has
    a site app at / on the karni-site module, where the client edits every
    text, image, menu and page title in the admin, registration off and the
    roles staff and editor. An app (--kind app) has the React app in
    frontend/. A site+app has both.

    A game (--kind game) is the game first: the game in
    game/<slug>/ on @karni/game, served at /play/<slug>/, its server on
    karni-game, and no staff app unless --staff-app. An app+game (--kind
    app+game) is an app with the game on one of its pages.

    With --design, the site is built from a designer's pages, and the next
    steps say what is left: the models, the real content and the loops
    (karni rules --procedure site-from-design). The design is copied into
    the project's design/ folder first, and the project records design, so a
    re-import runs from the copy (--no-copy-design keeps it where it is).

    With --recipe, the app starts from a recipe's karni.yaml,
    and karni build makes it: the models and the API, the recipe's own
    domain code, seeds and tests, the migrations, demo data, the tests and
    karni check.

    Example: karni new "Crumb Bakery" --kind site --design ../design

    Example: karni new "Corner Shop" --recipe shop

    Example: karni new "Block Hopper" --kind game

    Example: karni new "Sky Dash" --kind game --genre runner

    Example: karni new "Studio" --recipe booking --recipe crm

    Example: mkdir crumb && cd crumb && karni new "Crumb Bakery" --kind site --here

    Example: karni new "Crumb Bakery" --kind site --python 3.14
    """
    from cookiecutter.main import cookiecutter  # lazy: heavy import

    slug = validate_name(name)
    if here:
        if output_dir != Path("."):
            raise CliError(
                "--here and --output-dir exclude each other: --here writes into the current "
                "folder. cd into the folder instead.",
                code="C106",
            )
        output_dir = Path.cwd()
        check_here(output_dir)
    elif (output_dir / slug).exists():
        raise CliError(
            f"{output_dir / slug} already exists, and karni new does not write into an existing "
            "folder. Pick another name or --output-dir, or remove the folder if it is a "
            "leftover. To change an existing project use karni make, karni add or karni build.",
            code="C850",
        )
    require_snake(site_app, "Site app name")
    local_db = localdb.use_sqlite(database)
    verbose = verbose and not output.is_quiet()
    make_venv = venv_mod.enabled() if venv is None else venv
    uv = shutil.which("uv")
    interpreter = venv_mod.interpreter(python, uv=uv)
    chosen_recipes = list(recipe or [])
    picked, recipe_kind = choose_recipe(
        chosen_recipes[0] if chosen_recipes else None,
        kind=kind,
        design=design,
        staff_app=staff_app,
    )
    more = more_recipes(chosen_recipes)
    if genre is not None and kind is None:
        kind = "game"  # a starter is a game first
    starter = choose_genre(genre, kind=kind, recipe=bool(chosen_recipes), design=design is not None)
    source = _design_folder(design) if design is not None else None
    ask = interactive()
    chosen = choose_kind(recipe_kind or kind, source, ask=ask)
    with_staff_app = choose_staff_app(chosen, staff_app, ask=ask)
    site = kinds.has_site(chosen)
    print_mark()
    template = resolve_template()
    project = output_dir if here else output_dir / slug
    if source is not None and copy_design and source.is_dir():
        _check_copy(source, project)
    ui_source = scaffold.resolve_ui_source_for(project) if with_staff_app else None
    if ui_source is not None:
        prepare_ui_source(ui_source)
    cookiecutter(
        str(template),
        no_input=True,
        extra_context={
            "project_name": name,
            "domain": domain,
            "karni_ui": (ui_spec := scaffold.ui_spec(ui_source, project)),
            "karni_ui_mount": scaffold.ui_mount_target(ui_spec),
            "karni_baseline": _baseline_release(),
            "karni_range": _karni_range(),
            "kind": chosen,
            "staff_app": "yes" if with_staff_app else "no",
            "python_version": venv_mod.python_version(interpreter) or venv_mod.DEFAULT_PYTHON,
        },
        output_dir=str(output_dir),
    )
    if here:
        move_up(output_dir / slug, project)
    scaffold.remove_bytecode(project)  # pip compiles the installed template: do not copy that
    if not with_staff_app:
        shutil.rmtree(project / "frontend")
    if source is not None:
        if source.is_file():
            # A single file is split into design/: the split writes the folder, so
            # there is nothing to copy (and --no-copy-design does not apply).
            source = _split_design(project, source)
        elif copy_design:
            source = _copy_design(source, project)
        _site_from_design(project, source, site_app)
    elif site:
        _make_site(project, site_app)
    game_lines = _make_game(project, name, slug, chosen, starter) if kinds.has_game(chosen) else []
    if with_staff_app:
        _brand(project)
    # The production stack: the same files `karni make deploy compose` writes.
    deploy.write_new_project(project, domain=domain, staff_app=with_staff_app)
    write_agent_adapters(project)
    lock_note, outcome = _lock_and_venv(
        project, staff_app=with_staff_app, python=interpreter if make_venv else None, uv=uv
    )
    typer.echo("")
    typer.echo(
        f"Created {project}: kind {chosen} (recorded under [tool.karni] in pyproject.toml), "
        f"the agent instructions in AGENTS.md, and the production stack in "
        f"{deploy.COMPOSE_FILE} (docs/deploy.md)."
        if verbose
        else f"Created {project}: kind {chosen}, the agent instructions in AGENTS.md, {deploy.COMPOSE_FILE}."
    )
    local_line = localdb.write_env(project) if local_db else None
    if local_line:
        typer.echo(local_line)
    if git:
        typer.echo(init_repository(project))
    venv_ready = False
    if outcome is not None:
        venv_ready = outcome.ok
        typer.echo(outcome.message)
    for line in game_lines:
        typer.echo(line)
    if not with_staff_app:
        output.detail("No staff app (frontend/): staff work in the admin.")
    elif ui_source is not None:
        typer.echo(f"@karni/ui: {ui_spec} (local checkout)")
        if not ui_spec.startswith("file:.."):
            typer.echo(
                "That path exists on this machine only: frontend/package.json needs the npm "
                f"range ({scaffold.UI_REGISTRY_SPEC}) before the project is shared."
            )
    else:
        if verbose:
            typer.echo(
                f"@karni/ui: {scaffold.UI_REGISTRY_SPEC} from npm "
                "(KARNI_UI_SRC=/path/to/Karni/packages/karni-ui uses a checkout instead)"
            )
    if lock_note and (verbose or "not completed" in lock_note):
        typer.echo(lock_note)
    built = False
    if recipe:
        spec_file = write_recipe_spec(project, name, chosen, picked)
        typer.echo(_recipe_line(picked, spec_file, verbose=verbose))
        for line in add_more_recipes(project, more):
            typer.echo(line)
        blocker = build_blocker(project) if picked is not None else None
        if picked is not None and blocker is None:
            try:
                _run_build(project)
                built = True
            except typer.Exit:
                typer.echo(f"The project is in {project}: run karni build there again.")
                raise
        _recipe_next(
            picked,
            blocker,
            _setup_lines(
                slug,
                project,
                with_staff_app,
                site,
                here=here,
                venv_ready=venv_ready,
                local=bool(local_line),
                built=built,
                verbose=verbose,
            ),
            verbose=verbose,
        )
        return
    typer.echo("Next steps:")
    setup = _setup_lines(
        slug,
        project,
        with_staff_app,
        site,
        here=here,
        game_first=chosen == "game",
        venv_ready=venv_ready,
        local=bool(local_line),
        migrates=source is not None or site or kinds.has_game(chosen),  # said below
        verbose=verbose,
    )
    for line in setup:
        typer.echo(line)
    if source is not None:
        typer.echo("  karni migrate && karni test  # the page test covers every page")
        typer.echo(_admin_account(chosen))
        typer.echo(
            f"Then the {PROCEDURE} procedure. karni new ran steps 2 and 3, the analysis and the "
            "import, so it goes on at step 4:"
        )
        for line in _procedure_lines(project, source, site_app):
            typer.echo(line)
        return
    if site:
        typer.echo("  karni migrate")
        typer.echo(_admin_account(chosen))
        typer.echo(
            f"  # pages: karni import design <design folder> --app {site_app} --editable for a "
            f"designer's pages (karni rules --procedure {PROCEDURE}), or karni make view <name> "
            f"--app {site_app}"
        )
    if kinds.has_game(chosen):
        typer.echo("  karni migrate && karni load content/game.yaml  # the game on the server")
    if chosen == "game":
        played = game_slug(slug)
        typer.echo(
            f"  # the game: game/{played}/ on @karni/game, at http://localhost:5174/play/{played}/ "
            f"(docker compose's game service, or npm run dev in game/{played}/), the admin at "
            "http://localhost:8000/admin/"
        )
    elif chosen == "app+game":
        typer.echo(
            "  # the game's code: frontend/src/game/, on @karni/game, on the page /game of the "
            "app (http://localhost:5173/game)"
        )
    typer.echo("  karni check")
    lines = _new_game_lines(game_slug(slug), starter) if chosen == "game" else _new_app_lines()
    for line in lines:
        typer.echo(line)
