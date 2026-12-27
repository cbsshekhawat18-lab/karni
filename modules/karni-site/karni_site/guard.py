"""Experimental. Blocks a template keeps for a role: ``{% editable "giving.bank" role="owner" %}``.

Giving and bank details must not change because an editor typed into the
wrong field, or because someone used an owner's unlocked session. A block
whose tag names a role is changed only by holders of that role (and
superusers), everywhere a change can come from:

* the admin shows the block read-only to everyone else, and its *Reset to the
  template* action leaves it alone (:class:`karni_site.admin.BlockAdmin`);
* any save or delete by a signed-in person who does not hold the role is
  refused before SQL runs (:func:`refuse`, a ``pre_write`` receiver),
  ``SITE060``, so code and an API of the project's own cannot do it either.

A holder's change then waits for a confirmation through karni-approvals: the
``Block`` model declares ``requires_approval`` with ``approval_when`` (only a
block kept for a role) and ``approver_roles`` (that role). What
"confirmation" means is ``KARNI_SITE_OWNER_CONFIRM``:

* ``"maker"`` (the default): the person who made the change types their
  password again on the confirmation page the admin opens, or another holder
  of the role approves it in the queue. It works for a site with one owner,
  where a second person does not exist, and the password tells the owner
  from someone at their open session. Every holder of the role is emailed
  when the change is written, so another owner sees it and can restore the
  earlier text from the block's history.
* ``"checker"``: another holder of the role must approve it (four eyes). For
  a site with two owners or more that wants no change written by one person.

Without karni-approvals installed the role still decides who changes the
block, but a holder's change is written at once (``karni check``: ``SITE061``).

Who the role is: the block's stored ``role`` (the tag's ``role=``, stored when
the page renders), else what the templates say (:func:`karni_site.orphans.scan`),
so a block whose page has not rendered since the tag gained ``role=`` is kept
too. Writes that store a template's defaults run as nobody and pass.

Override / escape hatch: ``KARNI_SITE_OWNER_CONFIRM``; ``karni_approvals``'
``bypass(reason=...)`` and ``current_user(None)`` for trusted code; disconnect
:func:`refuse` (``dispatch_uid`` :data:`UID`) to keep only the admin's rule.
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import PermissionDenied
from karni.exceptions import KarniError
from karni.middleware import get_current_user

__all__ = [
    "UID",
    "BlockKeptForRole",
    "connect",
    "kept_for",
    "may_change",
    "problems",
    "refuse",
]

logger = logging.getLogger("karni_site")
UID = "karni_site.guard.refuse"
CODE = "SITE060"
NO_APPROVALS_CODE = "SITE061"
UNDECLARED_CODE = "SITE062"
CONFIRM_CODE = "SITE063"
HIDDEN_CODE = "SITE064"


class BlockKeptForRole(KarniError, PermissionDenied):
    """A person without the block's role tried to change it (``SITE060``)."""


def kept_for(block: Any) -> str:
    """The role a template keeps ``block`` for: stored, else the templates' word, else ``""``."""
    if getattr(block, "role", ""):
        return str(block.role)
    try:
        from karni_site.orphans import scan

        return scan().role(str(block.key))
    except Exception:  # noqa: BLE001 - an unreadable template folder never breaks a save
        logger.exception("karni_site: the templates could not be read for %s's role", block.key)
        return ""


def may_change(user: Any, block: Any) -> bool:
    """Whether ``user`` may change ``block``: no role keeps it, a superuser, or a holder."""
    role = kept_for(block)
    if not role:
        return True
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    from karni.accounts.visibility import role_names

    return role in role_names(user)


def refuse(sender: type[Any], instance: Any, action: str, **kwargs: Any) -> None:
    """``pre_write``: a signed-in person without the block's role changes nothing (SITE060)."""
    if action == "create":
        return  # a block is created from its template, as nobody
    user = get_current_user()
    if user is None or may_change(user, instance):
        return
    raise BlockKeptForRole(
        f"Only the {kept_for(instance)!r} role changes the block {instance.key}: the template "
        "keeps it for that role (role= on its tag).",
        code=CODE,
    )


def connect() -> None:
    """Connect :func:`refuse` to ``pre_write`` for blocks (idempotent)."""
    from karni.signals import pre_write

    from karni_site.models import Block

    pre_write.connect(refuse, sender=Block, dispatch_uid=UID, weak=False)


# karni check


def problems() -> tuple[list[str], list[str]]:
    """``(failures, warnings)`` for ``karni check``: SITE061 to SITE064."""
    from django.apps import apps
    from karni.accounts.roles import declared_roles
    from karni.meta import field_roles

    from karni_site import conf
    from karni_site.orphans import scan

    failures: list[str] = []
    warnings: list[str] = []
    confirm = conf.get("KARNI_SITE_OWNER_CONFIRM")
    if confirm not in ("maker", "checker"):
        failures.append(
            f"{CONFIRM_CODE}: KARNI_SITE_OWNER_CONFIRM is {confirm!r}. It is 'maker' (the "
            "person who made the change types their password again, or another holder of the role "
            "approves) or 'checker' (another holder of the role must approve)."
        )
    try:
        kept = dict(scan().roles or {})
    except Exception:  # noqa: BLE001 - an unreadable template folder is SITE025's to say
        kept = {}
    try:
        declared = {spec.slug for spec in declared_roles()}
    except KarniError:
        declared = set()
    for key, role in sorted(kept.items()):
        if declared and role not in declared:
            failures.append(
                f"{UNDECLARED_CODE}: {{% editable {key!r} role={role!r} %}} names a role "
                "nobody declared, so only superusers could change the block. Declare it in "
                f"KARNI_ROLES, or name a declared one: {', '.join(sorted(declared))}."
            )
    if kept and not apps.is_installed("karni_approvals"):
        warnings.append(
            f"{NO_APPROVALS_CODE}: templates keep {len(kept)} block(s) for a role "
            f"({', '.join(sorted(kept))}), but karni-approvals is not installed, so a "
            "holder's change is written without a confirmation and nobody is emailed. "
            "Run `karni add approvals`."
        )
    owner = conf.get("KARNI_SITE_OWNER_ROLE")
    if owner and owner in declared:
        from karni_site.roles import inbox_models

        for model in inbox_models():
            hidden = sorted(
                name for name, rule in field_roles(model).items() if owner not in rule.read
            )
            if hidden:
                warnings.append(
                    f"{HIDDEN_CODE}: the {owner!r} role cannot see {', '.join(hidden)} of "
                    f"{model._meta.label}: its field_roles name other roles only. Add {owner!r} "
                    "(and 'viewer' to let the viewer read them) to those entries of "
                    f"{model.__name__}.Karni.field_roles."
                )
    return failures, warnings
