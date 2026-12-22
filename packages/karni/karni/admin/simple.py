"""Experimental. ``KARNI_ADMIN_SIMPLE``: the admin made simple for the people who run a site.

One settings dict turns it on (``karni add admin-simple`` writes
it) and holds every part of it::

    KARNI_ADMIN_SIMPLE = {
        "menu": [...],        # the side menu, a KARNI_ADMIN_MENU value in plain words
        "jobs": [...],        # the big buttons on the dashboard
        "inbox": None,        # the cards of new rows (None: every Karni.dashboard model)
        "welcome": {"title": "...", "text": "..."},
        "help": ["...", ...], # short lines under the dashboard
        "sign_in": {"title": "...", "text": "...", "picture": "<static path>", "quote": "..."},
        "add_label": "Add new {name}",
        "pages": {"get_involved": "Get involved"},  # page names (karni-site's blocks list)
        "app_list": False,    # True keeps the list of every section under the dashboard
        "date_drilldown": False,  # True keeps the year / month row above date lists
    }

``True`` is the same as ``{}``: every part with its default. A site project
starts from karni-site's ``KARNI_SITE_ADMIN_SIMPLE`` (the website's words,
pictures, menus and page titles first, the inbox, the content, the settings).

What it changes, each part through what Karni already has:

* **The side menu** is ``"menu"`` when given, else ``KARNI_ADMIN_MENU``
  (:func:`karni.admin.menu.declared_menu`). An item may name a model with a
  plain title, an icon, a query and a badge (:mod:`karni.admin.menu`).
* **The home page** is a dashboard (:func:`dashboard_context`): a welcome,
  the jobs, a card per inbox model with the number of new rows and the newest
  ones, and the help lines. It replaces the *Getting started* panel.
* **The sign-in page** shows the site's name, a welcome line and a picture
  beside the form (:func:`sign_in_context`, ``karni_admin/sign_in_layout.html``).
* **Lists** carry the menu's plain name as their heading, and no year /
  month drill-down above them (``date_drilldown``).
* **Add buttons** say ``add_label`` (``"Add new news story"``).
* **Colours** are the design tokens (``var(--karni-color-*)``), which come
  from the project's ``karni-theme.css`` (``KARNI_THEME_CSS``): the design's
  palette, with no colour written here (``karni/admin-simple.css``).

"New rows" of a model (:func:`new_filter`): the inbox entry's own
``filter``, else the first state its ``Karni.dashboard`` counts, when it counts
by a ``StateField`` (a form's ``status = "new"``), else the rows of the last
``new_days`` days, else every row. Every count reads the model admin's own queryset, so a
user sees only the rows the row scope lets them see.

Override / escape hatch: leave any key out for its default, set
``KARNI_ADMIN_SIMPLE = None`` to turn it off, or replace the templates
``karni_admin/includes/simple_dashboard.html`` and
``karni_admin/sign_in_layout.html``.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable, Mapping
from typing import Any, Final
from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import FieldError, ValidationError
from django.http import HttpRequest, HttpResponse
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

__all__ = [
    "DEFAULTS",
    "SETTING",
    "bad_filters",
    "config",
    "dashboard_context",
    "enabled",
    "inbox_spec",
    "install",
    "new_filter",
    "new_rows",
    "preset_menu",
    "preset_problems",
    "sign_in_context",
    "unknown_models",
]

#: The setting that turns the simple admin on and holds every part of it.
SETTING: Final = "KARNI_ADMIN_SIMPLE"

#: Every key, with its default. A key the project leaves out takes this value.
DEFAULTS: Final[Mapping[str, Any]] = {
    "menu": None,
    "jobs": None,
    "inbox": None,
    "welcome": {"title": "", "text": ""},
    "help": [],
    "sign_in": {"title": "", "text": "", "picture": "", "quote": ""},
    "add_label": "Add new {name}",
    "pages": {},
    "app_list": False,
    "date_drilldown": False,
}

#: The template the sign-in page extends while the simple admin is on.
SIGN_IN_LAYOUT: Final = "karni_admin/sign_in_layout.html"
#: The stylesheet of the dashboard and the sign-in page (design tokens only).
STYLESHEET: Final = "karni/admin-simple.css"

_JOB_KEYS: Final = frozenset({"title", "icon", "model", "action", "query", "url"})
_INBOX_KEYS: Final = frozenset({"model", "title", "icon", "filter"})
_ACTIONS: Final = ("list", "add")
#: Jobs made when ``"jobs"`` is ``None``: an "Add new" button per model of the project.
_DEFAULT_JOBS_MAX: Final = 8
#: The newest rows a card lists.
_CARD_ROWS: Final = 4
_INSTALLED: Final = "_karni_simple_installed"
#: What a filter that does not fit its model raises.
_FILTER_ERRORS: Final = (FieldError, ValidationError, ValueError, TypeError)


def enabled() -> bool:
    """Whether the simple admin is on: ``KARNI_ADMIN_SIMPLE`` is ``True`` or a dict."""
    value = getattr(settings, SETTING, None)
    return value is True or isinstance(value, Mapping)


def config() -> dict[str, Any] | None:
    """The setting with every default filled in, or ``None`` when it is off.

    ``welcome`` and ``sign_in`` merge key by key over their defaults, so a
    project sets only the line it changes.
    """
    value = getattr(settings, SETTING, None)
    if value is True:
        value = {}
    if not isinstance(value, Mapping):
        return None
    merged = {**DEFAULTS, **value}
    for key in ("welcome", "sign_in"):
        merged[key] = {**DEFAULTS[key], **(value.get(key) or {})}
    return merged


def preset_menu() -> Any:
    """The simple admin's ``"menu"``, or ``None`` (off, or no menu of its own)."""
    found = config()
    return None if found is None else found.get("menu")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _mapping_problems(
    where: str, value: Any, keys: frozenset[str], *, texts: tuple[str, ...] = ()
) -> list[str]:
    if not isinstance(value, Mapping):
        return [f"{where} = {value!r} must be a mapping with keys {sorted(keys)}"]
    problems: list[str] = []
    extra = sorted(set(value) - keys)
    if extra:
        problems.append(f"{where} has keys {extra}, and takes {sorted(keys)}")
    for key in texts:
        if key in value and not isinstance(value[key], str):
            problems.append(f"{where}[{key!r}] = {value[key]!r} must be text")
    return problems


def _job_problems(where: str, job: Any) -> list[str]:
    problems = _mapping_problems(
        where, job, _JOB_KEYS, texts=("title", "icon", "model", "query", "url")
    )
    if problems and not isinstance(job, Mapping):
        return problems
    if not _text(job.get("title")):
        problems.append(f"{where} needs a title, the button's words")
    if bool(job.get("model")) == bool(job.get("url")):
        problems.append(f"{where} needs a 'model' ('app.ModelName') or a 'url', one of the two")
    if job.get("action", "list") not in _ACTIONS:
        problems.append(f"{where}['action'] = {job.get('action')!r} must be 'list' or 'add'")
    return problems


def _inbox_problems(where: str, entry: Any) -> list[str]:
    if isinstance(entry, str):
        return [] if entry.count(".") == 1 else [f"{where} = {entry!r} must be 'app.ModelName'"]
    problems = _mapping_problems(where, entry, _INBOX_KEYS, texts=("model", "title", "icon"))
    if problems and not isinstance(entry, Mapping):
        return problems
    if not isinstance(entry.get("model"), str) or entry["model"].count(".") != 1:
        problems.append(f"{where} needs a 'model' ('app.ModelName')")
    if "filter" in entry and not (isinstance(entry["filter"], Mapping) and entry["filter"]):
        problems.append(f'{where}["filter"] must be a non-empty dict, e.g. {{"status": "new"}}')
    return problems


def preset_problems(value: Any) -> list[str]:
    """What is wrong with the shape of a ``KARNI_ADMIN_SIMPLE`` value, one line each.

    Settings validation reports these at startup. Labels that name no
    installed model, and a filter the model cannot apply, are system checks
    instead (``karni.W303``, ``karni.W304``).
    """
    from karni.admin.menu import menu_problems

    if value is None or value is True or value is False:
        return []
    if not isinstance(value, Mapping):
        return [f"{SETTING} = {value!r} must be None, True or a dict (docs/admin.md)"]
    problems: list[str] = []
    extra = sorted(set(value) - set(DEFAULTS))
    if extra:
        problems.append(f"{SETTING} has keys {extra}, and takes {sorted(DEFAULTS)}")
    problems += menu_problems(value.get("menu"), name=f"{SETTING}['menu']")
    jobs = value.get("jobs")
    if jobs is not None:
        if not isinstance(jobs, list | tuple):
            problems.append(f"{SETTING}['jobs'] must be a list of jobs or None")
        else:
            for index, job in enumerate(jobs):
                problems += _job_problems(f"{SETTING}['jobs'][{index}]", job)
    inbox = value.get("inbox")
    if inbox is not None:
        if not isinstance(inbox, list | tuple):
            problems.append(f"{SETTING}['inbox'] must be a list of model labels or None")
        else:
            for index, entry in enumerate(inbox):
                problems += _inbox_problems(f"{SETTING}['inbox'][{index}]", entry)
    problems += _mapping_problems(
        f"{SETTING}['welcome']",
        value.get("welcome", {}),
        frozenset(DEFAULTS["welcome"]),
        texts=tuple(DEFAULTS["welcome"]),
    )
    problems += _mapping_problems(
        f"{SETTING}['sign_in']",
        value.get("sign_in", {}),
        frozenset(DEFAULTS["sign_in"]),
        texts=tuple(DEFAULTS["sign_in"]),
    )
    lines = value.get("help", [])
    if not isinstance(lines, list | tuple) or not all(isinstance(line, str) for line in lines):
        problems.append(f"{SETTING}['help'] must be a list of lines of text")
    label = value.get("add_label", "")
    try:
        usable = isinstance(label, str) and isinstance(label.format(name="x"), str)
    except (KeyError, IndexError, ValueError, AttributeError):
        usable = False  # another placeholder, or a lone brace: every list would fail
    if not usable:
        problems.append(
            f"{SETTING}['add_label'] = {label!r} must be text whose only placeholder is "
            "{name}, e.g. 'Add new {name}'"
        )
    pages = value.get("pages", {})
    if not isinstance(pages, Mapping) or not all(
        isinstance(key, str) and isinstance(name, str) for key, name in pages.items()
    ):
        problems.append(f"{SETTING}['pages'] must map a page's key to its name")
    for key in ("app_list", "date_drilldown"):
        if not isinstance(value.get(key, False), bool):
            problems.append(f"{SETTING}[{key!r}] must be True or False")
    return problems


def _model(label: str) -> Any:
    """The installed model ``label`` names (the one in use, when it is swapped)."""
    from django.apps import apps

    from karni.admin.menu import in_use_label

    try:
        return apps.get_model(in_use_label(label))
    except (LookupError, ValueError):
        return None


def _inbox_labels(found: Mapping[str, Any]) -> list[str]:
    return [
        entry if isinstance(entry, str) else str(entry.get("model", ""))
        for entry in found.get("inbox") or ()
    ]


def unknown_models() -> list[str]:
    """The model labels of ``"jobs"`` and ``"inbox"`` that name no installed model."""
    found = config()
    if found is None or preset_problems(getattr(settings, SETTING, None)):
        return []
    labels = [str(job["model"]) for job in found.get("jobs") or () if job.get("model")]
    labels += _inbox_labels(found)
    unknown: list[str] = []
    for label in labels:
        if _model(label) is None and label not in unknown:
            unknown.append(label)
    return unknown


def bad_filters() -> list[tuple[str, str]]:
    """Each ``"inbox"`` entry whose ``filter`` its model cannot apply: the label and why.

    Building the query is enough to tell: nothing is read from the database.
    """
    found = config()
    if found is None or preset_problems(getattr(settings, SETTING, None)):
        return []
    bad: list[tuple[str, str]] = []
    for entry in found.get("inbox") or ():
        model = _model(str(entry["model"])) if isinstance(entry, Mapping) else None
        if model is None or not entry.get("filter"):
            continue
        try:
            model._base_manager.filter(**entry["filter"])
        except _FILTER_ERRORS as exc:
            bad.append((str(entry["model"]), str(exc)))
    return bad


def inbox_spec(model: Any) -> dict[str, Any] | None:
    """The model's normalized ``Karni.dashboard``, or ``None`` (none, or one that cannot work).

    A declaration that cannot work is ``karni check``'s ``E133``: the admin
    leaves the model out of the inbox instead of failing the page.
    """
    from karni.dashboard import dashboard_spec
    from karni.exceptions import KarniImproperlyConfigured

    try:
        return dashboard_spec(model)
    except KarniImproperlyConfigured:
        return None


def new_filter(model: Any, explicit: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The lookups that select the model's new rows (see the module's docstring)."""
    from karni.fields import StateField

    if explicit:
        return dict(explicit)
    spec = inbox_spec(model)
    if spec is None:
        return {}
    by = model._meta.get_field(spec["by"]) if spec["by"] else None
    if isinstance(by, StateField) and spec["values"]:
        # A state machine has a first state. A plain choice or a yes-or-no has no "new" value.
        return {spec["by"]: spec["values"][0]}
    if spec["date_field"] and spec["new_days"]:
        since = timezone.localtime(timezone.now() - datetime.timedelta(days=spec["new_days"]))
        day = since.replace(hour=0, minute=0, second=0, microsecond=0)
        field = model._meta.get_field(spec["date_field"])
        timed = field.get_internal_type() == "DateTimeField"
        return {f"{spec['date_field']}__gte": day.isoformat() if timed else str(day.date())}
    return {}


def _model_admin(model: Any) -> Any:
    from karni.scoping import admin_site

    return admin_site()._registry.get(model)


def _rows(request: HttpRequest, model: Any, lookups: Mapping[str, Any]) -> Any:
    """The rows the user may see in the model's admin, filtered, or ``None`` (no admin or view)."""
    model_admin = _model_admin(model)
    if model_admin is None or not model_admin.has_view_or_change_permission(request):
        return None
    return model_admin.get_queryset(request).filter(**lookups)


def new_rows(request: HttpRequest, model: Any, explicit: Mapping[str, Any] | None = None) -> int:
    """How many new rows of ``model`` the user may see (``0`` without view rights)."""
    rows = _rows(request, model, new_filter(model, explicit))
    return 0 if rows is None else int(rows.count())


def _admin_url(model: Any, view: str, query: str = "", *args: Any) -> str | None:
    from karni.scoping import admin_site

    opts = model._meta
    try:
        url = reverse(f"{admin_site().name}:{opts.app_label}_{opts.model_name}_{view}", args=args)
    except NoReverseMatch:
        return None
    return f"{url}?{query}" if query else url


def _job(request: HttpRequest, job: Mapping[str, Any]) -> dict[str, Any] | None:
    """One button for this user, or ``None`` when they may not take the job."""
    if job.get("url"):
        return {"title": job["title"], "icon": job.get("icon", ""), "url": job["url"]}
    model = _model(str(job["model"]))
    model_admin = _model_admin(model) if model is not None else None
    if model_admin is None:
        return None
    if job.get("action", "list") == "add":
        allowed = model_admin.has_add_permission(request)
        url = _admin_url(model, "add", job.get("query", ""))
    else:
        allowed = model_admin.has_view_or_change_permission(request)
        url = _admin_url(model, "changelist", job.get("query", ""))
    if not allowed or url is None:
        return None
    return {"title": job["title"], "icon": job.get("icon", ""), "url": url}


def _default_jobs(request: HttpRequest, add_label: str) -> list[dict[str, Any]]:
    """An "Add new" button per model of the project's own apps the user may add to."""
    from karni.testing._source import project_app_configs

    jobs: list[dict[str, Any]] = []
    for config_ in project_app_configs(skip_apps=False):
        for model in config_.get_models():
            model_admin = _model_admin(model)
            if model_admin is None or not model_admin.has_add_permission(request):
                continue
            url = _admin_url(model, "add")
            if url is None:
                continue
            title = add_label.format(name=model._meta.verbose_name)
            jobs.append({"title": title, "icon": "add", "url": url})
            if len(jobs) == _DEFAULT_JOBS_MAX:
                return jobs
    return jobs


def _inbox_entries(found: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The inbox as mappings: the setting's entries, or every model with ``Karni.dashboard``."""
    from django.apps import apps

    declared = found.get("inbox")
    if declared is None:
        dashboards = [model for model in apps.get_models() if inbox_spec(model) is not None]
        dashboards.sort(key=lambda model: (inbox_spec(model) or {}).get("order", 0))
        return [{"model": model._meta.label} for model in dashboards]
    return [{"model": entry} if isinstance(entry, str) else dict(entry) for entry in declared]


def _query(lookups: Mapping[str, Any]) -> str:
    """The list's query string for ``lookups`` (a plain field name filters ``__exact``)."""
    return urlencode({(k if "__" in k else f"{k}__exact"): v for k, v in lookups.items()})


def _when(value: Any) -> str:
    """A row's date for people: a day, with the time when it has one."""
    if value is None:
        return ""
    if isinstance(value, datetime.datetime):
        return date_format(timezone.template_localtime(value), "j M Y, H:i")
    return date_format(value, "j M Y")


def _card(request: HttpRequest, entry: Mapping[str, Any]) -> dict[str, Any] | None:
    model = _model(str(entry["model"]))
    if model is None:
        return None
    lookups = new_filter(model, entry.get("filter"))
    try:
        rows = _rows(request, model, lookups)
    except _FILTER_ERRORS:
        return None  # karni.W304 says why: the home page must open all the same
    if rows is None:
        return None
    spec = inbox_spec(model) or {}
    date_field = spec.get("date_field")
    newest = rows.order_by(f"-{date_field}" if date_field else "-pk")[:_CARD_ROWS]
    plural = str(model._meta.verbose_name_plural)
    return {
        "title": entry.get("title") or _("New %(plural)s") % {"plural": plural},
        "icon": entry.get("icon") or "inbox",
        "count": rows.count(),
        "url": _admin_url(model, "changelist", _query(lookups)),
        "rows": [
            {
                "label": str(row),
                "when": _when(getattr(row, date_field)) if date_field else "",
                "url": _admin_url(model, "change", "", row.pk),
            }
            for row in newest
        ],
    }


def dashboard_context(request: HttpRequest) -> dict[str, Any] | None:
    """The home page's dashboard for ``request``, or ``None`` while the simple admin is off."""
    found = config()
    if found is None:
        return None
    declared = found.get("jobs")
    if declared is None:
        jobs = _default_jobs(request, found["add_label"])
    else:
        jobs = [job for job in (_job(request, item) for item in declared) if job is not None]
    cards = [card for card in map(lambda e: _card(request, e), _inbox_entries(found)) if card]
    return {
        "welcome": found["welcome"],
        "jobs": jobs,
        "inbox": cards,
        "help": list(found["help"]),
        "app_list": found["app_list"],
        "stylesheet": STYLESHEET,
    }


def _picture_url(picture: str) -> str:
    if not picture or picture.startswith(("/", "http://", "https://")):
        return picture
    from django.templatetags.static import static

    return static(picture)


def sign_in_context(request: HttpRequest) -> dict[str, Any] | None:
    """The sign-in page's words and picture, or ``None`` while the simple admin is off.

    The picture is ``sign_in["picture"]`` (a static path or a URL), else
    unfold's own ``UNFOLD["LOGIN"]["image"]``, which the page passes as
    ``login_image``.
    """
    found = config()
    if found is None:
        return None
    sign_in = found["sign_in"]
    return {
        "layout": SIGN_IN_LAYOUT,
        "title": sign_in["title"],
        "text": sign_in["text"],
        "picture": _picture_url(sign_in["picture"]),
        "quote": sign_in["quote"],
        "stylesheet": STYLESHEET,
    }


def add_label(verbose_name: str) -> str | None:
    """The words of an "Add" button while the simple admin is on, else ``None``."""
    found = config()
    if found is None:
        return None
    return str(found["add_label"]).format(name=verbose_name)


def install(site: Any) -> None:
    """Give ``site`` the dashboard and the sign-in page's context. Idempotent.

    Both read the setting on every request, so it can change in tests. Call
    it after :func:`karni.admin.guide.install`, whose panel it hides.
    """
    if getattr(site, _INSTALLED, False):
        return
    setattr(site, _INSTALLED, True)
    index: Callable[..., HttpResponse] = site.index
    login: Callable[..., HttpResponse] = site.login

    def index_simple(
        request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        extra = dict(extra_context or {})
        simple = dashboard_context(request)
        if simple is not None:
            extra.setdefault("karni_simple", simple)
            extra.setdefault("karni_guide", None)  # the dashboard replaces the panel
        return index(request, extra)

    def login_simple(
        request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        extra = dict(extra_context or {})
        sign_in = sign_in_context(request)
        if sign_in is not None:
            extra.setdefault("karni_sign_in", sign_in)
        return login(request, extra)

    site.index = index_simple
    site.login = login_simple
