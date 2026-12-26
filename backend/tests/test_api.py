import io
import secrets
import sqlite3
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app import database
from app.config import get_settings
from app.services import file_utils

SAMPLES = Path(__file__).parents[2] / "frontend" / "public" / "samples"


def upload(client, content, name="r.png", demo=True, **headers):
    return client.post("/api/extract", files=[("files", (name, content))], data={"demo": str(demo).lower()}, headers=headers)


def one(client, content, **kw):
    result = upload(client, content, **kw).json()[0]
    assert result["ok"], result
    return result["invoice"]


def test_edit_revalidate_and_delete(client, png):
    invoice = one(client, png())
    data = invoice["data"] | {"grand_total": 1}
    saved = client.put(f"/api/invoices/{invoice['id']}", json=data).json()
    assert saved["status"] == "needs_review" and saved["data"]["grand_total"] == 1
    assert client.get(f"/api/invoices/{invoice['id']}/file").content == png()
    assert client.delete(f"/api/invoices/{invoice['id']}").status_code == 204
    assert client.get(f"/api/invoices/{invoice['id']}").status_code == 404


def test_workspaces_cannot_see_or_touch_each_other(client, png):
    invoice = one(client, png())
    url, other = f"/api/invoices/{invoice['id']}", {"X-Workspace-Key": secrets.token_urlsafe(32)}
    assert client.get("/api/invoices", headers=other).json() == []
    assert client.get(url, headers=other).status_code == 404
    assert client.get(url + "/file", headers=other).status_code == 404
    assert client.put(url, json=invoice["data"], headers=other).status_code == 404
    assert client.delete(url, headers=other).status_code == 404
    assert client.post("/api/export", json={"ids": [invoice["id"]]}, headers=other).status_code == 404
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("key", ["", "short", "x" * 200, "bad key with spaces and enough length"])
def test_workspace_key_is_required(client, key):
    assert client.get("/api/invoices", headers={"X-Workspace-Key": key}).status_code == 401


def test_access_code_guards_real_ai_but_not_demo(client, png, monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "s3cret")
    get_settings.cache_clear()
    assert client.get("/api/health").json()["access_code_required"] is True
    assert upload(client, png(), demo=False).status_code == 403
    assert upload(client, png(), demo=False, **{"X-Access-Code": "wrong"}).status_code == 403
    assert upload(client, png(), demo=False, **{"X-Access-Code": "s3cret"}).status_code == 200
    assert upload(client, png(), demo=True).status_code == 200


def test_daily_limit(settings):
    database.init_db()
    assert [database.reserve_ai_call("2026-12-26", 2) for _ in range(3)] == [True, True, False]
    assert database.reserve_ai_call("2026-12-27", 2)


def test_upload_rate_limit(client, png, monkeypatch):
    monkeypatch.setenv("UPLOADS_PER_MINUTE", "2")
    get_settings.cache_clear()
    assert [upload(client, png()).status_code for _ in range(3)] == [200, 200, 429]


def test_duplicate_is_detected_only_inside_the_workspace(client, png):
    first = one(client, png())
    assert first["duplicate_of"] is None
    assert one(client, png())["duplicate_of"] == first["id"]
    assert one(client, png(), **{"X-Workspace-Key": secrets.token_urlsafe(32)})["duplicate_of"] is None


def test_exports_do_not_run_formulas(client, png):
    invoice = one(client, png())
    evil = '=HYPERLINK("http://example.test","x")'
    client.put(f"/api/invoices/{invoice['id']}", json=invoice["data"] | {"vendor_name": evil})
    xlsx = client.post("/api/export", json={"ids": [invoice["id"]], "format": "xlsx"})
    cell = load_workbook(io.BytesIO(xlsx.content))["Summary"]["B2"]
    assert (cell.value, cell.data_type) == (evil, "s")
    csv = client.post("/api/export", json={"ids": [invoice["id"]], "format": "csv"}).content.decode("utf-8-sig")
    assert "'=HYPERLINK" in csv


@pytest.mark.parametrize(
    "name, vendor, status",
    [
        ("bengali-cash-memo", "রহমান জেনারেল স্টোর", "verified"),
        ("english-invoice", "Tech Bazar BD", "needs_review"),
        ("mixed-tailor-memo", "ঢাকা ফেব্রিক্স অ্যান্ড টেইলার্স", "verified"),
    ],
)
def test_bundled_samples_return_their_own_data(client, name, vendor, status):
    invoice = one(client, (SAMPLES / f"{name}.jpg").read_bytes())
    assert (invoice["data"]["vendor_name"], invoice["status"]) == (vendor, status)


def test_one_bad_file_does_not_fail_the_batch(client, png):
    files = [("files", ("a.png", png())), ("files", ("b.png", b"junk")), ("files", ("c.png", b""))]
    results = client.post("/api/extract", files=files, data={"demo": "true"}).json()
    assert [r["ok"] for r in results] == [True, False, False]


def test_server_errors_keep_cors_headers(client, monkeypatch):
    def boom(*_, **__):
        raise RuntimeError("x")

    monkeypatch.setattr(database, "list_invoices", boom)
    response = client.get("/api/invoices", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_v1_database_is_migrated(settings):
    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.database_path)
    conn.execute(
        """CREATE TABLE invoices (id TEXT PRIMARY KEY, filename TEXT NOT NULL, mime_type TEXT NOT NULL,
           created_at TEXT NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL, vendor_name TEXT, invoice_date TEXT,
           invoice_number TEXT, grand_total REAL, data_json TEXT NOT NULL, validation_json TEXT NOT NULL, file_path TEXT)"""
    )
    conn.commit()
    conn.close()
    database.init_db()
    database.init_db()
    assert database.list_invoices("someone") == []


def test_small_images_are_sent_untouched(png):
    assert file_utils.prepare_image(png()) == (png(), "image/png")
    big, mime = file_utils.prepare_image(png(size=(3000, 100)))
    assert mime == "image/jpeg" and big != png(size=(3000, 100))


def test_big_phone_photo_is_downscaled_and_huge_one_rejected():
    from PIL import Image

    from app.services.errors import ExtractionError

    def jpeg(size):
        buffer = io.BytesIO()
        Image.new("RGB", size, "white").save(buffer, "JPEG")
        return buffer.getvalue()

    content, _ = file_utils.prepare_image(jpeg((4032, 3024)))
    assert max(Image.open(io.BytesIO(content)).size) == 2400
    with pytest.raises(ExtractionError, match="resolution"):
        file_utils.prepare_image(jpeg((9000, 6000)))
