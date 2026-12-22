"""Entry point for the ``karni`` command."""

from __future__ import annotations

import typer

from karni_cli import __version__
from karni_cli.commands.add import add
from karni_cli.commands.backup import backup, restore
from karni_cli.commands.beat import beat
from karni_cli.commands.build import build
from karni_cli.commands.check import check
from karni_cli.commands.config import config_app
from karni_cli.commands.context import context
from karni_cli.commands.createsuperuser import createsuperuser
from karni_cli.commands.deploy import deploy_app
from karni_cli.commands.design import design_app
from karni_cli.commands.doctor import doctor
from karni_cli.commands.explain import explain
from karni_cli.commands.import_design import import_app
from karni_cli.commands.load import load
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

app = typer.Typer(
    name="karni",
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


def run() -> None:
    """Console-script entry that renders CliError without a traceback."""
    try:
        app(standalone_mode=True)
    except CliError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise SystemExit(1) from None


if __name__ == "__main__":
    run()
