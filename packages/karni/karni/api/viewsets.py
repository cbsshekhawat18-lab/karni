"""Karni's declarative ``BaseViewSet``.

The target developer experience::

    from karni.api import Access, BaseViewSet, HasRole, Public
    from myapp.models import Event

    class EventViewSet(BaseViewSet):
        model = Event
        access = Access(read=Public(), write=HasRole("staff"))
        search_fields = ["title"]

gives working CRUD, filtering, pagination, ordering, search, access control,
expansion and OpenAPI schema — everything else is convention plus settings.

Access (ADR 0001, Decision 2): every viewset declares ``access``; see
:mod:`karni.api.access` for the vocabulary. A viewset without one denies
every request (and fails the ``viewset-access`` architecture rule).

Escape hatches (every DRF hook still applies — override any of
``get_queryset`` / ``get_serializer_class`` / ``get_permissions`` / … as
usual):

* ``serializer_class`` — an explicit serializer always wins over generation.
* ``queryset`` — replaces the ``model._default_manager.all()`` default.
* ``get_queryset()`` — may be overridden freely: ``__init_subclass__`` wraps
  it so the ``access`` read scope and expansion still apply to whatever it
  returns.
* ``get_access()`` — return a declaration computed per request.
* ``@action(..., access=HasRole("x"))`` — one action's predicate.
* ``permission_classes`` — extra DRF permissions, ANDed after the access
  gate (they can only narrow).
* ``filter_queryset_for_user`` — the row hook from
  :class:`karni.accounts.permissions.ObjectPermissionsMixin`; it receives
  the access-scoped queryset. Overriding it needs
  ``# karni: allow(access-override): <reason>``.
* ``access = Unscoped(reason=...)`` — plain DRF permissions, no row policy.
* ``expandable_fields`` — restrict/alias what ``?expand=`` may name.
* ``expand_depth`` — per-viewset override of ``KARNI_API_MAX_EXPAND_DEPTH``.
* ``auto_register`` / ``route`` — steer (or opt out of) router autodiscovery.
* ``is_read_only()`` / ``read_only_refused_actions`` — a
  viewset over an external model (``class Karni: external = True``,
  :mod:`karni.db`) answers its writes with 405 unless the model is
  ``writable``; override to decide per viewset.
* ``filter_backends`` / ``filterset_fields`` / ``search_fields`` /
  ``ordering_fields`` — standard DRF/django-filter attributes.
* ``tree_max_nodes`` / ``tree_default_depth`` / ``tree_max_depth`` /
  ``tree_top_level()`` — the tree endpoints a viewset gets
  when its model is a ``TreeModel`` (:mod:`karni.api.tree`).
* ``aggregation`` / ``get_aggregation()`` / ``aggregate_queryset()``
 : what ``GET <resource>/aggregate/`` may group and sum
  (:mod:`karni.aggregation`). The model's ``class Karni: aggregate`` is the
  default.
* ``row_actions = {"ship": RowAction(from_="paid", to="shipped", by=...)}``
 : named actions with the states and roles where each is
  legal (:mod:`karni.api.actions`); ``run_row_action()`` is what a generated
  one does.
* ``check_written_row()``: a create or an update must leave
  the row inside its own predicate's rows (``E134``); override it to skip or
  widen the check. ``Access(assign=...)`` names who may set an owner field
  to another user (``E135``).

Performance (ADR 0001, Decision 3) — every hatch is a declaration, never
silence:

* ``select_related`` / ``prefetch_related`` — hints merged into the lookups
  the optimiser derives from the serializer (:mod:`karni.api.optimizer`);
  ``optimize = False`` keeps only the hints; ``optimize_queryset()`` may be
  overridden.
* ``query_budget = Budget(list=25, reason="...")`` — raise (or lift with
  ``None``) the per-action query budget (:mod:`karni.performance`).
* ``pagination = Unpaginated(max_rows=N, reason="...")`` — the only way to
  switch pagination off (:mod:`karni.pagination`); list-returning custom
  actions use ``self.paginated_response(queryset)``.
* ``cache = Uncached(reason="...")`` / ``Cache(ttl=..., depends_on=[...])`` —
  opt out of / tune response caching when ``KARNI_API_CACHE`` is on
  (:mod:`karni.api.caching`).
"""

from __future__ import annotations

import functools
import logging
import weakref
from collections.abc import Callable, Mapping, Sequence
from typing import Any, ClassVar, Final

import structlog
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from django.db import router, transaction
from django.db.models import Model, Prefetch, QuerySet
from django.db.models.expressions import Combinable
from django.http import Http404, HttpRequest
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, NotFound
from rest_framework.pagination import BasePagination
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.settings import api_settings
from rest_framework.viewsets import ModelViewSet

from karni.accounts.permissions import ObjectPermissionsMixin
from karni.aggregation import PARAMETERS as AGGREGATE_PARAMETERS
from karni.aggregation import Aggregation, AggregationError, aggregation_of
from karni.api.access import (
    Access,
    AccessPermission,
    Authenticated,
    Granted,
    Predicate,
    RowFilter,
    Unscoped,
    action_predicate,
    apply_rows,
    owner_candidates,
    owner_fields,
    rows_or_exempt,
    target_read_scope,
    trace,
    validate_access,
)
from karni.api.caching import Cache, ResponseCache, Uncached, access_scope, response_cache
from karni.api.expansion import collect_expand_param, validate_expand
from karni.api.filters import KarniFilterBackend, KarniOrderingFilter, KarniSearchFilter
from karni.api.honeypot import honeypot_field, honeypot_filled
from karni.api.optimizer import TargetScope, optimize, validate_hints
from karni.api.related import mark_read_scoped
from karni.api.serializers import build_serializer
from karni.api.throttling import ActionRateThrottle, Throttle
from karni.deprecation import warn_deprecated
from karni.exceptions import KarniImproperlyConfigured, KarniValueError, KarniWriteDeferred
from karni.global_search import SearchDeclaration
from karni.pagination import Unpaginated, check_pagination_class
from karni.performance import (
    Budget,
    QueryBudgetExceeded,
    QueryRecorder,
    Scaling,
    budget_failure,
    budget_mode,
    record_queries,
    resolve_budget,
)

__all__ = ["BaseViewSet"]

logger = logging.getLogger("karni.performance")
#: Structured events of the API layer (``karni.api.honeypot``).
api_logger = structlog.get_logger("karni.api")

#: Actions whose queryset the optimiser shapes from the serializer.
OPTIMIZED_ACTIONS: Final = frozenset({"list", "retrieve"})

#: Standard actions a ``Budget`` may name (plus the viewset's ``@action`` names).
_STANDARD_ACTIONS: Final = frozenset(
    {"list", "retrieve", "create", "update", "partial_update", "destroy", "metadata", "*"}
)

_SCOPED_MARK = "_karni_scoped_queryset"
_DEPTH_ATTR = "_karni_queryset_depth"


def _file_renderers() -> list[type[Any]]:
    from karni.transfer.exports import CSVRenderer, XLSXRenderer

    return [CSVRenderer, XLSXRenderer]


#: ``?format=csv|xlsx`` on export (csv first) and the template (reversed: xlsx first).
_FILE_RENDERERS: Final[list[type[Any]]] = _file_renderers()


def _file_format(request: Any, default: str) -> str:
    """The negotiated file format (``?format=``), else ``default``."""
    from karni.transfer.formats import FORMATS

    fmt = getattr(getattr(request, "accepted_renderer", None), "format", None)
    if fmt not in FORMATS:
        fmt = request.query_params.get("format") if hasattr(request, "query_params") else None
    return fmt if fmt in FORMATS else default


def _scoped_get_queryset(func: Callable[[Any], QuerySet[Any]]) -> Callable[[Any], QuerySet[Any]]:
    """Wrap a ``get_queryset`` so the access scope applies to its result (ADR 0001 Q2.7).

    Nested calls (an override calling ``super().get_queryset()``) return the
    unscoped base; only the outermost call scopes, so the scope runs exactly
    once whatever the override does.
    """

    @functools.wraps(func)
    def get_queryset(self: Any) -> QuerySet[Any]:
        depth = self.__dict__.get(_DEPTH_ATTR, 0)
        setattr(self, _DEPTH_ATTR, depth + 1)
        try:
            queryset = func(self)
        finally:
            setattr(self, _DEPTH_ATTR, depth)
        if depth:
            return queryset
        scoped: QuerySet[Any] = self.scope_queryset(queryset)
        return scoped

    setattr(get_queryset, _SCOPED_MARK, True)
    return get_queryset


class BaseViewSet(ObjectPermissionsMixin, ModelViewSet):
    """Model-driven ``ModelViewSet``: declare ``model`` and ``access``, get a full API.

    Declarative attributes (see the module docstring for the escape
    hatches):

    * ``model`` — required unless ``queryset`` is set (or ``get_queryset``
      overridden).
    * ``access`` — required: ``Granted()`` (the roles' grants for this model
      and the current action, row-scoped; shorthand for ``Access(read=Granted(),
      write=Granted())``), ``Access(read=..., write=..., create=...)`` or
      ``Unscoped(reason=...)``. Without it every request is denied with a 403
      naming the fix.
    * ``scope_exempt`` — ``True`` (with ``scope_exempt_reason``) keeps the
      gate and shows every row it admits; ``karni check`` lists each one.
    * ``serializer_class`` — explicit serializer; ``None`` generates one via
      :func:`karni.api.serializers.build_serializer`.
    * ``queryset`` — explicit base queryset; ``None`` uses
      ``model._default_manager.all()``.
    * ``expand_depth`` — ``0`` defers to ``KARNI_API_MAX_EXPAND_DEPTH``; a
      positive value overrides the expansion depth limit for this viewset.
    * ``expandable_fields`` — mapping of expand key → model relation name;
      ``None`` allows every forward FK/O2O/M2M under its own name.
    * ``auto_register`` — ``False`` hides the viewset from router
      autodiscovery.
    * ``route`` — router prefix; ``None`` derives the kebab-cased plural of
      the model name.
    * ``search_fields`` — fields searched by ``?search=`` through the
      configured search provider.

    * ``select_related`` / ``prefetch_related`` — query hints merged into
      the optimiser's derived lookups; ``optimize = False`` keeps only them.
    * ``query_budget`` — ``Budget(list=25, reason=...)``; ``None`` uses
      ``KARNI_QUERY_BUDGET``.
    * ``pagination`` — ``Unpaginated(max_rows=N, reason=...)`` to return
      plain (still bounded) lists; ``None`` keeps ``pagination_class``.
    * ``cache`` — ``Uncached(reason=...)`` or ``Cache(ttl=..., depends_on=...)``;
      ``None`` follows ``KARNI_API_CACHE``.

    The read pipeline is fixed (ADR 0001 §4): the model's default manager
    (model-level scopes such as soft delete) → ``queryset`` / an overridden
    ``get_queryset`` → the ``access.read`` row filter →
    ``filter_queryset_for_user`` → the optimiser (``list``/``retrieve``:
    lookups derived from the serializer, each prefetch through its target's
    read scope) → filter backends → pagination. No access predicate can lift
    a model-level scope.

    Pagination always applies (a :class:`karni.pagination.KarniPagination`;
    ``pagination_class = None`` without ``Unpaginated`` is a class-definition
    error), and every request is counted against its query budget unless
    ``KARNI_QUERY_BUDGET_MODE`` is ``"off"``. Throttling comes from the DRF
    defaults that ``karni.conf`` configures.
    ``REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]`` does **not** apply to a
    viewset with an ``Access`` declaration — the declaration is
    the gate; only ``Unscoped`` viewsets fall back to it. The filter backends
    are pinned on the class so they keep working even when a project
    replaces the DRF defaults.
    """

    model: ClassVar[type[Model] | None] = None
    access: ClassVar[Access | Unscoped | Granted | None] = None
    serializer_class: type[BaseSerializer[Any]] | None = None
    queryset: QuerySet[Any] | None = None
    expand_depth: ClassVar[int] = 0
    expandable_fields: ClassVar[Mapping[str, str] | None] = None
    auto_register: ClassVar[bool] = True
    route: ClassVar[str | None] = None
    search_fields: Sequence[str] = ()
    optimize: ClassVar[bool] = True
    select_related: ClassVar[Sequence[str]] = ()
    prefetch_related: ClassVar[Sequence[str | Prefetch]] = ()
    query_budget: ClassVar[Budget | None] = None
    #: ``Scaling(rows=(5, 500), seconds=0.3)``: the scaling check's row counts
    #: and a time budget at the large count (:class:`karni.performance.Scaling`).
    query_scaling: ClassVar[Scaling | None] = None
    pagination: ClassVar[Unpaginated | None] = None
    cache: ClassVar[Cache | Uncached | None] = None
    #: ``Throttle(create="10/hour")`` limits each caller of the named actions, on
    #: top of the project-wide ``anon``/``user`` throttles (:mod:`karni.api.throttling`).
    #: ``None`` declares nothing: a public ``create`` still gets ``KARNI_PUBLIC_CREATE_RATE``,
    #: and ``Throttle(create=None)`` turns that default off.
    throttle: ClassVar[Throttle | None] = None
    #: The throttle class a ``throttle`` declaration adds to ``throttle_classes``.
    #: Override / escape hatch: a subclass of ``ActionRateThrottle`` with another
    #: ``get_cache_key`` (a different caller identity).
    action_throttle_class: ClassVar[type[ActionRateThrottle]] = ActionRateThrottle
    scope_exempt: ClassVar[bool] = False
    scope_exempt_reason: ClassVar[str] = ""
    #: What ``GET <resource>/aggregate/`` may group by and sum: an
    #: ``Aggregation(...)`` or its dict (:mod:`karni.aggregation`). ``None`` uses the
    #: model's ``class Karni: aggregate``. Override / escape hatch: :meth:`get_aggregation`.
    aggregation: ClassVar[Aggregation | Mapping[str, Any] | None] = None
    #: Named row actions: ``{"ship": RowAction(from_="paid", to="shipped",
    #: by=Owned("listing__seller__user"))}`` (:mod:`karni.api.actions`).
    row_actions: ClassVar[Mapping[str, Any]] = {}

    #: The actions a viewset answers with 405 while :meth:`is_read_only` (a
    #: model with ``class Karni: external = True`` and no ``writable = True``): the writes
    #: and the import screens. The OpenAPI document leaves them out. Override / escape
    #: hatch: a subclass narrows or widens the set.
    read_only_refused_actions: ClassVar[frozenset[str]] = frozenset(
        {
            "create",
            "update",
            "partial_update",
            "destroy",
            "import_data",
            "import_template",
            "import_job",
            "import_preview",
            "import_commit",
            "move",
        }
    )

    #: The actions a viewset serves only when its model is a
    #: :class:`karni.models.TreeModel` (:mod:`karni.api.tree`).
    tree_actions: ClassVar[frozenset[str]] = frozenset(
        {"tree", "children", "ancestors", "move", "access_forest"}
    )
    #: The most nodes one ``tree/`` answer holds.
    tree_max_nodes: ClassVar[int] = 1000
    #: The levels ``tree/`` returns without ``?depth=``.
    tree_default_depth: ClassVar[int] = 2
    #: The most levels ``?depth=`` may ask for.
    tree_max_depth: ClassVar[int] = 10

    #: The taxonomy actions (:mod:`karni.api.taxonomy`): ``facets`` is served
    #: when the model declares ``class Karni: taxonomies``, ``tagged`` when a taxonomy of
    #: another model points at this tree model.
    taxonomy_actions: ClassVar[frozenset[str]] = frozenset({"facets", "tagged"})

    #: Actions governed by ``access.create`` **or** ``access.write`` (an
    #: import creates some rows and changes others); the action decides per
    #: row. ``import_data = False`` on a subclass removes the import routes.
    write_or_create_actions: ClassVar[frozenset[str]] = frozenset(
        {"import_data", "import_job", "import_preview", "import_commit", "owners"}
    )

    # The access declaration is the gate; DRF's project-wide default does
    # not apply. Classes listed here (or via @action) are ANDed after it.
    permission_classes: Sequence[type[BasePermission]] = ()

    # Pinned explicitly (not just via conf defaults) so BaseViewSet behaves
    # the same even if a project overrides REST_FRAMEWORK defaults. Search
    # runs LAST so an explicit ?ordering= wins while search-rank ordering
    # survives when no ordering was requested. ordering_fields stays unset:
    # OrderingFilter then accepts exactly the fields this request's serializer
    # reads back, so neither a write-only field nor one Karni.field_roles hides
    # from the requester can order the list (an ordering oracle, ADR 0002 P3).
    filter_backends = [KarniFilterBackend, KarniOrderingFilter, KarniSearchFilter]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Wrap ``get_queryset`` (Q2.7); validate access and the performance declarations."""
        super().__init_subclass__(**kwargs)
        declared = cls.__dict__.get("access")
        if isinstance(declared, Granted):
            # The shorthand: reads, writes and creates all follow the roles' grants.
            cls.access = Access(read=declared, write=declared)
        from karni.api.actions import install

        install(cls)
        resolved = cls.get_queryset
        if not getattr(resolved, _SCOPED_MARK, False):
            cls.get_queryset = _scoped_get_queryset(resolved)  # type: ignore[method-assign]
        _validate_performance(cls)
        declares = isinstance(cls.throttle, Throttle)
        # Every viewset carries the action throttle, so a public create gets
        # its default limit (KARNI_PUBLIC_CREATE_RATE) without a declaration.
        # A class that sets its own throttle_classes and declares nothing owns
        # its throttling, as in plain DRF.
        own_classes = "throttle_classes" in cls.__dict__
        if (declares or not own_classes) and cls.action_throttle_class not in list(
            cls.throttle_classes
        ):
            # The limit rides in throttle_classes, so everything that switches
            # DRF throttling off (tests, probes, a project) covers it.
            cls.throttle_classes = [*cls.throttle_classes, cls.action_throttle_class]
        if "object_permission_classes" in cls.__dict__ and cls.object_permission_classes:
            # Still honoured (checked after the access object check) until removal.
            warn_deprecated(
                f"{cls.__name__}.object_permission_classes on a BaseViewSet",
                "the access declaration (e.g. access = Access(read=..., write=Owned('owner')))",
                removed_in="1.0",
                doc_anchor="migrations/0.2.md#object_permission_classes",
            )
        if apps.models_ready:
            _validate_once(cls)

    @classmethod
    def get_extra_actions(cls) -> list[Any]:
        """DRF's extra actions, without the tree and taxonomy actions the model does not use.

        The tree actions need a tree model, ``facets`` a model with taxonomies
        and ``tagged`` a tree model a taxonomy points at. Only Karni's own
        actions are left out: a subclass's action of the same name (a ``move``
        that moves a card between columns) is the project's and stays routed.
        """
        actions: list[Any] = list(super().get_extra_actions())
        hidden: set[str] = set()
        if not cls.serves_tree():
            hidden |= cls.tree_actions
        if not cls.serves_facets():
            hidden.add("facets")
        if not cls.serves_tagged():
            hidden.add("tagged")
        karni_own = BaseViewSet.__dict__
        return [
            extra
            for extra in actions
            if extra.__name__ not in hidden or extra is not karni_own.get(extra.__name__)
        ]

    @classmethod
    def _served_model(cls) -> type[Model] | None:
        model = cls.model
        if model is None and cls.queryset is not None:
            model = cls.queryset.model
        return model

    @classmethod
    def serves_tree(cls) -> bool:
        """Whether the viewset's model is a :class:`karni.models.TreeModel`."""
        model = cls._served_model()
        if model is None:
            return False
        from karni.tree import is_tree_model

        return is_tree_model(model)

    @classmethod
    def serves_facets(cls) -> bool:
        """Whether the model declares taxonomies, so ``facets/`` is routed."""
        if "facets" not in cls.taxonomy_actions:
            return False
        from karni.api.taxonomy import serves_facets

        return serves_facets(cls._served_model())

    @classmethod
    def serves_tagged(cls) -> bool:
        """Whether a taxonomy points at the model, so ``<key>/tagged/`` is routed."""
        if "tagged" not in cls.taxonomy_actions:
            return False
        from karni.api.taxonomy import serves_tagged

        return serves_tagged(cls._served_model())

    # model & access

    def get_model(self) -> type[Model]:
        """Return the model this viewset serves.

        Resolves ``model`` first, then ``queryset.model``.

        :raises django.core.exceptions.ImproperlyConfigured: when neither is
            declared — set one of them or override the relevant hooks.
        """
        if self.model is not None:
            return self.model
        if self.queryset is not None:
            return self.queryset.model
        raise KarniImproperlyConfigured(
            f"{type(self).__name__} must declare 'model' or 'queryset' (or "
            "override get_queryset()/get_serializer_class()).",
            code="E110",
        )

    def is_read_only(self) -> bool:
        """Whether this viewset only reads (:func:`karni.db.is_read_only`).

        True for a model with ``class Karni: external = True`` that does not
        declare ``writable = True``: :attr:`read_only_refused_actions` then
        answer 405 and are not in the OpenAPI document.

        Override / escape hatch: return ``False`` to serve writes from this
        viewset alone, or ``True`` to make any viewset read-only.
        """
        from karni.db import is_read_only

        try:
            model = self.get_model()
        except ImproperlyConfigured:
            return False
        return is_read_only(model)

    def refuses_read_only(self, action: str | None) -> bool:
        """Whether ``action`` answers 405 here because the viewset only reads."""
        return action in self.read_only_refused_actions and self.is_read_only()

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        """DRF's checks, after refusing a write to a read-only model with 405 (for everyone)."""
        if self.refuses_read_only(getattr(self, "action", None)):
            model = self.get_model()
            raise MethodNotAllowed(
                request.method or "",
                detail=(
                    f"{model.__name__} is read-only: another system owns its table (class "
                    "Karni: external = True), so the API only reads it. Declare class Karni: "
                    "writable = True on the model to allow writes."
                ),
            )
        super().initial(request, *args, **kwargs)

    @property
    def allowed_methods(self) -> list[str]:
        """DRF's ``Allow`` methods, without the writes a read-only model refuses."""
        methods: list[str] = list(super().allowed_methods)
        if not self.is_read_only():
            return methods
        mapping = getattr(self, "action_map", None) or {}
        return [
            method
            for method in methods
            if mapping.get(method.lower()) not in self.read_only_refused_actions
        ]

    def get_access(self) -> Access | Unscoped | None:
        """The viewset's access declaration (the class attribute ``access``).

        Read from the class, never the instance: DRF copies
        ``@action(access=...)`` onto the instance, and that per-action
        predicate must not replace the viewset's declaration.

        Override / escape hatch: return a declaration computed per request.
        """
        declared = type(self).access
        if isinstance(declared, Granted):  # set after class definition: normalise here
            return Access(read=declared, write=declared)
        return declared

    def get_access_predicate(self) -> Predicate | None:
        """The predicate governing the current action (``None`` without an ``Access``)."""
        declaration = self.get_access()
        if not isinstance(declaration, Access):
            return None
        return action_predicate(self, declaration)

    def get_permissions(self) -> list[BasePermission]:
        """The access gate first, then any ``permission_classes`` (ANDed).

        ``Unscoped`` viewsets get plain DRF behaviour instead: their
        ``permission_classes``, else ``DEFAULT_PERMISSION_CLASSES``.
        """
        _validate_once(type(self))
        extra = [permission() for permission in self.permission_classes]
        if isinstance(self.get_access(), Unscoped):
            if extra:
                return extra
            return [permission() for permission in api_settings.DEFAULT_PERMISSION_CLASSES]
        return [AccessPermission(), *extra]

    def get_owner_fields(self) -> tuple[str, ...]:
        """Owner FKs of the declaration: stamped on create, read-only when generated."""
        try:
            model = self.get_model()
        except ImproperlyConfigured:
            return ()
        return owner_fields(self.get_access(), model)

    # the read pipeline

    @property
    def ordering(self) -> Sequence[str | Combinable]:
        """Default ordering: ``Meta.ordering``, else ``-created_at``, else ``-pk``.

        Consumed by ``OrderingFilter`` only when the request carries no
        ``?ordering=`` parameter. Override / escape hatch: assign a plain
        ``ordering`` attribute on a subclass — it shadows this property.
        """
        try:
            model = self.get_model()
        except ImproperlyConfigured:
            return ["-pk"]
        if model._meta.ordering:
            return list(model._meta.ordering)
        field_names = {field.name for field in model._meta.get_fields()}
        if "created_at" in field_names:
            return ["-created_at"]
        return ["-pk"]

    def get_validated_expand(self) -> frozenset[str]:
        """Return the request's validated ``?expand=`` paths (cached per request).

        Resolves aliases to model relation names via
        :func:`karni.api.expansion.validate_expand`. Without a request (e.g.
        during schema generation) this is an empty set, never an error.
        """
        cached = getattr(self, "_validated_expand", None)
        if cached is not None:
            return cached
        request = getattr(self, "request", None)
        if request is None:
            expand: frozenset[str] = frozenset()
        else:
            expand = validate_expand(self, collect_expand_param(request))
        self._validated_expand = expand
        return expand

    @_scoped_get_queryset
    def get_queryset(self) -> QuerySet[Any]:
        """The base queryset: ``queryset`` or ``model._default_manager.all()``.

        Whatever this returns — here or in any override, with or without
        ``super()`` — is passed through :meth:`scope_queryset` (the access
        read scope, ``filter_queryset_for_user`` and, for ``list`` /
        ``retrieve``, the optimiser) exactly once.
        """
        if self.queryset is not None:
            return self.queryset.all()
        queryset: QuerySet[Any] = self.get_model()._default_manager.all()
        return queryset

    def base_queryset(self) -> QuerySet[Any]:
        """What :meth:`get_queryset` returns before the read pipeline scopes it.

        The declared ``queryset`` or an overridden ``get_queryset()``, model
        scopes included, the access scope not. ``karni why`` uses it to say
        how many rows each step of the pipeline removes.
        """
        depth = self.__dict__.get(_DEPTH_ATTR, 0)
        setattr(self, _DEPTH_ATTR, depth + 1)
        try:
            return self.get_queryset()
        finally:
            setattr(self, _DEPTH_ATTR, depth)

    def scope_queryset(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        """Steps 3–4 of the read pipeline: :meth:`read_scope`, then the optimiser.

        The optimiser runs for ``list`` and ``retrieve`` (custom actions opt
        in through :meth:`paginated_response` or :meth:`optimize_queryset`).
        Schema generation (drf-spectacular's fake views) gets an empty
        queryset of the right model without evaluating any predicate.
        """
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        queryset, _filtered = self.read_scope(queryset)
        if getattr(self, "action", None) in OPTIMIZED_ACTIONS:
            queryset = self.optimize_queryset(queryset)
        return queryset

    def target_scope(self) -> TargetScope:
        """``scope(model) -> (readable rows, filtered)`` for prefetches (ADR 0001 R3).

        The rows are marked as read-scoped (:func:`karni.api.related.mark_read_scoped`),
        so rendering them needs no second check.
        """
        request = getattr(self, "request", None)

        def scope(target: type[Model]) -> tuple[QuerySet[Any], bool]:
            queryset, filtered = target_read_scope(target._default_manager.all(), request)
            return mark_read_scoped(queryset), filtered

        return scope

    def optimize_queryset(
        self,
        queryset: QuerySet[Any],
        serializer_class: type[BaseSerializer[Any]] | None = None,
    ) -> QuerySet[Any]:
        """Add the lookups rendering with ``serializer_class`` needs, plus the hints.

        ``serializer_class`` defaults to :meth:`get_serializer_class` (so
        ``?expand=`` is covered). ``optimize = False`` applies only
        ``select_related`` / ``prefetch_related`` (and ``APIMeta`` hints).
        Calling it twice is harmless: lookups already present win.

        Override / escape hatch: override this method for a hand-built
        strategy.
        """
        serializer = None
        if self.optimize:
            serializer = serializer_class or self.get_serializer_class()
        context = {
            "request": getattr(self, "request", None),
            "format": getattr(self, "format_kwarg", None),
            "view": self,
        }
        return optimize(
            queryset,
            serializer,
            scope=self.target_scope(),
            select=self.select_related,
            prefetch=self.prefetch_related,
            context=context,
        )

    def read_scope(self, queryset: QuerySet[Any]) -> tuple[QuerySet[Any], bool]:
        """Narrow ``queryset`` by ``access.read`` and ``filter_queryset_for_user``.

        Returns ``(queryset, filtered)``; ``filtered`` is ``False`` only when
        every row stays visible. A missing declaration or a missing request
        yields no rows. Relation validation and expansion into this model
        reuse this method (:func:`karni.api.access.target_read_scope`).
        """
        declaration = self.get_access()
        request = getattr(self, "request", None)
        if declaration is None or request is None:
            return queryset.none(), True
        predicate: Predicate | None = None
        if isinstance(declaration, Unscoped):
            rows: RowFilter = True
        else:
            predicate = declaration.read.bind(self, "view")
            rows = rows_or_exempt(self, predicate, request)
        queryset = apply_rows(queryset, rows)
        filtered = rows is not True
        hook = type(self).filter_queryset_for_user
        hooked = hook is not ObjectPermissionsMixin.filter_queryset_for_user
        trace(
            request,
            "read_scope",
            view=self,
            predicate=predicate,
            rows=rows,
            exempt=bool(getattr(self, "scope_exempt", False)),
            hook=hooked,
        )
        if hooked:
            queryset = self.filter_queryset_for_user(queryset)
            filtered = True
        return queryset, filtered

    def global_search_queryset(
        self, queryset: QuerySet[Any], query: str, declaration: SearchDeclaration
    ) -> QuerySet[Any]:
        """The rows of this model that cross-model search finds for ``query``.

        ``queryset`` is this viewset's ``list`` queryset for the request
        (access applied); ``declaration`` is the model's ``Karni.search``.
        ``GET /api/search/`` slices the result and reads the primary key and
        the annotations :data:`karni.api.global_search.TITLE`, ``SUBTITLE``
        and ``SCORE``, best first, in one query.

        Override / escape hatch: return another ranking or match (a full-text
        rank, a title built from two fields), starting from
        :func:`karni.api.global_search.search_queryset` or from ``queryset``.
        Keep the result narrowed from ``queryset`` so access still holds.
        """
        from karni.api.global_search import search_queryset

        return search_queryset(queryset, query, declaration)

    def get_object(self) -> Any:
        """DRF lookup over the read scope: out of scope → 404, not writable → 403.

        A 404 caused by a narrowing read scope names that scope, so the
        cause is visible without revealing whether the row exists. Inside a
        row action the row its guard looked up is reused.
        """
        found = self.__dict__.get("_karni_row_object")
        if found is not None:
            return found
        try:
            return super().get_object()
        except Http404 as exc:
            declaration = self.get_access()
            request = getattr(self, "request", None)
            if isinstance(declaration, Access) and request is not None:
                bound = declaration.read.bind(self, "view")
                if rows_or_exempt(self, bound, request) is not True:
                    shown = f"read={declaration.read!r}"
                    if bound != declaration.read:
                        shown += f" (= {bound!r})"
                    raise NotFound(
                        f"{exc} Rows are limited by {type(self).__name__}.access {shown}."
                    ) from exc
            raise

    # change history (ADR 0002, P4)

    @action(detail=True, methods=["get"], url_path="history")
    def history(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/<id>/history/``: the row's field-level changes, newest first.

        Answers only for models that opt in with ``class Karni: audit = True``
        (404 otherwise, saying so). The row is looked up through the read
        scope, so an unreadable row is a 404 like everywhere else, and each
        entry's diff omits the fields ``Karni.field_roles`` hides from the
        requester.
        """
        from karni.audit.serializers import ChangeLogSerializer
        from karni.audit.services import audited, history_for

        if not audited(self.get_model()):
            raise NotFound(
                f"No history is kept for {self.get_model().__name__}: opt in with "
                "`class Karni: audit = True` on the model."
            )
        # Not paginated_response: the viewset's select_related/prefetch hints
        # and serializer lookups name this resource's relations, and the
        # queryset here is ChangeLog's (the entries already join the actor).
        entries = history_for(self.get_object())
        if not entries.ordered:
            entries = entries.order_by(*self.ordering)
        page = self.paginate_queryset(entries)
        serializer = ChangeLogSerializer(page, many=True, context=self.get_serializer_context())
        response: Response = self.get_paginated_response(serializer.data)
        return response

    # aggregations (karni.aggregation)

    def get_aggregation(self) -> Aggregation | None:
        """What this resource may be aggregated by, or ``None``.

        The viewset's ``aggregation`` when declared, else the model's ``class
        Karni: aggregate``. Override / escape hatch: return a declaration
        computed per request (``self.request`` is set), or ``None`` to turn the
        action off.
        """
        declared = type(self).aggregation
        if declared is not None:
            return Aggregation.coerce(declared, f"{type(self).__name__}.aggregation")
        try:
            model = self.get_model()
        except ImproperlyConfigured:
            return None
        return aggregation_of(model)

    def aggregate_queryset(self) -> QuerySet[Any]:
        """The rows an aggregate counts: the list's, with the request's filters.

        :meth:`get_queryset` (the access read scope, model scopes) then
        :meth:`filter_queryset` (filters and ``?search=``), with the aggregate's
        own parameters (``group_by``, ``metric``, ``value``, ``top``, ``stack``,
        ``series``) kept from the filter backends. Override / escape hatch:
        narrow or replace the rows.
        """
        queryset = self.get_queryset()
        django_request = self.request._request
        original = django_request.GET
        stripped = original.copy()
        for name in AGGREGATE_PARAMETERS:
            stripped.pop(name, None)
        django_request.GET = stripped
        try:
            filtered: QuerySet[Any] = self.filter_queryset(queryset)
        finally:
            django_request.GET = original
        return filtered

    @action(detail=False, methods=["get"], url_path="aggregate")
    def aggregate(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Grouped counts, sums, averages, minimums and maximums of the list's rows.

        ``group_by`` names a declared field, relation path or expression (a date
        takes ``:year``, ``:quarter`` or ``:month``), ``metric`` one of count, sum,
        avg, min, max and distinct_count, ``value`` the declared field it reads,
        ``top`` keeps the largest groups and puts the rest in Other, and ``stack``
        or ``series`` adds a second dimension. Every list filter and ``search``
        apply, after access.
        """
        from karni.aggregation import parse_query, run_aggregate

        declaration = self.get_aggregation()
        model = self.get_model()
        if declaration is None:
            return Response(
                {
                    "code": "E381",
                    "detail": (
                        f"{model.__name__} declares no aggregation: add `class Karni: aggregate "
                        "= {'group_by': [...], 'values': [...]}` to the model."
                    ),
                },
                status=404,
            )
        try:
            query = parse_query(
                declaration, model, request.query_params, user=getattr(request, "user", None)
            )
            result = run_aggregate(self.aggregate_queryset(), query)
        except AggregationError as exc:
            return self._refused(exc)
        return Response(result)

    # import and export (ADR 0002, P6)

    @staticmethod
    def _refused(exc: Any) -> Response:
        """A ``KarniValueError`` from the import/export layer as a 400 with its code."""
        return Response({"code": getattr(exc, "code", None), "detail": str(exc)}, status=400)

    @action(detail=False, methods=["get"], url_path="export", renderer_classes=_FILE_RENDERERS)
    def export(self, request: Request, *args: Any, **kwargs: Any) -> Any:
        """``GET /<resource>/export/?format=csv|xlsx``: the list, as a file.

        The same rows the list would show for this request — its filters,
        ``?search=`` and ``?ordering=`` applied, the read scope applied —
        and the columns the requester may read; relations are written as
        the target's ``Karni.natural_key`` so the file imports back.
        """
        from karni.transfer.exports import export_response

        queryset = self.filter_queryset(self.get_queryset())
        if not queryset.ordered:
            queryset = queryset.order_by(*self.ordering)
        serializer_class = self.get_serializer_class()
        try:
            return export_response(
                self.optimize_queryset(queryset, serializer_class),
                serializer_class,
                self.get_serializer_context(),
                fmt=_file_format(request, "csv"),
            )
        except KarniValueError as exc:
            return self._refused(exc)

    @action(
        detail=False,
        methods=["get"],
        url_path="import/template",
        renderer_classes=list(reversed(_FILE_RENDERERS)),
    )
    def import_template(self, request: Request, *args: Any, **kwargs: Any) -> Any:
        """``GET /<resource>/import/template/``: headers, an example row, the allowed values."""
        from karni.transfer.imports import Importer
        from karni.transfer.template import template_response

        importer = Importer(self.get_model(), request, view=self)
        return template_response(
            self.get_model(),
            importer.importable(),
            _file_format(request, "xlsx"),
        )

    @action(detail=False, methods=["get", "post"], url_path="import", url_name="import")
    def import_data(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/import/``: the importable fields; ``POST``: upload a file.

        ``POST`` (multipart ``file``, optional ``mapping``) creates an import
        job and answers with its state — the file's columns and the mapping
        suggested from the headers or remembered from the user's last
        import. Preview it (the mandatory dry run) before committing.
        """
        from karni.transfer.imports import Importer
        from karni.transfer.models import ColumnMapping
        from karni.transfer.serializers import ImportUploadSerializer
        from karni.transfer.services import (
            create_job,
            inline_rows,
            job_state,
            max_import_rows,
        )

        model = self.get_model()
        if request.method == "GET":
            importer = Importer(model, request, view=self)
            return Response(
                {
                    "fields": [spec.to_dict() for spec in importer.importable()],
                    "mapping": ColumnMapping.remembered(request.user, model),
                    "inline_rows": inline_rows(),
                    "max_rows": max_import_rows(),
                    "key": importer.options.key,
                }
            )
        body = ImportUploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        mapping = body.validated_data.get("mapping")
        try:
            job = create_job(
                model,
                request,
                body.validated_data["file"],
                mapping=mapping if isinstance(mapping, dict) else None,
            )
        except KarniValueError as exc:
            return self._refused(exc)
        return Response(job_state(job, request), status=201)

    def _import_job(self, request: Request, job: str) -> Any:
        from karni.transfer.models import ImportJob

        found = (
            ImportJob.objects.filter(
                pk=job,
                content_type__app_label=self.get_model()._meta.app_label,
                content_type__model=self.get_model()._meta.model_name,
            )
            .select_related("content_type")
            .first()
        )
        user = getattr(request, "user", None)
        if (
            found is None
            or not getattr(user, "is_authenticated", False)
            or (
                not getattr(user, "is_superuser", False)
                and found.created_by_id != getattr(user, "pk", None)
            )
        ):
            # An anonymous caller owns no job: two of them would share every
            # job saved without a creator.
            raise NotFound("No such import job (or it is not yours).")
        return found

    @action(detail=False, methods=["get"], url_path=r"import/(?P<job>[0-9a-f-]{36})")
    def import_job(self, request: Request, job: str = "", *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/import/<job>/``: the job's state and progress."""
        from karni.transfer.services import job_state

        return Response(job_state(self._import_job(request, job), request))

    @action(detail=False, methods=["post"], url_path=r"import/(?P<job>[0-9a-f-]{36})/preview")
    def import_preview(
        self, request: Request, job: str = "", *args: Any, **kwargs: Any
    ) -> Response:
        """``POST /<resource>/import/<job>/preview/``: the dry run, with ``{"mapping": …}``.

        ``"match_ids": true`` matches existing rows by the file's id column, and
        ``"keep_ids": true`` creates rows with the file's ids (both off by default).

        Every row is validated and written inside a transaction that is
        rolled back, so the counts and the per-row errors are exactly what
        the commit will do. Large files run in Celery: poll the job.
        """
        from karni.transfer.serializers import ImportMappingSerializer
        from karni.transfer.services import PREVIEW, job_state, set_mapping, start_stage

        found = self._import_job(request, job)
        body = ImportMappingSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        mapping = body.validated_data.get("mapping")
        try:
            set_mapping(
                found,
                request,
                mapping if mapping is not None else found.mapping,
                match_ids=body.validated_data.get("match_ids"),
                keep_ids=body.validated_data.get("keep_ids"),
            )
            started = start_stage(found, request, PREVIEW)
        except KarniValueError as exc:
            return self._refused(exc)
        return Response(job_state(started, request))

    @action(detail=False, methods=["post"], url_path=r"import/(?P<job>[0-9a-f-]{36})/commit")
    def import_commit(self, request: Request, job: str = "", *args: Any, **kwargs: Any) -> Response:
        """``POST /<resource>/import/<job>/commit/``: write it, after a preview, atomically."""
        from karni.transfer.services import COMMIT, job_state, start_stage

        found = self._import_job(request, job)
        try:
            started = start_stage(found, request, COMMIT)
        except KarniValueError as exc:
            return self._refused(exc)
        return Response(job_state(started, request))

    # trees (karni.api.tree): routed only when the model is a TreeModel

    @action(detail=False, methods=["get"], url_path="tree")
    def tree(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/tree/?root=&depth=``: the tree, nested, a few levels at a time."""
        from karni.api.tree import tree_response

        return tree_response(self, request)

    @action(detail=True, methods=["get"], url_path="children")
    def children(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/<id>/children/``: the node's children, paginated."""
        from karni.api.tree import children_response

        return children_response(self, request)

    @action(detail=True, methods=["get"], url_path="ancestors")
    def ancestors(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/<id>/ancestors/``: the nodes above it, root first."""
        from karni.api.tree import ancestors_response

        return ancestors_response(self, request)

    @action(detail=True, methods=["post"], url_path="move")
    def move(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``POST /<resource>/<id>/move/``: a new parent and, on an ordered tree, a position."""
        from karni.api.tree import move_response

        try:
            return move_response(self, request)
        except KarniWriteDeferred as exc:
            return self.deferred_response(exc)

    @action(detail=False, methods=["get"], url_path="access", access=Authenticated())
    def access_forest(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/access/?permission=``: the requester's granted nodes and their paths.

        The nodes the requester's tree:<path> grants name, their
        ancestors and every other root. Any signed-in user may ask about their
        own grants (karni.accounts.tree_scope).
        """
        from karni.api.tree import access_forest_response

        return access_forest_response(self, request)

    def tree_top_level(self, readable: QuerySet[Any], filtered: bool, base: QuerySet[Any]) -> Any:
        """The top level of ``tree/`` without ``?root=`` .

        ``readable`` is the read-scoped queryset, ``filtered`` whether the
        read scope narrowed it, ``base`` the queryset before the read scope.
        Override / escape hatch: return another queryset of the model.
        """
        from karni.api.tree import top_level

        return top_level(self, readable, filtered, base)

    def get_tree_node_serializer_class(self) -> type[BaseSerializer[Any]]:
        """A tree node's serializer: the row's, ``has_children`` and ``children``."""
        from karni.api.tree import tree_node_serializer

        return tree_node_serializer(self._row_serializer_class())

    # taxonomies (karni.api.taxonomy): routed only when the model uses them

    @action(detail=False, methods=["get"], url_path="facets")
    def facets(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/facets/?taxonomy=&rollup=``: rows per node, under the list's filters.

        How many of the rows the list shows for this request are
        tagged with each node of one taxonomy (class Karni: taxonomies),
        rolled up to the ancestors with rollup=true (karni.api.taxonomy).
        """
        from karni.api.taxonomy import facets_response

        return facets_response(self, request)

    @action(detail=True, methods=["get"], url_path="tagged")
    def tagged(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """``GET /<resource>/<id>/tagged/?descendants=``: the rows tagged with the node, per model.

        For each model whose taxonomy points at this tree, how
        many of its rows the requester may read are tagged with the node
        (or, with descendants=true, with the node or a node below it).
        """
        from karni.api.taxonomy import tagged_response

        return tagged_response(self, request)

    def facet_queryset(self) -> QuerySet[Any]:
        """The rows ``facets/`` counts: the list's, filters and search applied.

        Override / escape hatch: return another queryset of the model (for
        example without one filter, so a facet keeps counting its own options).
        """
        return self.filter_queryset(self.get_queryset())

    # writes & serializers

    def deferred_response(self, exc: KarniWriteDeferred) -> Response:
        """The answer when a ``pre_write`` receiver deferred the write: its payload, 202 by default.

        ``karni-approvals`` raises it with the pending change; override to
        shape the answer differently.
        """
        return Response(exc.payload, status=exc.status)

    def handle_exception(self, exc: Exception) -> Response:
        """Lifecycle and capacity errors become API answers, from any action.

        An illegal transition (``E980`` / ``E982``) is a 400 on the field; a
        conflict (``E981`` state changed concurrently, ``E984`` slot taken,
        ``E985`` sold out, or an ``IntegrityError`` from those constraints) is
        a 409 whose body names it (:func:`karni.conflicts.api_exception`).
        Override / escape hatch: override this method, or catch the error in
        the action.
        """
        from karni.conflicts import api_exception

        response: Response = super().handle_exception(api_exception(exc) or exc)
        return response

    def get_honeypot_field(self) -> str | None:
        """The hidden form field that marks a script on this viewset's public create, or ``None``.

        :func:`karni.api.honeypot.honeypot_field`: ``KARNI_PUBLIC_CREATE_HONEYPOT_FIELD``
        when ``create`` lets anonymous callers in and the model has no field of
        that name. Override / escape hatch: return ``None`` to turn it off for
        this viewset, or another name.
        """
        return honeypot_field(self)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        honeypot = self.get_honeypot_field()
        if honeypot and honeypot_filled(request, honeypot):
            # A person never sees the field, so whoever filled it is a script.
            # Pretend to accept, as registration does, and save nothing.
            api_logger.info("karni.api.honeypot", viewset=type(self).__name__, field=honeypot)
            return Response({"detail": "Received."}, status=202)
        try:
            response: Response = super().create(request, *args, **kwargs)
        except KarniWriteDeferred as exc:
            return self.deferred_response(exc)
        return response

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        try:
            response: Response = super().update(request, *args, **kwargs)
        except KarniWriteDeferred as exc:
            return self.deferred_response(exc)
        return response

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        try:
            response: Response = super().destroy(request, *args, **kwargs)
        except KarniWriteDeferred as exc:
            return self.deferred_response(exc)
        return response

    def perform_destroy(self, instance: Any) -> None:
        """Delete the row; on a tree model ``?branch=true`` deletes the whole branch.

        A tree node with live children is refused (``E341``, 409) unless the
        request says ``?branch=true``, which needs write access to every node
        of the branch.
        """
        from karni.tree import is_tree_model

        if is_tree_model(instance):
            from karni.api.tree import parse_branch

            if parse_branch(self.request.query_params.get("branch")):
                self._check_branch_writable(instance)
                instance.delete_branch()
                return
        super().perform_destroy(instance)

    def _check_branch_writable(self, instance: Any) -> None:
        """403 unless the destroy predicate covers every live node of ``instance``'s branch."""
        from rest_framework.exceptions import PermissionDenied

        declaration = self.get_access()
        if not isinstance(declaration, Access):
            return
        predicate = action_predicate(self, declaration)
        rows = rows_or_exempt(self, predicate, self.request)
        if rows is True:
            return
        manager = type(instance)._default_manager
        branch = manager.descendants(instance, include_self=True)
        writable = apply_rows(manager.all(), rows).values("pk")
        if rows is False or branch.exclude(pk__in=writable).exists():
            raise PermissionDenied(
                f"Access denied: deleting the branch needs {predicate!r} on every node in it, "
                "and some are not yours to change."
            )

    def perform_create(self, serializer: BaseSerializer[Any]) -> None:
        """Save, stamping every owner field from ``request.user`` (ADR 0001 R6).

        The request body never chooses the owner, unless ``Access(assign=...)``
        admits the caller (``E135`` otherwise). The row is saved and checked
        against the create predicate in one transaction (``E134``). Override /
        escape hatch: override this method (call ``serializer.save(...)``
        yourself), or :meth:`check_written_row`.
        """
        user = getattr(self.request, "user", None)
        stamps: dict[str, Any] = {}
        if user is not None and user.is_authenticated:
            given = getattr(serializer, "validated_data", {}) or {}
            self.check_assigned(
                [name for name in self.get_owner_fields() if _other(given.get(name), user)]
            )
            stamps = {name: user for name in self.get_owner_fields() if given.get(name) is None}
        self._save_in_scope(lambda: serializer.save(**stamps), serializer)

    def perform_update(self, serializer: BaseSerializer[Any]) -> None:
        """Save, then check the row is still inside the write predicate (``E134``).

        Changing an owner field needs ``Access(assign=...)`` (``E135``).
        Override / escape hatch: override this method or :meth:`check_written_row`.
        """
        given = getattr(serializer, "validated_data", {}) or {}
        instance = serializer.instance
        changed = [
            name
            for name in self.get_owner_fields()
            if name in given and _key(given[name]) != _key(getattr(instance, name, None))
        ]
        self.check_assigned(changed)
        self._save_in_scope(serializer.save, serializer)

    def _save_in_scope(self, save: Callable[[], Any], serializer: BaseSerializer[Any]) -> None:
        """``save()`` and :meth:`check_written_row` in one transaction.

        A write a ``pre_write`` receiver defers (``karni-approvals`` holds it for a
        second person) commits what the receiver wrote, the pending change, and
        is re-raised outside the transaction: nothing of the row was written.
        """
        deferred: KarniWriteDeferred | None = None
        with transaction.atomic(using=router.db_for_write(self.get_model())):
            try:
                save()
            except KarniWriteDeferred as exc:
                deferred = exc
            else:
                self.check_written_row(serializer.instance)
        if deferred is not None:
            raise deferred

    def may_assign(self) -> bool:
        """Whether the caller may set an owner field to another user."""
        declaration = self.get_access()
        if not isinstance(declaration, Access) or declaration.assign is None:
            return False
        return bool(declaration.assign.bind(self).allows(self.request))

    def check_assigned(self, names: Sequence[str]) -> None:
        """``E135`` (403) when the request sets ``names`` without ``assign``."""
        if not names or self.may_assign():
            return
        from rest_framework.exceptions import PermissionDenied

        from karni.exceptions import docs_url

        declaration = self.get_access()
        who = (
            repr(declaration.assign)
            if isinstance(declaration, Access) and declaration.assign is not None
            else "nobody (no Access(assign=...))"
        )
        shown = ", ".join(names)
        raise PermissionDenied(
            detail=(
                f"E135: {shown} is you on this {self.get_model().__name__}: leave it out. Only "
                f"{who} may set it to someone else. See {docs_url('E135')}"
            ),
            code="E135",
        )

    def check_written_row(self, instance: Any) -> None:
        """``E134`` (403) when the saved row is outside the action's predicate.

        ``Owned("seller__user")`` in ``write`` limits the rows a caller may
        change, so a create or an update that leaves the row outside it (a
        listing in someone else's shop) is refused, and the transaction around
        the save rolls it back. A predicate that admits every row costs no
        query. Override / escape hatch: override this method.
        """
        declaration = self.get_access()
        if instance is None or not isinstance(declaration, Access):
            return
        predicate = action_predicate(self, declaration)
        rows = rows_or_exempt(self, predicate, self.request)
        if rows is True:
            return
        model = type(instance)
        allowed = rows is not False and (
            apply_rows(model._default_manager.filter(pk=instance.pk), rows).exists()
        )
        if allowed:
            return
        from rest_framework.exceptions import PermissionDenied

        from karni.exceptions import docs_url

        raise PermissionDenied(
            detail=(
                f"E134: this {model.__name__} would not be yours to change: it must satisfy "
                f"{predicate!r}. Nothing was saved. Point it at something of yours. "
                f"See {docs_url('E134')}"
            ),
            code="E134",
        )

    def get_serializer(self, *args: Any, **kwargs: Any) -> Any:
        """DRF's, with the owner fields optional when ``Access(assign=...)`` is declared."""
        serializer = super().get_serializer(*args, **kwargs)
        if self._assignable() and not kwargs.get("many"):
            fields = getattr(serializer, "fields", {})
            for name in self.get_owner_fields():
                if name in fields:
                    fields[name].required = False
                    fields[name].allow_null = True
        return serializer

    def _assignable(self) -> bool:
        declaration = self.get_access()
        return isinstance(declaration, Access) and declaration.assign is not None

    # owner choices (Access(assign=...))

    def assignable_owner_fields(self) -> tuple[str, ...]:
        """The owner fields a form offers a choice of users for: all of them under ``assign``."""
        return self.get_owner_fields() if self._assignable() else ()

    def get_owner_choices(self, field: str) -> QuerySet[Any]:
        """The users owner field ``field`` may name for the requester (``owners/``).

        A requester the ``assign`` gate admits gets the active users who could
        create a row themselves (:func:`karni.api.access.owner_candidates` of
        the ``create`` predicate). Anyone else gets themselves only: that is
        all the API lets them send. Override / escape hatch: return any
        queryset of users (a team, the members of one branch).
        """
        from django.contrib.auth import get_user_model

        users = get_user_model()._default_manager.all()
        if "is_active" in {f.name for f in users.model._meta.get_fields()}:
            users = users.filter(is_active=True)
        if not self.may_assign():
            return users.filter(pk=getattr(self.request.user, "pk", None))
        declaration = self.get_access()
        if not isinstance(declaration, Access):  # may_assign() said it is one
            return users.none()
        narrowed = owner_candidates(declaration.create.bind(self, "create"))
        return users if narrowed is None else users.filter(narrowed).distinct()

    @action(detail=False, methods=["get"], url_path="owners")
    def owners(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Experimental. ``GET /<resource>/owners/?field=<name>``: the users the field may name.

        What the form's owner picker lists (``x-karni-owner``
        on the field). Served when ``Access(assign=...)`` is declared; the
        caller needs the ``create`` or ``write`` gate. ``?search=`` matches
        the name and email, ``?id__in=`` (comma-separated) labels chosen
        users. ``field`` may be left out when the model has one owner field.
        Override :meth:`get_owner_choices` to change who is listed.
        """
        from karni.api.serializers import OwnerChoiceSerializer

        names = self.assignable_owner_fields()
        if not names:
            raise NotFound(
                f"{self.get_model().__name__} has no owner field to choose: declare "
                "Access(assign=...) to let some roles set it to another user."
            )
        field = request.query_params.get("field") or (names[0] if len(names) == 1 else "")
        if field not in names:
            return Response(
                {"detail": f"Name the owner field with ?field=: one of {', '.join(names)}."},
                status=400,
            )
        users = self.get_owner_choices(field)
        known = {f.name for f in users.model._meta.get_fields()}
        term = (request.query_params.get("search") or "").strip()
        if term:
            from django.db.models import Q

            searched = Q(pk__in=[])
            for name in ("email", "first_name", "last_name", "username"):
                if name in known:
                    searched |= Q(**{f"{name}__icontains": term})
            users = users.filter(searched)
        given = [part for part in (request.query_params.get("id__in") or "").split(",") if part]
        if given:
            from django.core.exceptions import ValidationError

            ids = []
            for part in given:
                try:
                    ids.append(users.model._meta.pk.to_python(part))
                except ValidationError:
                    continue  # not an id: it names nobody
            users = users.filter(pk__in=ids)
        order = [name for name in ("first_name", "last_name", "email") if name in known]
        users = users.order_by(*order, "pk")
        page = self.paginate_queryset(users)
        data = OwnerChoiceSerializer(page, many=True).data
        response: Response = self.get_paginated_response(data)
        return response

    def run_row_action(self, name: str, request: Request) -> Response:
        """What a generated row action does (:func:`karni.api.actions.run`)."""
        from karni.api.actions import run

        return run(self, name, request)

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        """Explicit ``serializer_class`` if set, else a generated serializer.

        Generation is cached per ``(model, expand, depth, owner fields)`` —
        see :func:`karni.api.serializers.build_serializer`; owner fields of
        the ``access`` declaration are read-only. Without a request (schema
        generation) the unexpanded base serializer is returned. The tree
        actions render tree nodes (:meth:`get_tree_node_serializer_class`).
        """
        if getattr(self, "action", None) in self.tree_actions and self.serves_tree():
            return self.get_tree_node_serializer_class()
        return self._row_serializer_class()

    def _row_serializer_class(self) -> type[BaseSerializer[Any]]:
        """``serializer_class``, else the generated serializer.

        On an ordered tree the generated serializer reads ``position`` only:
        ``move/`` sets it.
        """
        if self.serializer_class is not None:
            return self.serializer_class
        from karni.tree import tree_spec

        read_only = () if self._assignable() else self.get_owner_fields()
        try:
            spec = tree_spec(self.get_model())
        except ImproperlyConfigured:
            spec = None
        if spec is not None and spec.position is not None:
            read_only = (*read_only, spec.position)
        return build_serializer(
            self.get_model(),
            expand=self.get_validated_expand(),
            max_depth=self.expand_depth or None,
            read_only=read_only,
        )

    # pagination

    @property
    def paginator(self) -> BasePagination:
        """The paginator instance; a viewset without one is a configuration error.

        ``REST_FRAMEWORK["DEFAULT_PAGINATION_CLASS"]`` missing (``None``)
        would silently return whole tables; boot validation refuses it, and
        this is the backstop when validation is off.
        """
        if self.pagination_class is None:
            raise KarniImproperlyConfigured(
                f"{type(self).__name__} has no pagination_class (REST_FRAMEWORK"
                "['DEFAULT_PAGINATION_CLASS'] is None?). Keep "
                "'karni.pagination.KarniPageNumberPagination', or declare "
                "pagination = Unpaginated(max_rows=N, reason='...').",
                code="E111",
            )
        paginator: BasePagination = super().paginator
        return paginator

    def paginated_response(
        self,
        queryset: QuerySet[Any],
        serializer_class: type[BaseSerializer[Any]] | None = None,
    ) -> Response:
        """Paginate, optimise and serialise ``queryset`` — the list-returning ``@action`` path.

        ``return self.paginated_response(self.get_queryset().filter(...))``
        gives the same envelope, page-size cap and query optimisation as
        ``list``. An unordered queryset gets the viewset's default
        ``ordering`` (stable pages). Pass ``self.filter_queryset(qs)`` to
        apply the request's filters and ``?ordering=`` too.
        ``serializer_class`` defaults to :meth:`get_serializer_class`.
        """
        serializer_class = serializer_class or self.get_serializer_class()
        if not queryset.ordered:
            queryset = queryset.order_by(*self.ordering)
        page = self.paginate_queryset(self.optimize_queryset(queryset, serializer_class))
        serializer = serializer_class(page, many=True, context=self.get_serializer_context())
        response: Response = self.get_paginated_response(serializer.data)
        return response

    # query budget

    #: Actions whose query count grows with the file they handle: unbudgeted
    #: unless the viewset's ``query_budget`` names them explicitly.
    unbudgeted_actions: ClassVar[frozenset[str]] = frozenset(
        {
            "export",
            "import_template",
            "import_data",
            "import_job",
            "import_preview",
            "import_commit",
        }
    )

    def get_query_budget(self) -> int | None:
        """The query budget of the current action (``None`` = unchecked).

        ``query_budget`` on the class first, then ``KARNI_QUERY_BUDGET``. The
        import and export actions are unbudgeted (their queries scale with
        the rows) unless ``query_budget`` names them.
        """
        action = getattr(self, "action", None)
        declared = type(self).query_budget
        if action in self.unbudgeted_actions and (
            declared is None or action not in declared.limits
        ):
            return None
        return resolve_budget(declared, action)

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
        """DRF's dispatch, counted against the action's query budget.

        ``KARNI_QUERY_BUDGET_MODE``: ``"off"`` → no counting; ``"warn"`` →
        an over-budget request logs the grouped duplicate report; ``"raise"``
        → it raises :class:`karni.performance.QueryBudgetExceeded`. Both
        counting modes set ``X-Karni-Queries`` (and ``X-Karni-Query-Budget``).
        """
        mode = budget_mode()
        if mode == "off":
            return super().dispatch(request, *args, **kwargs)
        with record_queries() as recorder:
            response = super().dispatch(request, *args, **kwargs)
        self.check_query_budget(recorder, response, mode)
        return response

    def check_query_budget(self, recorder: QueryRecorder, response: Any, mode: str) -> None:
        """Compare ``recorder`` with :meth:`get_query_budget`; warn or raise per ``mode``."""
        limit = self.get_query_budget()
        response["X-Karni-Queries"] = str(recorder.count)
        if limit is None:
            return
        response["X-Karni-Query-Budget"] = str(limit)
        if recorder.count <= limit:
            return
        action = getattr(self, "action", None) or "*"
        name = type(self).__name__
        message = budget_failure(
            f"{name}.{action}",
            recorder.report(),
            limit,
            "Fix the repeated query (the optimiser derives select_related/prefetch_related "
            "from the serializer, so hint opaque fields with select_related/prefetch_related "
            f"on {name}), or declare query_budget = Budget({action}=N, reason=...).",
        )
        if mode == "raise":
            raise QueryBudgetExceeded(message)
        logger.warning(message)

    # response cache

    def get_response_cache(self) -> ResponseCache | None:
        """The cache entry for this request, or ``None`` when it is not cached.

        Cached: ``GET`` ``list``/``retrieve`` while ``KARNI_API_CACHE`` is on
        and ``cache`` is not ``Uncached`` (see :mod:`karni.api.caching`).
        Override / escape hatch: return ``None`` to skip caching per request.
        """
        return response_cache(self)

    def get_cache_scope(self) -> str:
        """Who may share this request's cached response (:func:`karni.api.caching.access_scope`).

        The role set when the read access depends on roles alone, else the
        user. Override / escape hatch: return a value that differs between
        callers who must not share an entry, e.g. ``f"user:{self.request.user.pk}"``
        when the response renders something per user that Karni cannot see.
        """
        return access_scope(self)

    # list/retrieve: DRF's, served from the response cache when it is enabled.
    # No docstrings on purpose — drf-spectacular would publish them as every
    # operation's description in place of the viewset's own docstring.

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        cache = self.get_response_cache()
        if cache is not None and (hit := cache.get()) is not None:
            return hit
        response: Response = super().list(request, *args, **kwargs)
        if cache is not None:
            cache.store(response)
        return response

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        cache = self.get_response_cache()
        if cache is not None and (hit := cache.get()) is not None:
            return hit
        response: Response = super().retrieve(request, *args, **kwargs)
        if cache is not None:
            cache.store(response)
        return response


def _key(value: Any) -> Any:
    """A related row or its key, as its key (owner fields compare by key)."""
    return value.pk if isinstance(value, Model) else value


def _other(value: Any, user: Any) -> bool:
    """Whether an owner field's value names someone other than ``user``."""
    return value is not None and _key(value) != user.pk


def _validate_performance(cls: type[BaseViewSet]) -> None:
    """Class-definition checks for the Decision 3 declarations (ADR 0001 Q3.5)."""
    name = cls.__name__
    declared = cls.__dict__.get("pagination")
    if declared is not None:
        if not isinstance(declared, Unpaginated):
            raise KarniImproperlyConfigured(
                f"{name}.pagination must be Unpaginated(max_rows=N, reason='...'), got "
                f"{declared!r}. To change the paginator, set pagination_class instead.",
                code="E113",
            )
        own = cls.__dict__.get("pagination_class")
        if own is not None:
            raise KarniImproperlyConfigured(
                f"{name} declares both pagination = Unpaginated(...) and pagination_class. "
                "Keep one.",
                code="E114",
            )
        cls.pagination_class = declared.paginator_class()
    elif "pagination_class" in cls.__dict__:
        check_pagination_class(name, cls.__dict__["pagination_class"])
    budget = cls.__dict__.get("query_budget")
    if budget is not None:
        if not isinstance(budget, Budget):
            raise KarniImproperlyConfigured(
                f"{name}.query_budget must be a Budget, e.g. "
                f"query_budget = Budget(list={budget!r}, reason='...'), got {budget!r}.",
                code="E115",
            )
        known = _STANDARD_ACTIONS | {extra.__name__ for extra in cls.get_extra_actions()}
        unknown = sorted(set(budget.limits) - known)
        if unknown:
            raise KarniImproperlyConfigured(
                f"{name}.query_budget names unknown action(s) {', '.join(unknown)}. "
                f"Known: {', '.join(sorted(known - {'*'}))} (default= for the rest).",
                code="E116",
            )
    cache = cls.__dict__.get("cache")
    if cache is not None and not isinstance(cache, Cache | Uncached):
        raise KarniImproperlyConfigured(
            f"{name}.cache must be Cache(...) or Uncached(reason='...'), got {cache!r}.",
            code="E119",
        )
    throttle = cls.__dict__.get("throttle")
    if throttle is not None:
        if not isinstance(throttle, Throttle):
            raise KarniImproperlyConfigured(
                f"{name}.throttle must be a Throttle, e.g. throttle = Throttle(create='10/hour'), "
                f"got {throttle!r}.",
                code="E132",
            )
        known = _STANDARD_ACTIONS | {extra.__name__ for extra in cls.get_extra_actions()}
        unknown = sorted(set(throttle.rates) - known)
        if unknown:
            raise KarniImproperlyConfigured(
                f"{name}.throttle names unknown action(s) {', '.join(unknown)}. "
                f"Known: {', '.join(sorted(known - {'*'}))}.",
                code="E132",
            )
    aggregation = cls.__dict__.get("aggregation")
    if aggregation is not None:
        cls.aggregation = Aggregation.coerce(aggregation, f"{name}.aggregation")
    for hint in ("select_related", "prefetch_related"):
        if hint in cls.__dict__:
            validate_hints(name, hint, cls.__dict__[hint])
    if not isinstance(cls.optimize, bool):
        raise KarniImproperlyConfigured(f"{name}.optimize must be True or False.", code="E121")


_VALIDATED: weakref.WeakSet[type[Any]] = weakref.WeakSet()


def _validate_once(cls: type[BaseViewSet]) -> None:
    """Validate ``cls.access`` against its model once (at class creation when apps are ready)."""
    if cls in _VALIDATED:
        return
    model = cls.model
    if model is None:
        model = getattr(cls.queryset, "model", None)
    validate_access(cls, model)
    _VALIDATED.add(cls)
