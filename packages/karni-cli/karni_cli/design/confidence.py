"""Experimental. How sure ``karni design analyze`` is of each model it proposes: a score from 0 to 1.

A proposal is as good as its evidence. The score multiplies three measures
and adds small bonuses, and every part is a reason the report states in one
line:

* **Structure.** How alike the rows' element trees are
  (:func:`karni_cli.design.scan.likeness`): the detail pages' trees for a
  model with a page per row, else the items' trees in each list. Rows that
  share a head and hold different things are a layout, not a model.
* **Rows.** Two rows are a weak pattern, four or more a strong one.
* **Content.** The fields whose values differ between rows. A list whose
  items differ in one short text is closer to page copy than to a model.
* **Bonuses.** A detail page per row, the same rows on several pages, an
  image field, and other models pointing at it each make a model likelier.
  A list that no class or heading names (only its page does) is less likely.

``karni design analyze --min-confidence`` (default :data:`MIN_CONFIDENCE`)
leaves the models below it out of the commands and the map, and names them
on one line.

Override / escape hatch: pass ``score=`` to :func:`karni_cli.design.analyze.analyze`
to replace :func:`score`, or ``--min-confidence 0`` to keep every proposal.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

from karni_cli.design.scan import likeness, trees

if TYPE_CHECKING:
    from karni_cli.design.proposal import Model

__all__ = ["MIN_CONFIDENCE", "MIN_ROWS", "PATTERNS", "Confidence", "score"]

#: The score below which a proposal is left out of the commands and the map.
MIN_CONFIDENCE: Final = 0.5

#: The known patterns (:func:`karni_cli.design.proposal.pattern_of`), as the report names them.
PATTERNS: Final = {
    "faq": "a known pattern: questions and answers",
    "cards": "a known pattern: news or story cards",
}

#: A model needs this many rows, unless a known pattern or a page per row shows it is one.
MIN_ROWS: Final = 3

#: Field kinds that are no content of their own: the key, the order, the parent.
_STRUCTURAL: Final = frozenset({"key", "position", "page", "child"})


@dataclass
class Confidence:
    """A proposal's score (0 to 1) and the reasons for it, each a few words."""

    score: float
    reasons: list[str] = field(default_factory=list)

    def line(self) -> str:
        return "; ".join(self.reasons)

    def to_dict(self) -> dict[str, object]:
        return {"score": self.score, "reasons": list(self.reasons)}


def _structure(model: Model) -> tuple[float, str]:
    if model.family is not None:
        return model.family.likeness, model.family.evidence()
    scores: list[float] = []
    for source in model.sources:
        entries = [entry for entry in source.entries if entry.entity is not None]
        if len(entries) < 2 or source.kind == "detail":
            continue
        found = trees([[entry.node] for entry in entries], [e.page.text for e in entries])
        scores.append(min(likeness(found)))
    least = min(scores, default=1.0)
    return least, f"items' element trees {round(least * 100)}% alike"


def _value_key(value: object) -> object:
    """A value as something to compare: text as itself, a row (an entity) by identity."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return tuple(_value_key(item) for item in value)
    return id(value)


def _varying(model: Model) -> list[str]:
    names: list[str] = []
    for f in model.columns:
        if f.kind in _STRUCTURAL or f.decide or f.name == "slug":
            continue
        if f.target is not None and f.target is model.parent:
            continue
        values = {_value_key(value) for value in f.values.values()}
        if len(values) > 1 or f.optional:
            names.append(f.name)
    return names


def score(model: Model, models: Sequence[Model] = ()) -> Confidence:
    """The confidence in ``model`` from its rows' structure, its rows and its content.

    ``models`` are every model of the analysis: one that others point at is likelier.
    """
    alike, structure = _structure(model)
    rows = model.rows
    varying = _varying(model)
    value = alike * min(1.0, 0.4 + 0.15 * rows) * min(1.0, 0.45 + 0.15 * len(varying))
    reasons = [structure, f"{rows} row(s)", f"{len(varying)} field(s) vary"]
    if model.family is not None:
        value += 0.1
    pages = {page.path for source in model.sources for page in source.pages}
    if model.family is None and len(pages) > 1 and model.kind == "items":
        value += 0.05
        reasons.append(f"the same rows on {len(pages)} pages")
    if any(f.slot_kind == "image" for f in model.columns):
        value += 0.05
        reasons.append("an image")
    pointing = sorted(
        {
            other.name
            for other in models
            if other is not model
            and other.parent is not model
            and any(f.target is model for f in other.fields)
        }
    )
    if pointing:
        value += 0.1
        reasons.append(f"{', '.join(pointing)} point(s) at it")
    if model.pattern:
        value += 0.1
        reasons.append(PATTERNS[model.pattern])
    if model.named_by == "page":
        value -= 0.3
        reasons.append("no class or heading names it")
    if model.kind == "pages":
        value -= 0.1
        reasons.append("a different list on each page")
    return Confidence(round(max(0.0, min(1.0, value)), 2), reasons)
