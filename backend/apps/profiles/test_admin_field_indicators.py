from django.contrib.staticfiles import finders
from django.template.loader import get_template
from django.urls import reverse


def test_django_admin_uses_project_field_assets(client, db):
    page = client.get(reverse("admin:login"))
    assert page.status_code == 200
    assert "admin-field-labels.js" in page.content.decode()
    assert "admin-field-labels.css" in page.content.decode()
    assert get_template("admin/base_site.html")
    for extension in ("css", "js"):
        assert finders.find(f"tcareer/admin-field-labels.{extension}")
