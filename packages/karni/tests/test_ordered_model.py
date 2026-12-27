"""``OrderedModel`` puts new rows last and ``AdminMeta.simple`` makes a list drag-sortable."""

from __future__ import annotations

import pytest
from django.contrib import admin

from karni.admin.base import build_model_admin
from karni.admin.derive import admin_meta_options, simple_options
from karni.models import OrderedModel
from tests.adminapp.models import Ranked

pytestmark = pytest.mark.django_db


def test_new_rows_go_last_and_an_explicit_position_is_kept() -> None:
    first = Ranked.objects.create(name="a")
    second = Ranked.objects.create(name="b")
    third = Ranked.objects.create(name="c", position=7)
    fourth = Ranked.objects.create(name="d")
    assert (first.position, second.position, third.position, fourth.position) == (0, 1, 7, 8)
    first.save()
    assert first.position == 0  # a saved row keeps its place


def test_ordered_model_is_abstract() -> None:
    assert OrderedModel._meta.abstract


def test_simple_sets_the_four_options_and_the_model_wins() -> None:
    options = admin_meta_options(Ranked)
    assert options == simple_options()
    assert options["karni_transfer"] is False
    assert options["ordering_field"] == "position"
    assert options["hide_ordering_field"] is True


def test_the_derived_admin_has_no_drilldown_and_no_transfer() -> None:
    site = admin.AdminSite(name="ranked")
    model_admin = build_model_admin(Ranked)(Ranked, site)
    assert model_admin.date_hierarchy is None
    assert model_admin.karni_transfer is False
    assert model_admin.ordering_field == "position"
    assert model_admin.hide_ordering_field is True
