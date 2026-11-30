"""Konsistenz zwischen Entscheidungsbaum (YAML) und den Beispieldateien der Schnittstellen."""

import json
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
TEMPLATE_YAML = REPO / "backend" / "timbertalk_cad" / "seeds" / "carport.yaml"
EXAMPLES = REPO / "docs" / "schnittstellen" / "beispiele"


def load_template():
    return yaml.safe_load(TEMPLATE_YAML.read_text(encoding="utf-8"))


def cad_aliases(template):
    return {node["cad_alias"] for node in template["nodes"] if node.get("cad_alias")}


def job_files():
    return sorted(EXAMPLES.glob("job_*.json"))


def test_every_node_has_cad_alias_field():
    for node in load_template()["nodes"]:
        assert "cad_alias" in node, node["id"]


def test_not_asked_nodes_have_default():
    for node in load_template()["nodes"]:
        if node.get("asked", True) is False:
            assert node["default"] is not None, node["id"]
            assert node["cad_alias"], node["id"]


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")), ids=lambda p: p.name)
def test_example_is_valid_json(path):
    json.loads(path.read_text(encoding="utf-8"))


def test_job_examples_exist():
    assert len(job_files()) >= 2


@pytest.mark.parametrize("path", job_files(), ids=lambda p: p.name)
def test_job_params_match_cad_aliases(path):
    template = load_template()
    job = json.loads(path.read_text(encoding="utf-8"))

    assert set(job["params"]) == cad_aliases(template)
    assert job["template"] == template["template_id"]
    assert job["template_revision"] == template["template_revision"]


@pytest.mark.parametrize("path", job_files(), ids=lambda p: p.name)
def test_job_lengths_are_int(path):
    template = load_template()
    job = json.loads(path.read_text(encoding="utf-8"))
    for node in template["nodes"]:
        if node.get("cad_alias") and node.get("unit") == "mm":
            assert type(job["params"][node["cad_alias"]]) is int, node["cad_alias"]


def test_template_example_matches_asked_nodes():
    template = load_template()
    example = json.loads((EXAMPLES / "template_carport.json").read_text(encoding="utf-8"))
    asked = [n["id"] for n in sorted(template["nodes"], key=lambda n: n["order"]) if n.get("asked", True)]

    assert [n["id"] for n in example["nodes"]] == asked
    assert example["template_revision"] == template["template_revision"]
