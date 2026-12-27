"""What a web worker imports as it starts: the heavy modules stay out (docs/memory.md).

Each test starts a fresh interpreter with a project's settings (``karni_settings()``
in production mode, the URLconf a new project has, and karni-site when it is
installed), loads the ASGI application the way gunicorn does, resolves the URLconf
as the first request does, and lists ``sys.modules``. A module named below that
shows up again costs every worker of every site its memory, so the test fails.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

from django.conf import settings
from django.test import override_settings

from karni.checks import check_settings_validation

#: Never loaded by starting a worker and resolving its URLs. Each comes in when the
#: feature that needs it runs: an image's smaller copies (PIL), an XLSX import or
#: export (openpyxl), S3 storage (boto3), a PDF report (weasyprint), test data and
#: seeding (factory, faker).
NEVER_AT_STARTUP = ("PIL", "openpyxl", "boto3", "botocore", "weasyprint", "factory", "faker")

#: Loaded only to validate the settings: with ``KARNI_VALIDATE = "checks"`` the
#: system checks do it, and a worker never loads them.
VALIDATION_ONLY = ("pydantic", "pydantic_core", "karni.conf.validation")

_SITE = importlib.util.find_spec("karni_site") is not None

_SETTINGS = """
from pathlib import Path

from karni.conf import karni_settings

BASE_DIR = Path(__file__).resolve().parent
karni_settings(globals())
ROOT_URLCONF = "guard_urls"
if {site!r}:
    INSTALLED_APPS += ["karni_site"]  # noqa: F821
    MIDDLEWARE += ["karni_site.middleware.RedirectMiddleware"]  # noqa: F821
    TEMPLATES[0]["OPTIONS"]["context_processors"] += [  # noqa: F821
        "karni_site.context_processors.site",
    ]
{extra}
"""

# A new project's config/urls.py (templates/project), with karni-site's include for a site.
_URLS = """
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerSplitView
from karni.api.versions import api_urls
from karni.health.probe_urls import urlpatterns as probe_urls
from karni.welcome import media_urls, welcome_urls

urlpatterns = [
    path(settings.KARNI_ADMIN_PATH, admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerSplitView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/auth/", include("karni.accounts.urls")),
    *api_urls(),
    path("health/", include("karni.health.urls")),
    *probe_urls,
    *media_urls(),
    *([path("", include("karni_site.urls"))] if {site!r} else []),
    *welcome_urls(),
]
"""

_START = """
import json
import sys

from django.core.asgi import get_asgi_application
from django.urls import get_resolver

get_asgi_application()  # what gunicorn's worker loads
get_resolver().url_patterns  # what the first request loads
print(json.dumps(sorted(sys.modules)))
"""


def _started_modules(tmp_path: Path, extra_settings: str = "") -> set[str]:
    (tmp_path / "guard_settings.py").write_text(
        textwrap.dedent(_SETTINGS).format(site=_SITE, extra=extra_settings)
    )
    (tmp_path / "guard_urls.py").write_text(textwrap.dedent(_URLS).format(site=_SITE))
    env = {
        **{name: value for name, value in os.environ.items() if not name.startswith("KARNI_")},
        "DJANGO_SETTINGS_MODULE": "guard_settings",
        "DJANGO_ENV": "prod",
        "SECRET_KEY": "startup-imports-test-" + "x" * 40,
        "ALLOWED_HOSTS": "localhost",
        "DATABASE_URL": f"sqlite:///{tmp_path / 'db.sqlite3'}",
        "PYTHONPATH": os.pathsep.join([str(tmp_path), os.environ.get("PYTHONPATH", "")]),
    }
    result = subprocess.run(
        [sys.executable, "-c", _START],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    return set(json.loads(result.stdout.strip().splitlines()[-1]))


def _loaded(modules: set[str], names: tuple[str, ...]) -> list[str]:
    return [name for name in names if name in modules]


def test_a_worker_starts_without_the_heavy_optional_modules(tmp_path: Path) -> None:
    modules = _started_modules(tmp_path)

    assert "karni" in modules and ("karni_site" in modules) == _SITE
    assert not _loaded(modules, NEVER_AT_STARTUP), (
        "a worker now imports these at startup; import them where they are used: "
        f"{_loaded(modules, NEVER_AT_STARTUP)}"
    )


def test_validation_in_the_checks_leaves_pydantic_out_of_a_worker(tmp_path: Path) -> None:
    modules = _started_modules(tmp_path, 'KARNI_VALIDATE = "checks"')

    assert not _loaded(modules, VALIDATION_ONLY), (
        'with KARNI_VALIDATE = "checks" a worker still imports these at startup: '
        f"{_loaded(modules, VALIDATION_ONLY)}"
    )


def test_by_default_a_worker_validates_at_startup(tmp_path: Path) -> None:
    modules = _started_modules(tmp_path)

    assert "karni.conf.validation" in modules


def _bad_page_size() -> dict[str, object]:
    return {**settings.REST_FRAMEWORK, "PAGE_SIZE": -5}


def test_with_validation_in_the_checks_a_bad_setting_fails_the_check() -> None:
    with override_settings(KARNI_VALIDATE="checks", REST_FRAMEWORK=_bad_page_size()):
        messages = check_settings_validation()

    assert [message.id for message in messages] == ["karni.E504"]
    assert "PAGE_SIZE" in messages[0].msg


def test_by_default_the_check_leaves_validation_to_startup() -> None:
    with override_settings(REST_FRAMEWORK=_bad_page_size()):
        assert check_settings_validation() == []
    with override_settings(KARNI_VALIDATE="checks"):
        assert check_settings_validation() == []
