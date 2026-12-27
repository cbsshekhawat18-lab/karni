"""Entry point for the ``karni`` command."""

from __future__ import annotations

import sys
from typing import Any

import typer
from typer.core import TyperGroup

from karni_cli import __version__, helptext, output
from karni_cli.commands.add import add
from karni_cli.commands.backup import backup, restore
from karni_cli.commands.beat import beat
from karni_cli.commands.build import build
from karni_cli.commands.check import check
from karni_cli.commands.config import config_app
from karni_cli.commands.content import content_app
from karni_cli.commands.context import context
from karni_cli.commands.createsuperuser import createsuperuser
from karni_cli.commands.deploy import deploy_app
from karni_cli.commands.design import design_app
from karni_cli.commands.doctor import doctor
from karni_cli.commands.explain import explain
from karni_cli.commands.import_design import import_app
from karni_cli.commands.launch import launch
from karni_cli.commands.load import load
from karni_cli.commands.mail import mail_app
from karni_cli.commands.make import make_app, register_aliases
from karni_cli.commands.manage_passthrough import manage
from karni_cli.commands.mcp import mcp
from karni_cli.commands.migrate import migrate
from karni_cli.commands.modules import modules_app
from karni_cli.commands.new import new
from karni_cli.commands.plan import plan
from karni_cli.commands.publish import publish
from karni_cli.commands.queries import queries
from karni_cli.commands.recipes import recipes_app
from karni_cli.commands.remove import remove
from karni_cli.commands.replay import replay
from karni_cli.commands.routes import routes
from karni_cli.commands.rules import rules_app
from karni_cli.commands.run_tests import test
from karni_cli.commands.schedule import schedule_app
from karni_cli.commands.schema import schema
from karni_cli.commands.seed import seed
from karni_cli.commands.seo import seo_app
from karni_cli.commands.serve import serve
from karni_cli.commands.shell import shell
from karni_cli.commands.spec import spec_app
from karni_cli.commands.starters import starters_app
from karni_cli.commands.suggest import suggest
from karni_cli.commands.sync_roles import sync_roles
from karni_cli.commands.trace import trace
from karni_cli.commands.types import types
from karni_cli.commands.ui import ui_app
from karni_cli.commands.upgrade import upgrade
from karni_cli.commands.why import why, why_empty
from karni_cli.commands.worker import worker
from karni_cli.project import PASSTHROUGH, CliError

ROOT_HELP = (
    'The Karni framework CLI. Start a project with `karni new "Name"`: --kind site (a public '
    "website), app, site+app, game (a game first) or app+game, and --design <folder> to build "
    "the site from a designer's pages. Inside a project, AGENTS.md, `karni context` and `karni "
    "rules` say what to do next."
)

#: What `karni --help` says first when a program reads it (:mod:`karni_cli.helptext`).
ROOT_SHORT_HELP = """\
Karni builds Django + React apps from a karni.yaml spec on tested framework parts.
Shortest path to an app:
1. karni recipes list --match "<the request>"
2. karni new "<Name>" --recipe <recipe> --here
3. karni build (again after each change to karni.yaml)
4. karni test
Questions about Karni's API: karni explain <topic>, never Karni's installed source."""

#: One short line per command in that `karni --help`. A command missing here
#: shows the first sentence of its own help.
ROOT_SHORT_COMMANDS: dict[str, str] = {
    "new": "create a project (--recipe, --kind)",
    "add": "install a module",
    "remove": "take a module out",
    "types": "TS types and hooks from the OpenAPI",
    "context": "the project inventory",
    "check": "architecture and system checks",
    "suggest": "what Karni could do that the project does by hand",
    "upgrade": "upgrade across Karni versions",
    "plan": "what karni build would change",
    "build": "make the project match karni.yaml",
    "mcp": "the tools as an MCP server",
    "doctor": "the environment",
    "explain": "an error code, a traceback, a topic, a UI component",
    "trace": "follow a captured request",
    "replay": "re-run a captured request",
    "serve": "the dev stack",
    "migrate": "apply migrations",
    "test": "run the tests",
    "shell": "a Django shell",
    "routes": "every URL with its view and access",
    "schema": "every column, constraint and index",
    "queries": "the queries of one endpoint",
    "worker": "a Celery worker",
    "beat": "Celery beat",
    "launch": "check a public site before launch",
    "seed": "demo data",
    "load": "real content from JSON or YAML",
    "publish": "publish the web server's files",
    "backup": "back up the database and uploads",
    "restore": "restore a backup",
    "sync-roles": "create the KARNI_ROLES roles",
    "createsuperuser": "an admin user",
    "manage": "any management command",
    "why": "why access is refused",
    "why-empty": "why a list is empty",
    "modules": "the module catalog",
    "ui": "fit the components to a design system",
    "rules": "Karni's conventions and procedures",
    "spec": "check or export karni.yaml",
    "recipes": "ready-made apps for a one-line request",
    "starters": "ready-made games",
    "config": "Karni settings",
    "schedule": "Celery beat schedules",
    "seo": "search-engine titles of a site",
    "mail": "check the email",
    "make": "generate code (karni make --list)",
    "deploy": "run the project on a server",
    "import": "import a designer's files",
    "design": "read a designer's pages",
    "content": "site text out to a document and back",
}


class _RootGroup(TyperGroup):
    """``karni``: applies the global ``--quiet`` and ``--json`` around the command (:mod:`karni_cli.output`)."""

    def main(self, args: Any = None, *rest: Any, **kwargs: Any) -> Any:
        """Short help when a program reads it, the full help at a terminal (:mod:`karni_cli.helptext`)."""
        argv = list(sys.argv[1:] if args is None else args)
        if helptext.wants_short(argv):
            self.compact_help = ROOT_SHORT_HELP
            self.compact_commands = ROOT_SHORT_COMMANDS
            helptext.use_short_help(self)
        return super().main(helptext.without_help_all(argv), *rest, **kwargs)

    # ctx: Typer >= 0.20 vendors its own click (typer._click), older ones use click
    def invoke(self, ctx: Any) -> Any:
        quiet = bool(ctx.params.get("quiet"))
        as_json = bool(ctx.params.get("as_json"))
        if not (quiet or as_json):
            return super().invoke(ctx)
        protected = getattr(ctx, "_protected_args", None)  # click < 8.2: protected_args
        if protected is None:
            protected = ctx.protected_args
        path = output.command_path(self, [*protected, *ctx.args])
        ctx.default_map = output.flag_defaults(self, quiet=quiet, as_json=as_json)
        with output.using(quiet=quiet, as_json=as_json):
            if not as_json:
                return super().invoke(ctx)
            name = " ".join(path)
            output.run_as_json(
                name,
                lambda: _invoke_json(self, ctx, name),
                native=bool(path) and output.own_flag(self, path, "--json"),
                error_type=CliError,
                exit_types=_EXITS,
            )
        return None


def _invoke_json(group: _RootGroup, ctx: Any, name: str) -> Any:
    top = name.split(" ", 1)[0]
    if top in output.LIVE_COMMANDS:
        raise CliError(
            f"--json holds a command's output for one JSON object, and `karni {top}` runs "
            "until it is stopped or asks questions. Run it without --json.",
            code="C014",
        )
    return TyperGroup.invoke(group, ctx)


def _click_exit(exc: Any) -> int:
    message = exc.format_message() if hasattr(exc, "format_message") else str(exc)
    typer.echo(f"error: {message}", err=True)
    return int(getattr(exc, "exit_code", 1))


def _system_exit(exc: SystemExit) -> int:
    if isinstance(exc.code, str):
        typer.echo(exc.code, err=True)
        return 1
    return int(exc.code or 0)


def _usage_errors() -> type[Exception]:
    """click's error class: typer's own since it vendors click (0.20), else click's."""
    try:
        from typer.exceptions import TyperException
    except ImportError:  # typer < 0.20
        import click

        return click.ClickException
    return TyperException


#: The exits ``karni --json`` turns into the envelope's exit_code.
_EXITS: dict[type[BaseException], Any] = {
    typer.Exit: lambda exc: int(exc.exit_code),
    typer.Abort: lambda exc: 1,
    _usage_errors(): _click_exit,
    SystemExit: _system_exit,
}

app = typer.Typer(
    name="karni",
    cls=_RootGroup,
    help=ROOT_HELP,
    no_args_is_help=True,
    add_completion=False,
)


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"karni-cli {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_show_version,
        is_eager=True,
        help="Print the karni-cli version and exit (the project's karni: karni doctor).",
    ),
    quiet: bool = typer.Option(
        False,
        "--quiet",
        "-q",
        help="One line per step, with every warning and error and its code. Before the "
        "command: karni --quiet import design ../design.",
    ),
    as_json: bool = typer.Option(
        False,
        "--json",
        help="One JSON object for the command: {command, ok, exit_code, codes, data or "
        "lines}. Before the command: karni --json check.",
    ),
) -> None:
    """The Karni framework CLI."""


# `karni new --help` is its docstring: the kinds, --design, examples.
app.command()(new)
app.command(help="Install an optional module and wire it into settings")(add)
app.command(help="Take a module out again: what karni add wired, never its data")(remove)
app.add_typer(modules_app, name="modules")
app.command(help="Generate TS types and typed hooks from the backend OpenAPI")(types)
app.add_typer(ui_app, name="ui")
app.command()(context)
app.command()(check)
app.command(help="What Karni could do that the project does by hand, with the fix of each")(suggest)
app.command(help="Upgrade across Karni versions: codemods, diff, manual-change report")(upgrade)
app.add_typer(rules_app, name="rules")
app.add_typer(spec_app, name="spec")
app.command(help="Compare karni.yaml with the project: what karni build would change")(plan)
app.command(help="Make the project match karni.yaml, without touching hand-written code")(build)
app.add_typer(recipes_app, name="recipes")
app.add_typer(starters_app, name="starters")
app.command(
    help="Serve context, rules, check, the debugging tools and the app-builder flow (recipes, "
    "questions, answer, plan, build) as MCP tools (needs karni-cli\\[mcp])"
)(mcp)
app.command(help="Report the environment: project, interpreter, Node, adapters, history")(doctor)
app.command(
    help="Explain an error code (E104, C101, PAY004, K106), or a pasted traceback or log "
    "line (karni explain -): class, cause, where, fix"
)(explain)
# Debugging (development capture under .karni/): follow and re-run requests.
app.command(help="Follow a captured request: its tasks, retries, email, webhooks, audit")(trace)
app.command(help="Re-run a captured request against the current code, as any user")(replay)
app.add_typer(config_app, name="config")

# Runners: each wraps one project command (named in its --help), run through
# the project interpreter (.venv, else the running compose service).
app.command()(serve)
app.command(context_settings=PASSTHROUGH)(migrate)
app.command(context_settings=PASSTHROUGH)(test)
app.command(context_settings=PASSTHROUGH)(shell)
app.command()(routes)
app.command()(schema)
app.command()(queries)
app.command(context_settings=PASSTHROUGH)(worker)
app.command(context_settings=PASSTHROUGH)(beat)
app.add_typer(schedule_app, name="schedule")
app.add_typer(seo_app, name="seo")
app.add_typer(mail_app, name="mail")
app.command(help="Check a public site before launch, then let search engines in")(launch)
app.command(context_settings=PASSTHROUGH)(seed)
app.command(context_settings=PASSTHROUGH)(load)
app.command(context_settings=PASSTHROUGH)(publish)
app.command(context_settings=PASSTHROUGH)(backup)
app.command(context_settings=PASSTHROUGH)(restore)
app.command("sync-roles", context_settings=PASSTHROUGH)(sync_roles)
app.command(context_settings=PASSTHROUGH)(createsuperuser)
app.command(context_settings=PASSTHROUGH)(manage)

# Debugging: `karni why` / `karni why-empty` (access decisions, manage.py karni_why).
app.command(help="Explain an access decision: why a row, field or action is refused or missing")(
    why
)
app.command("why-empty", help="Explain an empty list: which step removes the rows, and the fix")(
    why_empty
)

# Generators: `karni make <type>` (+ hidden `karni make:<type>` aliases).
app.add_typer(make_app, name="make")
register_aliases(app)
# Servers: `karni deploy vps HOST`, `karni deploy move FROM TO` (deploy/ over ssh).
app.add_typer(deploy_app, name="deploy")
# Imports: `karni import design <dir>`.
app.add_typer(import_app, name="import")
# A design's content: `karni design analyze <dir>`, `karni design extract <dir> --map <file>`.
app.add_typer(design_app, name="design")
# A site's copy reviewed in a document: `karni content export --docx`, `karni content import FILE`.
app.add_typer(content_app, name="content")


def run() -> None:
    """Console-script entry that renders CliError without a traceback."""
    try:
        app(standalone_mode=True)
    except CliError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise SystemExit(1) from None


if __name__ == "__main__":
    run()
