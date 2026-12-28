"""OpenAPI schema generation for Karni endpoints.

:class:`KarniAutoSchema` extends drf-spectacular's ``AutoSchema`` with
exactly one extra query parameter — ``expand`` on ``BaseViewSet`` list and
retrieve operations (an enum of the allowed top-level keys) — plus the
vendor extensions the ``@karni/ui`` frontend consumes:

* ``x-karni-resource: "<router prefix>"`` on the list operation of every
  ``BaseViewSet`` registered with the default router, with
  ``x-karni-label``: what people call the rows, the model's
  ``verbose_name_plural`` capitalised ("Questions (FAQ)"). The staff app's
  menu names the resource's page with it (``useRouteLabel`` in @karni/ui);
* ``x-karni-relation: {"resource": "<router prefix>", "many": bool}`` on
  every relation field of a generated serializer whose target model has a
  registered route (omitted silently otherwise), with ``"label"`` (the
  field that names a row, ``class Karni: label``) when the target declares
  it;
* ``x-karni-user: true`` on a relation to the user model:
  @karni/ui expands it and shows the person's name, never the id;
* ``x-karni-owner: {"resource": "<router prefix>", "field": "<name>"}``
  on an owner field whose viewset declares
  ``Access(assign=...)``: the form picks the owner from
  ``<resource>/owners/?field=<name>`` (``BaseViewSet.owners``);
* ``x-karni-access`` on every ``BaseViewSet`` operation: the access
  predicate governing that operation (ADR 0001 Decision 2), e.g.
  ``{"any": [{"owned": "organizer"}, {"role": ["staff"]}]}``. Keys:
  ``public``, ``authenticated``, ``role`` (any of the names), ``owned``
  (owner path), ``where`` (custom function name), ``any`` / ``all``
  (``|`` / ``&``), ``unscoped`` (the reason) and ``deny`` (no declaration).
  Display hints for clients only — the server enforces.
* ``x-karni-throttle: "10/hour"`` on an operation whose action the viewset's
  ``throttle`` declaration limits, or on a public ``create``
  (``KARNI_PUBLIC_CREATE_RATE``, :mod:`karni.api.throttling`): the rate in
  force, settings included.
* ``x-karni-honeypot: "homepage"`` on a public ``create`` with a honeypot
  field (:mod:`karni.api.honeypot`). The field is not in the request body,
  so it is never required. ``@karni/ui``'s form renders it hidden.
* ``x-karni-tree: {"parent": "parent", "ordered": bool}`` on
  the component schema of a tree model (:class:`karni.models.TreeModel`)
  and on every relation field that points at one, so a client shows a tree
  where it would show a list (:mod:`karni.api.tree`).
* ``x-karni-taxonomy: "<key>"`` on the relation field of a
  ``class Karni: taxonomies`` key, so a client knows the field has list
  filters and ``facets/`` counts (:mod:`karni.api.taxonomy`).
* ``x-karni-aggregate: {"group_by": [...], "values": [...], "metrics": [...]}``
  on the ``aggregate`` operation of a resource that declares an aggregation
  (:mod:`karni.aggregation`). Without a declaration the
  operation is left out.
* ``x-karni-actions`` on the list and retrieve operations of a
  viewset that declares ``row_actions``: each action's ``from``, ``to``,
  ``field``, ``by`` and ``requires`` (:mod:`karni.api.actions`); each
  action's own operation carries its entry as ``x-karni-action``.
* ``x-karni-related`` on the list operation: the model's
  reverse relations whose model has a route, each
  ``{"name", "resource", "field", "param", "key", "label"}``: the relation's
  name on this model (``deals``, or Django's ``deal_set``), the related
  resource, its field that points here, the query parameter its list filters
  that field with (``null`` when the list has no such filter), the field of
  this model whose value the parameter takes, and the related rows in words.
  ``@karni/ui``'s ResourceDetail builds its related tabs from it
  (:meth:`KarniAutoSchema.get_karni_related`).
* ``x-karni-field-groups`` and ``x-karni-column-sets`` on the
  list operation of a model that declares ``Karni.field_groups`` /
  ``Karni.column_sets`` (:mod:`karni.layout`): the groups ResourceForm and
  ResourceDetail show and the column presets ResourceTable offers, limited
  to the fields the requester's serializer has
  (:meth:`KarniAutoSchema.get_karni_field_groups`, ``get_karni_column_sets``).

Operations whose access predicate can admit anonymous callers (``Public``,
``Where``, or a combination containing them) list the empty security
requirement ``{}``, as drf-spectacular does for ``AllowAny``.

The ``search`` parameter is contributed by ``KarniSearchFilter``; ordering
and pagination parameters come from their native classes untouched. v0.1
documents only the unexpanded response shape — expanded variants never
appear in the schema.

Two postprocessing hooks run after generation (``SPECTACULAR_SETTINGS
["POSTPROCESSING_HOOKS"]``): :func:`postprocess_schema_enums` names the
shared choice enums, by model and field where a plain field name collides
(``BookingStatusEnum``, never ``Status469Enum``), and :func:`add_auth_mode`
stamps ``x-karni-auth-mode`` at the root.

Override / escape hatch: subclass and point
``REST_FRAMEWORK["DEFAULT_SCHEMA_CLASS"]`` (or a view's ``schema``
attribute) at your class; replace ``KARNI_API_ROUTER`` to change where
route prefixes are looked up.
"""

from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping
from functools import partial
from typing import Any, NamedTuple, cast

from django.conf import settings
from django.core.exceptions import FieldDoesNotExist, ImproperlyConfigured
from django.db.models import Model
from django.utils.module_loading import import_string
from django.utils.text import capfirst
from drf_spectacular.extensions import OpenApiSerializerFieldExtension
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import OpenApiParameter

from karni.api.access import (
    Access,
    AllOf,
    AnyOf,
    Owned,
    Predicate,
    Public,
    Where,
    action_predicate,
    describe_access,
)
from karni.api.expansion import auto_expandable_fields
from karni.api.throttling import throttle_rate

__all__ = ["KarniAutoSchema"]

DEFAULT_ROUTER_FACTORY = "karni.api.routers.get_default_router"
"""Fallback for ``settings.KARNI_API_ROUTER`` when it is unset."""


class KarniAutoSchema(AutoSchema):
    """Karni's default ``AutoSchema`` (see the module docstring).

    Set as ``REST_FRAMEWORK["DEFAULT_SCHEMA_CLASS"]`` by ``karni.conf``.
    """

    def get_operation(
        self,
        path: str,
        path_regex: str,
        path_prefix: str,
        method: str,
        registry: Any,
    ) -> dict[str, Any] | None:
        """Stock operation plus the ``x-karni-resource``/``-access``/``-throttle``/``-honeypot``."""
        if self._karni_action() == "history" and not self._karni_audited():
            return None  # no history is kept for this resource: no operation to document
        if self._karni_action() == "aggregate" and self._karni_aggregation() is None:
            return None  # nothing declared to aggregate: the action answers 404
        view = self._karni_view()
        if self._karni_action() == "owners" and not (
            view is not None and view.assignable_owner_fields()
        ):
            return None  # no owner field to choose: the action answers 404
        if view is not None and view.refuses_read_only(self._karni_action()):
            return None  # a read-only external model: its writes answer 405, so none is documented
        operation = super().get_operation(path, path_regex, path_prefix, method, registry)
        if operation is None:
            return None
        if self._karni_action() == "list":
            prefix = _route_for_viewset(type(self.view))
            if prefix is not None:
                operation["x-karni-resource"] = prefix
                label = self.get_karni_label()
                if label:
                    operation["x-karni-label"] = label
                dashboard = self._karni_dashboard()
                if dashboard is not None:
                    operation["x-karni-dashboard"] = dashboard
                related = self.get_karni_related()
                if related:
                    operation["x-karni-related"] = related
                groups = self.get_karni_field_groups()
                if groups is not None:
                    operation["x-karni-field-groups"] = groups
                sets = self.get_karni_column_sets()
                if sets is not None:
                    operation["x-karni-column-sets"] = sets
        view = self._karni_view()
        if view is not None:
            declaration, predicate = self._karni_access(view)
            operation["x-karni-access"] = describe_access(declaration, predicate)
            self._karni_row_actions(view, operation)
            rate = throttle_rate(view, self._karni_action())
            if rate is not None:
                operation["x-karni-throttle"] = rate
            if self._karni_action() == "create":
                honeypot = view.get_honeypot_field()
                if honeypot:
                    operation["x-karni-honeypot"] = honeypot
            aggregation = self._karni_aggregation()
            if self._karni_action() == "aggregate" and aggregation is not None:
                operation["x-karni-aggregate"] = aggregation.describe(view.get_model())
        return operation

    def _karni_row_actions(self, view: Any, operation: dict[str, Any]) -> None:
        """``x-karni-actions`` on the list and detail operations, ``x-karni-action`` on each one.

        Each is :meth:`karni.api.actions.RowAction.describe`: the states it runs
        from, the state it moves to, its StateField, who may (as
        ``x-karni-access`` writes it) and the fields the move requires.
        """
        from karni.api.actions import described

        try:
            model = view.get_model()
        except ImproperlyConfigured:
            return
        actions = described(type(view), model)
        if not actions:
            return
        action = self._karni_action()
        if action in ("list", "retrieve"):
            operation["x-karni-actions"] = actions
        elif action in actions:
            operation["x-karni-action"] = actions[action]

    def _karni_aggregation(self) -> Any:
        """The view's aggregation declaration (``None`` when it has none or it is malformed)."""
        from karni.errorcodes import KarniError

        view = self._karni_view()
        if view is None:
            return None
        try:
            return view.get_aggregation()
        except (KarniError, ImproperlyConfigured):
            return None  # karni check reports a malformed declaration (E380)

    def get_karni_label(self) -> str | None:
        """The list operation's ``x-karni-label``: the model's ``verbose_name_plural``.

        Capitalised, as the admin writes it. Override to name the rows
        otherwise. Return ``None`` to publish none.
        """
        model = getattr(self.view, "model", None) or getattr(
            getattr(self.view, "queryset", None), "model", None
        )
        if not isinstance(model, type) or not issubclass(model, Model):
            return None
        return str(capfirst(str(cast("type[Model]", model)._meta.verbose_name_plural)))

    def _karni_dashboard(self) -> dict[str, Any] | None:
        """The model's ``Karni.dashboard`` (:mod:`karni.dashboard`), when it opts in.

        A malformed declaration is left out here: ``karni check`` reports it
        (``E133``), and a schema endpoint that answers 500 would hide it.
        """
        from karni.dashboard import dashboard_spec
        from karni.errorcodes import KarniError

        model = getattr(self.view, "model", None) or getattr(
            getattr(self.view, "queryset", None), "model", None
        )
        if not isinstance(model, type) or not issubclass(model, Model):
            return None
        try:
            return dashboard_spec(model)
        except KarniError:
            return None

    def get_karni_related(self) -> list[dict[str, Any]]:
        """The list operation's ``x-karni-related``: the model's reverse relations.

        One entry per reverse foreign key or many-to-many relation whose model
        has a route, in the model's field order (see the module docstring for
        the keys). A one-to-one is left out (one row is a detail page, not a
        table), and so is a hidden relation (``related_name="+"``).

        Override to add, drop or relabel entries. Return ``[]`` to publish none.
        """
        view = self._karni_view()
        if view is None:
            return []
        try:
            model = view.get_model()
        except ImproperlyConfigured:
            return []
        relations = [
            rel
            for rel in model._meta.related_objects
            if (rel.one_to_many or rel.many_to_many) and not rel.hidden
        ]
        routed: list[tuple[Any, str, type]] = []
        for rel in relations:
            route = _registered_route(partial(_serves, model=rel.related_model))
            if route is not None:
                routed.append((rel, *route))
        per_resource = Counter(prefix for _rel, prefix, _viewset in routed)
        entries: list[dict[str, Any]] = []
        for rel, prefix, viewset in routed:
            field = rel.field
            label = capfirst(str(rel.related_model._meta.verbose_name_plural))
            if per_resource[prefix] > 1:
                label = f"{label} ({field.verbose_name})"
            key = field.target_field.name if rel.one_to_many else model._meta.pk.name
            entries.append(
                {
                    "name": rel.get_accessor_name(),
                    "resource": prefix,
                    "field": field.name,
                    "param": _filter_param(viewset, rel.related_model, field.name, view),
                    "key": key,
                    "label": label,
                }
            )
        return entries

    def get_karni_field_groups(self) -> dict[str, Any] | None:
        """The list operation's ``x-karni-field-groups``: ``Karni.field_groups``.

        ``{"layout": "sections" | "tabs", "groups": [{"label", "fields"}]}``,
        each group limited to the fields this request's serializer has (a
        field the role may not read is never named), and a group left empty
        dropped. The fields in no group are the client's last group.
        ``None`` when the model declares no groups, or a malformed declaration
        (``karni check`` reports it: E550 to E552). Override to publish other
        groups.
        """
        from karni.errorcodes import KarniError
        from karni.layout import field_group_layout, field_groups

        model, names = self._karni_model_and_fields()
        if model is None:
            return None
        try:
            groups = field_groups(model)
            layout = field_group_layout(model)
        except KarniError:
            return None
        shown = [
            {"label": group.label, "fields": [name for name in group.fields if name in names]}
            for group in groups
        ]
        shown = [group for group in shown if group["fields"]]
        return {"layout": layout, "groups": shown} if shown else None

    def get_karni_column_sets(self) -> dict[str, Any] | None:
        """The list operation's ``x-karni-column-sets``: ``Karni.column_sets``.

        ``{"default": "<name>", "sets": [{"name", "label", "columns"}]}``, each
        set limited to the fields this request's serializer has and a set
        left empty dropped. ``default`` is the set named ``default``, else the
        first. ``None`` when the model declares no sets, or a malformed
        declaration (E551, E553). Override to publish other sets.
        """
        from karni.errorcodes import KarniError
        from karni.layout import ColumnSet, column_sets, default_column_set

        model, names = self._karni_model_and_fields()
        if model is None:
            return None
        try:
            declared = column_sets(model)
        except KarniError:
            return None
        kept = [
            ColumnSet(found.name, found.label, tuple(c for c in found.columns if c in names))
            for found in declared
        ]
        kept = [found for found in kept if found.columns]
        if not kept:
            return None
        return {
            "default": default_column_set(kept),
            "sets": [
                {"name": found.name, "label": found.label, "columns": list(found.columns)}
                for found in kept
            ],
        }

    def _karni_model_and_fields(self) -> tuple[type[Model] | None, set[str]]:
        """The view's model and the field names its serializer has for this request."""
        view = self._karni_view()
        if view is None:
            return None, set()
        try:
            model = view.get_model()
            serializer = view.get_serializer()
        except (ImproperlyConfigured, AssertionError):
            return None, set()
        return model, set(getattr(serializer, "fields", {}))

    #: The detail routes drf-spectacular already names apart from the list.
    _DETAIL_ACTIONS = frozenset({"retrieve", "update", "partial_update", "destroy"})

    def get_operation_id(self) -> str:
        """Stock ID, plus ``_by_<param>`` for any other route that ends in a path parameter.

        drf-spectacular drops path parameters from the ID, so ``GET import/``
        and ``GET import/{job}/`` (or ``permissions/effective/`` and
        ``.../{user_id}/``) both became ``..._retrieve`` and a client got a
        ``_2`` suffix. The standard detail routes keep their IDs.
        """
        operation_id: str = super().get_operation_id()
        if self._karni_action() in self._DETAIL_ACTIONS:
            return operation_id
        params = re.findall(r"\{(\w+)\}", self.path)
        if not params or not self.path.rstrip("/").endswith("}"):
            return operation_id
        base, _, verb = operation_id.rpartition("_")
        return f"{base}_by_{params[-1]}_{verb}" if base else operation_id

    def _map_serializer(
        self, serializer: Any, direction: Any, bypass_extensions: bool = False
    ) -> Any:
        """Stock component schema, plus ``x-karni-tree`` for a tree model's serializer."""
        schema = super()._map_serializer(serializer, direction, bypass_extensions)
        model = getattr(getattr(serializer, "Meta", None), "model", None)
        if isinstance(schema, dict) and isinstance(model, type):
            from karni.tree import tree_spec

            spec = tree_spec(model)
            if spec is not None:
                schema["x-karni-tree"] = spec.as_extension()
        return schema

    def _karni_tree_node(self) -> Any:
        """The tree node serializer of the view (``None`` when it serves no tree)."""
        view = self._karni_view()
        if view is None or not view.serves_tree():
            return None
        return view.get_tree_node_serializer_class()

    def get_response_serializers(self) -> Any:
        """History answers with change-log entries; export and import with files and job states.

        ``tree/`` answers with the nested tree, ``ancestors/`` with a list of
        tree nodes and ``access/`` with the access forest.
        """
        action = self._karni_action()
        view = self._karni_view()
        if action == "access_forest" and view is not None and view.serves_tree():
            from karni.api.tree import tree_access_serializer

            return tree_access_serializer(view.get_model())
        if action == "facets" and view is not None and view.serves_facets():
            from karni.api.taxonomy import facets_serializer

            return facets_serializer(view.get_model())
        if action == "tagged" and view is not None and view.serves_tagged():
            from karni.api.taxonomy import tagged_serializer

            return tagged_serializer(view.get_model())
        if action == "tree" and (node := self._karni_tree_node()) is not None:
            from karni.api.tree import tree_response_serializer

            return tree_response_serializer(node)
        if action == "ancestors" and (node := self._karni_tree_node()) is not None:
            return node
        if action == "history":
            from karni.audit.serializers import ChangeLogSerializer

            return ChangeLogSerializer
        if action == "aggregate":
            from karni.api.aggregate import AggregateResultSerializer

            return AggregateResultSerializer
        if action == "owners":
            from karni.api.serializers import OwnerChoiceSerializer

            return OwnerChoiceSerializer
        if action in ("export", "import_template"):
            from drf_spectacular.types import OpenApiTypes

            return OpenApiTypes.BINARY
        if action == "import_data" and self.method == "GET":
            from karni.transfer.serializers import ImportDescribeSerializer

            return ImportDescribeSerializer
        if action in ("import_data", "import_job", "import_preview", "import_commit"):
            from karni.transfer.serializers import ImportJobSerializer

            return ImportJobSerializer
        return super().get_response_serializers()

    def get_request_serializer(self) -> Any:
        """The import endpoints take an upload, then a mapping. ``move/`` takes a parent."""
        action = self._karni_action()
        view = self._karni_view()
        if action == "move" and view is not None and view.serves_tree():
            from karni.api.tree import tree_move_serializer

            return tree_move_serializer(view.get_model())
        if action in ("aggregate", "owners"):
            return None
        if action == "import_data" and self.method == "POST":
            from karni.transfer.serializers import ImportUploadSerializer

            return ImportUploadSerializer
        if action == "import_preview":
            from karni.transfer.serializers import ImportMappingSerializer

            return ImportMappingSerializer
        if action == "import_commit":
            return None
        return super().get_request_serializer()

    def get_override_parameters(self) -> list[Any]:
        """Contribute ``expand`` on list/retrieve and ``format`` on export/template."""
        parameters = list(super().get_override_parameters())
        expand = self._build_expand_parameter()
        if expand is not None:
            parameters.append(expand)
        parameters.extend(self._karni_tree_parameters())
        parameters.extend(self._karni_taxonomy_parameters())
        aggregation = self._karni_aggregation()
        if self._karni_action() == "aggregate" and aggregation is not None:
            from karni.api.aggregate import aggregate_parameters

            parameters += aggregate_parameters(aggregation, self.view.get_model())
        parameters.extend(self._karni_owner_parameters())
        if self._karni_action() in ("export", "import_template"):
            parameters.append(
                OpenApiParameter(
                    name="format",
                    type=str,
                    location=OpenApiParameter.QUERY,
                    required=False,
                    enum=["csv", "xlsx"],
                    description="File format (csv by default for an export, xlsx for a template).",
                )
            )
        return parameters

    def _karni_owner_parameters(self) -> list[Any]:
        """``field``, ``search`` and ``id__in`` on ``owners/``."""
        view = self._karni_view()
        if self._karni_action() != "owners" or view is None:
            return []
        names = list(view.assignable_owner_fields())
        if not names:
            return []
        return [
            OpenApiParameter(
                name="field",
                type=str,
                location=OpenApiParameter.QUERY,
                required=len(names) > 1,
                enum=names,
                description="The owner field (optional when the model has one).",
            ),
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Part of a name or an email.",
            ),
            OpenApiParameter(
                name="id__in",
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Comma-separated user ids: label the users already chosen.",
            ),
        ]

    def _karni_tree_parameters(self) -> list[Any]:
        """The tree parameters: ``root``/``depth``, ``branch`` on DELETE, ``permission``."""
        view = self._karni_view()
        action = self._karni_action()
        if (
            view is None
            or action not in ("tree", "destroy", "access_forest")
            or not view.serves_tree()
        ):
            return []
        if action == "access_forest":
            return [
                OpenApiParameter(
                    name="permission",
                    type=str,
                    location=OpenApiParameter.QUERY,
                    required=False,
                    description=(
                        "A permission key or pattern (shop.order:view, shop.order:*): only the "
                        "grants of the permissions it matches count. Default: every tree grant."
                    ),
                )
            ]
        if action == "destroy":
            return [
                OpenApiParameter(
                    name="branch",
                    type=bool,
                    location=OpenApiParameter.QUERY,
                    required=False,
                    description=(
                        "true deletes the node and every node below it. Without it a node "
                        "with live children is refused (409, E341)."
                    ),
                )
            ]
        return [
            OpenApiParameter(
                name="root",
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description="A node's key: its children are the top level. Default: the roots.",
            ),
            OpenApiParameter(
                name="depth",
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    f"Levels to return, from 1 to {view.tree_max_depth} "
                    f"(default {view.tree_default_depth})."
                ),
            ),
        ]

    def _karni_taxonomy_parameters(self) -> list[Any]:
        """``taxonomy`` and ``rollup`` on ``facets/``, ``descendants`` on ``<key>/tagged/``."""
        view = self._karni_view()
        action = self._karni_action()
        if view is None:
            return []
        if action == "tagged" and view.serves_tagged():
            return [
                OpenApiParameter(
                    name="descendants",
                    type=bool,
                    location=OpenApiParameter.QUERY,
                    required=False,
                    description="true: count the rows tagged with the node or a node below it.",
                )
            ]
        if action != "facets" or not view.serves_facets():
            return []
        from karni.taxonomy import taxonomies

        keys = list(taxonomies(view.get_model()))
        return [
            OpenApiParameter(
                name="taxonomy",
                type=str,
                location=OpenApiParameter.QUERY,
                required=len(keys) > 1,
                enum=keys,
                description="The taxonomy to count (optional when the model has one).",
            ),
            OpenApiParameter(
                name="rollup",
                type=bool,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    "true: a node also counts the rows tagged with any node below it, each "
                    "row once."
                ),
            ),
        ]

    def get_filter_backends(self) -> list[Any]:
        """Stock, except ``children/``, ``ancestors/`` and ``access/``: no list filters there.

        ``facets/`` counts the list's rows, so it takes the list's filters and
        search (not its ordering), and so does ``aggregate/``.
        """
        action = self._karni_action()
        if action in ("children", "ancestors", "access_forest", "tagged", "owners"):
            return []
        if action in ("facets", "aggregate"):
            from rest_framework.filters import OrderingFilter

            return [
                backend
                for backend in getattr(self.view, "filter_backends", None) or []
                if not (isinstance(backend, type) and issubclass(backend, OrderingFilter))
            ]
        return list(super().get_filter_backends())

    def _get_paginator(self) -> Any:
        """Stock, except ``ancestors/``: a plain array (a path is never long enough to page)."""
        if self._karni_action() == "ancestors":
            return None
        return super()._get_paginator()

    def _is_list_view(self, serializer: Any = None) -> bool:
        """History, a node's children and its ancestors are lists; the rest are not."""
        action = self._karni_action()
        if action in ("history", "children", "ancestors", "owners"):
            return True
        if action in ("tree", "move", "access_forest", "facets", "tagged"):
            return False
        if action in (
            "export",
            "import_template",
            "import_data",
            "import_job",
            "import_preview",
            "import_commit",
        ):
            return False
        return bool(super()._is_list_view(serializer))

    def _karni_audited(self) -> bool:
        """Whether the view's model keeps change history (``Karni.audit``)."""
        from karni.audit.services import audited

        view = self._karni_view()
        model = getattr(view, "model", None) if view is not None else None
        if model is None and view is not None:
            model = getattr(getattr(view, "queryset", None), "model", None)
        return model is not None and audited(model)

    def get_auth(self) -> list[Any]:
        """Stock security requirements, optional (``{}``) where access admits anonymous."""
        auths = list(super().get_auth())
        view = self._karni_view()
        if view is None or {} in auths:
            return auths
        _declaration, predicate = self._karni_access(view)
        if predicate is not None and _admits_anonymous(predicate):
            auths.append({})
        return auths

    def _karni_access(self, view: Any) -> tuple[Any, Predicate | None]:
        """The view's declaration and the predicate governing this operation."""
        declaration = view.get_access()
        if not isinstance(declaration, Access):
            return declaration, None
        return declaration, action_predicate(view, declaration, method=self.method)

    def _karni_view(self) -> Any | None:
        """The view when it is a ``BaseViewSet``, else ``None``."""
        from karni.api.viewsets import BaseViewSet

        view = getattr(self, "view", None)
        return view if isinstance(view, BaseViewSet) else None

    def _karni_action(self) -> str | None:
        """The viewset action ("list", "retrieve", …) for BaseViewSets."""
        view = self._karni_view()
        if view is None:
            return None
        return getattr(view, "action", None)

    def _build_expand_parameter(self) -> OpenApiParameter | None:
        """The ``expand`` parameter, or ``None`` when it does not apply."""
        view = self._karni_view()
        if view is None or self._karni_action() not in {"list", "retrieve"}:
            return None
        try:
            model = view.get_model()
        except ImproperlyConfigured:
            return None
        allowed: Mapping[str, str] = view.expandable_fields or auto_expandable_fields(model)
        if not allowed:
            return None
        keys = sorted(allowed)
        return OpenApiParameter(
            name="expand",
            type=str,
            many=True,
            explode=False,
            style="form",
            location=OpenApiParameter.QUERY,
            required=False,
            enum=keys,
            description=(
                "Comma-separated relations to embed as nested objects instead of "
                "primary keys (dotted paths nest deeper, e.g. `a.b`). Allowed "
                "keys: " + ", ".join(keys) + "."
            ),
        )


class KarniRelatedFieldExtension(OpenApiSerializerFieldExtension):
    """Adds ``x-karni-relation`` to generated to-one relation fields.

    Matches only :class:`karni.api.serializers.KarniPrimaryKeyRelatedField`
    (the field class generated serializers use), so hand-written serializers
    are untouched. The extension is omitted silently when the target model
    has no registered route.
    """

    target_class = "karni.api.serializers.KarniPrimaryKeyRelatedField"
    match_subclasses = True

    def map_serializer_field(self, auto_schema: AutoSchema, direction: Any) -> Any:
        """Default field schema plus the relation vendor extension."""
        schema = auto_schema._map_serializer_field(self.target, direction, bypass_extensions=True)
        return _annotate_relation(schema, self.target, many=False)


class KarniManyRelatedFieldExtension(OpenApiSerializerFieldExtension):
    """Adds ``x-karni-relation`` (``"many": true``) to generated to-many fields.

    Counterpart of :class:`KarniRelatedFieldExtension` for
    :class:`karni.api.serializers.KarniManyRelatedField`.
    """

    target_class = "karni.api.serializers.KarniManyRelatedField"
    match_subclasses = True

    def map_serializer_field(self, auto_schema: AutoSchema, direction: Any) -> Any:
        """Default array schema plus the relation vendor extension."""
        schema = auto_schema._map_serializer_field(self.target, direction, bypass_extensions=True)
        return _annotate_relation(schema, self.target, many=True)


def _admits_anonymous(predicate: Predicate) -> bool:
    """Whether ``predicate``'s request gate can pass for an anonymous caller (static)."""
    if isinstance(predicate, Public | Where):
        return True
    if isinstance(predicate, AnyOf):
        return any(_admits_anonymous(part) for part in predicate.parts)
    if isinstance(predicate, AllOf):
        return all(_admits_anonymous(part) for part in predicate.parts)
    if isinstance(predicate, Owned) and predicate.bypass is not None:
        return _admits_anonymous(predicate.bypass)
    return False


def _annotate_relation(schema: Any, field: Any, *, many: bool) -> Any:
    """Attach ``x-karni-relation`` when the target model has a route, ``x-karni-tree`` to a tree."""
    if not isinstance(schema, dict):
        return schema
    model = _field_target_model(field)
    if model is None:
        return schema
    from karni.tree import tree_spec

    spec = tree_spec(model)
    if spec is not None:
        schema["x-karni-tree"] = spec.as_extension()
        key = _taxonomy_key(field)
        if key is not None:
            schema["x-karni-taxonomy"] = key
    if _is_user_target(model):
        # A person: @karni/ui expands it and shows their name, never the id.
        schema["x-karni-user"] = True
        owner = _owner_choice(field)
        if owner is not None:
            schema["x-karni-owner"] = owner
    resource = _route_for_model(model)
    if resource is None:
        return schema
    relation: dict[str, Any] = {"resource": resource, "many": many}
    label = _row_label(model)
    if label is not None:
        relation["label"] = label
    schema["x-karni-relation"] = relation
    return schema


def _owner_choice(field: Any) -> dict[str, str] | None:
    """``x-karni-owner`` of an owner field whose viewset declares ``Access(assign=...)``.

    ``{"resource": "<router prefix>", "field": "<name>"}``: a form lists the
    users it may name from ``<resource>/owners/?field=<name>``.
    """
    from karni.api.access import Access, owner_fields
    from karni.api.routers import viewset_for_model

    parent = getattr(field, "parent", None)
    while parent is not None and getattr(parent, "Meta", None) is None:
        parent = getattr(parent, "parent", None)
    model = getattr(getattr(parent, "Meta", None), "model", None)
    name = getattr(field, "source", None) or getattr(field, "field_name", None)
    if not isinstance(model, type) or not name:
        return None
    viewset = viewset_for_model(model)
    declaration = getattr(viewset, "access", None)
    if not isinstance(declaration, Access) or declaration.assign is None:
        return None
    if name not in owner_fields(declaration, model):
        return None
    resource = _route_for_model(model)
    return None if resource is None else {"resource": resource, "field": str(name)}


def _is_user_target(model: type[Model]) -> bool:
    from django.contrib.auth import get_user_model

    return model is get_user_model()


def _row_label(model: type[Model]) -> str | None:
    """``class Karni: label`` of ``model``: the field that names a row (``number``)."""
    from karni.meta import karni_option

    label = karni_option(model, "label")
    if not isinstance(label, str) or not label:
        return None
    names = {field.name for field in model._meta.get_fields()}
    return label if label in names else None  # not a field: the client's own guess


def _taxonomy_key(field: Any) -> str | None:
    """The taxonomy key a serializer field carries (``class Karni: taxonomies``), else ``None``."""
    from karni.taxonomy import get_taxonomy

    parent = getattr(field, "parent", None)
    while parent is not None and getattr(parent, "Meta", None) is None:
        parent = getattr(parent, "parent", None)
    model = getattr(getattr(parent, "Meta", None), "model", None)
    name = getattr(field, "source", None) or getattr(field, "field_name", None)
    if not isinstance(model, type) or not name:
        return None
    try:
        return name if get_taxonomy(model, str(name)) is not None else None
    except Exception:  # noqa: BLE001 - a malformed declaration fails at import (E570)
        return None


def _field_target_model(field: Any) -> type[Model] | None:
    """Resolve the model a (possibly many) related field points at."""
    child = getattr(field, "child_relation", None) or field
    queryset = getattr(child, "queryset", None)
    if queryset is not None:
        return queryset.model
    # Read-only relations carry no queryset: derive from the bound parent
    # serializer's model and the field's source.
    parent = getattr(field, "parent", None)
    while parent is not None and getattr(parent, "Meta", None) is None:
        parent = getattr(parent, "parent", None)
    model = getattr(getattr(parent, "Meta", None), "model", None)
    if model is None:
        return None
    name = getattr(field, "source", None) or getattr(field, "field_name", None)
    if not name:
        return None
    try:
        model_field = model._meta.get_field(name)
    except FieldDoesNotExist:
        return None
    return getattr(model_field, "related_model", None)


def _default_router() -> Any | None:
    """Resolve and call the ``KARNI_API_ROUTER`` factory (``None`` on failure).

    Override / escape hatch: point ``KARNI_API_ROUTER`` at any zero-argument
    factory returning an object with a DRF ``registry``.
    """
    dotted = getattr(settings, "KARNI_API_ROUTER", DEFAULT_ROUTER_FACTORY)
    try:
        factory = import_string(dotted)
    except ImportError:
        return None
    return factory()


def _registered_route(match: Callable[[Any], bool]) -> tuple[str, type] | None:
    """``(prefix, viewset)`` of the first registered viewset that satisfies ``match``."""
    router = _default_router()
    if router is None:
        return None
    for prefix, viewset, _basename in getattr(router, "registry", ()):
        if match(viewset):
            return str(prefix), viewset
    return None


def _registered_prefix(match: Callable[[Any], bool]) -> str | None:
    """First router prefix whose registered viewset satisfies ``match``."""
    route = _registered_route(match)
    return route[0] if route is not None else None


def _serves(viewset: type, model: type[Model]) -> bool:
    from karni.api.routers import serves_model

    return serves_model(viewset, model)


def _filter_param(viewset: type, model: type[Model], field: str, parent_view: Any) -> str | None:
    """The query parameter ``viewset``'s list filters ``field`` with (exact), else ``None``.

    The filterset is the one the list documents and applies: each filter
    backend's ``get_filterset_class``, for the requester of the schema (a
    field ``Karni.field_roles`` hides from them has no filter).
    """
    try:
        view = viewset(
            request=getattr(parent_view, "request", None),
            format_kwarg=None,
            action="list",
            args=(),
            kwargs={},
        )
    except Exception:  # noqa: BLE001 - a viewset that cannot be built has no filters to read
        return None
    queryset = model._default_manager.none()
    for backend in getattr(view, "filter_backends", ()):
        get_filterset_class = getattr(backend(), "get_filterset_class", None)
        if get_filterset_class is None:
            continue
        try:
            filterset = get_filterset_class(view, queryset)
        except Exception:  # noqa: BLE001 - a misconfigured filterset is reported by its own list
            continue
        for name, declared in (getattr(filterset, "base_filters", None) or {}).items():
            if declared.field_name == field and declared.lookup_expr == "exact":
                return str(name)
    return None


def _route_for_viewset(viewset_class: type) -> str | None:
    """Router prefix under which exactly ``viewset_class`` is registered."""
    return _registered_prefix(lambda registered: registered is viewset_class)


def _route_for_model(model: type[Model]) -> str | None:
    """Router prefix of the first registered viewset serving ``model``.

    Same model → viewset rule as relation scoping
    (:func:`karni.api.routers.viewset_for_model`): registry order, the
    viewset's ``model`` else ``queryset.model``.
    """
    from karni.api.routers import serves_model

    return _registered_prefix(lambda registered: serves_model(registered, model))


def add_auth_mode(result: dict, generator: object, request: object, public: bool) -> dict:
    """drf-spectacular postprocessing hook: expose the backend auth mode.

    ``@karni/ui``'s AuthProvider defaults its mode from this root-level
    ``x-karni-auth-mode`` value (a prop overrides it). Remove the hook from
    ``SPECTACULAR_SETTINGS["POSTPROCESSING_HOOKS"]`` to opt out.
    """
    from django.conf import settings

    result["x-karni-auth-mode"] = getattr(settings, "KARNI_AUTH_MODE", "jwt")
    return result


def add_api_versions(result: dict, generator: object, request: object, public: bool) -> dict:
    """drf-spectacular postprocessing hook: list the API versions.

    While versions are mounted the document gets a root-level ``x-karni-api-versions``, a list
    of ``{"name", "current", "deprecated", "sunset", "notes"}`` (the last two when set), and
    ``x-karni-api-version``, the version this document describes. ``karni types`` reads the
    list to write a client per version. Nothing is added while the API is unversioned.
    """
    from karni.api.versions import current_version, versions

    mounted = versions()
    if not mounted:
        return result
    current = current_version()
    entries = []
    for version in mounted.values():
        entry: dict[str, object] = {
            "name": version.name,
            "current": version.name == current,
            "deprecated": version.deprecated,
        }
        if version.sunset is not None:
            entry["sunset"] = version.sunset.isoformat()
        if version.notes:
            entry["notes"] = version.notes
        entries.append(entry)
    result["x-karni-api-versions"] = entries
    result["x-karni-api-version"] = getattr(generator, "api_version", None) or current
    return result


_SCHEMA_REF = "#/components/schemas/"


class _EnumOwner(NamedTuple):
    """Who a choice property belongs to: the model, else the serializer component."""

    name: str  # "Booking"
    qualified: str  # "EventsBooking" (app label first), the fallback on a clash
    is_model: bool


def postprocess_schema_enums(
    result: dict[str, Any], generator: Any, **kwargs: Any
) -> dict[str, Any]:
    """drf-spectacular postprocessing hook: shared choice enums, named by model and field.

    Runs drf-spectacular's ``postprocess_schema_enums`` (every choice set
    becomes one shared ``<Field>Enum`` component), then renames the enums
    whose plain name collided. When two models expose a ``status`` field with
    different choices, drf-spectacular names them ``<Component><Field>Enum``
    or, when a choice set appears in several components, with a hash such as
    ``Status469Enum`` that changes whenever the choices do. Karni names them
    ``<Model><Field>Enum`` instead (``BookingStatusEnum``, ``EventStatusEnum``),
    so generated TypeScript types keep readable, stable names:

    * A field name used for one choice set keeps drf-spectacular's plain
      ``<Field>Enum``, so schemas without a collision do not change.
    * The model is the serializer's ``Meta.model``. A serializer without a
      model contributes its component name, as drf-spectacular does.
    * One choice set shared by several models stays one enum, named after
      all of them in alphabetical order (``InvoiceOrderStatusEnum``).
    * Two models of the same name in different apps get the app label in
      front (``EventsBookingStatusEnum``). An enum whose name is still taken
      keeps drf-spectacular's name.
    * drf-spectacular's collision warning is dropped for the enums Karni
      named. Every other warning is reported as usual.

    Override / escape hatch: a choice set listed in
    ``SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"]`` keeps the project's name.
    For drf-spectacular's own naming, list
    ``"drf_spectacular.hooks.postprocess_schema_enums"`` in
    ``POSTPROCESSING_HOOKS`` in place of this hook, or point it at your own.
    """
    from drf_spectacular.drainage import GENERATOR_STATS
    from drf_spectacular.hooks import postprocess_schema_enums as spectacular_enums

    before = set(result.get("components", {}).get("schemas", {}))
    caches = (GENERATOR_STATS._warn_cache, GENERATOR_STATS._error_cache)
    reported = [dict(cache) for cache in caches]
    silent = bool(GENERATOR_STATS.silent)
    with GENERATOR_STATS.silence():  # held back until Karni knows which collisions it named
        result = spectacular_enums(result, generator, **kwargs)
    schemas = result.get("components", {}).get("schemas", {})
    renames = _enum_renames(schemas, generator, created=set(schemas) - before)
    if renames:
        _rename_schemas(result, generator, renames)
    resolved = tuple(f'resolved with "{old}"' for old in renames)
    for cache, earlier in zip(caches, reported, strict=True):
        for message in [m for m in cache if cache[m] > earlier.get(m, 0)]:
            if any(marker in message for marker in resolved):
                if message in earlier:
                    cache[message] = earlier[message]
                else:
                    del cache[message]
            elif not silent and message not in earlier:
                print(message, file=sys.stderr)  # what drf-spectacular would have printed
    return result


def _enum_renames(
    schemas: Mapping[str, Any], generator: Any, *, created: set[str]
) -> dict[str, str]:
    """``{drf-spectacular's name: Karni's name}`` for the enums whose plain name collided."""
    from drf_spectacular.plumbing import load_enum_name_overrides
    from drf_spectacular.settings import spectacular_settings

    suffix = str(spectacular_settings.ENUM_SUFFIX)
    overridden = set(load_enum_name_overrides().values())
    users: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for component, properties in _property_maps(schemas):
        for prop, prop_schema in properties.items():
            enum = _enum_target(prop_schema)
            if enum is not None and enum in created:
                users[enum].append((component, prop))
    wanted: dict[str, tuple[str, str]] = {}
    for enum, uses in users.items():
        if enum in overridden or any(_camelize(prop) + suffix == enum for _, prop in uses):
            continue  # the project's override, or drf-spectacular's plain <Field>Enum
        owners = [_enum_owner(generator, component) for component, _ in uses]
        owners = [owner for owner in owners if owner.is_model] or owners
        fields = "".join(sorted({_camelize(prop) for _, prop in uses}))
        wanted[enum] = (
            "".join(sorted({owner.name for owner in owners})) + fields + suffix,
            "".join(sorted({owner.qualified for owner in owners})) + fields + suffix,
        )
    return _assign_enum_names(wanted, taken=set(schemas))


def _assign_enum_names(wanted: Mapping[str, tuple[str, str]], *, taken: set[str]) -> dict[str, str]:
    """Pick each enum's short name, else its app-qualified one, never a name in use.

    A name two enums want goes to neither (both try the next form), so the
    result does not depend on order. An enum with no free name is left out
    and keeps drf-spectacular's name.
    """
    chosen: dict[str, str] = {}
    for form in (0, 1):
        pending = [enum for enum in sorted(wanted) if enum not in chosen]
        demand = Counter(wanted[enum][form] for enum in pending)
        for enum in pending:
            name = wanted[enum][form]
            free = name == enum or (name not in taken and name not in chosen.values())
            if demand[name] == 1 and free:
                chosen[enum] = name
    return {old: new for old, new in chosen.items() if old != new}


def _property_maps(schemas: Mapping[str, Any]) -> Iterator[tuple[str, Mapping[str, Any]]]:
    """``(component, properties)`` pairs, as drf-spectacular's enum hook walks them."""

    def walk(name: str, node: Any) -> Iterator[tuple[str, Mapping[str, Any]]]:
        if isinstance(node, list):
            for item in node:
                yield from walk(name, item)
        elif isinstance(node, dict):
            properties = node.get("properties")
            if isinstance(properties, dict) and properties:
                yield name, properties
            for key in ("oneOf", "allOf", "anyOf"):
                yield from walk(name, node.get(key, []))

    for name, schema in schemas.items():
        yield from walk(name, schema)


def _enum_target(schema: Any) -> str | None:
    """The component a property's choices point at (drf-spectacular puts it first)."""
    if isinstance(schema, dict) and schema.get("type") == "array":
        schema = schema.get("items")
    if not isinstance(schema, dict):
        return None
    ref = schema.get("$ref")
    for key in ("allOf", "oneOf"):
        branches = schema.get(key)
        if ref is None and isinstance(branches, list) and branches:
            first = branches[0]
            ref = first.get("$ref") if isinstance(first, dict) else None
    if isinstance(ref, str) and ref.startswith(_SCHEMA_REF):
        return ref.removeprefix(_SCHEMA_REF)
    return None


def _enum_owner(generator: Any, component: str) -> _EnumOwner:
    """The model behind ``component``'s serializer, else the component's base name."""
    from drf_spectacular.settings import spectacular_settings

    model = _serializer_model(generator, component)
    if model is not None:
        name = model.__name__
        return _EnumOwner(name, _camelize(model._meta.app_label) + name, is_model=True)
    # The request and patch twins of a component share its base name.
    if spectacular_settings.COMPONENT_SPLIT_PATCH:
        component = re.sub("^Patched(.+)", r"\1", component)
    if spectacular_settings.COMPONENT_SPLIT_REQUEST:
        component = re.sub("(.+)Request$", r"\1", component)
    return _EnumOwner(component, component, is_model=False)


def _serializer_model(generator: Any, component: str) -> type[Model] | None:
    """``Meta.model`` of the serializer registered as ``component``, if it has one."""
    from drf_spectacular.plumbing import ResolvedComponent

    registry = getattr(generator, "registry", None)
    if registry is None:
        return None
    try:
        resolved = registry[(component, ResolvedComponent.SCHEMA)]
    except KeyError:
        return None
    model = getattr(getattr(resolved.object, "Meta", None), "model", None)
    return model if isinstance(model, type) and issubclass(model, Model) else None


def _rename_schemas(result: dict[str, Any], generator: Any, renames: Mapping[str, str]) -> None:
    """Rename schema components (kept sorted) and every ``$ref`` that points at them."""
    from drf_spectacular.plumbing import ResolvedComponent

    components = result["components"]
    renamed = {renames.get(name, name): schema for name, schema in components["schemas"].items()}
    components["schemas"] = dict(sorted(renamed.items()))
    _rewrite_refs(result, {_SCHEMA_REF + old: _SCHEMA_REF + new for old, new in renames.items()})
    registry = getattr(generator, "registry", None)
    if registry is None:
        return
    for old, new in renames.items():  # so a later hook that rebuilds components agrees
        try:
            resolved = registry[(old, ResolvedComponent.SCHEMA)]
        except KeyError:
            continue
        del registry[resolved]
        resolved.name = new
        registry.register_on_missing(resolved)


def _rewrite_refs(node: Any, refs: Mapping[str, str]) -> None:
    """Point every ``$ref`` found in ``refs`` at its new target, in place."""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref in refs:
            node["$ref"] = refs[ref]
        for value in node.values():
            _rewrite_refs(value, refs)
    elif isinstance(node, list):
        for item in node:
            _rewrite_refs(item, refs)


def _camelize(name: str) -> str:
    """``device_type`` to ``DeviceType``, the rule drf-spectacular names enums with."""
    return re.sub(r"(?:^|_)(.)", lambda match: match.group(1).upper(), name)
