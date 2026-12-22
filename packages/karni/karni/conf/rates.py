"""The throttle-rate format DRF accepts (``"100/min"``, ``"5/second"``).

Settings validation and the throttles both check a rate against it. It lives
apart from :mod:`karni.conf.validation`, which imports Pydantic, so a throttle
can check a rate without loading Pydantic into a web worker.
"""

from __future__ import annotations

import re
from typing import Final

__all__ = ["THROTTLE_RATE_RE"]

THROTTLE_RATE_RE: Final = re.compile(r"^\d+/(s|sec|second|m|min|minute|h|hour|d|day)$")
"""Accepted DRF throttle-rate format, e.g. ``"100/min"`` or ``"5/second"``."""
