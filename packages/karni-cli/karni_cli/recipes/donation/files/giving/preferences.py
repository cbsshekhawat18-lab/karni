"""The giving settings: what staff change on the Settings page (Giving), without code.

The receipt reads them: the organization's EIN (its US tax number, written 12-3456789)
and the line every receipt ends with. The organization's name is Settings, Details
(its legal name when it has one). Read one with ``preferences.value("giving.ein", "")``.
"""

from __future__ import annotations

from karni import preferences
from pydantic import Field


@preferences.section("giving", title="Giving", change="role:giving-staff")
class GivingPreferences(preferences.Section):
    """The receipt: the EIN and its closing line."""

    ein: str = Field(
        "",
        pattern=r"^(\d{2}-\d{7})?$",
        description="The organization's EIN, as 12-3456789. Every receipt shows it.",
    )
    receipt_note: str = Field(
        "No goods or services were provided in exchange for this gift.",
        max_length=500,
        description="The line at the end of every receipt.",
    )
