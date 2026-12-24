"""``manage.py karni_site_seo_seed``: a "Page titles for Google" row for every page that has none.

A page's title and description come from its template until a row of *Page titles and
descriptions* (:class:`karni_site.models.PageSeo`) says otherwise. A client who wants to
change one needs the row to exist, so this command renders every page the way
``karni_site_seed`` does and writes one row per page, from the title and description the
page shows, keyed by its address. It writes only rows that are missing: a page that has a
row of its own address or of its route (named URL) is left alone, so a row the client
edited is never overwritten, and a second run writes nothing.

Left out, and counted in the output: a page with no title, a page that asks search engines
to stay away (``noindex``) or names another page as its canonical one, an address with a
query, a page whose address takes arguments (a row's own page: its title comes from the
row), and a description that is still the placeholder ``karni make site`` writes.

``--dry-run`` lists the rows and writes nothing, not even the defaults rendering stores.

Override / escape hatch: ``KARNI_SITE_SEO_IGNORE`` and ``KARNI_SITE_SEO_MAX_PAGES`` choose the
pages (as for ``karni check --seo``); a row written by hand always wins.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.urls import Resolver404, resolve

from karni_site.management.commands.karni_site_seed import render_pages


class _DryRun(Exception):
    """Raised to roll the dry run back."""


def _static_route(path: str) -> str | None:
    """The view name of ``path`` when its address takes no arguments, else ``None``."""
    try:
        match = resolve(path)
    except Resolver404:
        return None
    if match.args or match.kwargs:
        return None
    return match.view_name or ""


def missing_rows(pages: list[Any]) -> tuple[list[tuple[str, str, str]], dict[str, int]]:
    """``(path, title, description)`` of each page without a row, and why others were left."""
    from karni_site.checks_seo import PLACEHOLDER_DESCRIPTION
    from karni_site.models import PageSeo

    have_path = set(PageSeo.objects.exclude(path="").values_list("path", flat=True))
    have_route = set(PageSeo.objects.exclude(route="").values_list("route", flat=True))
    rows: list[tuple[str, str, str]] = []
    left = {"has a row": 0, "not indexed": 0, "no title": 0, "takes arguments": 0}
    for page in sorted(pages, key=lambda p: p.path):
        route = _static_route(page.path.split("?")[0]) if "?" not in page.path else None
        if "?" in page.path or route is None:
            left["takes arguments"] += 1
        elif not page.indexable:
            left["not indexed"] += 1
        elif page.path in have_path or (route and route in have_route):
            left["has a row"] += 1
        elif not (page.title or "").strip():
            left["no title"] += 1
        else:
            description = " ".join((page.description or "").split())
            if description == PLACEHOLDER_DESCRIPTION:
                description = ""
            rows.append((page.path, " ".join((page.title or "").split()), description))
    return rows, left


class Command(BaseCommand):
    help = (
        "Write a 'Page titles and descriptions' row for every page that has none, from the "
        "title and description its template gives. Rows that exist are never changed."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run", action="store_true", help="List the rows and write nothing."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        from django.apps import apps

        from karni_site.models import PageSeo

        if not apps.is_installed("karni_site"):
            self.stdout.write("karni_site_seo_seed: karni_site is not in INSTALLED_APPS.")
            return
        dry = bool(options.get("dry_run"))
        rows: list[tuple[str, str, str]] = []
        left: dict[str, int] = {}
        try:
            with transaction.atomic():
                crawl, _errors = render_pages()
                pages = [page for page in crawl.pages.values() if page.html]
                rows, left = missing_rows(pages)
                if not dry:
                    for path, title, description in rows:
                        PageSeo.objects.create(path=path, title=title, description=description)
                else:
                    raise _DryRun
        except _DryRun:
            pass
        for path, title, _description in rows:
            self.stdout.write(f"  {path}  {title}")
        kept = ", ".join(f"{n} {why}" for why, n in left.items() if n)
        verb = "would write" if dry else "wrote"
        self.stdout.write(
            f"karni_site_seo_seed: {verb} {len(rows)} page title row(s)"
            f"{f'. Left alone: {kept}' if kept else ''}."
        )
