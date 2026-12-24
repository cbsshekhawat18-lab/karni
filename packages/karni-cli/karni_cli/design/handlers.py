"""A design's inline event handlers, moved into a script file the site loads.

Karni's Content-Security-Policy runs no inline script, and an event handler
attribute (``onclick="setAmount(25)"``, ``onsubmit="return send(this)"``)
is one. The import moves each into a script file of the site app
(``static/<app>/handlers.js``) and leaves a data attribute in its place:

.. code-block:: html

    <button onclick="setAmount(25)">       ->  <button data-on-click="setAmount(25)">

The file holds each handler's code once, as the body of a function the way
the browser runs an inline handler (``this`` is the element, ``event`` the
event, ``return false`` cancels it), and one listener per event type on the
document that finds the element with the attribute and runs its handler.
The page needs no inline script, so the policy needs no ``'unsafe-hashes'``.

A handler moves when every name it reads is the page's own (a function or
variable the design's scripts declare) or the browser's (``document``,
``event``, ``this``). One that reads a name only an inline handler sees
(``value`` for ``this.value``, ``form``, ``submit()``), or that handles
``load`` or ``error`` of an element (which can happen before the file
loads), cannot move: :class:`Handlers` lists it, and the import stops
rather than leave a handler that cannot run.

The finding and the file do not depend on how a page is written: the site
renderer asks :meth:`Handlers.attribute` for each handler attribute it meets.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Final

from karni_cli.design import script

__all__ = ["ATTRIBUTE_PREFIX", "MOVED_CODE", "STUCK_CODE", "Handler", "Handlers", "design_globals"]

#: The report's code for a handler the import moved, and for one it cannot move.
MOVED_CODE: Final = "C151"
STUCK_CODE: Final = "C152"
#: The attribute a moved handler leaves: ``data-on-click``.
ATTRIBUTE_PREFIX: Final = "data-on-"
#: ``<body>`` handlers of events the window has: they run on the window's event.
_WINDOW_EVENTS: Final = frozenset(
    {
        "load",
        "unload",
        "beforeunload",
        "pagehide",
        "pageshow",
        "resize",
        "scroll",
        "hashchange",
        "popstate",
        "online",
        "offline",
        "message",
        "storage",
        "beforeprint",
        "afterprint",
    }
)
#: Events of an element that may fire before a deferred script runs.
_EARLY_EVENTS: Final = frozenset({"load", "error", "abort"})
_HEADER: Final = """\
/* The design's inline event handlers, moved here by `karni import design`: the
   site's Content-Security-Policy runs no inline handler. An element names its
   handler in a data-on-<event> attribute, and a listener on the document runs
   it, with `this` the element and `event` the event, as the browser ran the
   inline one. Edit freely: the next import keeps an edited file. */
"""
_DISPATCH: Final = """\
  function run(type, element, event) {
    var handler = handlers[element.getAttribute("data-on-" + type)];
    if (handler && handler.call(element, event) === false) {
      event.preventDefault();
    }
  }
  function listen(type) {
    document.addEventListener(type, function (event) {
      var element = event.target;
      while (element && element.nodeType === 1) {
        if (element.hasAttribute("data-on-" + type)) {
          run(type, element, event);
          if (!event.bubbles || event.cancelBubble) {
            return;
          }
        } else if (!event.bubbles) {
          return;
        }
        element = element.parentNode;
      }
    }, true);
  }
"""


@dataclass
class Handler:
    """One handler attribute of the design."""

    where: str
    tag: str
    event: str
    code: str
    #: Why it cannot move, or ``""``.
    problem: str = ""

    @property
    def on_window(self) -> bool:
        return self.tag in ("body", "frameset") and self.event in _WINDOW_EVENTS

    def shown(self, width: int = 60) -> str:
        code = " ".join(self.code.split())
        if len(code) > width:
            code = code[: width - 3] + "..."
        return f"{self.where} <{self.tag} on{self.event}> {code}"


def design_globals(scripts: Iterable[str]) -> set[str]:
    """The names the design's scripts declare: what a moved handler may call."""
    names: set[str] = set()
    for text in scripts:
        names |= script.declared_names(text)
    return names


@dataclass
class Handlers:
    """The handlers of one import: which move, which cannot, and the file that runs them.

    :param names: the design's own global names (:func:`design_globals`).
    :param keep: keep a handler that cannot move as it is (``--keep-handlers``).
    """

    names: set[str]
    keep: bool = False
    found: dict[str, Handler] = field(default_factory=dict)

    def attribute(
        self, where: str, key: str, tag: str, name: str, code: str, raw: str, quote: str
    ) -> str | None:
        """The attribute that replaces ``name="raw"`` (``data-on-click="..."``).

        ``None`` keeps the attribute as the renderer writes it today
        (``{% csp_hash attribute %}``): a handler that cannot move, which
        the import refuses unless ``keep``. ``key`` identifies the attribute
        in the design (its page and offset): a part rendered twice is one handler.
        """
        event = name[2:].lower()
        handler = self.found.get(key)
        if handler is None:
            handler = Handler(where, tag, event, code, self._problem(tag, event, code))
            self.found[key] = handler
        if handler.problem:
            return None
        mark = quote or '"'
        return f"{ATTRIBUTE_PREFIX}{event}={mark}{raw}{mark}"

    def _problem(self, tag: str, event: str, code: str) -> str:
        if event in _EARLY_EVENTS and tag not in ("body", "frameset"):
            return (
                f"on{event} of <{tag}> can run before a script file loads: listen for it in the "
                "design's own script"
            )
        tokens = script.tokenize(code)
        unknown = [
            name
            for name in script.free_names(tokens)
            if name not in self.names and name not in script.BROWSER_GLOBALS
        ]
        if unknown:
            return (
                f"it reads {', '.join(unknown)}, which no script of the design declares (an "
                "inline handler also sees the element's own properties): write it with "
                "this.<name>, or declare the function in the design's script"
            )
        return ""

    @property
    def moved(self) -> list[Handler]:
        return [handler for handler in self.found.values() if not handler.problem]

    @property
    def stuck(self) -> list[Handler]:
        return [handler for handler in self.found.values() if handler.problem]

    def source(self) -> str:
        """The script file: each moved handler once, and a listener per event type."""
        moved = self.moved
        codes: dict[str, str] = {}
        for handler in moved:
            codes.setdefault(handler.code, handler.code)
        entries = [
            f"    {script.literal(code)}: function (event) {{\n      {_body(code)}\n    }}"
            for code in codes
        ]
        element_events = sorted({h.event for h in moved if not h.on_window})
        window_events = sorted({h.event for h in moved if h.on_window})
        lines = [
            _HEADER + "(function () {",
            "  var handlers = {",
            ",\n".join(entries),
            "  };",
            _DISPATCH.rstrip("\n"),
        ]
        lines += [f"  listen({script.literal(event)});" for event in element_events]
        for event in window_events:
            lines.append(
                f"  window.addEventListener({script.literal(event)}, function (event) {{\n"
                f"    if (document.body) run({script.literal(event)}, document.body, event);\n"
                "  });"
            )
        lines.append("})();")
        return "\n".join(lines) + "\n"


def _body(code: str) -> str:
    """A handler's code as a function body: its own lines, indented."""
    lines = code.strip().splitlines() or [""]
    return "\n      ".join(line.strip() for line in lines)
