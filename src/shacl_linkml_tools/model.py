"""Intermediate representation shared by both converters.

The two CLI tools (``shacl2linkml`` and ``linkml2shacl``) both operate on a
small, explicit data model that sits *between* SHACL and LinkML. Keeping this
representation in one place is what makes the two tools inverse to each other:
the SHACL reader and the SHACL writer agree on exactly the same set of
constraints, and the LinkML reader and writer agree on exactly the same set of
class/slot features.

The model is intentionally minimal. It only carries the SHACL features that
have a clean, human-readable LinkML counterpart. Anything outside that subset
is reported to the user rather than being silently dropped (see
``shacl_reader``).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class LogicalConstraint:
    """A SHACL logical combinator (``sh:or`` / ``sh:and``).

    These have no native LinkML counterpart, so they are kept as an opaque but
    faithfully reconstructable structure: the combinator ``kind`` plus an
    ordered list of members. Each member is a flat mapping of SHACL facet name
    (local, e.g. ``class``, ``minCount``, ``inversePath``) to a string value,
    which is enough to rebuild the original blank-node list on write-out.
    """

    #: Either ``"or"`` or ``"and"``.
    kind: str
    #: Ordered list of member facet-maps.
    members: list[dict[str, str]] = field(default_factory=list)


@dataclass
class Constraint:
    """A single property constraint.

    This corresponds to one SHACL ``sh:PropertyShape`` and, on the LinkML side,
    to one slot usage inside a class. Only the fields relevant to a
    human-readable schema are modelled.
    """

    #: Local name of the slot, derived from the property path (e.g. ``name``).
    name: str
    #: The full predicate IRI the constraint applies to (the ``sh:path``).
    path: str
    #: ``xsd``/datatype IRI for literal-valued properties (``sh:datatype``).
    datatype: str | None = None
    #: Target class IRI for object-valued properties (``sh:class``).
    class_: str | None = None
    #: Minimum cardinality (``sh:minCount``).
    min_count: int | None = None
    #: Maximum cardinality (``sh:maxCount``).
    max_count: int | None = None
    #: ``sh:nodeKind`` as a short string such as ``IRI`` or ``Literal``.
    node_kind: str | None = None
    #: Human-readable label (``sh:name``).
    label: str | None = None
    #: Human-readable description (``sh:description``).
    description: str | None = None
    #: Enumerated allowed values (``sh:in``).
    allowed_values: list[str] = field(default_factory=list)
    #: Regular-expression pattern (``sh:pattern``).
    pattern: str | None = None
    #: Inclusive value bounds (``sh:minInclusive`` / ``sh:maxInclusive``).
    min_inclusive: str | None = None
    max_inclusive: str | None = None
    #: Exclusive value bounds (``sh:minExclusive`` / ``sh:maxExclusive``).
    min_exclusive: str | None = None
    max_exclusive: str | None = None
    #: String-length bounds (``sh:minLength`` / ``sh:maxLength``).
    min_length: int | None = None
    max_length: int | None = None
    #: Pairwise comparisons against another path (``sh:lessThan`` /
    #: ``sh:lessThanOrEquals``); stored as the compared predicate IRI.
    less_than: str | None = None
    less_than_or_equals: str | None = None
    #: Presentation/metadata SHACL features kept verbatim for round-tripping.
    severity: str | None = None
    order: str | None = None
    group: str | None = None
    message: str | None = None
    #: A SPARQL-based constraint, kept opaque (the ``sh:select`` query text).
    sparql: str | None = None
    #: True when the property path is an inverse path (``sh:inversePath``).
    #: ``path`` then holds the IRI of the inverted predicate.
    inverse: bool = False
    #: Logical combinator attached to this property shape, if any.
    logical: LogicalConstraint | None = None

    @property
    def required(self) -> bool:
        """Whether the property must occur at least once."""
        return bool(self.min_count and self.min_count >= 1)

    @property
    def multivalued(self) -> bool:
        """Whether the property may occur more than once.

        A property is multivalued unless an explicit ``sh:maxCount`` of 1 (or
        less) pins it to a single value.
        """
        return self.max_count is None or self.max_count > 1


@dataclass
class Shape:
    """A node shape: one class plus its property constraints.

    Corresponds to a SHACL ``sh:NodeShape`` with a ``sh:targetClass`` and, on
    the LinkML side, to one ``ClassDefinition``.
    """

    #: Local name of the class (e.g. ``Substation``).
    name: str
    #: IRI of the shape node itself.
    shape_iri: str
    #: IRI of the targeted class (``sh:targetClass``).
    target_class: str
    #: Property constraints attached to this shape.
    constraints: list[Constraint] = field(default_factory=list)
    #: Human-readable label (``sh:name``) for the class.
    label: str | None = None
    #: Human-readable description (``sh:description``) for the class.
    description: str | None = None
    #: Whether the shape is abstract (``sh:abstract``-style hint, if present).
    closed: bool | None = None
    #: Node-level presentation/metadata SHACL features, kept for round-tripping.
    severity: str | None = None
    order: str | None = None
    group: str | None = None
    message: str | None = None
    #: Node-level SPARQL constraints, kept opaque as the ``sh:select`` texts.
    sparql: list[str] = field(default_factory=list)
    #: Node-level logical combinators (``sh:or`` / ``sh:and``).
    logical: list[LogicalConstraint] = field(default_factory=list)


@dataclass
class Aspect:
    """All shapes that belong to a single namespace ("aspect").

    Program 1 splits a SHACL file into one ``Aspect`` per prefix namespace and
    writes each aspect to its own LinkML file. The ``prefix`` and
    ``namespace`` together identify the aspect; ``name`` is the file/schema
    stem derived from the prefix.
    """

    #: Short prefix (e.g. ``cim``).
    prefix: str
    #: Namespace IRI the prefix expands to.
    namespace: str
    #: Shapes whose target class lives in this namespace.
    shapes: list[Shape] = field(default_factory=list)
