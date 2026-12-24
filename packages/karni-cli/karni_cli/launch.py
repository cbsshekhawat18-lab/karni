"""Experimental. ``karni launch --domain example.org``: check a site, then open it to search engines.

The checks are the site launch checklist (docs/site-launch.md), in :data:`CHECKS`:

* the environment file the server reads (``.env.prod``, else ``.env``) is there and says
  ``DJANGO_ENV=prod`` (C891);
* ``ALLOWED_HOSTS`` and ``CSRF_TRUSTED_ORIGINS`` in it name the domain, and the domain
  and its www name resolve (C892);
* the certificate the server shows for each name is valid and has 14 days or more left
  (C893);
* the live robots.txt and sitemap.xml answer (C894);
* nothing outside the environment file decides what the launch writes: a setting
  assigned in config/settings.py, an ``X-Robots-Tag`` or ``Strict-Transport-Security``
  header in a web server file (C895);
* ``karni check --deploy`` passes with the file's values (C897);
* ``manage.py karni_site_launch`` finds nothing missing: form email, robots.txt and the
  sitemap as the launched site serves them, placeholder text, empty details
  (SITE055 to SITE058).

When nothing is missing, it writes three lines in the environment file:
``KARNI_SITE_ALLOW_INDEXING=True`` (robots.txt, the X-Robots-Tag header and the
robots meta tag then let search engines in), ``SECURE_HSTS_SECONDS=31536000`` (one
year) and ``KARNI_SITE_URL=https://<domain>``. The values the file held before go to
``.karni/local/launch.json`` (beside the file when it lives outside the project), and
``karni launch --undo`` puts them back. The settings
are written in the environment file only: they differ between a server and a staging
copy, config/settings.py is shared by both, and Karni reads all three from the
environment. It never restarts or deploys anything.

``--dry-run`` runs every check, lists what is missing and what it would write, and
changes nothing.

Override / escape hatch: :class:`Network` (DNS, the certificate, a GET) and the
``manage`` function are parameters of :func:`run`, and :data:`CHECKS` and
:data:`WRITES` are the lists it works from.
"""

from __future__ import annotations

import json
import os
import re
import socket
import ssl
import subprocess
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from karni_cli import envfile, local_state

__all__ = [
    "CHECKS",
    "WRITES",
    "Certificate",
    "Fetched",
    "Launch",
    "Missing",
    "Network",
    "SocketNetwork",
    "run",
    "undo",
]

#: The values the launch writes in the environment file.
HSTS_YEAR = "31536000"
STATE_FILE = "launch.json"
#: Days a certificate must still be valid for.
CERT_DAYS = 14
TIMEOUT = 10.0


def writes(domain: str) -> dict[str, str]:
    """What the launch writes in the environment file for ``domain``."""
    return {
        "KARNI_SITE_ALLOW_INDEXING": "True",
        "SECURE_HSTS_SECONDS": HSTS_YEAR,
        "KARNI_SITE_URL": f"https://{domain}",
    }


WRITES: tuple[str, ...] = tuple(writes("example.org"))


# --- the network ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Certificate:
    """What the server showed for a name: the names it covers and when it ends, or an error."""

    names: tuple[str, ...] = ()
    not_after: datetime | None = None
    error: str = ""


@dataclass(frozen=True)
class Fetched:
    """A GET's status and text, or an error (status 0)."""

    status: int = 0
    text: str = ""
    error: str = ""


class Network(Protocol):
    """The three things the launch asks the network. Tests pass a fake."""

    def resolve(self, host: str) -> list[str]: ...

    def certificate(self, host: str) -> Certificate: ...

    def fetch(self, url: str) -> Fetched: ...


class SocketNetwork:
    """The real network, each call bounded by ``timeout`` seconds."""

    def __init__(self, timeout: float = TIMEOUT) -> None:
        self.timeout = timeout

    def resolve(self, host: str) -> list[str]:
        try:
            found = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        except (OSError, UnicodeError):
            return []
        return sorted({str(info[4][0]) for info in found})

    def certificate(self, host: str) -> Certificate:
        context = ssl.create_default_context()
        try:
            with (
                socket.create_connection((host, 443), timeout=self.timeout) as raw,
                context.wrap_socket(raw, server_hostname=host) as tls,
            ):
                cert = tls.getpeercert() or {}
        except ssl.SSLCertVerificationError as exc:
            return Certificate(error=f"it does not verify ({exc.verify_message}).")
        except (OSError, ssl.SSLError) as exc:
            return Certificate(error=f"no TLS answer on port 443 ({exc}).")
        alt: tuple[tuple[str, str], ...] = tuple(cert.get("subjectAltName") or ())  # type: ignore[arg-type]
        names = tuple(str(pair[1]) for pair in alt if pair[0] == "DNS")
        ends = cert.get("notAfter")
        not_after = (
            datetime.fromtimestamp(ssl.cert_time_to_seconds(str(ends)), UTC) if ends else None
        )
        return Certificate(names, not_after)

    def fetch(self, url: str) -> Fetched:
        request = urllib.request.Request(url, headers={"User-Agent": "karni-launch"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read(1_000_000).decode("utf-8", errors="replace")
                return Fetched(int(response.status), body)
        except urllib.error.HTTPError as exc:
            return Fetched(int(exc.code), "", f"it answered {exc.code}.")
        except (OSError, ValueError) as exc:
            return Fetched(0, "", f"no answer ({exc}).")


# --- the checks -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Missing:
    """One thing missing before launch: its code, the check that found it, what to do."""

    code: str
    check: str
    message: str

    def line(self) -> str:
        return f"{self.code} ({self.check}): {self.message}"


Manage = Callable[[list[str], Mapping[str, str]], subprocess.CompletedProcess[str]]


@dataclass
class Launch:
    """One launch: the project, the domain, the environment file and how to reach the rest."""

    project: Path
    domain: str
    env_file: Path
    network: Network
    manage: Manage
    values: dict[str, str] = field(default_factory=dict)

    @property
    def names(self) -> tuple[str, str]:
        return self.domain, f"www.{self.domain}"

    def launched(self) -> dict[str, str]:
        """The file's values with what the launch writes: the environment the checks run in."""
        return {**self.values, **writes(self.domain)}

    def env_label(self) -> str:
        try:
            return str(self.env_file.relative_to(self.project))
        except ValueError:
            return str(self.env_file)


def _list(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def check_env_file(launch: Launch) -> list[Missing]:
    """C891: the environment file is missing, or it is not production's."""
    label = launch.env_label()
    if not launch.env_file.is_file():
        return [
            Missing(
                "C891",
                "environment file",
                f"{label} is not there. Run karni launch where the server's environment file "
                "is, or name it with --env-file.",
            )
        ]
    mode = launch.values.get("DJANGO_ENV", os.environ.get("DJANGO_ENV", ""))
    if mode.strip().lower() != "prod":
        return [
            Missing(
                "C891",
                "environment file",
                f"{label} does not set DJANGO_ENV=prod: the site would not run with the "
                "production settings.",
            )
        ]
    return []


def check_hosts(launch: Launch) -> list[Missing]:
    """C892: the hosts settings leave the domain out, or a name does not resolve."""
    out: list[Missing] = []
    label = launch.env_label()
    hosts = _list(launch.values.get("ALLOWED_HOSTS", ""))
    name = launch.domain
    if not any(h in ("*", name) or (h.startswith(".") and name.endswith(h)) for h in hosts):
        out.append(Missing("C892", "hosts", f"ALLOWED_HOSTS in {label} does not name {name}."))
    origins = _list(launch.values.get("CSRF_TRUSTED_ORIGINS", ""))
    if f"https://{launch.domain}" not in origins:
        out.append(
            Missing(
                "C892",
                "hosts",
                f"CSRF_TRUSTED_ORIGINS in {label} does not name https://{launch.domain}: "
                "the site's forms would fail.",
            )
        )
    for name in launch.names:
        if not launch.network.resolve(name):
            out.append(
                Missing(
                    "C892",
                    "DNS",
                    f"{name} does not resolve. Add its DNS record (an A or AAAA record, or a "
                    "CNAME for the www name) pointing at the server.",
                )
            )
    return out


def _covers(names: tuple[str, ...], host: str) -> bool:
    for name in names:
        if name == host:
            return True
        if name.startswith("*.") and host.split(".", 1)[-1] == name[2:]:
            return True
    return False


def check_certificate(launch: Launch, now: datetime | None = None) -> list[Missing]:
    """C893: a name has no valid certificate, or it ends within :data:`CERT_DAYS` days."""
    out: list[Missing] = []
    now = now or datetime.now(UTC)
    for name in launch.names:
        if not launch.network.resolve(name):
            continue  # check_hosts says so
        cert = launch.network.certificate(name)
        if cert.error:
            out.append(Missing("C893", "certificate", f"The certificate for {name}: {cert.error}"))
            continue
        if not _covers(cert.names, name):
            out.append(
                Missing(
                    "C893",
                    "certificate",
                    f"The certificate {name} shows does not cover it (it names "
                    f"{', '.join(cert.names) or 'nothing'}).",
                )
            )
        elif cert.not_after is not None and (cert.not_after - now).days < CERT_DAYS:
            out.append(
                Missing(
                    "C893",
                    "certificate",
                    f"The certificate for {name} ends on {cert.not_after:%Y-%m-%d}, in less "
                    f"than {CERT_DAYS} days, and has not been renewed.",
                )
            )
    return out


def check_live_files(launch: Launch) -> list[Missing]:
    """C894: the live robots.txt or sitemap.xml does not answer."""
    out: list[Missing] = []
    if not launch.network.resolve(launch.domain):
        return out
    for page in ("robots.txt", "sitemap.xml"):
        url = f"https://{launch.domain}/{page}"
        got = launch.network.fetch(url)
        if got.status != 200:
            why = got.error or f"it answered {got.status}."
            out.append(Missing("C894", "robots.txt and sitemap", f"{url}: {why}"))
    return out


#: Web server files where a hand-added header outlives the launch.
SERVER_FILES = ("Caddyfile", "deploy/*.conf", "deploy/*.nginx", "deploy/Caddyfile", "nginx/*.conf")
_NOINDEX = re.compile(r"X-Robots-Tag\b[^\n]*noindex", re.IGNORECASE)
_HSTS = re.compile(r"Strict-Transport-Security\b[^\n]*max-age=(\d+)", re.IGNORECASE)
_ASSIGNED = re.compile(r"^\s*(" + "|".join(WRITES) + r")\s*=(?!=)(.*)", re.MULTILINE)


def check_overrides(launch: Launch) -> list[Missing]:
    """C895: a setting or a web server file decides what the launch writes in the file."""
    out: list[Missing] = []
    for path in sorted((launch.project / "config").glob("settings*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in _ASSIGNED.finditer(text):
            if re.search(r"\benv\b|\benviron\b|\bgetenv\b", match.group(2)):
                continue  # it reads the environment, so the file still decides
            number = text.count("\n", 0, match.start()) + 1
            out.append(
                Missing(
                    "C895",
                    "overrides",
                    f"{path.relative_to(launch.project)}:{number} sets {match.group(1)}, which "
                    f"wins over {launch.env_label()}. Remove the line: the environment decides it.",
                )
            )
    for pattern in SERVER_FILES:
        for path in sorted(launch.project.glob(pattern)):
            text = path.read_text(encoding="utf-8", errors="replace")
            where = path.relative_to(launch.project)
            for line_no, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if _NOINDEX.search(line):
                    out.append(
                        Missing(
                            "C895",
                            "overrides",
                            f"{where}:{line_no} adds X-Robots-Tag noindex to every response. "
                            "Remove the line: the site sends it itself while indexing is off.",
                        )
                    )
                hsts = _HSTS.search(line)
                if hsts and int(hsts.group(1)) < int(HSTS_YEAR):
                    out.append(
                        Missing(
                            "C895",
                            "overrides",
                            f"{where}:{line_no} sends Strict-Transport-Security max-age="
                            f"{hsts.group(1)}. Remove the line: the site sends it from "
                            "SECURE_HSTS_SECONDS.",
                        )
                    )
    return out


#: The id of a system check finding as Django prints it: "(karni.W501)", "(security.W004)".
_CHECK_IDS = re.compile(r"\(([a-z_]+\.[A-Z]+\d+)\)")


def _tail(proc: subprocess.CompletedProcess[str]) -> str:
    text = " ".join(((proc.stdout or "") + " " + (proc.stderr or "")).split())
    return text[-600:] if text else f"exit status {proc.returncode}."


def check_deploy(launch: Launch) -> list[Missing]:
    """C897: ``karni check --deploy`` fails with the launch's values."""
    proc = launch.manage(["karni_check", "--deploy", "--no-suggestions"], launch.launched())
    if proc.returncode == 0:
        return []
    found = _CHECK_IDS.findall((proc.stdout or "") + (proc.stderr or ""))
    named = ", ".join(dict.fromkeys(found)) if found else _tail(proc)
    return [
        Missing(
            "C897",
            "deploy checks",
            f"karni check --deploy fails with the values the launch writes ({named}). Run it "
            "with the production environment to read each one.",
        )
    ]


def check_site(launch: Launch) -> list[Missing]:
    """SITE055 to SITE058, from ``manage.py karni_site_launch --json``."""
    proc = launch.manage(
        ["karni_site_launch", "--domain", launch.domain, "--json"], launch.launched()
    )
    found: list[Missing] = []
    try:
        data = json.loads((proc.stdout or "").strip().splitlines()[-1])
        findings = data["findings"]
    except (IndexError, KeyError, TypeError, ValueError):
        return [
            Missing(
                "C897",
                "the site",
                f"manage.py karni_site_launch did not run: {_tail(proc)} Is karni-site "
                "0.8.0 or later installed?",
            )
        ]
    for item in findings:
        found.append(Missing(str(item["code"]), str(item["check"]), str(item["message"])))
    return found


#: The checks, in the order docs/site-launch.md lists them.
CHECKS: tuple[Callable[[Launch], list[Missing]], ...] = (
    check_env_file,
    check_hosts,
    check_certificate,
    check_live_files,
    check_overrides,
    check_deploy,
    check_site,
)


# --- the environment file ---------------------------------------------------------------------


def _key_line(key: str) -> re.Pattern[str]:
    return re.compile(rf"\A(?:export )?{re.escape(key)}=")


def set_values(path: Path, values: Mapping[str, str | None]) -> dict[str, str | None]:
    """Write ``values`` in the environment file at ``path``; ``None`` removes the key.

    The last line that sets a key is the one a project reads, so that line gets the new
    value and earlier ones stay. A new key goes at the end. Comments and every other line
    stay as they are. Returns what each key held before, as written after the ``=``
    (quotes included), so that writing it back restores the line, or ``None`` when the
    file did not set it.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    before: dict[str, str | None] = {}
    for key, value in values.items():
        matcher = _key_line(key)
        places = [i for i, line in enumerate(lines) if matcher.match(line)]
        head, _, held = lines[places[-1]].partition("=") if places else (key, "", "")
        before[key] = held if places else None
        if value is None:
            lines = [line for i, line in enumerate(lines) if i not in places]
        elif places:
            lines[places[-1]] = f"{head}={value}"
        else:
            lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return before


def state_path(project: Path, env_file: Path) -> Path:
    """Where the values before the launch are kept: ``.karni/local/launch.json``.

    An environment file outside the project (systemd-nginx links ``shared/.env`` into each
    release) outlives the project folder, so its state is kept beside it.
    """
    file = env_file.resolve()
    if file.is_relative_to(project.resolve()):
        return project / local_state.LOCAL_DIR / STATE_FILE
    return file.with_name(f"{file.name}.karni-launch.json")


@dataclass
class Outcome:
    """What :func:`run` found and did."""

    missing: list[Missing]
    written: dict[str, str] = field(default_factory=dict)
    previous: dict[str, str | None] = field(default_factory=dict)


def run(
    project: Path,
    domain: str,
    *,
    env_file: Path,
    network: Network,
    manage: Manage,
    dry_run: bool = False,
    checks: tuple[Callable[[Launch], list[Missing]], ...] = CHECKS,
) -> Outcome:
    """Run ``checks``; when nothing is missing and it is no dry run, write the file."""
    values = envfile.parse(env_file.read_text(encoding="utf-8")) if env_file.is_file() else {}
    launch = Launch(project, domain, env_file, network, manage, values)
    missing: list[Missing] = []
    for check in checks:
        found = check(launch)
        missing.extend(found)
        if check is check_env_file and found and not env_file.is_file():
            break  # nothing else can be judged without the file
    wanted = writes(domain)
    changes = {k: v for k, v in wanted.items() if values.get(k) != v}
    if missing or dry_run:
        return Outcome(missing, changes)
    if not changes:
        return Outcome([])
    state_file = state_path(project, env_file)
    if state_file.is_relative_to(project):
        local_state.ensure_dir(project)
    state_file.touch()  # before the file changes: a launch that cannot be undone is not made
    previous = set_values(env_file, changes)
    state = {
        "domain": domain,
        "written": changes,
        "previous": previous,
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    state_file.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return Outcome([], changes, previous)


def undo(project: Path, env_file: Path) -> tuple[dict[str, str | None], list[str]]:
    """Put back what the last launch changed in ``env_file``.

    Returns what was restored and the keys left alone because they changed since. Raises
    ``LookupError`` (C896) with nothing to undo.
    """
    path = state_path(project, env_file)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        written: dict[str, str] = dict(state["written"])
        previous: dict[str, str | None] = dict(state["previous"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise LookupError(f"no launch to undo: karni launch has not changed {env_file}.") from exc
    if not env_file.is_file():
        raise LookupError(f"{env_file} is gone, so nothing is put back.")
    now = envfile.parse(env_file.read_text(encoding="utf-8"))
    restored = {k: previous.get(k) for k, v in written.items() if now.get(k) == v}
    kept = sorted(k for k, v in written.items() if now.get(k) != v)
    if restored:
        set_values(env_file, restored)
    path.unlink()
    return restored, kept


def default_env_file(project: Path) -> Path:
    """``.env.prod`` (karni make deploy compose), else ``.env`` (systemd-nginx links it)."""
    prod = project / ".env.prod"
    return prod if prod.is_file() else project / ".env"
