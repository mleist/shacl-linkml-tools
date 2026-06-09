"""Tests for the LinkML writer (Program 1 back end)."""

from __future__ import annotations

import yaml

from shacl_linkml_tools.linkml_writer import LinkmlWriter
from shacl_linkml_tools.shacl_reader import ShaclReader


def _aspects(path):
    reader = ShaclReader()
    reader.read(str(path))
    return reader


def test_writes_valid_yaml_per_aspect(simple_shacl_path):
    reader = _aspects(simple_shacl_path)
    writer = LinkmlWriter()
    cim = next(a for a in reader.aspects.values() if a.prefix == "cim")
    doc = yaml.safe_load(writer.write_aspect(cim, reader.prefixes))
    assert doc["name"] == "cim"
    assert doc["default_prefix"] == "cim"
    assert set(doc["classes"]) == {"Substation", "VoltageLevel"}


def test_only_used_prefixes_are_emitted(simple_shacl_path):
    reader = _aspects(simple_shacl_path)
    writer = LinkmlWriter()
    cim = next(a for a in reader.aspects.values() if a.prefix == "cim")
    doc = yaml.safe_load(writer.write_aspect(cim, reader.prefixes))
    # The cim aspect must not drag in the unrelated 'eu' prefix.
    assert "eu" not in doc["prefixes"]
    assert "cim" in doc["prefixes"]


def test_enum_is_emitted_as_enum_not_slot(simple_shacl_path):
    reader = _aspects(simple_shacl_path)
    writer = LinkmlWriter()
    eu = next(a for a in reader.aspects.values() if a.prefix == "eu")
    doc = yaml.safe_load(writer.write_aspect(eu, reader.prefixes))
    assert "enums" in doc
    enum_name = next(iter(doc["enums"]))
    values = list(doc["enums"][enum_name]["permissible_values"])
    assert values == ["active", "reactive", "apparent"]
    slot = doc["classes"]["EnumeratedValue"]["attributes"]["EnumeratedValue.kind"]
    assert slot["range"] == enum_name


def test_object_slot_records_class_iri(simple_shacl_path):
    reader = _aspects(simple_shacl_path)
    writer = LinkmlWriter()
    cim = next(a for a in reader.aspects.values() if a.prefix == "cim")
    doc = yaml.safe_load(writer.write_aspect(cim, reader.prefixes))
    slot = doc["classes"]["Substation"]["attributes"]["Substation.Region"]
    assert slot["annotations"]["shacl_class"] == "cim:SubGeographicalRegion"


def test_index_imports_every_aspect(simple_shacl_path):
    reader = _aspects(simple_shacl_path)
    writer = LinkmlWriter()
    doc = yaml.safe_load(writer.write_index(list(reader.aspects.values())))
    assert "cim" in doc["imports"]
    assert "eu" in doc["imports"]
