"""karni import design --editable: the links of a <nav> become a menu, named by its label.

A design often writes its main links straight inside ``<nav>``, with a button
and a dropdown beside them, or a footer ``<nav>`` that starts with a heading.
The run of links becomes a menu of its own (the rest stays as written), named
from the navigation's ``aria-label`` or ``id``. Links that differ in markup
each keep their text as a block, never one block with the links inside.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from karni_cli.design.site import plan

PAGES = {"index.html": "Home", "about.html": "About", "contact.html": "Contact"}

LANTERN_NAV = (
    '<nav aria-label="Main navigation" id="nav">{links}'
    '<div class="more-nav" id="morenav">'
    '<button type="button" class="btn" id="moretoggle" aria-expanded="false">More</button>'
    '<div class="drop" id="moredrop"><a href="team.html">Team</a><a href="jobs.html">Jobs</a>'
    "</div></div></nav>"
)
LANTERN_FOOTER = (
    '<nav class="f-links" aria-label="Footer"><h3>Explore the works</h3>'
    '<a href="about.html">About</a><a href="contact.html">Contact</a>'
    '<a href="team.html">Team</a></nav>'
)
MEADOW_NAV = (
    '<nav class="main" id="mainNav" aria-label="Main">\n  {links}\n'
    '  <a class="give" href="give.html">Give today</a>\n</nav>'
)


def _links(current: str, separator: str = "") -> str:
    found = []
    for href, title in PAGES.items():
        mark = ' class="on" aria-current="page"' if href == current else ""
        found.append(f'<a href="{href}"{mark}>{title}</a>')
    return separator.join(found)


def _design(root: Path, nav: str, footer: str = "", separator: str = "") -> Path:
    design = root / "design"
    design.mkdir()
    extra = {"team.html": "Team", "jobs.html": "Jobs", "give.html": "Give"}
    for href, title in {**PAGES, **extra}.items():
        header = nav.replace("{links}", _links(href, separator))
        (design / href).write_text(
            f'<html lang="en"><head><title>{title}</title></head><body>'
            f'<header><a class="brand" href="index.html">Lantern Works</a>{header}</header>'
            f"<main><h1>{title}</h1><p>Words about {title.lower()} here.</p></main>"
            f"<footer>{footer}<p>Made with care in a small town.</p></footer></body></html>"
        )
    return design


def _base(result: Any) -> str:
    return str(result.templates["templates/website/base.html"])


def _seed(result: Any, name: str) -> str:
    return str(result.templates[f"templates/website/menus/{name}.html"])


def _targets(seed: str) -> list[str]:
    """The pages a menu's seed links to, by their URL names."""
    return re.findall(r"href=\"\{% url 'website:([\w-]+)' %\}\"", seed)


def _blocks_with_links(template: str) -> list[str]:
    blocks = re.findall(r"\{% editable [^%]*%\}(.*?)\{% endeditable %\}", template, re.DOTALL)
    return [block for block in blocks if "{% url" in block or "<a " in block]


def test_links_beside_a_dropdown_become_a_menu_named_by_the_label(tmp_path: Path) -> None:
    result = plan(_design(tmp_path, LANTERN_NAV, LANTERN_FOOTER), "website", editable=True)
    assert sorted(result.editable.menus) == ["footer", "main", "more"]
    base = _base(result)
    assert '{% get_menu "main" seed="website/menus/main.html" as menu_main %}' in base
    assert _blocks_with_links(base) == []
    assert _targets(_seed(result, "main")) == ["home", "about", "contact"]
    assert _targets(_seed(result, "more")) == ["team", "jobs"]
    # The button and the heading stay as written, around the menus, their texts blocks.
    assert re.search(r'<button [^>]*id="moretoggle"[^>]*>\{% editable "[^"]+" %\}More', base)
    assert re.search(r"<h3>\{% editable \"[^\"]+\" %\}Explore the works", base)


def test_a_footer_nav_that_starts_with_a_heading_is_a_menu(tmp_path: Path) -> None:
    result = plan(_design(tmp_path, LANTERN_NAV, LANTERN_FOOTER), "website", editable=True)
    seed = _seed(result, "footer")
    assert _targets(seed) == ["about", "contact", "team"]
    assert "<h3>" not in seed


def test_a_link_that_differs_stays_beside_the_menu_with_its_own_block(tmp_path: Path) -> None:
    design = _design(tmp_path, MEADOW_NAV, separator="\n  ")
    result = plan(design, "website", editable=True)
    assert result.editable.menus == ["main"]
    base = _base(result)
    assert _blocks_with_links(base) == []
    assert _targets(_seed(result, "main")) == ["home", "about", "contact"]
    assert re.search(r'<a class="give" href="[^"]+">\{% editable "[^"]+" %\}Give today', base)


def test_a_menu_keeps_the_name_the_last_import_gave_it(tmp_path: Path) -> None:
    design = _design(tmp_path, LANTERN_NAV, LANTERN_FOOTER)
    previous = {"editable": {"menus": {"header": "website/menus/header.html"}, "keys": {}}}
    result = plan(design, "website", editable=True, previous=previous)
    # The dropdown was "header" before it had a name of its own: kept, so its edits stay.
    assert sorted(result.editable.menus) == ["footer", "header", "main"]
    assert _targets(_seed(result, "header")) == ["team", "jobs"]
