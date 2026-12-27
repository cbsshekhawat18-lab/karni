"""``karni launch``: the site launch checklist, the environment file it writes and its undo.

The network is a fake (:class:`FakeNetwork`) and so is manage.py: no test resolves a
name, opens a connection or starts the project.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from karni_cli import launch
from karni_cli import project as project_mod
from karni_cli.commands import launch as command
from karni_cli.main import app
from karni_cli.project import CliError

DOMAIN = "riverside.test"
NOW = datetime(2030, 1, 1, tzinfo=UTC)

ENV = """# Production environment
DJANGO_ENV=prod
ALLOWED_HOSTS=riverside.test,www.riverside.test
CSRF_TRUSTED_ORIGINS=https://riverside.test
# KARNI_SITE_ALLOW_INDEXING=False
KARNI_SITE_ALLOW_INDEXING=False
SECURE_HSTS_SECONDS=3600
APPOINTMENT_RECIPIENTS=desk@riverside.test
"""


class FakeNetwork:
    """A domain with DNS, certificates and a site that answers, unless told otherwise."""

    def __init__(self) -> None:
        self.names: dict[str, list[str]] = {DOMAIN: ["192.0.2.10"], f"www.{DOMAIN}": ["192.0.2.10"]}
        self.certs = {
            name: launch.Certificate((DOMAIN, f"www.{DOMAIN}"), NOW + timedelta(days=80))
            for name in self.names
        }
        self.pages = {f"https://{DOMAIN}/robots.txt": 200, f"https://{DOMAIN}/sitemap.xml": 200}
        self.asked: list[str] = []

    def resolve(self, host: str) -> list[str]:
        self.asked.append(f"dns {host}")
        return self.names.get(host, [])

    def certificate(self, host: str) -> launch.Certificate:
        self.asked.append(f"tls {host}")
        return self.certs.get(host, launch.Certificate(error="no TLS answer on port 443."))

    def fetch(self, url: str) -> launch.Fetched:
        self.asked.append(f"get {url}")
        status = self.pages.get(url, 404)
        return launch.Fetched(status, "", "" if status == 200 else f"it answered {status}.")


class FakeManage:
    """manage.py: the deploy check's exit status and the site's findings."""

    def __init__(self) -> None:
        self.deploy_status = 0
        self.findings: list[dict[str, str]] = []
        self.calls: list[tuple[list[str], dict[str, str]]] = []

    def __call__(
        self, args: list[str], values: Mapping[str, str]
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append((args, dict(values)))
        if args[0] == "karni_check":
            out = "?: (karni.W501) one\n?: (karni.W501) two\n" if self.deploy_status else ""
            return subprocess.CompletedProcess(args, self.deploy_status, out, "")
        body = json.dumps({"domain": DOMAIN, "findings": self.findings})
        return subprocess.CompletedProcess(args, 0, body + "\n", "")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "manage.py").write_text("", encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "settings.py").write_text("DEBUG = False\n", encoding="utf-8")
    (tmp_path / ".env.prod").write_text(ENV, encoding="utf-8")
    return tmp_path


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> FakeNetwork:
    fake = FakeNetwork()
    monkeypatch.setattr(launch, "datetime", _Frozen)
    return fake


class _Frozen(datetime):
    @classmethod
    def now(cls, tz: object = None) -> datetime:  # type: ignore[override]
        return NOW


def go(project: Path, network: FakeNetwork, manage: FakeManage, **kw: object) -> launch.Outcome:
    return launch.run(
        project,
        DOMAIN,
        env_file=project / ".env.prod",
        network=network,
        manage=manage,
        **kw,  # type: ignore[arg-type]
    )


def test_the_checklist_page_lists_every_check() -> None:
    page = Path(__file__).parents[3] / "docs" / "site-launch.md"
    listed = re.findall(r"^\| `(check_\w+)` \|", page.read_text(encoding="utf-8"), re.MULTILINE)
    assert listed == [check.__name__ for check in launch.CHECKS]


def test_a_ready_site_is_launched_and_the_file_keeps_its_other_lines(
    project: Path, network: FakeNetwork
) -> None:
    manage = FakeManage()
    outcome = go(project, network, manage)
    assert outcome.missing == []
    assert outcome.written == {
        "KARNI_SITE_ALLOW_INDEXING": "True",
        "SECURE_HSTS_SECONDS": "31536000",
        "KARNI_SITE_URL": "https://riverside.test",
    }
    assert outcome.previous == {
        "KARNI_SITE_ALLOW_INDEXING": "False",
        "SECURE_HSTS_SECONDS": "3600",
        "KARNI_SITE_URL": None,
    }
    assert (project / ".env.prod").read_text(encoding="utf-8") == ENV.replace(
        "KARNI_SITE_ALLOW_INDEXING=False\nSECURE_HSTS_SECONDS=3600",
        "KARNI_SITE_ALLOW_INDEXING=True\nSECURE_HSTS_SECONDS=31536000",
    ) + "KARNI_SITE_URL=https://riverside.test\n"
    # The checks ran with the values the launch writes.
    assert [args[0] for args, _ in manage.calls] == ["karni_check", "karni_site_launch"]
    assert manage.calls[0][1]["KARNI_SITE_ALLOW_INDEXING"] == "True"
    assert manage.calls[1][0] == ["karni_site_launch", "--domain", DOMAIN, "--json"]
    assert f"tls www.{DOMAIN}" in network.asked


def test_undo_puts_the_file_back_as_it_was(project: Path, network: FakeNetwork) -> None:
    go(project, network, FakeManage())
    restored, kept = launch.undo(project, project / ".env.prod")
    assert restored == {
        "KARNI_SITE_ALLOW_INDEXING": "False",
        "SECURE_HSTS_SECONDS": "3600",
        "KARNI_SITE_URL": None,
    }
    assert kept == []
    assert (project / ".env.prod").read_text(encoding="utf-8") == ENV
    with pytest.raises(LookupError):
        launch.undo(project, project / ".env.prod")


def test_undo_leaves_a_value_changed_since(project: Path, network: FakeNetwork) -> None:
    go(project, network, FakeManage())
    launch.set_values(project / ".env.prod", {"KARNI_SITE_URL": "https://www.riverside.test"})
    restored, kept = launch.undo(project, project / ".env.prod")
    assert kept == ["KARNI_SITE_URL"] and "KARNI_SITE_URL" not in restored
    assert "KARNI_SITE_URL=https://www.riverside.test" in (project / ".env.prod").read_text()


def test_a_dry_run_lists_what_is_missing_and_changes_nothing(
    project: Path, network: FakeNetwork
) -> None:
    del network.names[f"www.{DOMAIN}"]
    network.certs[DOMAIN] = launch.Certificate((DOMAIN,), NOW + timedelta(days=5))
    network.pages[f"https://{DOMAIN}/sitemap.xml"] = 500
    (project / "Caddyfile").write_text(
        'riverside.test {\n\theader X-Robots-Tag "noindex, nofollow"\n}\n', encoding="utf-8"
    )
    (project / "config" / "settings.py").write_text(
        "DEBUG = False\nSECURE_HSTS_SECONDS = 3600\n", encoding="utf-8"
    )
    manage = FakeManage()
    manage.deploy_status = 1
    manage.findings = [
        {"code": "SITE055", "check": "form email", "message": "EMAIL_URL is not set."},
        {"code": "SITE057", "check": "placeholder text", "message": "/give/ shows ..."},
    ]
    outcome = go(project, network, manage, dry_run=True)
    assert [m.code for m in outcome.missing] == [
        "C892",  # www does not resolve
        "C893",  # the certificate ends in 5 days
        "C894",  # sitemap.xml answers 500
        "C895",  # settings.py sets SECURE_HSTS_SECONDS
        "C895",  # the Caddyfile adds X-Robots-Tag
        "C897",  # karni check --deploy fails
        "SITE055",
        "SITE057",
    ]
    lines = [m.line() for m in outcome.missing]
    assert lines[0].startswith("C892 (DNS): www.riverside.test does not resolve.")
    assert "ends on 2030-01-06" in lines[1]
    assert "config/settings.py:2 sets SECURE_HSTS_SECONDS" in lines[3]
    assert "Caddyfile:2 adds X-Robots-Tag noindex" in lines[4]
    assert "fails with the values the launch writes (karni.W501). Run it" in lines[5]
    assert (project / ".env.prod").read_text(encoding="utf-8") == ENV
    assert not launch.state_path(project, project / ".env.prod").exists()


def test_a_missing_thing_changes_nothing_either(project: Path, network: FakeNetwork) -> None:
    manage = FakeManage()
    manage.findings = [{"code": "SITE058", "check": "site details", "message": "x"}]
    outcome = go(project, network, manage)
    assert [m.code for m in outcome.missing] == ["SITE058"]
    assert (project / ".env.prod").read_text(encoding="utf-8") == ENV


def test_the_environment_file_must_be_production_s(project: Path, network: FakeNetwork) -> None:
    (project / ".env.prod").write_text(ENV.replace("DJANGO_ENV=prod", "DJANGO_ENV=dev"))
    (first,) = [m for m in go(project, network, FakeManage()).missing if m.code == "C891"]
    assert "does not set DJANGO_ENV=prod" in first.message
    (project / ".env.prod").unlink()
    network.asked.clear()
    outcome = go(project, network, FakeManage())
    assert [m.code for m in outcome.missing] == ["C891"]
    assert network.asked == [], "nothing else is checked without the file"


def test_the_hosts_settings_must_name_the_domain(project: Path, network: FakeNetwork) -> None:
    text = ENV.replace(
        "ALLOWED_HOSTS=riverside.test,www.riverside.test", "ALLOWED_HOSTS=.other.test"
    )
    (project / ".env.prod").write_text(text.replace("https://riverside.test", "https://other.test"))
    missing = [m.message for m in go(project, network, FakeManage()).missing]
    assert missing == [
        "ALLOWED_HOSTS in .env.prod does not name riverside.test.",
        (
            "CSRF_TRUSTED_ORIGINS in .env.prod does not name https://riverside.test: the site's "
            "forms would fail."
        ),
    ]


def test_a_certificate_for_other_names_or_one_that_fails_is_missing(
    project: Path, network: FakeNetwork
) -> None:
    network.certs[DOMAIN] = launch.Certificate(("*.riverside.test",), NOW + timedelta(days=80))
    network.certs[f"www.{DOMAIN}"] = launch.Certificate(error="it does not verify (expired).")
    missing = [m.message for m in go(project, network, FakeManage()).missing]
    assert missing == [
        "The certificate riverside.test shows does not cover it (it names *.riverside.test).",
        "The certificate for www.riverside.test: it does not verify (expired).",
    ]


def test_a_site_command_that_does_not_run_is_said(project: Path, network: FakeNetwork) -> None:
    def manage(args: list[str], values: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
        if args[0] == "karni_check":
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, 1, "", "Unknown command: 'karni_site_launch'")

    (found,) = go(project, network, manage).missing  # type: ignore[arg-type]
    assert found.code == "C897" and "Unknown command" in found.message


def test_set_values_edits_the_line_in_use_and_gives_back_its_text(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    text = "A=1\n# B=old\nB=2\nexport B='3'\nC=4\n"
    path.write_text(text, encoding="utf-8")
    before = launch.set_values(path, {"B": "9", "D": "new"})
    assert before == {"B": "'3'", "D": None}
    assert path.read_text(encoding="utf-8") == "A=1\n# B=old\nB=2\nexport B=9\nC=4\nD=new\n"
    launch.set_values(path, before)
    assert path.read_text(encoding="utf-8") == text


def test_a_setting_that_reads_the_environment_is_no_override(
    project: Path, network: FakeNetwork
) -> None:
    (project / "config" / "settings.py").write_text(
        'SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=60)\n'
        'KARNI_SITE_URL = os.environ["KARNI_SITE_URL"]\n',
        encoding="utf-8",
    )
    assert go(project, network, FakeManage(), dry_run=True).missing == []


def test_a_file_outside_the_project_keeps_its_undo_beside_it(
    project: Path, network: FakeNetwork, tmp_path_factory: pytest.TempPathFactory
) -> None:
    shared = tmp_path_factory.mktemp("shared") / ".env"
    shared.write_text(ENV, encoding="utf-8")
    (project / ".env").symlink_to(shared)
    launch.run(project, DOMAIN, env_file=project / ".env", network=network, manage=FakeManage())
    assert "SECURE_HSTS_SECONDS=31536000" in shared.read_text(encoding="utf-8")
    assert (project / ".env").is_symlink()
    assert (shared.parent / ".env.karni-launch.json").is_file()
    launch.undo(project, project / ".env")
    assert shared.read_text(encoding="utf-8") == ENV
    assert [p.name for p in shared.parent.iterdir()] == [".env"]


def _code(result: Result) -> str | None:
    """The code of the CliError the command raised (the CLI prints it outside the runner)."""
    return result.exception.code if isinstance(result.exception, CliError) else None


# --- the command ------------------------------------------------------------------------------


@pytest.fixture
def cli(project: Path, network: FakeNetwork, monkeypatch: pytest.MonkeyPatch) -> FakeManage:
    manage = FakeManage()
    monkeypatch.setattr(command, "require_project", lambda: project)
    monkeypatch.setattr(launch, "SocketNetwork", lambda: network)
    monkeypatch.setattr(command, "_manage", lambda *a: manage)
    return manage


def test_the_command_launches_and_undoes(project: Path, cli: FakeManage) -> None:
    result = CliRunner().invoke(app, ["launch", "--domain", "https://www.Riverside.test/"])
    assert result.exit_code == 0, result.output
    assert (
        "wrote in .env.prod: KARNI_SITE_ALLOW_INDEXING=True, SECURE_HSTS_SECONDS=31536000, "
        "KARNI_SITE_URL=https://riverside.test" in result.output
    )
    result = CliRunner().invoke(app, ["launch", "--domain", DOMAIN])
    assert result.exit_code == 0 and "launched already" in result.output
    result = CliRunner().invoke(app, ["launch", "--undo"])
    assert result.exit_code == 0, result.output
    assert "KARNI_SITE_URL: removed" in result.output
    assert "SECURE_HSTS_SECONDS: back to 3600" in result.output
    result = CliRunner().invoke(app, ["launch", "--undo"])
    assert result.exit_code == 1 and _code(result) == "C896"


def test_the_command_s_dry_run_and_its_failure(project: Path, cli: FakeManage) -> None:
    cli.findings = [{"code": "SITE057", "check": "placeholder text", "message": "/give/ ..."}]
    result = CliRunner().invoke(app, ["launch", "--domain", DOMAIN, "--dry-run"])
    assert result.exit_code == 1
    assert result.output.splitlines() == [
        "SITE057 (placeholder text): /give/ ...",
        (
            "would write in .env.prod: KARNI_SITE_ALLOW_INDEXING=True, "
            "SECURE_HSTS_SECONDS=31536000, KARNI_SITE_URL=https://riverside.test"
        ),
        "dry run: 1 thing(s) missing before launch at riverside.test. Nothing changed.",
    ]
    result = CliRunner().invoke(app, ["launch", "--domain", DOMAIN])
    assert result.exit_code == 1 and _code(result) == "C890"
    assert (project / ".env.prod").read_text(encoding="utf-8") == ENV


def test_the_command_wants_a_domain(cli: FakeManage) -> None:
    for argv in (["launch"], ["launch", "--domain", "localhost"]):
        result = CliRunner().invoke(app, argv)
        assert result.exit_code == 1 and _code(result) == "C891"


def test_a_file_the_user_may_not_write_is_said(project: Path, cli: FakeManage) -> None:
    (project / ".env.prod").chmod(0o444)
    try:
        result = CliRunner().invoke(app, ["launch", "--domain", DOMAIN])
    finally:
        (project / ".env.prod").chmod(0o644)
    assert result.exit_code == 1 and _code(result) == "C891"
    assert (project / ".env.prod").read_text(encoding="utf-8") == ENV


def test_a_container_gets_the_launch_values_and_no_other(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[list[str]] = []

    def run_process(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        ran.append(cmd)
        assert "env" not in kwargs
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(project_mod, "compose_service_running", lambda *a: True)
    monkeypatch.setattr(project_mod, "run_process", run_process)
    values = {**launch.writes(DOMAIN), "SECRET_KEY": "not-on-the-command-line"}
    command._manage(project, True, "django")(["karni_check"], values)
    (cmd,) = ran
    assert cmd[:3] == ["docker", "compose", "exec"]
    assert "KARNI_SITE_ALLOW_INDEXING=True" in cmd and "not-on-the-command-line" not in str(cmd)
    assert cmd[-2:] == ["manage.py", "karni_check"]
