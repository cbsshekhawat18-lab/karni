"""The web server's files, published by the release step: ``manage.py karni_publish_web``.

In the production stack Caddy serves files itself (the built staff app, static
files, media) and proxies everything else to Django. Its configuration comes
from the one production image, through the shared volume, so a release or a
rollback changes the Caddyfile, the staff app and the headers together:

* ``<root>/Caddyfile``: the project's ``Caddyfile``, copied.
* ``<root>/karni-headers.caddy``: a Caddy snippet, ``(karni_headers)``, with the
  security headers Django sends (the Content-Security-Policy and
  Permissions-Policy of :mod:`karni.security.headers`, HSTS, nosniff,
  X-Frame-Options, Referrer-Policy, Cross-Origin-Opener-Policy), computed from
  this project's settings. The Caddyfile imports it for the files Caddy serves,
  so the staff app gets the same policy as a Django page.
* ``<root>/app/``: the built staff app (``frontend/dist``). Files from earlier
  builds stay for ``keep_days`` after their last build, so a browser still
  holding the previous ``index.html`` loads its scripts during an update.
  ``index.html`` is written last.
* ``<root>/<path>/``: each other built front end the project serves itself,
  given as ``(path, build)`` in ``fronts`` (``--front play/sky-dash=game/sky-dash/dist``,
  a game the project serves at ``/play/sky-dash/``), copied the same way. Only the
  build is published, never the folder around it.

On a server with nginx instead of Caddy (``--server nginx``, the systemd-nginx
deploy), the same call writes ``<root>/karni-headers.conf``: the same headers,
from the same :func:`security_headers`, as nginx ``add_header`` lines that the
vhost includes in each location nginx serves from disk. There is no Caddyfile
then, and the staff app and the other front ends are copied the same way.

Override / escape hatch: every path is an argument (and a command option),
and :func:`caddy_headers` and :func:`nginx_headers` are plain functions a
project may call to write its own snippet. A project without a staff app or a
Caddyfile skips that part.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from karni.exceptions import KarniValueError

__all__ = [
    "HEADERS_FILE",
    "NGINX_HEADERS_FILE",
    "SERVERS",
    "Published",
    "caddy_headers",
    "front_path",
    "nginx_headers",
    "publish",
    "security_headers",
]

HEADERS_FILE = "karni-headers.caddy"
#: The nginx snippet: ``add_header`` lines the vhost includes (``--server nginx``).
NGINX_HEADERS_FILE = "karni-headers.conf"
#: The web servers ``publish`` writes for.
SERVERS = ("caddy", "nginx")
APP_DIR = "app"
SEEN_FILE = ".karni-app-files.json"
SNIPPET = "karni_headers"
_FRONT_PATH = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$")
#: Paths of the web root a front end may not take: the staff app's and the published files'.
_TAKEN = frozenset({APP_DIR, "Caddyfile", HEADERS_FILE, NGINX_HEADERS_FILE})


def security_headers() -> dict[str, str]:
    """The headers Django adds to a page, from the current settings (needs Django set up)."""
    from django.conf import settings

    from karni.security.headers import (
        csp_directives,
        csp_header_name,
        permissions_policy,
        render_csp,
    )

    headers: dict[str, str] = {}
    directives = csp_directives()
    if directives is not None:
        headers[csp_header_name()] = render_csp(directives)
    policy = permissions_policy()
    if policy:
        headers["Permissions-Policy"] = policy
    seconds = int(getattr(settings, "SECURE_HSTS_SECONDS", 0) or 0)
    if seconds:
        hsts = f"max-age={seconds}"
        if getattr(settings, "SECURE_HSTS_INCLUDE_SUBDOMAINS", False):
            hsts += "; includeSubDomains"
        if getattr(settings, "SECURE_HSTS_PRELOAD", False):
            hsts += "; preload"
        headers["Strict-Transport-Security"] = hsts
    if getattr(settings, "SECURE_CONTENT_TYPE_NOSNIFF", True):
        headers["X-Content-Type-Options"] = "nosniff"
    middleware = list(getattr(settings, "MIDDLEWARE", []) or [])
    if "django.middleware.clickjacking.XFrameOptionsMiddleware" in middleware:
        headers["X-Frame-Options"] = str(getattr(settings, "X_FRAME_OPTIONS", "DENY"))
    referrer = getattr(settings, "SECURE_REFERRER_POLICY", "same-origin")
    if referrer:
        if not isinstance(referrer, str):
            referrer = ",".join(str(value) for value in referrer)
        headers["Referrer-Policy"] = referrer
    opener = getattr(settings, "SECURE_CROSS_ORIGIN_OPENER_POLICY", "same-origin")
    if opener:
        headers["Cross-Origin-Opener-Policy"] = str(opener)
    return headers


def _quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def caddy_headers(headers: dict[str, str]) -> str:
    """A Caddyfile snippet, ``(karni_headers)``, that sets ``headers`` on a response."""
    lines = [
        "# Written by `manage.py karni_publish_web` from this project's settings: the",
        "# security headers Django sends, for the files Caddy serves itself. It is",
        "# rewritten on every release, so change the settings (KARNI_CSP, ...), not this file.",
        f"({SNIPPET}) {{",
        "\theader {",
        *(f"\t\t{name} {_quoted(value)}" for name, value in headers.items()),
        "\t}",
        "}",
    ]
    return "\n".join(lines) + "\n"


def _nginx_quoted(name: str, value: str) -> str:
    if "$" in value:
        # nginx reads $name in any string as a variable, and has no escape for it.
        raise KarniValueError(
            f"The {name} header holds a $ ({value!r}), which nginx reads as a variable. "
            "Take the $ out of the setting that makes the header (KARNI_CSP for the "
            "Content-Security-Policy), or write the snippet yourself.",
            code="E512",
        )
    return _quoted(value)


def nginx_headers(headers: dict[str, str]) -> str:
    """Experimental. An nginx snippet of ``add_header`` lines that set ``headers`` on a response.

    nginx drops a server's ``add_header`` lines in a location that has its own, so
    the vhost includes this file in each location that serves files from disk.

    :raises KarniValueError: ``E512`` for a value with a ``$``, which nginx would read
        as a variable.
    """
    lines = [
        "# Written by `manage.py karni_publish_web --server nginx` from this project's",
        "# settings: the security headers Django sends, for the files nginx serves itself.",
        "# The vhost includes it in each such location. It is rewritten on every release,",
        "# so change the settings (KARNI_CSP, ...), not this file.",
        *(
            f"add_header {name} {_nginx_quoted(name, value)} always;"
            for name, value in headers.items()
        ),
    ]
    return "\n".join(lines) + "\n"


@dataclass
class Published:
    """What :func:`publish` wrote, and what it skipped (for the command's output)."""

    written: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _copy_app(source: Path, target: Path, keep_days: float, now: float) -> int:
    files = sorted(path for path in source.rglob("*") if path.is_file())
    # Scripts and styles first, the HTML that points at them last.
    files.sort(key=lambda path: path.suffix == ".html")
    target.mkdir(parents=True, exist_ok=True)
    seen_path = target / SEEN_FILE
    try:
        seen: dict[str, float] = json.loads(seen_path.read_text())
    except (OSError, ValueError):
        seen = {}
    current = set()
    for path in files:
        rel = path.relative_to(source).as_posix()
        destination = target / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        staged = destination.with_name(f".{destination.name}.new")
        shutil.copy2(path, staged)
        staged.replace(destination)
        seen[rel] = now
        current.add(rel)
    for rel, last in list(seen.items()):
        if rel not in current and now - last > keep_days * 86400:
            (target / rel).unlink(missing_ok=True)
            del seen[rel]
    seen_path.write_text(json.dumps(seen, indent=0, sort_keys=True) + "\n")
    return len(files)


def _write(path: Path, text: str) -> None:
    """``text`` into ``path`` in one step: the web server never reads half a snippet."""
    staged = path.with_name(f".{path.name}.new")
    staged.write_text(text)
    staged.replace(path)


def front_path(path: str) -> str:
    """``path`` as a folder of the web root (``"/play/sky-dash/"`` is ``"play/sky-dash"``).

    :raises KarniValueError: ``E511`` for a path that is not plain folder names (``..``,
        a dot, a space) or that the staff app or the published files take.
    """
    clean = path.strip().strip("/")
    if not _FRONT_PATH.match(clean) or clean.split("/")[0] in _TAKEN:
        raise KarniValueError(
            f"{path!r} is not a path a front end can be published at: give folder names of "
            f"letters, digits, - and _ joined by /, such as play/sky-dash, and not "
            f"{', '.join(sorted(_TAKEN))}.",
            code="E511",
        )
    return clean


def publish(
    root: Path,
    *,
    app: Path | None,
    caddyfile: Path | None,
    headers: dict[str, str] | None = None,
    keep_days: float = 7.0,
    now: float | None = None,
    fronts: Sequence[tuple[str, Path]] = (),
    server: str = "caddy",
) -> Published:
    """Write the Caddyfile, the headers snippet, the staff app and ``fronts`` under ``root``.

    ``fronts`` are ``(path, build)`` pairs: the build folder of another front
    end, published at ``root/<path>/`` (:func:`front_path`). ``server="nginx"``
    writes the nginx snippet (:func:`nginx_headers`) instead of the Caddy one,
    and no Caddyfile.
    """
    if server not in SERVERS:
        raise KarniValueError(
            f"{server!r} is not a web server Karni publishes for: {', '.join(SERVERS)}.",
            code="E512",
        )
    targets = [(front_path(path), build) for path, build in fronts]
    result = Published()
    moment = time.time() if now is None else now
    root.mkdir(parents=True, exist_ok=True)
    values = security_headers() if headers is None else headers
    if server == "nginx":
        snippet = root / NGINX_HEADERS_FILE
        _write(snippet, nginx_headers(values))
    else:
        snippet = root / HEADERS_FILE
        _write(snippet, caddy_headers(values))
    result.written.append(str(snippet))
    if server == "caddy" and caddyfile is not None and caddyfile.is_file():
        shutil.copyfile(caddyfile, root / "Caddyfile")
        result.written.append(str(root / "Caddyfile"))
    elif server == "caddy":
        result.skipped.append(f"no Caddyfile at {caddyfile}")
    if app is not None and (app / "index.html").is_file():
        count = _copy_app(app, root / APP_DIR, keep_days, moment)
        result.written.append(f"{root / APP_DIR} ({count} files from {app})")
    else:
        result.skipped.append(f"no built staff app at {app} (no index.html)")
    for path, build in targets:
        if not (build / "index.html").is_file():
            result.skipped.append(f"no build at {build} for /{path}/ (no index.html)")
            continue
        count = _copy_app(build, root / path, keep_days, moment)
        result.written.append(f"{root / path} ({count} files from {build})")
    return result


def describe(paths: Iterable[str]) -> str:
    return "\n".join(f"  {path}" for path in paths)
