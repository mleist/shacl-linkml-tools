"""Regression tests for issues surfaced by the real ENTSO-E CGMES file.

Validating the tools against the full ``Equipment-AP-Con-Complex`` SHACL file
revealed three things the simplified fixture did not exercise:

1. CGMES spreads constraints for one class across several node shapes, which
   must be merged into a single LinkML class (no duplicate keys).
2. Several property shapes within one node shape can share a path.
3. Enum values such as the ISO country code ``NO`` (Norway) must survive a
   round-trip and not be read back as the boolean ``False`` (the YAML 1.1
   "Norway problem").
4. Complex SHACL paths (e.g. ``sh:inversePath``) are blank nodes and must be
   reported, not turned into a slot named after a blank-node id.
"""

from __future__ import annotations

import yaml
from rdflib import Graph

from shacl_linkml_tools.linkml_writer import LinkmlWriter, _yaml_scalar
from shacl_linkml_tools.shacl_reader import ShaclReader

MULTI_SHAPE_SAME_CLASS = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix cim: <http://iec.ch/TC57/CIM100#> .

cim:ACLineSegmentShapeA a sh:NodeShape ;
    sh:targetClass cim:ACLineSegment ;
    sh:property [ sh:path cim:Conductor.length ; sh:datatype xsd:decimal ;
                  sh:maxCount 1 ] .

cim:ACLineSegmentShapeB a sh:NodeShape ;
    sh:targetClass cim:ACLineSegment ;
    sh:property [ sh:path cim:ACLineSegment.r ; sh:datatype xsd:decimal ;
                  sh:maxCount 1 ] .
"""

DUP_PATH_IN_SHAPE = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix cim: <http://iec.ch/TC57/CIM100#> .

cim:ThingShape a sh:NodeShape ;
    sh:targetClass cim:Thing ;
    sh:property [ sh:path cim:Thing.p ; sh:minCount 1 ] ;
    sh:property [ sh:path cim:Thing.p ; sh:datatype xsd:string ; sh:maxCount 1 ] .
"""

INVERSE_PATH = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix cim: <http://iec.ch/TC57/CIM100#> .

cim:TerminalShape a sh:NodeShape ;
    sh:targetClass cim:Terminal ;
    sh:property [ sh:path [ sh:inversePath cim:Terminal.ConductingEquipment ] ;
                  sh:minCount 1 ] .
"""


def _read(ttl: str) -> ShaclReader:
    reader = ShaclReader()
    reader.read_graph(Graph().parse(data=ttl, format="turtle"))
    return reader


def test_multiple_shapes_for_one_class_are_merged():
    reader = _read(MULTI_SHAPE_SAME_CLASS)
    aspect = next(iter(reader.aspects.values()))
    classes = [s for s in aspect.shapes if s.name == "ACLineSegment"]
    assert len(classes) == 1
    paths = sorted(c.name for c in classes[0].constraints)
    assert paths == ["ACLineSegment.r", "Conductor.length"]


def test_duplicate_path_in_shape_is_merged_and_keeps_tightest():
    reader = _read(DUP_PATH_IN_SHAPE)
    aspect = next(iter(reader.aspects.values()))
    thing = aspect.shapes[0]
    p = [c for c in thing.constraints if c.name == "Thing.p"]
    assert len(p) == 1
    # min from the first shape, datatype/max from the second.
    assert p[0].required is True
    assert p[0].max_count == 1
    assert p[0].datatype.endswith("#string")


def test_inverse_path_is_translated_as_inverse_slot():
    reader = _read(INVERSE_PATH)
    aspect = next(iter(reader.aspects.values()))
    terminal = aspect.shapes[0]
    assert len(terminal.constraints) == 1
    c = terminal.constraints[0]
    assert c.inverse is True
    assert c.name == "inverse_Terminal.ConductingEquipment"
    assert c.path.endswith("#Terminal.ConductingEquipment")
    # No "complex path" warning should be emitted for an inverse path.
    assert not any("complex SHACL path" in n for n in reader.unsupported)


def test_merged_class_yaml_has_no_duplicate_keys():
    reader = _read(MULTI_SHAPE_SAME_CLASS)
    writer = LinkmlWriter()
    aspect = next(iter(reader.aspects.values()))
    text = writer.write_aspect(aspect, reader.prefixes)
    # yaml.safe_load raises on a genuine duplicate mapping key only with a
    # custom loader; instead assert both attributes survived the load.
    doc = yaml.safe_load(text)
    attrs = doc["classes"]["ACLineSegment"]["attributes"]
    assert set(attrs) == {"Conductor.length", "ACLineSegment.r"}


def test_norway_problem_values_are_quoted():
    # These would otherwise be read back as booleans/None by PyYAML.
    for token in ["NO", "Yes", "off", "Y", "N", "TRUE", "null"]:
        rendered = _yaml_scalar(token)
        assert rendered.startswith('"') and rendered.endswith('"')
        assert yaml.safe_load(rendered) == token


def test_numeric_like_strings_are_quoted():
    for token in ["3", "3.5", "1e3"]:
        rendered = _yaml_scalar(token)
        assert yaml.safe_load(rendered) == token


# --- newly supported constructs (v0.0.4) ------------------------------------

FULL_FEATURES = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix cim: <http://iec.ch/TC57/CIM100#> .

cim:ThingShape a sh:NodeShape ;
    sh:targetClass cim:Thing ;
    sh:severity sh:Violation ;
    sh:order 1 ;
    sh:message "class level message" ;
    sh:sparql [ sh:select "SELECT $this WHERE { $this a cim:Thing }" ] ;
    sh:property [
        sh:path cim:Thing.length ;
        sh:datatype xsd:decimal ;
        sh:minInclusive 0 ;
        sh:maxInclusive 100 ;
        sh:minExclusive 1 ;
        sh:maxLength 8 ;
        sh:severity sh:Warning ;
        sh:order 5 ;
        sh:message "must be in range"
    ] ;
    sh:property [
        sh:path cim:Thing.other ;
        sh:lessThan cim:Thing.length
    ] .
"""


def _full_roundtrip(ttl: str, tmp_path):
    """SHACL text -> LinkML files -> SHACL graph, returned for comparison."""
    from rdflib import Graph

    from shacl_linkml_tools.linkml_reader import LinkmlReader
    from shacl_linkml_tools.linkml_writer import LinkmlWriter
    from shacl_linkml_tools.shacl_writer import ShaclWriter

    reader = ShaclReader()
    reader.read_graph(Graph().parse(data=ttl, format="turtle"))
    writer = LinkmlWriter()
    paths = []
    for aspect in reader.aspects.values():
        p = tmp_path / f"{aspect.prefix}.yaml"
        p.write_text(writer.write_aspect(aspect, reader.prefixes), encoding="utf-8")
        paths.append(p)

    lr = LinkmlReader()
    lr.read_files([str(p) for p in paths])
    sw = ShaclWriter(lr.prefixes)
    sw.add_aspects(list(lr.aspects.values()))
    return reader, lr, sw.serialize()


def test_value_bounds_use_native_linkml(tmp_path):
    src, _, _ = _full_roundtrip(FULL_FEATURES, tmp_path)
    writer_yaml = (tmp_path / "cim.yaml").read_text(encoding="utf-8")
    doc = yaml.safe_load(writer_yaml)
    length = doc["classes"]["Thing"]["attributes"]["Thing.length"]
    # Inclusive bounds become native LinkML facets.
    assert str(length["minimum_value"]) == "0"
    assert str(length["maximum_value"]) == "100"
    # Exclusive bound and length live in annotations.
    assert length["annotations"]["shacl_min_exclusive"] == "1"
    assert str(length["annotations"]["shacl_max_length"]) == "8"


def test_full_feature_roundtrip_is_isomorphic(tmp_path):
    from rdflib import Graph
    from rdflib.compare import to_isomorphic

    _, _, ttl = _full_roundtrip(FULL_FEATURES, tmp_path)
    original = to_isomorphic(Graph().parse(data=FULL_FEATURES, format="turtle"))
    roundtrip = to_isomorphic(Graph().parse(data=ttl, format="turtle"))
    assert original == roundtrip


def test_sparql_query_text_is_preserved(tmp_path):
    multiline = (
        "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
        "@prefix cim: <http://iec.ch/TC57/CIM100#> .\n"
        "cim:S a sh:NodeShape ; sh:targetClass cim:T ;\n"
        '  sh:sparql [ sh:select "SELECT $this\\nWHERE {\\n\\t$this a cim:T }" ] .\n'
    )
    _, lr, _ = _full_roundtrip(multiline, tmp_path)
    shape = next(iter(lr.aspects.values())).shapes[0]
    assert "\n" in shape.sparql[0] and "\t" in shape.sparql[0]


# --- inverse paths and logical combinators (v0.0.5) -------------------------

INVERSE_ROUNDTRIP = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix cim: <http://iec.ch/TC57/CIM100#> .

cim:ShuntCompensatorShape a sh:NodeShape ;
    sh:targetClass cim:ShuntCompensator ;
    sh:property [
        sh:path [ sh:inversePath cim:Terminal.ConductingEquipment ] ;
        sh:class cim:Terminal ;
        sh:minCount 1 ;
        sh:maxCount 1
    ] .
"""

LOGICAL_ROUNDTRIP = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix cim: <http://iec.ch/TC57/CIM100#> .

cim:ACLineSegmentShape a sh:NodeShape ;
    sh:targetClass cim:ACLineSegment ;
    sh:or (
        [ sh:path [ sh:inversePath cim:Terminal.ConductingEquipment ] ;
          sh:minCount 2 ; sh:maxCount 2 ]
        [ sh:path [ sh:inversePath cim:DCTerminal.DCConductingEquipment ] ;
          sh:minCount 2 ; sh:maxCount 2 ]
    ) .
"""


def test_inverse_path_roundtrip_is_isomorphic(tmp_path):
    from rdflib import Graph
    from rdflib.compare import to_isomorphic

    _, _, ttl = _full_roundtrip(INVERSE_ROUNDTRIP, tmp_path)
    original = to_isomorphic(Graph().parse(data=INVERSE_ROUNDTRIP, format="turtle"))
    roundtrip = to_isomorphic(Graph().parse(data=ttl, format="turtle"))
    assert original == roundtrip


def test_logical_or_roundtrip_is_isomorphic(tmp_path):
    from rdflib import Graph
    from rdflib.compare import to_isomorphic

    src, _, ttl = _full_roundtrip(LOGICAL_ROUNDTRIP, tmp_path)
    # The combinator was captured on the class.
    shape = next(iter(src.aspects.values())).shapes[0]
    assert shape.logical and shape.logical[0].kind == "or"
    assert len(shape.logical[0].members) == 2
    original = to_isomorphic(Graph().parse(data=LOGICAL_ROUNDTRIP, format="turtle"))
    roundtrip = to_isomorphic(Graph().parse(data=ttl, format="turtle"))
    assert original == roundtrip
