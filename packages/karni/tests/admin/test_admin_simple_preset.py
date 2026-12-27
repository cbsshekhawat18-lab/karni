"""``KARNI_ADMIN_SIMPLE``: the admin made simple from one settings dict (site report 4, item 11).

Plain words in the side menu (and as the list's heading), badges of new rows,
the ``@inbox`` group, a dashboard of jobs and new rows in place of the guide,
a sign-in page with the site's own words and picture, "Add new" buttons, and
the checks that catch a bad dict. Small invented fixtures: the test apps'
widgets and orders (``Karni.dashboard`` with a draft state).
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core import checks
from django.test import Client, RequestFactory, override_settings
from django.utils import timezone

from karni.admin.menu import sidebar_navigation
from karni.admin.simple import new_rows, preset_problems
from karni.checks import check_admin_menu
from karni.conf import karni_settings
from karni.conf.validation import validate_settings
from tests.adminapp.models import Widget
from tests.aggregateapp.models import Product
from tests.lifecycleapp.models import Order

pytestmark = pytest.mark.django_db

MENU = [
    {
        "title": "Work",
        "icon": "work",
        "items": [
            {"model": "adminapp.Widget", "title": "Things we make", "icon": "build"},
            {"model": "adminapp.Gizmo", "query": "o=1"},
        ],
    },
    {"title": "Inbox", "icon": "inbox", "items": ["@inbox"]},
]

PRESET: dict[str, Any] = {
    "menu": MENU,
    "jobs": [
        {
            "title": "Add a thing we make",
            "icon": "add",
            "model": "adminapp.Widget",
            "action": "add",
        },
        {"title": "See the orders", "model": "lifecycleapp.Order"},
        {"title": "Read the handbook", "url": "/handbook/"},
    ],
    "welcome": {"title": "Hello, team"},
    "help": ["Press Save to publish a change."],
    "sign_in": {"text": "Sign in to look after the workshop.", "picture": "img/door.jpg"},
}


def _root() -> Any:
    return get_user_model().objects.create_superuser(
        email="root@example.com", password="pw-123456-simple"
    )


def _orders() -> None:
    Order.objects.create(title="First draft")
    Order.objects.create(title="Second draft")
    Order.objects.create(title="Done").transition("status", "confirmed")


def _client(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def test_the_menu_speaks_plain_words_and_counts_new_rows() -> None:
    _orders()
    request = RequestFactory().get("/admin/")
    request.user = _root()
    with override_settings(KARNI_ADMIN_SIMPLE=PRESET):
        groups = {group["title"]: group["items"] for group in sidebar_navigation(request)}
        assert new_rows(request, Order) == 2  # the first open state: draft
    things, gizmos = groups["Work"]
    assert (things["title"], things["icon"]) == ("Things we make", "build")
    assert gizmos["link"].endswith("/adminapp/gizmo/?o=1") and gizmos["icon"] == "work"
    inbox = [item for item in groups["Inbox"] if item["link"].endswith("/lifecycleapp/order/")]
    assert inbox and inbox[0]["badge"] == 2
    assert "badge" not in things  # only what the inbox or "badge": True marks


def test_the_lists_heading_is_the_menus_plain_name_with_no_date_drilldown() -> None:
    client = _client(_root())
    before = client.get("/admin/adminapp/widget/")
    assert before.context["cl"].date_hierarchy  # a date row above the list, by default
    with override_settings(KARNI_ADMIN_SIMPLE=PRESET):
        response = client.get("/admin/adminapp/widget/")
    assert '<h1 class="karni-plain-title">Things we make</h1>' in response.content.decode()
    assert response.context["cl"].date_hierarchy is None
    assert "Things we make" not in before.content.decode()
    with override_settings(KARNI_ADMIN_SIMPLE={**PRESET, "date_drilldown": True}):
        assert client.get("/admin/adminapp/widget/").context["cl"].date_hierarchy


def test_the_home_page_is_a_dashboard_of_jobs_and_new_rows_instead_of_the_guide() -> None:
    _orders()
    client = _client(_root())
    with override_settings(KARNI_ADMIN_SIMPLE=PRESET):
        response = client.get("/admin/")
    simple = response.context["karni_simple"]
    assert [job["title"] for job in simple["jobs"]] == [
        "Add a thing we make",
        "See the orders",
        "Read the handbook",
    ]
    assert simple["jobs"][0]["url"].endswith("/adminapp/widget/add/")
    card = next(card for card in simple["inbox"] if card["url"].startswith("/admin/lifecycleapp/"))
    assert card["count"] == 2 and card["url"].endswith("?status__exact=draft")
    assert sorted(row["label"] for row in card["rows"]) == ["First draft", "Second draft"]
    html = response.content.decode()
    assert "Hello, team" in html and "Press Save to publish a change." in html
    assert "karni/admin-simple.css" in html
    assert response.context["karni_guide"] is None and "Getting started" not in html
    assert "Getting started" in client.get("/admin/").content.decode()  # off: the guide


def test_a_user_sees_only_the_jobs_and_cards_their_rights_open() -> None:
    _orders()
    clerk = get_user_model().objects.create_user(
        email="clerk@example.com", password="pw-123456-simple", is_staff=True
    )
    with override_settings(KARNI_ADMIN_SIMPLE=PRESET):
        simple = _client(clerk).get("/admin/").context["karni_simple"]
    assert [job["title"] for job in simple["jobs"]] == ["Read the handbook"]  # a plain link
    assert simple["inbox"] == []


def test_without_jobs_every_project_model_gets_an_add_new_button() -> None:
    with override_settings(KARNI_ADMIN_SIMPLE=True):
        simple = _client(_root()).get("/admin/").context["karni_simple"]
    assert simple["jobs"] and all(job["title"].startswith("Add new ") for job in simple["jobs"])


def test_an_inbox_entry_names_its_own_filter_and_title() -> None:
    _orders()
    preset = {
        "inbox": [
            {"model": "lifecycleapp.Order", "title": "Done", "filter": {"status": "confirmed"}}
        ]
    }
    with override_settings(KARNI_ADMIN_SIMPLE=preset):
        simple = _client(_root()).get("/admin/").context["karni_simple"]
    assert [(card["title"], card["count"]) for card in simple["inbox"]] == [("Done", 1)]


def test_add_buttons_say_add_new() -> None:
    client = _client(_root())
    with override_settings(KARNI_ADMIN_SIMPLE=True):
        assert "Add new widget" in client.get("/admin/adminapp/widget/").content.decode()
    page = client.get("/admin/adminapp/widget/").content.decode()
    assert "Add widget" in page and "Add new widget" not in page


def test_the_sign_in_page_names_the_site_with_its_own_words_and_picture() -> None:
    with override_settings(KARNI_ADMIN_SIMPLE=PRESET):
        page = Client().get("/admin/login/").content.decode()
    assert "karni-sign-in-card" in page
    assert "Welcome back" in page and "Sign in to look after the workshop." in page
    assert 'src="/static/img/door.jpg"' in page
    assert 'id="login-form"' in page  # unfold's own form, unchanged
    plain = Client().get("/admin/login/").content.decode()
    assert "karni-sign-in-card" not in plain and 'id="login-form"' in plain


@pytest.mark.parametrize(
    ("value", "says"),
    [
        ("yes", "must be None, True or a dict"),
        ({"colours": {}}, "has keys ['colours']"),
        ({"jobs": [{"title": "x"}]}, "needs a 'model'"),
        ({"jobs": [{"title": "x", "model": "a.B", "action": "edit"}]}, "must be 'list' or 'add'"),
        ({"inbox": ["contact"]}, "must be 'app.ModelName'"),
        ({"menu": [{"title": "x", "items": [{"title": "no model"}]}]}, "['model']"),
        ({"sign_in": {"logo": "x"}}, "has keys ['logo']"),
        ({"help": "one line"}, "a list of lines"),
        ({"add_label": "New {thing}"}, "only placeholder is {name}"),
        ({"add_label": "New {"}, "only placeholder is {name}"),
    ],
)
def test_a_malformed_dict_fails_startup_validation(value: Any, says: str) -> None:
    assert any(says in problem for problem in preset_problems(value))
    namespace: dict[str, Any] = {"SECRET_KEY": "x" * 50}
    karni_settings(namespace, env_name="dev")
    namespace["KARNI_ADMIN_SIMPLE"] = value
    with pytest.raises(Exception, match="KARNI_ADMIN_SIMPLE"):
        validate_settings(namespace)


def test_a_model_that_is_not_installed_is_w303_and_a_menu_label_w301() -> None:
    preset = {
        "jobs": [{"title": "Typo", "model": "adminapp.Widgt"}],
        "inbox": ["website.Contact"],
        "menu": [{"title": "x", "items": [{"model": "adminap.Widget"}]}],
    }
    with override_settings(KARNI_ADMIN_SIMPLE=preset):
        found = check_admin_menu()
    assert [(m.id, m.level) for m in found] == [
        ("karni.W303", checks.WARNING),
        ("karni.W303", checks.WARNING),
        ("karni.W301", checks.WARNING),
    ]
    assert "KARNI_ADMIN_SIMPLE['menu']" in found[2].msg
    with override_settings(KARNI_ADMIN_SIMPLE=PRESET):
        assert check_admin_menu() == []


def test_the_dicts_menu_replaces_karni_admin_menu_and_none_turns_it_all_off() -> None:
    request = RequestFactory().get("/admin/")
    request.user = _root()
    other = [{"title": "Elsewhere", "items": ["adminapp.Widget"]}]
    with override_settings(KARNI_ADMIN_MENU=other, KARNI_ADMIN_SIMPLE=PRESET):
        assert [group["title"] for group in sidebar_navigation(request)][:2] == ["Work", "Inbox"]
    with override_settings(KARNI_ADMIN_MENU=other, KARNI_ADMIN_SIMPLE=None):
        assert sidebar_navigation(request)[0]["title"] == "Elsewhere"
    assert Widget._meta.verbose_name == "widget"


def test_a_swapped_model_is_found_under_the_label_the_menu_was_written_with() -> None:
    preset = {
        "menu": [{"title": "Settings", "items": [{"model": "auth.User", "title": "Logins"}]}],
        "jobs": [{"title": "Add a login", "model": "auth.User", "action": "add"}],
    }
    root = _root()
    request = RequestFactory().get("/admin/")
    request.user = root
    with override_settings(KARNI_ADMIN_SIMPLE=preset):
        response = _client(root).get("/admin/")
        settings_group = sidebar_navigation(request)[0]
        assert check_admin_menu() == []
    assert [item["title"] for item in settings_group["items"]] == ["Logins"]
    assert response.context["karni_simple"]["jobs"][0]["url"].endswith("/karni_accounts/user/add/")


def test_an_inbox_filter_the_model_cannot_apply_is_w304_and_the_home_page_still_opens() -> None:
    preset = {
        "inbox": [
            {"model": "lifecycleapp.Order", "filter": {"stage": "new"}},
            {"model": "lifecycleapp.Order", "title": "Drafts", "filter": {"status": "draft"}},
        ]
    }
    client = _client(_root())
    with override_settings(KARNI_ADMIN_SIMPLE=preset):
        found = check_admin_menu()
        response = client.get("/admin/")
    assert [m.id for m in found] == ["karni.W304"] and "stage" in found[0].msg
    assert response.status_code == 200
    assert [card["title"] for card in response.context["karni_simple"]["inbox"]] == ["Drafts"]


@pytest.mark.parametrize("date_field", ["created_at", "launched_on"])
def test_a_model_counted_by_a_yes_or_no_shows_its_last_days_and_its_list_opens(
    monkeypatch: pytest.MonkeyPatch, date_field: str
) -> None:
    """A yes-or-no has no "new" value to guess: the last days, by a time or by a day."""
    dashboard = {"by": "featured", "date_field": date_field}
    monkeypatch.setattr(
        Product, "Karni", type("Karni", (), {"dashboard": dashboard}), raising=False
    )
    today = timezone.localdate()
    Product.objects.create(name="Lamp", launched_on=today)
    old = Product.objects.create(name="Chair", launched_on=today - datetime.timedelta(days=30))
    Product.objects.filter(pk=old.pk).update(
        created_at=timezone.now() - datetime.timedelta(days=30)
    )
    client = _client(_root())
    with override_settings(KARNI_ADMIN_SIMPLE={"inbox": ["aggregateapp.Product"]}):
        response = client.get("/admin/")
        card = response.context["karni_simple"]["inbox"][0]
        listed = client.get(card["url"])
    assert (card["count"], [row["label"] for row in card["rows"]]) == (1, ["Lamp"])
    assert (":" in card["rows"][0]["when"]) == (date_field == "created_at")  # a day has no time
    assert listed.status_code == 200 and listed.context["cl"].result_count == 1
