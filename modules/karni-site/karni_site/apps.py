"""Django app configuration for ``karni_site``."""

from __future__ import annotations

from django.apps import AppConfig


class KarniSiteConfig(AppConfig):
    """App config for the site module (label ``karni_site``).

    ``ready()`` connects the receivers that clear the cache on every save
    (:mod:`karni_site.signals`) and the one that keeps a block for its role
    (:mod:`karni_site.guard`), and registers the deploy checks
    (:mod:`karni_site.deploy_checks`).

    Override / escape hatch: subclass this config in your project and point
    ``INSTALLED_APPS`` at the subclass. Keep the label ``karni_site`` so the
    migrations later releases ship keep applying.
    """

    name = "karni_site"
    label = "karni_site"
    verbose_name = "Site"
    default_auto_field = "django.db.models.BigAutoField"

    def static_aliases(self) -> dict[str, str]:
        """The module's scripts under the site's own folder with ``KARNI_WHITE_LABEL``.

        Served by :class:`karni.whitelabel.AliasFinder`.
        """
        from karni_site.whitelabel import aliases

        return aliases()

    def ready(self) -> None:
        from karni_site.signals import connect

        connect()
        from karni_site.renditions import connect as connect_renditions

        connect_renditions()
        from karni_site.guard import connect as connect_guard

        connect_guard()
        from karni_site import deploy_checks  # noqa: F401 - registers the deploy checks
