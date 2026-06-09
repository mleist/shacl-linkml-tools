# `linkml2shacl` — LinkML → SHACL

`linkml2shacl` reads a list of LinkML schema files and a namespace file, then
writes a **single combined SHACL TTL file** containing one node shape per class.

## Purpose

This is the reverse of [`shacl2linkml`](Readme_1.md). Where the first tool
splits a SHACL file into per-namespace LinkML schemas, this tool collects a set
of LinkML schemas back into one SHACL constraints file.

## Usage

```bash
linkml2shacl LINKML_YAML... -n NAMESPACE_FILE [OPTIONS]
```

You pass **one or more** LinkML YAML files; they are merged into a single graph.

### Options

| Option | Default | Description |
| --- | --- | --- |
| `-n`, `--namespaces` | *(required)* | YAML file of additional `prefix: namespace` pairs to merge in. |
| `-o`, `--output` | `shapes.ttl` | Path of the combined SHACL TTL file to write. |

### Example

```bash
linkml2shacl linkml_out/cim.yaml linkml_out/eu.yaml \
    -n namespaces.yaml -o shapes.ttl
```

## The namespace file

A plain YAML mapping of prefix to namespace IRI:

```yaml
cim: https://cim.example.org/CIM#
eu: https://cim.example.org/eu#
```

These entries **augment** the `prefixes:` blocks already declared inside the
LinkML files. The combined prefix map is what gets bound in the output TTL, so
the result uses readable CURIEs.

### Prefix-conflict policy

Merging is strict. If the **same prefix** is mapped to **different** namespace
IRIs — whether the clash is between two LinkML files or between a LinkML file
and the namespace file — the command **aborts with an error** and writes
nothing. Identical re-definitions of a prefix are accepted silently.

Example error:

```
Error: Prefix 'cim' is defined with conflicting namespaces:
'https://cim.example.org/CIM#' and 'https://different.example.org/CIM#'.
```

This conservative behaviour avoids producing a SHACL file in which the same
prefix silently means two different things.

## What gets translated

Each LinkML class becomes a `sh:NodeShape`; each attribute becomes a
`sh:property` blank node:

| LinkML | SHACL |
| --- | --- |
| class + `class_uri` | `sh:NodeShape` with `sh:targetClass` and a derived shape IRI (`<class>Shape`) |
| `title` (class) | `sh:name` |
| `description` (class) | `sh:description` |
| attribute + `slot_uri` | `sh:property` with `sh:path` |
| `range` = built-in type | `sh:datatype` |
| `range` = enum | `sh:datatype xsd:string` + `sh:in (...)` |
| `annotations.shacl_class` | `sh:class` (full target IRI) |
| `required: true` | `sh:minCount 1` |
| single-valued | `sh:maxCount 1` |
| `annotations.shacl_node_kind` | `sh:nodeKind` |
| `pattern` | `sh:pattern` |
| `minimum_value` / `maximum_value` | `sh:minInclusive` / `sh:maxInclusive` |
| `annotations.shacl_min_exclusive` / `shacl_max_exclusive` | `sh:minExclusive` / `sh:maxExclusive` |
| `annotations.shacl_min_length` / `shacl_max_length` | `sh:minLength` / `sh:maxLength` |
| `annotations.shacl_less_than` / `shacl_less_than_or_equals` | `sh:lessThan` / `sh:lessThanOrEquals` |
| `annotations.shacl_severity` / `shacl_order` / `shacl_group` / `shacl_message` | `sh:severity` / `sh:order` / `sh:group` / `sh:message` |
| `annotations.shacl_sparql` | `sh:sparql` with `sh:select` |
| `annotations.shacl_inverse_path` (`inverse_<predicate>` slot) | `sh:path [ sh:inversePath … ]` |
| `annotations.shacl_logical` | `sh:or` / `sh:and` (list rebuilt from `{kind, members}`) |
| `title` (attribute) | `sh:name` |
| `description` (attribute) | `sh:description` |

Numeric-looking bound and order values are written back as typed literals
(`xsd:integer` / `xsd:decimal`) so the regenerated graph matches the original.
Class-level annotations (`shacl_severity`, `shacl_order`, `shacl_group`,
`shacl_message`, `shacl_sparql`, `shacl_logical`) become facets on the node
shape itself. A slot whose name starts with `inverse_` and carries
`shacl_inverse_path: true` is rebuilt with a `sh:inversePath` blank node.

The `index` schema produced by `shacl2linkml` carries only imports and no
classes, so passing it in is harmless — it simply contributes no shapes. You
normally pass the per-namespace files (`cim.yaml`, `eu.yaml`, …) directly.

## Faithful round-trip

`shacl2linkml` records the SHACL details that have no native LinkML facet (the
object `sh:class` IRI, `sh:nodeKind`, exclusive bounds, lengths, comparisons,
`sh:severity`/`sh:order`/`sh:group`/`sh:message`, and `sh:sparql` query text)
inside LinkML `annotations`, and maps inclusive value bounds to native
`minimum_value`/`maximum_value`. `linkml2shacl` reads all of these back, which
is what makes a SHACL → LinkML → SHACL round-trip reproduce the original graph.
The guarantee is verified in `tests/test_roundtrip.py` and
`tests/test_real_world_regressions.py`; see the project
[README](README.md#round-trip-guarantee).

## Errors you may see

| Message | Cause |
| --- | --- |
| `No classes were found in the LinkML inputs.` | None of the supplied files declared any classes (e.g. only an index file was passed). |
| `Prefix '…' is defined with conflicting namespaces…` | A prefix clash, per the policy above. |
| `Namespace file '…' must be a mapping…` | The `-n` file is not a YAML mapping of `prefix: namespace`. |
| `Failed to read LinkML files: …` | A supplied YAML file could not be parsed. |
