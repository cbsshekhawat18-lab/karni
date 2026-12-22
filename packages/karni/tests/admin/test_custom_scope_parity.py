"""One row rule in the API and the admin: ``register_scope`` + ``custom:<name>`` + ``Granted()``.

The example in docs/accounts.md (*One rule for the API and the admin*). A
viewset's own ``access`` narrows the API only; the admin follows the role
grants. A rule both must follow is a registered scope that a role grants.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from karni.accounts.permissions import assign_role
from karni.accounts.roles import _custom_scopes, register_scope, sync_roles
from karni.admin.base import build_model_admin
from karni.api import Access, BaseViewSet, Granted, Where
from tests.testapp.models import Event, Venue

pytestmark = pytest.mark.django_db

ROLES = {
    "staff": {"system": True, "grants": {"*": "all"}},
    "berlin_desk": {"grants": {"testapp.event:view": "custom:berlin_events"}},
}


def berlin_events(user: Any, model: type[Any]) -> Q:
    """The events at a Berlin venue (the docs' example scope)."""
    return Q(venue__city="Berlin")


class GrantedEventViewSet(BaseViewSet):
    """The rows the user's grants reach: the admin's answer too."""

    model = Event
    access = Granted()
    auto_register = False


def _berlin_only(request: Any) -> Q:
    return Q(venue__city="Berlin")


class WhereEventViewSet(BaseViewSet):
    """A rule written on the viewset: the API follows it, the admin does not."""

    model = Event
    access = Access(read=Where(_berlin_only), write=Granted())
    auto_register = False


@pytest.fixture(autouse=True)
def _roles() -> Iterator[None]:
    register_scope("berlin_events", berlin_events)
    try:
        with override_settings(KARNI_ROLES=ROLES):
            sync_roles()
            yield
    finally:
        _custom_scopes.pop("berlin_events", None)


@pytest.fixture
def events() -> None:
    berlin = Venue.objects.create(name="Spree Hall", city="Berlin")
    paris = Venue.objects.create(name="Seine Hall", city="Paris")
    Event.objects.create(title="Berlin talk", starts_at=timezone.now(), venue=berlin)
    Event.objects.create(title="Paris talk", starts_at=timezone.now(), venue=paris)


def _desk_user(role: str = "berlin_desk") -> Any:
    user = get_user_model().objects.create_user(
        email="desk@example.com", password="a-strong-password-123", is_staff=True
    )
    assign_role(user, role)
    return user


def _api_titles(viewset: type[BaseViewSet], user: Any) -> set[str]:
    request = APIRequestFactory().get("/")
    force_authenticate(request, user=user)
    response = viewset.as_view({"get": "list"})(request)
    assert response.status_code == 200, response.data
    data = response.data
    rows = data["results"] if isinstance(data, dict) else data
    return {row["title"] for row in rows}


def _admin_titles(user: Any) -> set[str]:
    request = APIRequestFactory().get("/")
    request.user = user
    model_admin = build_model_admin(Event)(Event, AdminSite())
    return set(model_admin.get_queryset(request).values_list("title", flat=True))


def test_a_registered_scope_gives_the_api_and_the_admin_the_same_rows(events: None) -> None:
    user = _desk_user()
    assert _api_titles(GrantedEventViewSet, user) == {"Berlin talk"}
    assert _admin_titles(user) == {"Berlin talk"}


def test_a_where_on_the_viewset_narrows_the_api_only(events: None) -> None:
    # The note in docs/api.md: the admin follows the grants, not the viewset.
    user = _desk_user("staff")
    assert _api_titles(WhereEventViewSet, user) == {"Berlin talk"}
    assert _admin_titles(user) == {"Berlin talk", "Paris talk"}
