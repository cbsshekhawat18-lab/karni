"""Choosing an owner: ``GET /<resource>/owners/`` and ``x-karni-owner`` (Access(assign=...))."""

from __future__ import annotations

from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from karni.api import Authenticated, Can, HasRole, Owned
from karni.api.access import owner_candidates
from karni.testing.schema import generate_schema
from tests.rulesapp import viewsets

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.rulesapp.urls")]


def _user(email: str, *roles: str, **extra: Any) -> Any:
    user = get_user_model().objects.create_user(email=email, password="x-Password-1", **extra)
    for role in roles:
        user.groups.add(Group.objects.get_or_create(name=role)[0])
    return user


def _client(user: Any) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def _emails(response: Any) -> list[str]:
    assert response.status_code == 200, response.content
    return sorted(row["email"] for row in response.json()["results"])


@pytest.fixture
def people() -> dict[str, Any]:
    return {
        "staff": _user("staff@example.com", "staff"),
        "ann": _user("ann@example.com", "seller", first_name="Ann", last_name="Lee"),
        "bob": _user("bob@example.com"),
        "gone": _user("gone@example.com", "seller", is_active=False),
    }


@pytest.fixture
def routed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rules viewsets as the routed ones, so the schema finds their prefixes."""
    from karni.api import routers

    router = routers.KarniRouter()
    router.register("shops", viewsets.ShopViewSet, basename="shop")
    router.register("items", viewsets.ItemViewSet, basename="item")
    router.register("purchases", viewsets.PurchaseViewSet, basename="purchase")
    monkeypatch.setattr(routers, "get_default_router", lambda: router)
    monkeypatch.setattr(routers, "_RESOLVED_ROUTERS", {routers.DEFAULT_ROUTER_FACTORY: router})


def test_a_user_who_may_assign_gets_every_active_user_who_may_own(
    people: dict[str, Any],
) -> None:
    listed = _client(people["staff"]).get("/api/shops/owners/")
    assert _emails(listed) == ["ann@example.com", "bob@example.com", "staff@example.com"]
    row = next(r for r in listed.json()["results"] if r["email"] == "ann@example.com")
    assert row == {"id": str(people["ann"].pk), "name": "Ann Lee", "email": "ann@example.com"}


def test_anyone_else_gets_themselves_only(people: dict[str, Any]) -> None:
    assert _emails(_client(people["bob"]).get("/api/shops/owners/")) == ["bob@example.com"]


def test_search_and_ids_narrow_the_list(people: dict[str, Any]) -> None:
    staff = _client(people["staff"])
    assert _emails(staff.get("/api/shops/owners/?search=lee")) == ["ann@example.com"]
    chosen = f"{people['bob'].pk},not-an-id"
    assert _emails(staff.get(f"/api/shops/owners/?id__in={chosen}")) == ["bob@example.com"]


def test_the_field_must_be_an_owner_field(people: dict[str, Any]) -> None:
    staff = _client(people["staff"])
    assert staff.get("/api/shops/owners/?field=name").status_code == 400
    assert staff.get("/api/shops/owners/?field=owner").status_code == 200


def test_a_resource_without_assign_has_no_owner_choices(people: dict[str, Any]) -> None:
    assert _client(people["staff"]).get("/api/items/owners/").status_code == 404


def test_the_candidates_follow_the_create_gate(people: dict[str, Any]) -> None:
    users = get_user_model().objects.filter(is_active=True)

    def emails(predicate: Any) -> list[str]:
        narrowed = owner_candidates(predicate)
        found = users if narrowed is None else users.filter(narrowed).distinct()
        return sorted(found.values_list("email", flat=True))

    assert owner_candidates(Authenticated()) is None
    assert owner_candidates(Owned("owner") | HasRole("staff")) is None
    assert emails(HasRole("seller")) == ["ann@example.com"]
    assert emails(HasRole("seller") | HasRole("staff")) == [
        "ann@example.com",
        "staff@example.com",
    ]
    assert emails(Authenticated() & HasRole("staff")) == ["staff@example.com"]


def test_a_granted_create_lists_the_roles_that_grant_it(
    people: dict[str, Any], settings: Any
) -> None:
    from karni.accounts.roles import sync_roles

    settings.KARNI_ROLES = {
        "staff": {"name": "Staff", "system": True, "grants": {"*": "all"}},
        "seller": {"name": "Seller", "grants": {"rulesapp.shop:*": "own"}},
        "reader": {"name": "Reader", "grants": {"rulesapp.shop:view": "all"}},
    }
    sync_roles()
    _user("reader@example.com", "reader")
    users = get_user_model().objects.filter(is_active=True)
    narrowed = owner_candidates(Can("rulesapp.shop:add"))
    assert narrowed is not None
    found = sorted(users.filter(narrowed).distinct().values_list("email", flat=True))
    assert found == ["ann@example.com", "staff@example.com"]  # never the reader


def test_the_schema_names_the_owner_choices(routed: None) -> None:
    schema = generate_schema("tests.rulesapp.urls")
    owner = schema["components"]["schemas"]["RulesappShop"]["properties"]["owner"]
    assert owner["x-karni-owner"] == {"resource": "shops", "field": "owner"}
    buyer = schema["components"]["schemas"]["RulesappPurchase"]["properties"]["buyer"]
    assert buyer["x-karni-owner"] == {"resource": "purchases", "field": "buyer"}
    assert "/api/shops/owners/" in schema["paths"]
    assert "/api/items/owners/" not in schema["paths"]
    listed = schema["paths"]["/api/shops/owners/"]["get"]
    assert {p["name"] for p in listed["parameters"]} >= {"field", "search", "id__in"}


def test_an_import_row_with_a_blank_owner_is_the_importers(
    routed: None, people: dict[str, Any]
) -> None:
    """A required owner field may be blank in a file, as in a create through the API."""
    from karni.transfer.imports import Importer
    from tests.rulesapp.models import Shop
    from tests.transfer.conftest import api_request

    importer = Importer(Shop, api_request("post", "/shops/import/", people["staff"]))
    rows = [["Staff shop", ""], ["Ann's shop", "ann@example.com"]]
    mapping = {"name": "name", "owner": "owner"}
    result = importer.run(["name", "owner"], rows, mapping, dry_run=False)
    assert result.created == 2, result.to_dict()
    assert Shop.objects.get(name="Staff shop").owner == people["staff"]
    assert Shop.objects.get(name="Ann's shop").owner == people["ann"]
