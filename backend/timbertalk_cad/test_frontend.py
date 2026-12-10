"""Prüft, ob FastAPI den Konfigurator und seine lokalen Ressourcen ausliefert."""

import re


def test_configurator_assets_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="answers-form"' in page.text

    assets = re.findall(r'(?:src|href)="(/[^"]+)"', page.text)
    assert {"/styles.css", "/app.js", "/demo/carport_demo.glb"} <= set(assets)
    for path in assets:
        assert client.get(path).status_code == 200, path
