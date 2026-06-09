"""Tests for the LinkML reader (Program 2 front end)."""

from __future__ import annotations

import pytest

from shacl_linkml_tools.linkml_reader import LinkmlReader
from shacl_linkml_tools.namespaces import PrefixConflictError

CIM_SCHEMA = """
id: https://example.org/schema/cim
name: cim
prefixes:
  linkml: https://w3id.org/linkml/
  cim: https://cim.example.org/CIM#
default_prefix: cim
classes:
  Substation:
    title: Substation
    class_uri: "cim:Substation"
    attributes:
      IdentifiedObject.name:
        range: string
        required: true
        slot_uri: "cim:IdentifiedObject.name"
"""

CONFLICTING_SCHEMA = """
id: https://example.org/schema/other
name: other
prefixes:
  cim: https://different.example.org/CIM#
default_prefix: cim
classes:
  Thing:
    class_uri: "cim:Thing"
    attributes: {}
"""


def test_reads_classes_and_prefixes():
    reader = LinkmlReader()
    reader.read_text(CIM_SCHEMA)
    assert reader.prefixes["cim"] == "https://cim.example.org/CIM#"
    aspect = reader.aspects["cim"]
    assert aspect.shapes[0].name == "Substation"
    assert aspect.shapes[0].label == "Substation"


def test_expands_curies_to_full_iris():
    reader = LinkmlReader()
    reader.read_text(CIM_SCHEMA)
    shape = reader.aspects["cim"].shapes[0]
    assert shape.target_class == "https://cim.example.org/CIM#Substation"
    assert shape.constraints[0].path == (
        "https://cim.example.org/CIM#IdentifiedObject.name"
    )


def test_conflicting_prefix_across_documents_raises():
    reader = LinkmlReader()
    reader.read_text(CIM_SCHEMA)
    with pytest.raises(PrefixConflictError):
        reader.read_text(CONFLICTING_SCHEMA, source="other.yaml")


def test_index_only_document_contributes_no_classes():
    reader = LinkmlReader()
    reader.read_text(
        """
        id: https://example.org/schema/index
        name: index
        prefixes:
          linkml: https://w3id.org/linkml/
        default_prefix: linkml
        imports:
          - linkml:types
          - cim
        """
    )
    assert reader.aspects == {}
