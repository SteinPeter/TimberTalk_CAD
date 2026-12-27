"""Prüft, ob FastAPI den Konfigurator und seine lokalen Ressourcen ausliefert."""

import re

from timbertalk_cad.features.designs.service import FILE_KINDS


def test_configurator_assets_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="answers-form"' in page.text

    assets = re.findall(r'(?:src|href)="(/[^"]+)"', page.text)
    assert {"/styles.css", "/app.js", "/demo/carport_demo.glb"} <= set(assets)
    for path in assets:
        assert client.get(path).status_code == 200, path


def test_script_uses_only_existing_elements(client):
    page = client.get("/").text
    script = client.get("/app.js").text

    used = set(re.findall(r'\$\("([^"]+)"\)', script))
    assert {"build-button", "bom-rows", "downloads"} <= used
    assert used <= set(re.findall(r'id="([^"]+)"', page))


def test_every_built_file_has_a_download(client):
    script = client.get("/app.js").text
    downloads = script.split("const DOWNLOADS = [")[1].split("];")[0]

    assert set(re.findall(r'\["(\w+)",', downloads)) == set(FILE_KINDS)
