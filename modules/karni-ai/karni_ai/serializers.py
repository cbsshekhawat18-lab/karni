"""The request bodies of ``POST /api/ai/extract/`` and ``POST /api/ai/prompt/``."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

__all__ = ["ExtractSerializer", "PromptSerializer"]


class ExtractSerializer(serializers.Serializer[Any]):
    """``resource`` (a router prefix) and exactly one of ``text``, ``url``, ``file``.

    ``file`` is a PDF upload (multipart). Which one is given, and its limits,
    are checked by :func:`karni_ai.sources.read_source` (AI010).
    """

    resource = serializers.CharField(max_length=100)
    text = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)
    url = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    file = serializers.FileField(required=False, allow_empty_file=False)


class PromptSerializer(serializers.Serializer[Any]):
    """``task`` (a registered task's name), ``input`` (the text) and an optional ``schema``.

    The task's own limits and schema rules are checked by
    :class:`karni_ai.prompts.Prompter` (AI017, AI018). There is no field for a
    system prompt: the task's instructions come from the server's registry.
    """

    task = serializers.CharField(max_length=50)
    input = serializers.CharField(allow_blank=True, trim_whitespace=False)
    schema = serializers.JSONField(required=False, allow_null=True)
