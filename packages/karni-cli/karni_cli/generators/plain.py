"""Experimental. Plain names and help texts for ``karni make model --admin simple``.

A team that is not technical reads the admin, so a field is named the way the
page shows it: ``link_url`` is "link address", ``image`` is "picture" and
``image_alt`` is "picture description". ``*_alt`` fields and ``published`` get
the one help line every such list needs. Only a name Django's own would show
differently, and a help text the reader needs, are written.
"""

from __future__ import annotations

import ast

from karni_cli.generators.fields import FieldSpec, Rendered
from karni_cli.generators.pysource import call, pystr

#: Words the admin shows in plainer ones.
PLAIN_WORDS = {"url": "address", "alt": "description", "image": "picture", "img": "picture"}

ALT_HELP = "What the picture shows, for people who cannot see it."
PUBLISHED_HELP = "Untick to keep this off the site until it is ready."


def verbose_name(spec: FieldSpec) -> str | None:
    """The plain name of a field, or ``None`` when Django's own already reads plainly."""
    words = spec.name.split("_")
    plain = " ".join(PLAIN_WORDS.get(word, word) for word in words)
    return plain if plain != " ".join(words) else None


def help_text(spec: FieldSpec) -> str | None:
    """The one line of help a field of that name and kind needs, if any."""
    if spec.name.endswith("_alt"):
        return ALT_HELP
    if spec.kind == "bool" and spec.name in {"published", "is_published"}:
        return PUBLISHED_HELP
    return None


def plain_kwargs(spec: FieldSpec) -> list[str]:
    """``verbose_name=`` and ``help_text=`` arguments for a field, as source."""
    out: list[str] = []
    name = verbose_name(spec)
    if name is not None:
        out.append(f"verbose_name={pystr(name)}")
    text = help_text(spec)
    if text is not None:
        out.append(f"help_text={pystr(text)}")
    return out


def add_kwargs(out: Rendered, start: int, extra: list[str], indent: str, line_length: int) -> None:
    """Append ``extra`` arguments to the one field statement ``out.lines[start:]`` holds.

    A statement this cannot read (a field that writes several) is left as it is.
    """
    if not extra:
        return
    text = "\n".join(out.lines[start:]).strip()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assign):
        return
    assign = tree.body[0]
    value = assign.value
    target = assign.targets[0]
    if not isinstance(value, ast.Call) or not isinstance(target, ast.Name):
        return
    func = ast.get_source_segment(text, value.func)
    parts = [ast.get_source_segment(text, node) for node in (*value.args, *value.keywords)]
    args = [part for part in parts if part is not None]
    if func is None or len(args) != len(parts):
        return
    out.lines[start:] = [call(f"{target.id} = {func}", [*args, *extra], indent, line_length)]
