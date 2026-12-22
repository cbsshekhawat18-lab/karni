"""Experimental. What a public site still lacks before ``karni launch`` opens it to search engines.

``manage.py karni_site_launch --domain example.org`` runs the checks that need the
project, with the settings the launch writes (indexing allowed, ``KARNI_SITE_URL`` at
the domain):

* form email (SITE055): every ``notify_recipients()`` call has recipients in its
  setting, and the mail server answers. The probe opens a connection and sends nothing.
* robots.txt and the sitemap (SITE056) as the launched site serves them: robots.txt
  lets crawlers in and names the sitemap, and every address the sitemap lists is on
  the domain.
* placeholder text (SITE057): words of the design every page still shows, matched
  against ``KARNI_SITE_LAUNCH_PLACEHOLDERS`` (sample text, "TBD", "[your name]",
  an address at example.com, "email us for our payment details").
* empty details (SITE058): the site's name and email, and every setting
  ``KARNI_SITE_LAUNCH_SETTINGS`` names.

``karni launch`` reads the ``--json`` output, adds the checks only the outside can
make (DNS, the certificate, the live robots.txt and sitemap), and changes the
environment file only when nothing is missing.

Override / escape hatch: :func:`run` takes ``probe`` (the mail server check) and
``checks`` (any subset of :data:`CHECKS`, or functions of your own with the same
signature), and both settings above are the project's to replace.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from email.utils import parseaddr
from html.parser import HTMLParser
from typing import Any
from xml.etree import ElementTree

from django.conf import settings

from karni_site import conf

__all__ = [
    "CHECKS",
    "PLACEHOLDERS",
    "Finding",
    "form_email",
    "launched",
    "placeholders",
    "robots_and_sitemap",
    "run",
    "site_details",
]

#: The default of ``KARNI_SITE_LAUNCH_PLACEHOLDERS``: start from it to extend the setting.
PLACEHOLDERS: dict[str, str] = dict(conf.DEFAULTS["KARNI_SITE_LAUNCH_PLACEHOLDERS"])

_SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
_SKIPPED_TAGS = frozenset({"script", "style", "template", "noscript"})


@dataclass(frozen=True)
class Finding:
    """One thing the site lacks: its code, the check that found it and what to do."""

    code: str
    check: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


Probe = Callable[[], Any]
Check = Callable[[str, Probe | None], list[Finding]]


@contextmanager
def launched(domain: str) -> Iterator[None]:
    """The settings the launch writes, for the length of the block."""
    from django.test.utils import override_settings

    hosts = [*getattr(settings, "ALLOWED_HOSTS", []), domain, f"www.{domain}", "testserver"]
    with override_settings(
        KARNI_SITE_ALLOW_INDEXING=True,
        KARNI_SITE_URL=f"https://{domain}",
        ALLOWED_HOSTS=hosts,
        KARNI_DEBUG_CAPTURE=False,
    ):
        yield


# --- form email -----------------------------------------------------------------------------


def form_email(domain: str, probe: Probe | None = None) -> list[Finding]:
    """SITE055: a form emails staff, and nobody would receive it."""
    from karni_site.deploy_checks import default_mail_server, notifications

    found = notifications()
    if not found:
        return []
    out: list[Finding] = []
    for setting in sorted({n.setting for n in found if n.setting}):
        value = getattr(settings, setting, None)
        addresses = [value] if isinstance(value, str) else list(value or ())
        if not [a for a in addresses if str(a).strip()]:
            where = next(n.where() for n in found if n.setting == setting)
            out.append(
                Finding(
                    "SITE055",
                    "form email",
                    f"{setting} is empty: the form at {where} emails nobody. Set it in the "
                    "environment file to the addresses that answer the form.",
                )
            )
    local = default_mail_server()
    if local is not None:
        out.append(
            Finding(
                "SITE055",
                "form email",
                f"EMAIL_URL is not set: the forms' email goes to {local} and is lost.",
            )
        )
        return out
    if probe is None:
        from karni.mailcheck import probe as probe_server

        probe = probe_server
    delivery = probe()
    if not delivery.ok:
        out.append(
            Finding(
                "SITE055",
                "form email",
                f"The forms' email does not reach a mail server ({delivery.server}): "
                f"{delivery.error} Check it with `karni mail test <address>`.",
            )
        )
    sender = str(getattr(settings, "DEFAULT_FROM_EMAIL", "") or "")
    host = parseaddr(sender)[1].rpartition("@")[2].lower()
    if host != domain.lower() and not host.endswith("." + domain.lower()):
        out.append(
            Finding(
                "SITE055",
                "form email",
                f"DEFAULT_FROM_EMAIL is {sender or 'empty'!r}, not an address at {domain}: "
                "mail servers mark such email as spam or refuse it.",
            )
        )
    return out


# --- robots.txt and the sitemap ---------------------------------------------------------------


def _client() -> Any:
    from django.test import Client

    return Client(raise_request_exception=False)


def _get(client: Any, path: str, domain: str) -> Any:
    return client.get(path, secure=True, HTTP_HOST=domain)


def _body(response: Any) -> str:
    if getattr(response, "streaming", False):
        data = b"".join(response.streaming_content)
        response.close()
    else:
        data = bytes(response.content)
    return data.decode(response.charset or "utf-8", errors="replace")


def robots_and_sitemap(domain: str, probe: Probe | None = None) -> list[Finding]:
    """SITE056: robots.txt keeps crawlers out, or the sitemap is missing or names another host."""
    from django.urls import NoReverseMatch, reverse

    def fail(message: str) -> Finding:
        return Finding("SITE056", "robots.txt and sitemap", message)

    from karni_site.checks_seo import quiet_requests

    client = _client()
    out: list[Finding] = []
    with launched(domain), quiet_requests():
        robots = _get(client, "/robots.txt", domain)
        if robots.status_code != 200:
            out.append(fail(f"/robots.txt answers {robots.status_code}, not 200."))
        else:
            lines = [line.strip().lower() for line in _body(robots).splitlines()]
            if "disallow: /" in lines:
                out.append(fail("robots.txt keeps every crawler out (Disallow: /)."))
            if not any(line.startswith("sitemap:") for line in lines):
                out.append(fail("robots.txt names no sitemap."))
        try:
            start = reverse("karni_site:sitemap")
        except NoReverseMatch:
            start = "/sitemap.xml"
        sitemap = _get(client, start, domain)
        if sitemap.status_code != 200:
            out.append(fail(f"{start} answers {sitemap.status_code}, not 200."))
            return out
        try:
            root = ElementTree.fromstring(_body(sitemap))
        except ElementTree.ParseError as exc:
            out.append(fail(f"{start} is not XML: {exc}."))
            return out
    addresses = [(loc.text or "").strip() for loc in root.iter(f"{_SITEMAP_NS}loc")]
    if not addresses:
        out.append(fail(f"{start} lists no page."))
    elsewhere = [a for a in addresses if not a.startswith(f"https://{domain}/")]
    if elsewhere:
        out.append(
            fail(
                f"{len(elsewhere)} address(es) in {start} are not on https://{domain}/, the "
                f"first: {elsewhere[0]}. A setting or a sitemap of the project's own names "
                "another host."
            )
        )
    return out


# --- placeholder text -------------------------------------------------------------------------


class _Words(HTMLParser):
    """The words a page shows: its text and its title, without scripts and styles."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIPPED_TAGS:
            self._skipping += 1
        for name, value in attrs:
            if name in ("alt", "title", "aria-label") and value:
                self.parts.append(value)
            if name == "href" and value and value.lower().startswith("mailto:"):
                self.parts.append(value[7:])

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIPPED_TAGS and self._skipping:
            self._skipping -= 1

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.parts.append(data)

    def text(self) -> str:
        return " ".join(" ".join(self.parts).split())


def words(html: str) -> str:
    """The words ``html`` shows, one space between each."""
    parser = _Words()
    parser.feed(html)
    parser.close()
    return parser.text()


def patterns() -> dict[str, re.Pattern[str]]:
    """``KARNI_SITE_LAUNCH_PLACEHOLDERS`` compiled; an entry set to ``None`` is left out."""
    configured = conf.get("KARNI_SITE_LAUNCH_PLACEHOLDERS") or {}
    return {str(name): re.compile(str(rx)) for name, rx in configured.items() if rx}


def pages(domain: str) -> dict[str, str]:
    """Every page the site serves, path to HTML, as ``karni check --seo`` finds them."""
    from karni_site import renditions
    from karni_site.checks_seo import SeoCrawl, quiet_requests

    bodies: dict[str, str] = {}

    class Crawl(SeoCrawl):
        def get(self, path: str) -> Any:
            response = super().get(path)
            kind = str(response.get("Content-Type") or "").split(";")[0].strip().lower()
            if response.status_code == 200 and kind == "text/html":
                if not getattr(response, "streaming", False):
                    bodies.setdefault(path, _body(response))
            return response

    with launched(domain), renditions.made_inline(), quiet_requests():
        Crawl().crawl()
    return bodies


def placeholders(domain: str, probe: Probe | None = None) -> list[Finding]:
    """SITE057: a page still shows text that the design left as a blank to fill in."""
    found = patterns()
    out: list[Finding] = []
    for path, html in sorted(pages(domain).items()):
        text = words(html)
        for name, pattern in found.items():
            match = pattern.search(text)
            if match is None:
                continue
            start = max(0, match.start() - 30)
            context = text[start : match.end() + 30].strip()
            out.append(
                Finding(
                    "SITE057",
                    "placeholder text",
                    f"{path} shows {name}: ...{context}... Replace it in the admin (Page "
                    "content) or in the template.",
                )
            )
    return out


# --- empty details ----------------------------------------------------------------------------


def site_details(domain: str, probe: Probe | None = None) -> list[Finding]:
    """SITE058: the site's name or email is empty, or a setting the launch needs is."""
    from karni_site.sitesettings import get_site_settings

    out: list[Finding] = []
    site = get_site_settings()
    for field in ("name", "email"):
        if not str(getattr(site, field, "") or "").strip():
            out.append(
                Finding(
                    "SITE058",
                    "site details",
                    f"The site's {field} is empty: pages that show it show nothing. Fill it in "
                    "the admin (Site settings).",
                )
            )
    for name in conf.get("KARNI_SITE_LAUNCH_SETTINGS") or ():
        value = getattr(settings, str(name), None)
        empty = value is None or (isinstance(value, str | list | tuple | dict) and not value)
        if empty or (isinstance(value, str) and not value.strip()):
            out.append(
                Finding(
                    "SITE058",
                    "site details",
                    f"{name} is empty (KARNI_SITE_LAUNCH_SETTINGS lists it). Set it in the "
                    "environment file or in config/settings.py.",
                )
            )
    return out


#: The checks :func:`run` makes, in order.
CHECKS: tuple[Check, ...] = (form_email, robots_and_sitemap, placeholders, site_details)


def run(
    domain: str, *, probe: Probe | None = None, checks: Sequence[Check] | None = None
) -> list[Finding]:
    """Every finding of ``checks`` (default :data:`CHECKS`) for a launch at ``domain``."""
    out: list[Finding] = []
    for check in CHECKS if checks is None else checks:
        out.extend(check(domain, probe))
    return out
