"""The AI API, auto-registered at ``/api/ai/``.

* ``POST /api/ai/extract/`` with ``resource`` (a router prefix such as
  ``products``) and one of ``text``, ``url`` or ``file`` (a PDF) answers the
  import preview of the rows a language model read from the source: the
  proposed rows, a problem per field, the counts and the import job's id. It
  writes nothing to the resource. ``POST /api/<resource>/import/<id>/commit/``
  saves the rows once the user confirms. Only a signed-in user the resource's
  ``access`` lets create may call it, at most ``30/hour`` each (the
  ``ai.extract`` throttle scope).
* ``POST /api/ai/prompt/`` with ``task`` (a registered task's name), ``input``
  and an optional ``schema`` runs one prompt task with the configured provider
  (:mod:`karni_ai.prompts`) and answers ``{task, text, data, provider:
  "server", usage}``. A signed-in user may call it at most ``60/hour`` (the
  ``ai.prompt`` throttle scope). ``GET /api/ai/prompt/tasks/`` lists the tasks,
  for the browser's on-device model.
* ``GET /api/ai/`` lists the caller's own provider calls (tokens, cost),
  read-only. The admin shows everyone's.

Override / escape hatch: ``REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["ai.extract"]``
and ``["ai.prompt"]`` set the rates (``None`` turns one off),
``KARNI_AI_EXTRACTOR`` and ``KARNI_AI_PROMPTER`` swap the classes that run an
extraction and a prompt task.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from karni.api import Access, Authenticated, BaseViewSet, Owned, Throttle
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from karni_ai.exceptions import ExtractionRefused, ProviderError
from karni_ai.extraction import get_extractor
from karni_ai.models import AICall
from karni_ai.prompts import get_prompter, prompt_tasks
from karni_ai.serializers import ExtractSerializer, PromptSerializer

__all__ = ["AICallViewSet"]


def _refused(code: str, detail: str, status: int) -> Response:
    return Response({"code": code, "detail": detail}, status=status)


class AICallViewSet(BaseViewSet):
    """The usage log, each user reading their own calls, and the extract and prompt actions."""

    model = AICall
    route = "ai"
    access = Access(read=Owned("user"), write=Owned("user"))
    throttle = Throttle(extract="30/hour", prompt="60/hour")
    #: The extraction previews every proposed row, so its queries grow with the rows,
    #: like the import's own actions: unbudgeted.
    unbudgeted_actions = BaseViewSet.unbudgeted_actions | {"extract"}

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        raise MethodNotAllowed(
            "POST", detail="Calls are logged by extract/ and prompt/, never posted."
        )

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        raise MethodNotAllowed(request.method or "PUT", detail="The usage log is read-only.")

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        raise MethodNotAllowed("DELETE", detail="The usage log is read-only.")

    @extend_schema(
        request={
            "multipart/form-data": ExtractSerializer,
            "application/json": ExtractSerializer,
        },
        responses={201: OpenApiTypes.OBJECT},
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="extract",
        access=Authenticated(),
        parser_classes=[JSONParser, MultiPartParser, FormParser],
    )
    def extract(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Rows of a resource read from a source, as the import's preview."""
        body = ExtractSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        try:
            extraction = get_extractor(request).run(
                data["resource"],
                text=data.get("text") or None,
                url=data.get("url") or None,
                file=data.get("file"),
            )
        except ExtractionRefused as exc:
            return _refused(exc.code, exc.message, exc.status)
        except ProviderError as exc:
            return _refused(exc.code, exc.message, exc.status)
        return Response(extraction.to_dict(request), status=201)

    @extend_schema(request=PromptSerializer, responses={200: OpenApiTypes.OBJECT})
    @action(
        detail=False,
        methods=["post"],
        url_path="prompt",
        access=Authenticated(),
        parser_classes=[JSONParser],
    )
    def prompt(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """One prompt task run by the configured provider: the fallback of the browser's model."""
        body = PromptSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        try:
            answer = get_prompter(request).run(data["task"], data["input"], data.get("schema"))
        except (ExtractionRefused, ProviderError) as exc:
            return _refused(exc.code, exc.message, exc.status)
        return Response(answer.to_dict(), status=200)

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=["get"], url_path="prompt/tasks", access=Authenticated())
    def prompt_tasks(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """The prompt tasks, with the system prompt the browser's model is given."""
        return Response({"results": [task.to_dict() for task in prompt_tasks().values()]})
