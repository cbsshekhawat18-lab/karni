"""manage.py karni_site_seo_seed: a page-titles row for every page that has none."""

from __future__ import annotations

from collections.abc import Iterator
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command

from karni_site.models import PageSeo

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _site(settings: Any) -> Iterator[None]:
    settings.ROOT_URLCONF = "tests.seo_seed_urls"
    yield


def seo_seed(*args: str) -> str:
    out = StringIO()
    call_command("karni_site_seo_seed", *args, stdout=out, stderr=out)
    return out.getvalue()


def test_a_row_is_written_for_each_page_from_its_template() -> None:
    out = seo_seed()
    assert "wrote 2 page title row(s)" in out
    rows = {row.path: (row.title, row.description) for row in PageSeo.objects.all()}
    assert rows["/"] == ("Visit us", "Opening hours and the way to the quay.")
    assert rows["/story/"] == ("Our story", "How the harbour began.")


def test_a_second_run_writes_nothing() -> None:
    seo_seed()
    out = seo_seed()
    assert "wrote 0 page title row(s)" in out and "2 has a row" in out
    assert PageSeo.objects.count() == 2


def test_a_row_the_client_edited_is_never_overwritten() -> None:
    PageSeo.objects.create(path="/story/", title="The harbour's story", description="Edited.")
    seo_seed()
    row = PageSeo.objects.get(path="/story/")
    assert (row.title, row.description) == ("The harbour's story", "Edited.")
    assert PageSeo.objects.count() == 2


def test_a_route_row_counts_as_a_row() -> None:
    PageSeo.objects.create(route="seoseed:story", title="Chosen")
    seo_seed()
    assert not PageSeo.objects.filter(path="/story/").exists()


def test_a_dry_run_lists_and_writes_nothing() -> None:
    out = seo_seed("--dry-run")
    assert "would write 2 page title row(s)" in out and "/story/  Our story" in out
    assert PageSeo.objects.count() == 0
