"""The three roles of karni.yaml and a CSV import of every list.

A salesperson, a manager and an admin. Companies, contacts and deals import
from a CSV file on their list screens. A manager's import keeps the
salesperson a row names. A salesperson may not import a deal for someone
else (E135).
"""

from pathlib import Path
from typing import Any

import pytest
from crm.models import Company, Contact, Deal
from django.conf import settings as django_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from karni.testing.api import user_with_roles

pytestmark = pytest.mark.django_db


def _import(client: Any, resource: str, rows: str) -> dict[str, Any]:
    upload = SimpleUploadedFile(f"{resource}.csv", rows.encode(), "text/csv")
    url = f"/api/{resource}/import/"
    job = client.post(url, {"file": upload}, format="multipart").json()
    preview = client.post(
        f"{url}{job['id']}/preview/", {"mapping": job["mapping"]}, format="json"
    )
    assert preview.status_code == 200, preview.content
    done = client.post(f"{url}{job['id']}/commit/", {}, format="json")
    assert done.status_code == 200, done.content
    result: dict[str, Any] = done.json()
    return result


def test_the_three_roles() -> None:
    roles = {"admin", "crm-manager", "crm-rep"}  # other parts may add their own
    assert roles <= set(django_settings.KARNI_ROLES)


def test_every_list_screen_imports(settings: Any) -> None:
    schema = settings.BASE_DIR / "tests" / "openapi.snapshot.json"
    pages = settings.BASE_DIR / "frontend" / "src" / "pages" / "karni"
    for resource in ("companies", "contacts", "deals", "activities"):
        if pages.is_dir():  # karni build writes them, ResourceTable imports
            screen = (pages / f"{resource}.tsx").read_text()
            assert "ResourceTable" in screen and "importable" not in screen
        if schema.is_file():
            assert f"/api/{resource}/import/" in schema.read_text()


def test_companies_contacts_and_deals_import(
    client_as: Any, settings: Any, tmp_path: Path
) -> None:
    settings.MEDIA_ROOT = str(tmp_path)  # the upload is kept until the commit
    manager = client_as("crm-manager")
    rep = user_with_roles("crm-rep")
    done = _import(manager, "companies", "name,industry\nNorth Mill,Retail\n")
    assert done["status"] == "done", done
    rows = "company,first_name,last_name,email\nNorth Mill,Ana,Ray,ana@example.com\n"
    assert _import(manager, "contacts", rows)["status"] == "done"
    contact = Contact.objects.get(email="ana@example.com")
    assert contact.company == Company.objects.get(name="North Mill")
    rows = (
        "company,contact,title,value,salesperson\n"
        f"North Mill,ana@example.com,Pilot,100.00,{rep.email}\n"
        "North Mill,,Renewal,50.00,\n"
    )
    assert _import(manager, "deals", rows)["status"] == "done"
    assert Deal.objects.get(title="Pilot").salesperson == rep
    assert Deal.objects.get(title="Pilot").contact == contact
    assert Deal.objects.get(title="Renewal").salesperson == manager.user


def test_a_salesperson_imports_deals_only_for_themselves(
    client_as: Any, settings: Any, tmp_path: Path
) -> None:
    settings.MEDIA_ROOT = str(tmp_path)
    sales = client_as("crm-rep")
    other = user_with_roles("crm-rep")
    Company.objects.create(name="North Mill")
    rows = (
        "company,title,value,salesperson\n"
        f"North Mill,Pilot,100.00,{other.email}\n"
        "North Mill,Renewal,50.00,\n"
    )
    done = _import(sales, "deals", rows)
    assert "E135" in str(done["problems"]), done
    assert not Deal.objects.filter(title="Pilot").exists()
    assert Deal.objects.get(title="Renewal").salesperson == sales.user
