"""karni import design --editable --map: a block key starts with its page's name.

A model's detail pages in one folder share their blocks' keys under the model's
name, so one template can replace them later. Pages the map puts in one model
from elsewhere (two pages at the top of the design) keep their own names: a key
reads ``involved.main.…``, never the name of a model the client never sees.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from karni_cli.design.site import plan

PAGE = (
    '<html lang="en"><head><title>{title}</title></head><body>'
    '<header><nav><a href="{up}index.html">Home</a><a href="{up}involved.html">Help</a></nav>'
    "</header><main><h1>{title}</h1><p>Ways to take part with us.</p>"
    "<p>{lead}</p></main><footer><p>Made in a small town.</p></footer></body></html>"
)


def _page(design: Path, path: str, title: str, lead: str) -> None:
    up = "../" * path.count("/")
    (design / path).parent.mkdir(parents=True, exist_ok=True)
    (design / path).write_text(PAGE.format(title=title, lead=lead, up=up))


def _map(model: str, pages: list[str]) -> dict[str, Any]:
    return {
        "app": "website",
        "models": [
            {
                "name": model,
                "fields": [{"name": "title", "type": "str"}],
                "sources": [{"pages": pages, "values": {"title": "h1"}}],
            }
        ],
    }


def _keys(result: Any, template: str) -> list[str]:
    return re.findall(r'\{% editable "([^"]+)" %\}', result.templates[template])


def test_pages_at_the_top_keep_their_own_names(tmp_path: Path) -> None:
    design = tmp_path / "design"
    _page(design, "index.html", "Home", "Welcome in.")
    _page(design, "involved.html", "Get involved", "Give an hour a week.")
    _page(design, "contact.html", "Contact", "Write to us any day.")
    pages = ["involved.html", "contact.html"]
    result = plan(design, "website", editable=True, content_map=_map("Way", pages))
    involved = _keys(result, "templates/website/involved.html")
    contact = _keys(result, "templates/website/contact.html")
    assert involved and all(key.startswith("involved.") for key in involved)
    assert contact and all(key.startswith("contact.") for key in contact)
    assert not any(key.startswith("way.") for key in [*involved, *contact])


def test_detail_pages_in_one_folder_share_their_keys(tmp_path: Path) -> None:
    design = tmp_path / "design"
    _page(design, "index.html", "Home", "Welcome in.")
    _page(design, "involved.html", "Get involved", "Give an hour a week.")
    _page(design, "courses/pottery.html", "Pottery", "Clay and a wheel.")
    _page(design, "courses/drawing.html", "Drawing", "Pencil and paper.")
    pages = ["courses/pottery.html", "courses/drawing.html"]
    result = plan(design, "website", editable=True, content_map=_map("Course", pages))
    pottery = _keys(result, "templates/website/courses_pottery.html")
    drawing = _keys(result, "templates/website/courses_drawing.html")
    shared = "course.main.ways_to_take_part"
    assert shared in pottery and shared in drawing
