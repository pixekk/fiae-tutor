"""Originaldateien ausliefern, aber niemals etwas außerhalb von data/. Alle Dateien sind frei erfunden."""

import sys
import time
from types import SimpleNamespace
from urllib.parse import quote

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from fiae_tutor.api import create_api
from fiae_tutor.api.auth import EMAIL_HEADER, TOKEN_HEADER, Authenticator
from fiae_tutor.api.documents import find_document
from fiae_tutor.ingest import ingest

if sys.platform == "win32":
    import _winapi

EXAM = "AP2/2021 Sommer/Aufgaben.pdf"


@pytest.fixture
def client(tutor, material):
    tutor.settings.rate_limit_per_minute = 1000
    return TestClient(create_api(tutor))


@pytest.fixture
def secret(settings, material):
    path = settings.data_dir.parent / "geheim.pdf"
    path.write_bytes(b"%PDF-geheim")
    return path


def test_pdf_is_delivered_inline(client, material):
    response = client.get(f"/api/documents/{quote(EXAM)}")
    assert response.status_code == 200
    assert response.content == (material / EXAM).read_bytes()
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="Aufgaben.pdf"'
    assert response.headers["x-robots-tag"] == "noindex"
    assert "private" in response.headers["cache-control"]


@pytest.mark.parametrize(
    "path",
    [
        "../geheim.pdf",
        "AP2/../../geheim.pdf",
        "..%2Fgeheim.pdf",
        "%2e%2e/geheim.pdf",
        "%2e%2e%2fgeheim.pdf",
        "%252e%252e%252fgeheim.pdf",
        "..%5Cgeheim.pdf",
        "AP2%2F..%2F..%2Fgeheim.pdf",
        "/etc/passwd",
        "%2Fetc%2Fpasswd",
        "//server/freigabe/geheim.pdf",
        "C:/Windows/win.ini",
        "C%3A%5CWindows%5Cwin.ini",
        "geheim.pdf%00.pdf",
        "",
        "AP2",
        "AP2/2021%20Sommer/Loesungen.txt",
        "Datensicherung.md",
        "gibt-es-nicht.pdf",
    ],
)
def test_nothing_else_is_delivered(client, secret, path):
    response = client.get(f"/api/documents/{path}")
    assert response.status_code == 404
    assert b"geheim" not in response.content


@pytest.mark.parametrize(
    "name",
    [
        "../geheim.pdf",
        "..\\geheim.pdf",
        "AP2/../../geheim.pdf",
        "AP2/../AP2/2021 Sommer/Aufgaben.pdf",
        "../data/AP2/2021 Sommer/Aufgaben.pdf",
        "./AP2/../../geheim.pdf",
        "AP2\\..\\..\\geheim.pdf",
        "/geheim.pdf",
        "\\geheim.pdf",
        "C:geheim.pdf",
        "geheim.pdf\0.pdf",
        f"{EXAM}\0",
    ],
)
def test_decoded_traversal_is_refused(settings, secret, name):
    assert find_document(settings.data_dir, EXAM)
    assert find_document(settings.data_dir, name) is None


def test_absolute_path_of_an_existing_file(client, secret, settings):
    for path in (secret, settings.data_dir / EXAM):
        assert client.get(f"/api/documents/{quote(str(path), safe='')}").status_code == 404
        assert find_document(settings.data_dir, str(path)) is None


def test_symlinks_out_of_the_folder_are_refused(client, secret, settings):
    folder = settings.data_dir / "ordner"
    if sys.platform == "win32":
        _winapi.CreateJunction(str(secret.parent), str(folder))
    else:
        folder.symlink_to(secret.parent, target_is_directory=True)
        (settings.data_dir / "datei.pdf").symlink_to(secret)
        assert client.get("/api/documents/datei.pdf").status_code == 404
    assert (folder / "geheim.pdf").is_file()
    assert client.get("/api/documents/ordner/geheim.pdf").status_code == 404


def test_hidden_files_are_refused(client, settings):
    (settings.data_dir / ".versteckt.pdf").write_bytes(b"%PDF")
    assert client.get("/api/documents/.versteckt.pdf").status_code == 404


def test_login_is_required(tutor, material):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tutor.settings.cf_access_team_domain = "team.example.com"
    tutor.settings.cf_access_aud = "app-aud"
    jwks = SimpleNamespace(get_signing_key_from_jwt=lambda token: key.public_key())
    client = TestClient(create_api(tutor, Authenticator(tutor.settings, jwks)))
    url = f"/api/documents/{quote(EXAM)}"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={EMAIL_HEADER: "gast@example.com"}).status_code == 401

    claims = {"aud": "app-aud", "iss": "https://team.example.com", "exp": time.time() + 60}
    token = jwt.encode(claims | {"email": "gast@example.com"}, key, algorithm="RS256")
    assert client.get(url, headers={TOKEN_HEADER: token}).status_code == 200


def test_downloads_count_towards_the_rate_limit(tutor, material):
    tutor.settings.rate_limit_per_minute = 2
    client = TestClient(create_api(tutor))
    codes = [client.get(f"/api/documents/{quote(EXAM)}").status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_sources_describe_the_exam_and_know_the_original(client, tutor):
    ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None)
    chunks = {chunk.file: chunk for chunk in tutor.store.all_chunks()}
    source = client.get(f"/api/sources/{chunks[EXAM].id}").json()
    expected = {"part": "AP2", "year": 2021, "season": "Sommer", "kind": "pruefung", "has_original": True}
    assert {name: source[name] for name in expected} == expected
    assert source["task"] in (1, 2)
    assert client.get(f"/api/sources/{chunks['Datensicherung.md'].id}").json()["has_original"] is False

    (tutor.settings.data_dir / EXAM).unlink()
    assert client.get(f"/api/sources/{chunks[EXAM].id}").json()["has_original"] is False
