"""Prüft, ob FastAPI den Konfigurator und seine lokalen Ressourcen ausliefert."""

import json
import re

import pytest

from timbertalk_cad.cad.export_glb import WOOD_MATERIAL
from timbertalk_cad.features.builds import FILE_KINDS

SCRIPTS = ("/gemeinsam.js", "/glb.js", "/bauteile.js", "/app.js", "/ki.js", "/verbrauch.js")


def test_configurator_assets_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="answers-form"' in page.text and 'id="ki-form"' in page.text

    assets = re.findall(r'(?:src|href)="(/[^"]+)"', page.text)
    assert {"/styles.css", "/app.js", "/ki.js", "/demo/carport_demo.glb"} <= set(assets)
    for path in [*assets, *SCRIPTS]:
        assert client.get(path).status_code == 200, path


@pytest.mark.parametrize("path, expected", [
    ("/gemeinsam.js", {"bom-rows", "downloads", "page-title"}),
    ("/app.js", {"build-button", "answers-form"}),
    ("/ki.js", {"ki-send", "ki-messages", "ki-rebuild"}),
    ("/bauteile.js", {"part-select", "edit-form", "change-send"}),
    ("/verbrauch.js", {"usage", "usage-rows", "usage-send", "usage-preview-text"}),
])
def test_scripts_use_only_existing_elements(client, path, expected):
    page = client.get("/").text
    script = client.get(path).text

    used = set(re.findall(r'\$\("([^"]+)"\)', script))
    assert expected <= used
    assert used <= set(re.findall(r'id="([^"]+)"', page))


def test_imports_exist(client):
    for path in SCRIPTS:
        for names, source in re.findall(r"import \{([^}]+)\} from \"\.(/[\w.]+)\"", client.get(path).text):
            exported = set(re.findall(r"export (?:async )?(?:function|const) ([$\w]+)", client.get(source).text))
            assert {name.strip() for name in names.split(",") if name.strip()} <= exported, f"{path}: {source}"


def test_part_colour_matches_the_built_glb(client):
    factor = WOOD_MATERIAL["pbrMetallicRoughness"]["baseColorFactor"]
    assert f"const WOOD = {json.dumps(factor)};" in client.get("/bauteile.js").text


def test_tap_does_not_move_the_camera(client):
    assert re.search(r"<model-viewer [^>]*\bdisable-tap\b", client.get("/").text)


def test_ai_texts_are_never_html(client):
    for path in SCRIPTS:
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", client.get(path).text), path


def test_every_built_file_has_a_download(client):
    script = client.get("/gemeinsam.js").text
    downloads = script.split("const DOWNLOADS = [")[1].split("];")[0]

    assert set(re.findall(r'\["(\w+)",', downloads)) == set(FILE_KINDS)


def test_mobile_labels_match_table_header(client):
    table = client.get("/").text.split('<table class="bom">')[1].split("</table>")[0]
    header = re.findall(r'<th scope="col">([^<]+)</th>', table)
    labels = re.findall(r'nth-child\((\d)\)::before \{ content: "([^"]+)"', client.get("/styles.css").text)
    assert [(int(number), label) for number, label in labels] == list(enumerate(header, start=1))[1:]
