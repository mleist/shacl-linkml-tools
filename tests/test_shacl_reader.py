"""Tests for the SHACL reader (Program 1 front end)."""

from __future__ import annotations

from rdflib import Graph

from shacl_linkml_tools.shacl_reader import ShaclReader


def _read(path) -> ShaclReader:
    reader = ShaclReader()
    reader.read(str(path))
    return reader


def test_splits_into_one_aspect_per_namespace(simple_shacl_path):
    reader = _read(simple_shacl_path)
    prefixes = {a.prefix for a in reader.aspects.values()}
    assert prefixes == {"cim", "eu"}


def test_cim_aspect_has_expected_classes(simple_shacl_path):
    reader = _read(simple_shacl_path)
    cim = next(a for a in reader.aspects.values() if a.prefix == "cim")
    names = sorted(s.name for s in cim.shapes)
    assert names == ["Substation", "VoltageLevel"]


def test_constraint_cardinality_flags(simple_shacl_path):
    reader = _read(simple_shacl_path)
    cim = next(a for a in reader.aspects.values() if a.prefix == "cim")
    substation = next(s for s in cim.shapes if s.name == "Substation")
    name = next(c for c in substation.constraints if c.name == "IdentifiedObject.name")
    assert name.required is True
    assert name.multivalued is False
    assert name.datatype.endswith("#string")


def test_object_constraint_keeps_class_and_node_kind(simple_shacl_path):
    reader = _read(simple_shacl_path)
    cim = next(a for a in reader.aspects.values() if a.prefix == "cim")
    substation = next(s for s in cim.shapes if s.name == "Substation")
    region = next(c for c in substation.constraints if c.name == "Substation.Region")
    assert region.class_.endswith("#SubGeographicalRegion")
    assert region.node_kind == "IRI"


def test_enumerated_values_are_read(simple_shacl_path):
    reader = _read(simple_shacl_path)
    eu = next(a for a in reader.aspects.values() if a.prefix == "eu")
    kind = eu.shapes[0].constraints[0]
    assert kind.allowed_values == ["active", "reactive", "apparent"]


def test_node_shape_without_target_is_reported():
    graph = Graph()
    graph.parse(
        data="""
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        @prefix ex: <https://ex.org/> .
        ex:OrphanShape a sh:NodeShape .
        """,
        format="turtle",
    )
    reader = ShaclReader()
    reader.read_graph(graph)
    assert reader.aspects == {}
    assert any("targetClass" in note for note in reader.unsupported)


def test_unsupported_constraint_is_reported():
    graph = Graph()
    graph.parse(
        data="""
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        @prefix ex: <https://ex.org/> .
        ex:S a sh:NodeShape ;
            sh:targetClass ex:Thing ;
            sh:property [ sh:path ex:p ; sh:qualifiedValueShape ex:Q ] .
        """,
        format="turtle",
    )
    reader = ShaclReader()
    reader.read_graph(graph)
    assert any("qualifiedValueShape" in note for note in reader.unsupported)
