"""Experimental. A form's ``<select>`` options as a list staff manage: one model per list.

A volunteer form's *area of interest*, a contact form's *topic*: the options
are content the client changes (a new programme, a topic dropped), so
``karni design analyze`` proposes a model for each list, filled from the
design's own options, with ``name``, ``slug`` and ``position``. The form's
field then points at it (the form side is ``karni make form``'s).

The first option with an empty value (*Choose an area*) is the prompt, not
a row. The same list on several pages (a newsletter form in every footer)
is one model.

Override / escape hatch: the proposal is a model in the content map like
any other: rename it, or delete it to keep the options in the template.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from karni_cli.design.parse import Node
from karni_cli.design.proposal import Namer
from karni_cli.design.values import pascal, singular, slugify, words


def page_name(path: str) -> str:
    """``get-involved.html`` → get involved, ``news/index.html`` → news."""
    stem = path.rsplit(".", 1)[0].removesuffix("/index")
    return " ".join(words(stem.rsplit("/", 1)[-1])) or "page"


__all__ = ["ChoiceList", "choice_lists"]

#: Why the analysis is sure of a list of options (see :mod:`karni_cli.design.confidence`).
SCORE: Final = 0.9
REASON: Final = "a known pattern: a form's <select> options, a list staff manage"


@dataclass
class ChoiceList:
    """The options of one ``<select>``: the model that holds them and where they are."""

    name: str
    page: str
    selector: str
    options: list[str]
    label: str = ""

    def command(self, app: str) -> str:
        return (
            f"karni make model {self.name} name:str:80 slug:slug:name position:int "
            f"--app {app} --order position"
        )

    def reasons(self) -> list[str]:
        return [REASON, f"{len(self.options)} option(s)"]

    def render(self) -> list[str]:
        example = self.options[0] if self.options else ""
        return [
            (
                f"{self.name}: {len(self.options)} row(s), the options of {self.selector} on "
                f"{self.page}, confidence {SCORE:.2f}"
            ),
            f"  why: {'; '.join(self.reasons())}",
            f"  name      str:80      {example}",
            f"  slug      slug:name   {slugify(example)}",
            "  position  int         1",
            "  note: the form's field points at it (karni make form)",
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": "choices",
            "rows": len(self.options),
            "confidence": {"score": SCORE, "reasons": self.reasons()},
            "page": self.page,
            "select": self.selector,
            "options": list(self.options),
        }

    def map_entry(self) -> dict[str, Any]:
        """The content map's model: a row per option, keyed by its name."""
        return {
            "name": self.name,
            "confidence": SCORE,
            "fields": {"name": "str:80", "slug": "slug:name", "position": "int"},
            "key": "slug",
            "sources": [
                {
                    "page": self.page,
                    "items": f"{self.selector} option:not([value=''])",
                    "key": {"from": "field", "field": "name"},
                    "position": True,
                    "values": {"name": ":scope"},
                }
            ],
        }


def _inside(node: Node, tag: str) -> bool:
    current = node.parent
    while current is not None:
        if current.kind == "element" and current.tag == tag:
            return True
        current = current.parent
    return False


def _label(select: Node, root: Node, source: str) -> str:
    own = select.attr(source, "id") or ""
    for node in root.iter_elements():
        if node.tag == "label" and own and node.attr(source, "for") == own:
            return node.plain_text(source).rstrip(" *")
    return ""


def _name(select: Node, label: str, page: str, source: str) -> str:
    """The ``name`` attribute's words, else the id's, else a short label (not a
    question), else the page's name and ``Option``."""
    for text in (select.attr(source, "name") or "", select.attr(source, "id") or ""):
        found = words(text)
        if found and all(len(w) > 2 or w in ("of", "to") for w in found):
            return pascal(" ".join([*found[:-1], singular(found[-1])]))
    found = Namer().label_words(label, limit=2)
    if found and not label.rstrip().endswith("?"):
        return pascal(" ".join([*found[:-1], singular(found[-1])]))
    return pascal(f"{page_name(page)} option")


def choice_lists(pages: list[tuple[str, Node, str]], taken: set[str]) -> list[ChoiceList]:
    """The ``<select>`` lists inside the forms of ``pages`` (path, root, markup).

    ``taken`` holds the model names in use: a list's name never repeats one.
    """
    found: list[ChoiceList] = []
    seen: set[tuple[str, ...]] = set()
    names = set(taken)
    for path, root, source in pages:
        for select in root.iter_elements():
            if select.tag != "select" or not _inside(select, "form"):
                continue
            options = [
                option.plain_text(source)
                for option in select.iter_elements()
                if option.tag == "option"
                and (option.attr(source, "value") is None or option.attr(source, "value"))
                and option.plain_text(source)
            ]
            if len(options) < 2 or tuple(options) in seen:
                continue
            seen.add(tuple(options))
            label = _label(select, root, source)
            name = base = _name(select, label, path, source)
            counter = 2
            while name in names:
                name, counter = f"{base}{counter}", counter + 1
            names.add(name)
            own = select.attr(source, "id")
            selector = f"select#{own}" if own else f'select[name="{select.attr(source, "name")}"]'
            found.append(ChoiceList(name, path, selector, options, label))
    return found
