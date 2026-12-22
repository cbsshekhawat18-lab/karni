"""Experimental. Sign-in safety: lock-out after wrong passwords, and roles that need 2FA.

Two rules, both read from settings on every request:

* **Lock-out.** ``KARNI_SIGNIN_LOCKOUT_ATTEMPTS`` wrong passwords (default 5)
  for one sign-in name inside ``KARNI_SIGNIN_LOCKOUT_MINUTES`` (default 15)
  lock that name for the same number of minutes. While it is locked even the
  right password is refused. A right password before the limit clears the
  count, and a password reset by email (:func:`karni.accounts.services.confirm_password_reset`)
  opens the lock at once. ``0`` attempts turns lock-out off.

  The count is kept per sign-in name, lower-cased, in the ``default`` cache,
  under a SHA-256 of the name (no address is stored). A name without an
  account counts and locks the same way, so the answer never tells whether an
  account exists. The lock is enforced by :class:`LockoutModelBackend`, which
  ``karni_settings()`` puts in ``AUTHENTICATION_BACKENDS`` unless the project
  sets that list. The admin sign-in and ``login/`` both name the lock
  (``E237``) instead of the plain "wrong password".

* **Roles that need 2FA.** A user who holds a role in
  ``KARNI_2FA_REQUIRED_ROLES`` (default none) must use a TOTP code. In the
  admin they are sent to set it up before any page opens
  (:mod:`karni.admin.signin`). ``login/``, ``social/<provider>/`` and
  ``otp/verify/`` refuse them with ``E238`` until they have. This needs
  ``KARNI_2FA``: without it nothing can be required, and the check
  ``karni.W237`` says so.

Override / escape hatch: subclass :class:`LockoutModelBackend` (or put it
before your own backends in ``AUTHENTICATION_BACKENDS``), call
:func:`unlock` from an admin action of your own, or set
``KARNI_SIGNIN_LOCKOUT_ATTEMPTS = 0`` and lock in your own backend.
"""

from __future__ import annotations

import hashlib
import math
import time
from typing import TYPE_CHECKING, Any, Final

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache
from django.core.exceptions import PermissionDenied

from karni.exceptions import KarniError

if TYPE_CHECKING:
    from django.contrib.auth.base_user import AbstractBaseUser
    from django.http import HttpRequest

__all__ = [
    "ATTEMPTS_RANGE",
    "MINUTES_RANGE",
    "LockoutModelBackend",
    "SignInRefused",
    "attempts",
    "locked",
    "minutes",
    "needs_second_factor",
    "record_failure",
    "required_roles",
    "seconds_left",
    "unlock",
]

ATTEMPTS_RANGE: Final = (0, 100)
"""Allowed values of ``KARNI_SIGNIN_LOCKOUT_ATTEMPTS`` (0 turns lock-out off)."""

MINUTES_RANGE: Final = (1, 1440)
"""Allowed values of ``KARNI_SIGNIN_LOCKOUT_MINUTES``."""

_COUNT_PREFIX: Final = "karni:signin:fails:"
_LOCK_PREFIX: Final = "karni:signin:lock:"

LOCKED_CODE: Final = "E237"
SETUP_CODE: Final = "E238"
NOT_ENFORCED_CODE: Final = "W237"


class SignInRefused(KarniError):
    """A sign-in refused by a safety rule, with its HTTP answer.

    ``E237`` (403) while the sign-in name is locked, with ``retry_after`` in
    seconds. ``E238`` (403) for a user whose role needs 2FA and who has not
    set it up.
    """

    def __init__(self, message: str, *, code: str, status: int = 403, retry_after: int = 0):
        super().__init__(message, code=code)
        self.status = status
        self.retry_after = retry_after

    def payload(self) -> dict[str, Any]:
        """The response body: ``{"code", "detail"}``, plus ``retry_after`` for a lock."""
        body: dict[str, Any] = {"code": self.code, "detail": self.message}
        if self.retry_after:
            body["retry_after"] = self.retry_after
        return body


# settings


def attempts() -> int:
    """Wrong passwords that lock a sign-in name (``KARNI_SIGNIN_LOCKOUT_ATTEMPTS``, 0 = off)."""
    return int(getattr(settings, "KARNI_SIGNIN_LOCKOUT_ATTEMPTS", 5))


def minutes() -> int:
    """How long the count lives and a lock lasts (``KARNI_SIGNIN_LOCKOUT_MINUTES``)."""
    return int(getattr(settings, "KARNI_SIGNIN_LOCKOUT_MINUTES", 15))


def required_roles() -> list[str]:
    """The roles whose holders must use 2FA (``KARNI_2FA_REQUIRED_ROLES``)."""
    return list(getattr(settings, "KARNI_2FA_REQUIRED_ROLES", None) or [])


# lock-out


def _digest(name: object) -> str:
    return hashlib.sha256(str(name or "").strip().lower().encode()).hexdigest()


def seconds_left(name: object) -> int:
    """Seconds until *name* may sign in again, 0 when it is not locked."""
    if not name or attempts() <= 0:
        return 0
    until = cache.get(_LOCK_PREFIX + _digest(name))
    if until is None:
        return 0
    return max(1, math.ceil(float(until) - time.time()))


def locked(name: object) -> bool:
    """Whether *name* is locked out now."""
    return seconds_left(name) > 0


def record_failure(name: object) -> bool:
    """Count one wrong password for *name* and say whether this one locked it.

    A name already locked is not counted again, so the lock ends when it was
    set to end.
    """
    limit = attempts()
    if not name or limit <= 0 or locked(name):
        return False
    window = minutes() * 60
    key = _COUNT_PREFIX + _digest(name)
    cache.add(key, 0, window)
    try:
        count = cache.incr(key)
    except ValueError:  # the count expired between add() and incr()
        cache.set(key, 1, window)
        count = 1
    if count < limit:
        return False
    cache.set(_LOCK_PREFIX + _digest(name), time.time() + window, window)
    cache.delete(key)
    return True


def clear_failures(name: object) -> None:
    """Forget the wrong passwords counted for *name* (a right one came)."""
    if name:
        cache.delete(_COUNT_PREFIX + _digest(name))


def unlock(name: object) -> None:
    """Open the lock on *name* and forget its count (a password reset does this)."""
    if name:
        cache.delete_many([_COUNT_PREFIX + _digest(name), _LOCK_PREFIX + _digest(name)])


def locked_refusal(name: object) -> SignInRefused | None:
    """The ``E237`` refusal while *name* is locked, else ``None``."""
    left = seconds_left(name)
    if not left:
        return None
    wait = math.ceil(left / 60)
    unit = "minute" if wait == 1 else "minutes"
    return SignInRefused(
        f"Too many wrong passwords for this account. It is locked for {wait} more {unit}. "
        "Reset the password by email to open it now.",
        code=LOCKED_CODE,
        retry_after=left,
    )


def credential_name(credentials: dict[str, Any]) -> str | None:
    """The sign-in name in ``authenticate()`` credentials (``username`` or the model's field)."""
    field = get_user_model().USERNAME_FIELD
    value = credentials.get("username") or credentials.get(field)
    return str(value) if value else None


def on_login_failed(sender: Any, credentials: dict[str, Any], **kwargs: Any) -> None:
    """``user_login_failed`` receiver: count the wrong password."""
    record_failure(credential_name(credentials))


class LockoutModelBackend(ModelBackend):
    """Django's ``ModelBackend`` that refuses a locked sign-in name.

    A locked name raises ``PermissionDenied``, which stops every backend
    after this one too, so put it first. A right password clears the count.

    Override / escape hatch: subclass it and override :meth:`authenticate`,
    or set ``AUTHENTICATION_BACKENDS`` yourself (``karni.W238`` then says
    lock-out is not enforced, unless ``KARNI_SIGNIN_LOCKOUT_ATTEMPTS = 0``).
    """

    def authenticate(
        self,
        request: HttpRequest | None,
        username: str | None = None,
        password: str | None = None,
        **kwargs: Any,
    ) -> AbstractBaseUser | None:
        name = username if username is not None else kwargs.get(get_user_model().USERNAME_FIELD)
        if locked(name):
            raise PermissionDenied("locked")
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None:
            clear_failures(name)
        return user


def enforced() -> bool:
    """Whether a backend in ``AUTHENTICATION_BACKENDS`` enforces the lock."""
    from django.utils.module_loading import import_string

    for path in getattr(settings, "AUTHENTICATION_BACKENDS", []):
        try:
            backend = import_string(path)
        except ImportError:
            continue
        if isinstance(backend, type) and issubclass(backend, LockoutModelBackend):
            return True
    return False


# roles that need 2FA


def needs_second_factor(user: AbstractBaseUser | None) -> bool:
    """Whether *user* holds a role in ``KARNI_2FA_REQUIRED_ROLES`` while ``KARNI_2FA`` is on."""
    roles = required_roles()
    if not roles or not getattr(settings, "KARNI_2FA", False):
        return False
    from karni.accounts.permissions import has_role

    return has_role(user, *roles)


def setup_refusal(user: AbstractBaseUser | None) -> SignInRefused | None:
    """The ``E238`` refusal for a user whose role needs 2FA and who has none, else ``None``."""
    if not needs_second_factor(user):
        return None
    from karni.accounts import twofa

    if twofa.user_has_2fa(user):
        return None
    return SignInRefused(
        "Your role needs two-factor sign-in, and it is not set up for this account. "
        "Sign in to the admin once to set it up, then sign in here again.",
        code=SETUP_CODE,
    )
