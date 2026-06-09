# shacl-linkml-tools

[![CI](https://github.com/mleist/shacl-linkml-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/mleist/shacl-linkml-tools/actions/workflows/ci.yml)

Two complementary command-line tools for converting between
[SHACL](https://www.w3.org/TR/shacl/) constraints and
[LinkML](https://linkml.io/) schemas:

| Tool | Direction | Input | Output |
| --- | --- | --- | --- |
| `shacl2linkml` | SHACL → LinkML | one SHACL TTL file (path or URL) | one LinkML schema **per namespace** plus an `index` schema |
| `linkml2shacl` | LinkML → SHACL | a list of LinkML YAML files + a namespace file | one combined SHACL TTL file |

The two tools are designed to be **inverse to each other**: converting a SHACL
file to LinkML and back produces a semantically equivalent RDF graph. This
property is enforced by the test suite (see
[round-trip guarantee](#round-trip-guarantee)).

## Why two tools

* `shacl2linkml` takes a single, often large SHACL file and **separates it by
  namespace** so that each prefix becomes its own readable LinkML schema. An
  `index` schema ties them together through LinkML `imports`.
* `linkml2shacl` does the reverse: it **merges** a set of LinkML schemas back
  into a single SHACL constraints file, augmenting the prefixes declared in the
  schemas with an external namespace file.

Both share one small intermediate model, which is what keeps them consistent.

## Installation

Requires **Python 3.12+**.

```bash
git clone https://github.com/mleist/shacl-linkml-tools.git
cd shacl-linkml-tools
pip install -e .
```

This installs two console scripts, `shacl2linkml` and `linkml2shacl`.

## Quick start

```bash
# 1. SHACL -> LinkML (one file per namespace + index.yaml)
shacl2linkml tests/fixtures/equipment_simple.ttl -o linkml_out

# 2. LinkML -> SHACL (combine back into one TTL)
linkml2shacl linkml_out/cim.yaml linkml_out/eu.yaml \
    -n namespaces.yaml -o shapes.ttl
```

where `namespaces.yaml` is a plain prefix map:

```yaml
cim: https://cim.example.org/CIM#
eu: https://cim.example.org/eu#
```

Detailed usage for each tool lives in [`Readme_1.md`](Readme_1.md) and
[`Readme_2.md`](Readme_2.md).

## Supported SHACL subset

The tools translate the following constructs:

* `sh:NodeShape` with `sh:targetClass` → a LinkML class
* `sh:property` / `sh:PropertyShape` → a LinkML attribute (slot)
* `sh:path`, `sh:datatype`, `sh:class`, `sh:minCount`, `sh:maxCount`,
  `sh:nodeKind`, `sh:name`, `sh:description`, `sh:in`, `sh:pattern`
* value bounds `sh:minInclusive` / `sh:maxInclusive` (→ native
  `minimum_value` / `maximum_value`), `sh:minExclusive` / `sh:maxExclusive`,
  `sh:minLength` / `sh:maxLength`
* comparisons `sh:lessThan` / `sh:lessThanOrEquals`
* presentation/metadata `sh:severity`, `sh:order`, `sh:group`, `sh:message`
* `sh:sparql` constraints (the `sh:select` query text), on shapes and slots
* `sh:inversePath` (→ a dedicated `inverse_<predicate>` slot)
* logical combinators `sh:or` / `sh:and` (→ a `shacl_logical` annotation)

The only construct still **not translated** is the multi-step
sequence/alternative property path. Anything not translated is **reported**
(not silently dropped); run `shacl2linkml` with `--strict` to turn such reports
into an error.

Constructs with a natural LinkML home use native facets (e.g. inclusive value
bounds); the rest are preserved in LinkML `annotations` so the round-trip stays
faithful. On the full ENTSO-E CGMES Equipment profile this reproduces about 98%
of the original triples, the small remainder being the untranslated multi-step
paths.

## Round-trip guarantee

The test `tests/test_roundtrip.py` converts the bundled SHACL fixture to LinkML
and back, then asserts the resulting RDF graph is **isomorphic** to the
original (identical up to blank-node naming). This is the formal statement that
the two tools are inverse on the supported subset.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
ruff format --check .
```

## Continuous integration / delivery

GitHub Actions workflows live in `.github/workflows/`:

* **`ci.yml`** runs on every push and pull request to `main`. It runs the test
  suite on Python 3.12 and 3.13 and checks linting and formatting with Ruff.
* **`release.yml`** runs when a version tag (`v*`) is pushed. It builds the
  sdist and wheel, validates the metadata with `twine check`, and publishes to
  PyPI using [Trusted Publishing](https://docs.pypi.org/trusted-publishers/)
  (OIDC), so no API token secret is needed.

`.github/dependabot.yml` keeps the Actions and Python dependencies current.

### Cutting a release

```bash
# bump version in pyproject.toml and src/shacl_linkml_tools/__init__.py, then:
git tag v0.1.0
git push origin v0.1.0
```

The first publish requires configuring a PyPI trusted publisher for this
repository and workflow (one-time setup at pypi.org).

## Project layout

```
src/shacl_linkml_tools/
  model.py            # intermediate representation shared by both tools
  namespaces.py       # prefix / IRI helpers
  shacl_reader.py     # SHACL TTL  -> model        (Program 1 front end)
  linkml_writer.py    # model      -> LinkML YAML  (Program 1 back end)
  linkml_reader.py    # LinkML YAML -> model       (Program 2 front end)
  shacl_writer.py     # model      -> SHACL TTL    (Program 2 back end)
  cli_shacl2linkml.py # `shacl2linkml` entry point
  cli_linkml2shacl.py # `linkml2shacl` entry point
tests/                # pytest suite + fixtures
```

## License

BSD 3-Clause. See [`LICENSE`](LICENSE).

The bundled fixture `tests/fixtures/equipment_simple.ttl` is a small,
self-contained file written for this project. It is *inspired by* the structure
of the ENTSO-E CGMES Application Profiles but contains no content from them.
