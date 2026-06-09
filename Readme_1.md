# `shacl2linkml` — SHACL → LinkML

`shacl2linkml` reads a single SHACL constraints file (Turtle) and generates a
set of **human-readable LinkML schemas**, one per namespace, plus an `index`
schema that imports them all.

## Purpose

A SHACL file such as the ENTSO-E CGMES Equipment profile bundles shapes whose
target classes come from several different namespaces. This tool **separates
those aspects**: every prefix namespace gets its own LinkML file, which keeps
each generated schema small, focused, and easy to read.

## Usage

```bash
shacl2linkml SHACL_FILE_OR_URL [OPTIONS]
```

`SHACL_FILE_OR_URL` is either a local path or a URL; it is passed straight to
rdflib, so any location rdflib can resolve works.

### Options

| Option | Default | Description |
| --- | --- | --- |
| `-o`, `--output-dir` | `linkml_out` | Directory the LinkML files are written to (created if missing). |
| `--base-uri` | `https://example.org/schema/` | Base URI used to build each schema's `id`. |
| `--format` | `turtle` | RDF serialisation of the input, passed to rdflib (e.g. `xml`, `n3`). |
| `--strict` / `--no-strict` | `--no-strict` | When set, abort if any SHACL construct cannot be translated. |

### Example

```bash
shacl2linkml tests/fixtures/equipment_simple.ttl -o linkml_out
```

produces:

```
linkml_out/
  cim.yaml      # classes whose target is in the cim: namespace
  eu.yaml       # classes whose target is in the eu: namespace
  index.yaml    # imports cim and eu
```

## How separation works

1. Every `sh:NodeShape` that declares a `sh:targetClass` becomes a candidate
   class.
2. The shape is assigned to an **aspect** based on the namespace of its target
   class IRI.
3. Each aspect is written to `<prefix>.yaml`, where `<prefix>` is taken from the
   SHACL file's prefix declarations. If a namespace has no declared prefix, a
   stable synthetic prefix (`ns1`, `ns2`, …) is used.
4. `index.yaml` lists every aspect under LinkML `imports`, so loading the index
   pulls in all classes at once.

## What gets translated

| SHACL | LinkML |
| --- | --- |
| `sh:NodeShape` + `sh:targetClass` | a class, with `class_uri` set to the target IRI |
| `sh:name` (on a shape) | `title` |
| `sh:description` (on a shape) | `description` |
| `sh:property` → `sh:path` | an attribute (slot), with `slot_uri` set to the path IRI |
| `sh:datatype` | `range` mapped to a LinkML built-in type (`xsd:string` → `string`, etc.) |
| `sh:class` | `range` set to the local class name; full IRI kept in `annotations.shacl_class` |
| `sh:minCount >= 1` | `required: true` |
| `sh:maxCount 1` | single-valued (no `multivalued`) |
| absent / `sh:maxCount > 1` | `multivalued: true` |
| `sh:nodeKind` | kept in `annotations.shacl_node_kind` |
| `sh:pattern` | `pattern` |
| `sh:in (...)` | a LinkML `enum`, referenced by the slot's `range` |
| `sh:minInclusive` / `sh:maxInclusive` | native `minimum_value` / `maximum_value` |
| `sh:minExclusive` / `sh:maxExclusive` | `annotations.shacl_min_exclusive` / `shacl_max_exclusive` |
| `sh:minLength` / `sh:maxLength` | `annotations.shacl_min_length` / `shacl_max_length` |
| `sh:lessThan` / `sh:lessThanOrEquals` | `annotations.shacl_less_than` / `shacl_less_than_or_equals` |
| `sh:severity` | `annotations.shacl_severity` |
| `sh:order` | `annotations.shacl_order` |
| `sh:group` | `annotations.shacl_group` |
| `sh:message` | `annotations.shacl_message` |
| `sh:sparql` (with `sh:select`) | `annotations.shacl_sparql` (query text, on the class or slot) |
| `sh:inversePath` | a slot named `inverse_<predicate>` with `annotations.shacl_inverse_path: true` |
| `sh:or` / `sh:and` | `annotations.shacl_logical` (a list of `{kind, members}` blocks) |

These apply on both property shapes and node shapes; node-level facets become
class-level `annotations`.

### Readability choices

The generated YAML is shaped for a human reader, not a generic dumper:

* Only the prefixes a schema actually uses appear in its `prefixes:` block.
* Default cardinality (optional, single-valued) is left implicit; only
  `required` and `multivalued` are written.
* `class_uri` and `slot_uri` are written as CURIEs (`cim:Substation`) whenever a
  prefix matches.
* Enumerations are modelled as proper LinkML enums rather than inline values.
* Constructs with a natural LinkML home (value bounds) use native slot facets;
  everything without one is grouped into a single `annotations` block per
  element rather than scattered, so the common fields stay readable at a glance.

## Handling of unsupported constructs

The only constructs **reported but not translated** are SHACL sequence and
alternative property paths (a `sh:path` that is a multi-step path expression).
Inverse paths *are* supported. Each untranslated occurrence is reported on
stderr as a `warning:` line. With `--strict`, the presence of any such construct
makes the command exit non-zero so it can be caught in a pipeline.

A node shape without a `sh:targetClass`, or a property shape without a
`sh:path`, is skipped with a warning, since there is nothing to map it to.

## Behaviour on real CGMES files

The tool was validated against the full ENTSO-E CGMES
`61970-301_Equipment-AP-Con-Complex-SHACL.ttl` profile (73 targeted node
shapes). About **98%** of the original triples are reproduced on a full
SHACL → LinkML → SHACL round-trip; the small remainder is the two
sequence/alternative property paths in that file. Two characteristics of real
CGMES constraint files are handled explicitly:

* **One class described by several node shapes.** CGMES spreads the
  constraints for a class (e.g. `cim:ACLineSegment` appears in five shapes)
  across multiple `sh:NodeShape`s. These are **merged into a single LinkML
  class**, so the output has exactly one class per target class and no
  duplicate keys. Property shapes sharing a path are merged field by field,
  keeping the most restrictive cardinality.
* **Inverse and complex paths.** An inverse path (`sh:inversePath`) becomes a
  dedicated `inverse_<predicate>` slot. A multi-step sequence/alternative path
  is reported and skipped rather than producing a slot named after a blank node.

The only construct from the complex CGMES profile still **not translated** is
the multi-step sequence/alternative property path. Everything else — value and
length bounds, comparisons, `sh:severity`, `sh:order`, `sh:group`,
`sh:message`, `sh:sparql` constraints, inverse paths, and the `sh:or` / `sh:and`
combinators — now round-trips. Supporting the remaining paths is a possible
future extension.

## Validating the output

The generated files are valid LinkML and load with the standard tooling:

```python
from linkml_runtime.utils.schemaview import SchemaView
sv = SchemaView("linkml_out/index.yaml")
print(list(sv.all_classes()))
```

## Reversing the conversion

Use [`linkml2shacl`](Readme_2.md) to turn the generated LinkML files back into a
single SHACL TTL file. On the supported subset the round-trip is lossless; see
the project [README](README.md#round-trip-guarantee).
