"""Round-trip tests: SHACL -> LinkML -> SHACL must be semantically faithful.

These tests are the contract that the two tools are inverse to each other. They
convert the SHACL fixture into LinkML, convert it back, and assert that the
resulting RDF graph is isomorphic to the original (identical up to blank-node
naming).
"""

from __future__ import annotations

from rdflib import Graph
from rdflib.compare import to_isomorphic

from shacl_linkml_tools.linkml_reader import LinkmlReader
from shacl_linkml_tools.linkml_writer import LinkmlWriter
from shacl_linkml_tools.shacl_reader import ShaclReader
from shacl_linkml_tools.shacl_writer import ShaclWriter


def _shacl_to_linkml_files(shacl_path, out_dir):
    reader = ShaclReader()
    reader.read(str(shacl_path))
    writer = LinkmlWriter()
    paths = []
    for aspect in reader.aspects.values():
        path = out_dir / f"{aspect.prefix}.yaml"
        path.write_text(writer.write_aspect(aspect, reader.prefixes), encoding="utf-8")
        paths.append(path)
    return reader, paths


def test_full_round_trip_is_isomorphic(simple_shacl_path, tmp_path):
    src_reader, linkml_paths = _shacl_to_linkml_files(simple_shacl_path, tmp_path)

    linkml_reader = LinkmlReader()
    linkml_reader.read_files([str(p) for p in linkml_paths])

    shacl_writer = ShaclWriter(linkml_reader.prefixes)
    shacl_writer.add_aspects(list(linkml_reader.aspects.values()))
    ttl = shacl_writer.serialize()

    original = to_isomorphic(Graph().parse(str(simple_shacl_path), format="turtle"))
    roundtrip = to_isomorphic(Graph().parse(data=ttl, format="turtle"))
    assert original == roundtrip


def test_round_trip_preserves_triple_count(simple_shacl_path, tmp_path):
    _, linkml_paths = _shacl_to_linkml_files(simple_shacl_path, tmp_path)
    linkml_reader = LinkmlReader()
    linkml_reader.read_files([str(p) for p in linkml_paths])
    ttl = ShaclWriter(linkml_reader.prefixes)
    ttl.add_aspects(list(linkml_reader.aspects.values()))

    original = Graph().parse(str(simple_shacl_path), format="turtle")
    roundtrip = Graph().parse(data=ttl.serialize(), format="turtle")
    assert len(original) == len(roundtrip)
