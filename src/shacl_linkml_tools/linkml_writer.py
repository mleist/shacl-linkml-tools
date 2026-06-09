"""Write the intermediate model out as human-readable LinkML YAML.

This module is the back end of Program 1. Each :class:`Aspect` becomes its own
LinkML schema file (named after the prefix), and a small ``index`` schema ties
them together with LinkML ``imports``.

Readability is the priority, so the writer emits hand-shaped YAML rather than
relying on a generic dumper: keys appear in a predictable order, only
meaningful fields are written, and slots default to the common case (optional,
single-valued) so the noise stays low.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Aspect, Constraint, Shape
from .namespaces import local_name

#: Map common XSD datatypes to LinkML built-in types for clean output.
XSD_TO_LINKML = {
    "http://www.w3.org/2001/XMLSchema#string": "string",
    "http://www.w3.org/2001/XMLSchema#boolean": "boolean",
    "http://www.w3.org/2001/XMLSchema#integer": "integer",
    "http://www.w3.org/2001/XMLSchema#int": "integer",
    "http://www.w3.org/2001/XMLSchema#decimal": "decimal",
    "http://www.w3.org/2001/XMLSchema#float": "float",
    "http://www.w3.org/2001/XMLSchema#double": "double",
    "http://www.w3.org/2001/XMLSchema#date": "date",
    "http://www.w3.org/2001/XMLSchema#dateTime": "datetime",
    "http://www.w3.org/2001/XMLSchema#anyURI": "uriorcurie",
}

#: Default metamodel imports every generated schema needs.
LINKML_IMPORT = "linkml:types"


#: Tokens PyYAML (YAML 1.1) resolves to booleans/null when unquoted. Matched
#: case-insensitively. This is why an ISO country code like ``NO`` (Norway) or
#: ``ON`` must be quoted, otherwise it would round-trip back as ``False``/``True``.
_YAML_BOOL_NULL = {
    "y",
    "yes",
    "n",
    "no",
    "true",
    "false",
    "on",
    "off",
    "null",
    "none",
    "~",
}


def _yaml_scalar(value: str) -> str:
    """Render a scalar as YAML, quoting only when necessary.

    Multi-line content (e.g. SPARQL queries) is emitted as a double-quoted
    scalar with escaped ``\\n``/``\\t`` so it round-trips byte-for-byte; a plain
    YAML quoted scalar would otherwise fold real newlines into spaces on read.
    """
    if value == "":
        return '""'
    has_control = any(c in value for c in "\n\t\r")
    special = ":#{}[],&*!|>'\"%@`"
    needs_quote = (
        has_control or any(c in value for c in special) or value.strip() != value
    )
    # YAML 1.1 boolean/null look-alikes (case-insensitive) must be quoted so a
    # value such as "NO", "Yes" or "Off" is preserved as a string.
    if value.lower() in _YAML_BOOL_NULL:
        needs_quote = True
    # A string that looks like a number would be read back as a number.
    if not needs_quote and _looks_numeric(value):
        needs_quote = True
    if needs_quote:
        escaped = (
            value.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", "\\n")
            .replace("\t", "\\t")
            .replace("\r", "\\r")
        )
        return f'"{escaped}"'
    return value


def _looks_numeric(value: str) -> bool:
    """Return True if PyYAML would parse ``value`` as an int or float."""
    try:
        int(value)
        return True
    except ValueError:
        pass
    try:
        float(value)
        return True
    except ValueError:
        return False


def _is_iri(value: str) -> bool:
    """Heuristic: does this string look like an absolute IRI?"""
    return "://" in value


def _range_for(constraint: Constraint) -> str | None:
    """Pick a LinkML ``range`` for a constraint."""
    if constraint.datatype is not None:
        return XSD_TO_LINKML.get(constraint.datatype, local_name(constraint.datatype))
    if constraint.class_ is not None:
        return local_name(constraint.class_)
    return None


@dataclass
class _Line:
    """Tiny helper to accumulate indented YAML lines."""

    indent: int
    text: str

    def render(self) -> str:
        return "  " * self.indent + self.text


class LinkmlWriter:
    """Serialise aspects into LinkML YAML documents (as strings)."""

    def __init__(self, base_uri: str = "https://example.org/schema/") -> None:
        self.base_uri = base_uri.rstrip("/") + "/"
        self._prefixes: dict[str, str] = {}

    def write_aspect(
        self,
        aspect: Aspect,
        prefixes: dict[str, str],
    ) -> str:
        """Return the LinkML YAML for a single aspect."""
        # Keep the schema's prefix block to just what this aspect references,
        # so generated files stay short and readable instead of carrying every
        # prefix declared in the source graph.
        used = self._used_prefixes(aspect, prefixes)
        self._prefixes = dict(used)
        self._prefixes[aspect.prefix] = aspect.namespace

        lines: list[_Line] = []
        schema_name = aspect.prefix
        lines.append(_Line(0, f"id: {self.base_uri}{schema_name}"))
        lines.append(_Line(0, f"name: {schema_name}"))
        lines.append(
            _Line(
                0,
                f"description: LinkML schema generated for the "
                f"'{aspect.prefix}' namespace.",
            )
        )
        lines.append(_Line(0, ""))
        lines.append(_Line(0, "prefixes:"))
        lines.append(_Line(1, "linkml: https://w3id.org/linkml/"))
        lines.append(_Line(1, f"{aspect.prefix}: {aspect.namespace}"))
        for prefix, ns in sorted(used.items()):
            if prefix in {"linkml", aspect.prefix}:
                continue
            lines.append(_Line(1, f"{prefix}: {ns}"))
        lines.append(_Line(0, ""))
        lines.append(_Line(0, f"default_prefix: {aspect.prefix}"))
        lines.append(_Line(0, "default_range: string"))
        lines.append(_Line(0, ""))
        lines.append(_Line(0, "imports:"))
        lines.append(_Line(1, f"- {LINKML_IMPORT}"))
        lines.append(_Line(0, ""))

        self._write_enums(lines, aspect)
        self._write_classes(lines, aspect)
        return "\n".join(line.render() for line in lines).rstrip() + "\n"

    @staticmethod
    def _used_prefixes(aspect: Aspect, prefixes: dict[str, str]) -> dict[str, str]:
        """Return the subset of ``prefixes`` whose namespaces this aspect uses."""
        from .namespaces import namespace_of

        needed: set[str] = {aspect.namespace}
        for shape in aspect.shapes:
            needed.add(namespace_of(shape.target_class))
            for iri in (shape.severity, shape.group):
                if iri:
                    needed.add(namespace_of(iri))
            for constraint in shape.constraints:
                needed.add(namespace_of(constraint.path))
                for iri in (
                    constraint.class_,
                    constraint.severity,
                    constraint.group,
                    constraint.less_than,
                    constraint.less_than_or_equals,
                ):
                    if iri:
                        needed.add(namespace_of(iri))
        return {p: ns for p, ns in prefixes.items() if ns in needed}

    def _write_classes(self, lines: list[_Line], aspect: Aspect) -> None:
        lines.append(_Line(0, "classes:"))
        for shape in sorted(aspect.shapes, key=lambda s: s.name):
            self._write_class(lines, shape)

    def _write_class(self, lines: list[_Line], shape: Shape) -> None:
        lines.append(_Line(1, f"{shape.name}:"))
        if shape.label:
            lines.append(_Line(2, f"title: {_yaml_scalar(shape.label)}"))
        if shape.description:
            lines.append(_Line(2, f"description: {_yaml_scalar(shape.description)}"))
        lines.append(_Line(2, f"class_uri: {self._curie(shape.target_class)}"))
        if shape.closed:
            lines.append(_Line(2, "tree_root: false"))
        class_annotations: list[tuple[str, str]] = []
        if shape.severity is not None:
            class_annotations.append(
                ("shacl_severity", self._curie_raw(shape.severity))
            )
        if shape.order is not None:
            class_annotations.append(("shacl_order", shape.order))
        if shape.group is not None:
            class_annotations.append(("shacl_group", self._curie_raw(shape.group)))
        if shape.message is not None:
            class_annotations.append(("shacl_message", shape.message))
        for i, query in enumerate(shape.sparql):
            key = "shacl_sparql" if i == 0 else f"shacl_sparql_{i + 1}"
            class_annotations.append((key, query))
        if class_annotations or shape.logical:
            lines.append(_Line(2, "annotations:"))
            for key, value in class_annotations:
                lines.append(_Line(3, f"{key}: {_yaml_scalar(value)}"))
            if shape.logical:
                self._write_logical(lines, shape.logical, indent=3)
        if not shape.constraints:
            lines.append(_Line(2, "attributes: {}"))
            lines.append(_Line(0, ""))
            return
        lines.append(_Line(2, "attributes:"))
        for constraint in shape.constraints:
            self._write_attribute(lines, constraint)
        lines.append(_Line(0, ""))

    def _write_attribute(self, lines: list[_Line], constraint: Constraint) -> None:
        lines.append(_Line(3, f"{constraint.name}:"))
        if constraint.label:
            lines.append(_Line(4, f"title: {_yaml_scalar(constraint.label)}"))
        if constraint.description:
            lines.append(
                _Line(4, f"description: {_yaml_scalar(constraint.description)}")
            )
        # An enumerated constraint (``sh:in``) is modelled as a LinkML enum and
        # referenced here by range; the enum itself is written in the ``enums``
        # block. Otherwise the range is the datatype or object class.
        if constraint.allowed_values:
            lines.append(_Line(4, f"range: {self._enum_name(constraint)}"))
        else:
            rng = _range_for(constraint)
            if rng is not None:
                lines.append(_Line(4, f"range: {rng}"))
        # Only emit non-default cardinality to keep the schema quiet.
        if constraint.required:
            lines.append(_Line(4, "required: true"))
        if constraint.multivalued:
            lines.append(_Line(4, "multivalued: true"))
        if constraint.pattern:
            lines.append(_Line(4, f"pattern: {_yaml_scalar(constraint.pattern)}"))
        # Inclusive value bounds have a native, readable LinkML counterpart.
        if constraint.min_inclusive is not None:
            lines.append(
                _Line(4, f"minimum_value: {_yaml_scalar(constraint.min_inclusive)}")
            )
        if constraint.max_inclusive is not None:
            lines.append(
                _Line(4, f"maximum_value: {_yaml_scalar(constraint.max_inclusive)}")
            )
        lines.append(_Line(4, f"slot_uri: {self._curie(constraint.path)}"))
        # Some SHACL details have no first-class LinkML counterpart but must be
        # preserved for a faithful round-trip. They are kept in annotations,
        # which are valid LinkML and survive parsing.
        annotations: list[tuple[str, str]] = []
        if constraint.class_ is not None:
            # ``range`` keeps only the readable local class name; the annotation
            # preserves the full target-class IRI of the SHACL ``sh:class``.
            annotations.append(("shacl_class", self._curie_raw(constraint.class_)))
        if constraint.node_kind is not None:
            annotations.append(("shacl_node_kind", constraint.node_kind))
        # Exclusive bounds, lengths and comparisons have no direct LinkML slot
        # facet, so they are preserved verbatim as annotations.
        if constraint.min_exclusive is not None:
            annotations.append(("shacl_min_exclusive", constraint.min_exclusive))
        if constraint.max_exclusive is not None:
            annotations.append(("shacl_max_exclusive", constraint.max_exclusive))
        if constraint.min_length is not None:
            annotations.append(("shacl_min_length", str(constraint.min_length)))
        if constraint.max_length is not None:
            annotations.append(("shacl_max_length", str(constraint.max_length)))
        if constraint.less_than is not None:
            annotations.append(
                ("shacl_less_than", self._curie_raw(constraint.less_than))
            )
        if constraint.less_than_or_equals is not None:
            annotations.append(
                (
                    "shacl_less_than_or_equals",
                    self._curie_raw(constraint.less_than_or_equals),
                )
            )
        # Presentation/metadata facets.
        if constraint.severity is not None:
            annotations.append(("shacl_severity", self._curie_raw(constraint.severity)))
        if constraint.order is not None:
            annotations.append(("shacl_order", constraint.order))
        if constraint.group is not None:
            annotations.append(("shacl_group", self._curie_raw(constraint.group)))
        if constraint.message is not None:
            annotations.append(("shacl_message", constraint.message))
        if constraint.sparql is not None:
            annotations.append(("shacl_sparql", constraint.sparql))
        if constraint.inverse:
            annotations.append(("shacl_inverse_path", "true"))
        if annotations or constraint.logical is not None:
            lines.append(_Line(4, "annotations:"))
            for key, value in annotations:
                lines.append(_Line(5, f"{key}: {_yaml_scalar(value)}"))
            if constraint.logical is not None:
                self._write_logical(lines, [constraint.logical], indent=5)

    def _write_logical(self, lines: list[_Line], logical: list, indent: int) -> None:
        """Write logical combinators (``sh:or`` / ``sh:and``) as YAML.

        Emitted under a ``shacl_logical`` key (inside an ``annotations`` block)
        as a list of ``{kind, members}`` blocks. Members are flat facet-maps;
        CURIE-able facet values are written as CURIEs for readability.
        """
        if not logical:
            return
        lines.append(_Line(indent, "shacl_logical:"))
        for block in logical:
            lines.append(_Line(indent + 1, f"- kind: {block.kind}"))
            lines.append(_Line(indent + 2, "members:"))
            for member in block.members:
                first = True
                for key in sorted(member):
                    value = member[key]
                    rendered = self._curie_raw(value) if _is_iri(value) else value
                    prefix = "- " if first else "  "
                    lines.append(
                        _Line(indent + 3, f"{prefix}{key}: {_yaml_scalar(rendered)}")
                    )
                    first = False

    @staticmethod
    def _enum_name(constraint: Constraint) -> str:
        """Deterministic enum name derived from the slot name."""
        base = constraint.name.split(".")[-1]
        return base[:1].upper() + base[1:] + "Enum"

    def _write_enums(self, lines: list[_Line], aspect: Aspect) -> None:
        """Write an ``enums`` block for every enumerated constraint."""
        enums: dict[str, list[str]] = {}
        for shape in aspect.shapes:
            for constraint in shape.constraints:
                if constraint.allowed_values:
                    enums[self._enum_name(constraint)] = constraint.allowed_values
        if not enums:
            return
        lines.append(_Line(0, "enums:"))
        for name, values in sorted(enums.items()):
            lines.append(_Line(1, f"{name}:"))
            lines.append(_Line(2, "permissible_values:"))
            for value in values:
                lines.append(_Line(3, f"{_yaml_scalar(value)}:"))
        lines.append(_Line(0, ""))

    def write_index(self, aspects: list[Aspect]) -> str:
        """Return an index schema importing every aspect schema."""
        lines: list[_Line] = []
        lines.append(_Line(0, f"id: {self.base_uri}index"))
        lines.append(_Line(0, "name: index"))
        lines.append(
            _Line(
                0,
                "description: Aggregating schema that imports every namespace aspect.",
            )
        )
        lines.append(_Line(0, ""))
        lines.append(_Line(0, "prefixes:"))
        lines.append(_Line(1, "linkml: https://w3id.org/linkml/"))
        lines.append(_Line(0, ""))
        lines.append(_Line(0, "default_prefix: linkml"))
        lines.append(_Line(0, ""))
        lines.append(_Line(0, "imports:"))
        lines.append(_Line(1, f"- {LINKML_IMPORT}"))
        for aspect in sorted(aspects, key=lambda a: a.prefix):
            lines.append(_Line(1, f"- {aspect.prefix}"))
        return "\n".join(line.render() for line in lines).rstrip() + "\n"

    def _curie(self, iri: str) -> str:
        """Render an IRI as a CURIE when a known prefix matches, else as IRI."""
        from .namespaces import curie

        return _yaml_scalar(curie(iri, self._prefixes))

    def _curie_raw(self, iri: str) -> str:
        """Like :meth:`_curie` but without YAML quoting (caller quotes)."""
        from .namespaces import curie

        return curie(iri, self._prefixes)
