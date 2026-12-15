"""karni import design --editable: option texts are blocks, and no attribute repeats one.

A ``<select>``'s options are text the client sees, so each is a block. A data
attribute that repeats a block's text (``data-amount="25"`` on the button that
shows ``$25``, ``data-copy`` beside the number) is reported (C153), and where
it can, the template derives the attribute from the block, so an edit in the
admin changes both.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from django.template import Context, Engine

from karni_cli.design.site import plan

PAGE = (
    '<html lang="en"><head><title>{title}</title></head><body>'
    '<header><nav><a href="index.html">Home</a><a href="give.html">Give</a></nav></header>'
    "<main><h1>{title}</h1>{main}</main><footer><p>Made in a small town.</p></footer>"
    "</body></html>"
)
GIVE = (
    '<form action="#"><label>How often<select name="often">'
    '<option value="once">One time</option><option value="monthly">Every month</option>'
    "</select></label></form>"
    '<div class="amounts"><button type="button" data-amount="25">$25</button>'
    '<button type="button" data-amount="1000">$1,000</button>'
    '<button type="button" data-share="40">40%</button></div>'
    '<p class="account"><span class="number">111 900 659</span> '
    '<button type="button" data-copy="111900659">Copy</button></p>'
)


def _plan(tmp_path: Path) -> Any:
    design = tmp_path / "design"
    design.mkdir()
    (design / "index.html").write_text(PAGE.format(title="Home", main="<p>Welcome in.</p>"))
    (design / "give.html").write_text(PAGE.format(title="Give", main=GIVE))
    return plan(design, "website", editable=True)


def _rendered(attribute: str) -> str:
    """The attribute's template as the page renders it, the block unedited."""
    plain = re.sub(r'\{% editable "[^"]+" %\}|\{% endeditable %\}', "", attribute)
    return Engine().from_string(plain).render(Context())


def _attribute(template: str, name: str, shown: str) -> str:
    found = re.search(
        rf'{name}="(\{{% filter [^%]+%\}}\{{% editable "[^"]+" %\}}'
        rf"{re.escape(shown)}\{{% endeditable %\}}\{{% endfilter %\}})\"",
        template,
    )
    assert found, f"{name} is not derived from {shown!r}"
    return found.group(1)


def test_option_texts_are_blocks(tmp_path: Path) -> None:
    give = _plan(tmp_path).templates["templates/website/give.html"]
    assert re.search(r'<option value="once">\{% editable "give\.[^"]+" %\}One time', give)
    assert re.search(r'<option value="monthly">\{% editable "give\.[^"]+" %\}Every month', give)


def test_an_attribute_that_repeats_a_block_is_derived_from_it(tmp_path: Path) -> None:
    result = _plan(tmp_path)
    give = result.templates["templates/website/give.html"]
    assert _rendered(_attribute(give, "data-amount", "$25")) == "25"
    assert _rendered(_attribute(give, "data-amount", "$1,000")) == "1000"
    assert _rendered(_attribute(give, "data-copy", "111 900 659")) == "111900659"
    # The attribute and the text read the same block.
    amount = _attribute(give, "data-amount", "$25")
    key = re.search(r'\{% editable "([^"]+)" %\}', amount)
    assert key and give.count(f'{{% editable "{key.group(1)}" %}}$25') == 2
    notes = [n for n in result.editable.notes if n.startswith("C153 ")]
    assert len([n for n in notes if "the template derives it from the block" in n]) == 3
    assert any('<button data-copy="111900659">' in n and "give.html:" in n for n in notes)


def test_an_attribute_the_import_cannot_derive_is_reported(tmp_path: Path) -> None:
    result = _plan(tmp_path)
    give = result.templates["templates/website/give.html"]
    assert 'data-share="40"' in give  # "%" is not a character the template leaves out
    note = next(n for n in result.editable.notes if "data-share" in n)
    assert note.startswith("C153 give.html:")
    assert "derive the attribute from the block in the template" in note
