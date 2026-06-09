"""Tests for the namespace and prefix helpers."""

from __future__ import annotations

import pytest

from shacl_linkml_tools.namespaces import (
    PrefixConflictError,
    curie,
    expand_curie,
    find_prefix,
    local_name,
    merge_prefixes,
    namespace_of,
    split_iri,
)

PREFIXES = {
    "cim": "https://cim.example.org/CIM#",
    "eu": "https://cim.example.org/eu#",
}


def test_split_iri_hash():
    assert split_iri("https://cim.example.org/CIM#Substation") == (
        "https://cim.example.org/CIM#",
        "Substation",
    )


def test_split_iri_slash():
    assert split_iri("https://example.org/a/b") == ("https://example.org/a/", "b")


def test_split_iri_no_separator():
    assert split_iri("urn:thing") == ("", "urn:thing")


def test_namespace_and_local_roundtrip():
    iri = "https://cim.example.org/CIM#VoltageLevel"
    assert namespace_of(iri) + local_name(iri) == iri


def test_find_prefix_hit_and_miss():
    assert find_prefix("https://cim.example.org/CIM#", PREFIXES) == "cim"
    assert find_prefix("https://unknown.example.org/", PREFIXES) is None


def test_curie_known_and_unknown():
    assert curie("https://cim.example.org/CIM#Substation", PREFIXES) == "cim:Substation"
    unknown = "https://other.example.org/Thing"
    assert curie(unknown, PREFIXES) == unknown


def test_expand_curie_known_and_plain_iri():
    assert (
        expand_curie("cim:Substation", PREFIXES)
        == "https://cim.example.org/CIM#Substation"
    )
    iri = "https://cim.example.org/CIM#Substation"
    assert expand_curie(iri, PREFIXES) == iri


def test_merge_prefixes_accepts_identical():
    merged = merge_prefixes(PREFIXES, {"cim": "https://cim.example.org/CIM#"})
    assert merged["cim"] == "https://cim.example.org/CIM#"


def test_merge_prefixes_rejects_conflict():
    with pytest.raises(PrefixConflictError):
        merge_prefixes(PREFIXES, {"cim": "https://different.example.org/CIM#"})
