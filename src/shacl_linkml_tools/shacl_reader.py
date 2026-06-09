"""Read a SHACL TTL graph into the intermediate model.

This module is the front end of Program 1. It loads an RDF graph (from a file
path or a URL), walks every ``sh:NodeShape`` that declares a ``sh:targetClass``,
and turns each property shape into a :class:`~shacl_linkml_tools.model.Constraint`.

Design choices that keep the output human-readable and round-trippable:

* Only the SHACL subset listed in :data:`SUPPORTED_PROPERTIES` is consumed.
  Anything else encountered on a property shape is collected and surfaced to the
  caller via :attr:`ShaclReader.unsupported` instead of being silently lost.
* Shapes are grouped into *aspects* by the namespace of their target class, so
  each prefix namespace becomes its own LinkML file downstream.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rdflib import RDF, Graph, URIRef
from rdflib.namespace import SH

from .model import Aspect, Constraint, LogicalConstraint, Shape
from .namespaces import local_name, namespace_of

#: SHACL property-shape predicates the reader understands.
SUPPORTED_PROPERTIES = {
    SH.path,
    SH.datatype,
    SH["class"],
    SH.minCount,
    SH.maxCount,
    SH.nodeKind,
    SH.name,
    SH.description,
    SH["in"],
    SH.pattern,
    SH.minInclusive,
    SH.maxInclusive,
    SH.minExclusive,
    SH.maxExclusive,
    SH.minLength,
    SH.maxLength,
    SH.lessThan,
    SH.lessThanOrEquals,
    SH.severity,
    SH.order,
    SH.group,
    SH.message,
    SH.sparql,
    SH["and"],
    SH["or"],
}


def _node_kind_name(value: URIRef) -> str:
    """Return the short, LinkML-friendly name of a ``sh:nodeKind`` value."""
    return local_name(str(value))


@dataclass
class ShaclReader:
    """Parse a SHACL graph into aspects grouped by namespace.

    Attributes:
        prefixes: prefix -> namespace IRI map taken from the graph.
        aspects: namespace IRI -> :class:`Aspect`, populated after :meth:`read`.
        unsupported: human-readable notes about constructs that were skipped.
    """

    prefixes: dict[str, str] = field(default_factory=dict)
    aspects: dict[str, Aspect] = field(default_factory=dict)
    unsupported: list[str] = field(default_factory=list)

    def read(self, source: str, fmt: str = "turtle") -> dict[str, Aspect]:
        """Load ``source`` (path or URL) and return aspects keyed by namespace."""
        graph = Graph()
        graph.parse(source, format=fmt)
        self.prefixes = {prefix: str(ns) for prefix, ns in graph.namespaces() if prefix}
        self._read_graph(graph)
        return self.aspects

    def read_graph(self, graph: Graph) -> dict[str, Aspect]:
        """Variant of :meth:`read` for an already-parsed :class:`rdflib.Graph`."""
        self.prefixes = {prefix: str(ns) for prefix, ns in graph.namespaces() if prefix}
        self._read_graph(graph)
        return self.aspects

    def _read_graph(self, graph: Graph) -> None:
        for shape_node in graph.subjects(RDF.type, SH.NodeShape):
            target = graph.value(shape_node, SH.targetClass)
            if target is None:
                # A node shape without a target class has no class to map to.
                self.unsupported.append(
                    f"Node shape <{shape_node}> has no sh:targetClass and was skipped."
                )
                continue
            shape = self._read_shape(graph, shape_node, target)
            self._assign_to_aspect(shape)

    def _read_shape(self, graph: Graph, shape_node, target: URIRef) -> Shape:
        shape = Shape(
            name=local_name(str(target)),
            shape_iri=str(shape_node),
            target_class=str(target),
            label=self._opt_str(graph.value(shape_node, SH.name)),
            description=self._opt_str(graph.value(shape_node, SH.description)),
            closed=self._opt_bool(graph.value(shape_node, SH.closed)),
            severity=self._opt_str(graph.value(shape_node, SH.severity)),
            order=self._opt_str(graph.value(shape_node, SH.order)),
            group=self._opt_str(graph.value(shape_node, SH.group)),
            message=self._opt_str(graph.value(shape_node, SH.message)),
            sparql=self._read_sparql_select(graph, shape_node),
            logical=self._read_logical(graph, shape_node),
        )
        constraints: dict[str, Constraint] = {}
        for prop_node in graph.objects(shape_node, SH.property):
            constraint = self._read_property(graph, prop_node)
            if constraint is None:
                continue
            existing = constraints.get(constraint.name)
            if existing is None:
                constraints[constraint.name] = constraint
            else:
                # Two property shapes on the same path within one node shape:
                # merge them so the class keeps a single slot for that path.
                _merge_constraints(existing, constraint)
        shape.constraints = sorted(constraints.values(), key=lambda c: c.name)
        return shape

    def _read_property(self, graph: Graph, prop_node) -> Constraint | None:
        path = graph.value(prop_node, SH.path)
        if path is None:
            self.unsupported.append(
                f"Property shape <{prop_node}> has no sh:path and was skipped."
            )
            return None

        # A plain IRI path maps directly to a slot. An inverse path
        # (``sh:path [ sh:inversePath <P> ]``) is also supported: it is recorded
        # with the inverted predicate as the path and an ``inverse`` flag.
        # Other complex paths (sequence/alternative) remain unsupported.
        inverse = False
        if not isinstance(path, URIRef):
            inv = graph.value(path, SH.inversePath)
            if isinstance(inv, URIRef):
                path = inv
                inverse = True
            else:
                self.unsupported.append(
                    f"Property shape <{prop_node}> uses a complex SHACL path "
                    f"(sequence/alternative); it was not translated."
                )
                return None

        # Report any predicate we are not going to act on.
        for predicate in set(graph.predicates(prop_node)):
            if predicate != RDF.type and predicate not in SUPPORTED_PROPERTIES:
                self.unsupported.append(
                    f"Property shape on <{path}> uses unsupported "
                    f"constraint <{predicate}>; it was not translated."
                )

        datatype = graph.value(prop_node, SH.datatype)
        class_ = graph.value(prop_node, SH["class"])
        node_kind = graph.value(prop_node, SH.nodeKind)
        allowed = self._read_list(graph, graph.value(prop_node, SH["in"]))
        less_than = graph.value(prop_node, SH.lessThan)
        less_than_eq = graph.value(prop_node, SH.lessThanOrEquals)
        sparql_list = self._read_sparql_select(graph, prop_node)
        sparql = sparql_list[0] if sparql_list else None
        logical = self._read_logical(graph, prop_node)

        # Inverse paths get a distinct slot name so they never collide with a
        # forward property of the same predicate within the same class.
        base_name = local_name(str(path))
        name = f"inverse_{base_name}" if inverse else base_name

        return Constraint(
            name=name,
            path=str(path),
            datatype=str(datatype) if datatype is not None else None,
            class_=str(class_) if class_ is not None else None,
            min_count=self._opt_int(graph.value(prop_node, SH.minCount)),
            max_count=self._opt_int(graph.value(prop_node, SH.maxCount)),
            node_kind=_node_kind_name(node_kind) if node_kind is not None else None,
            label=self._opt_str(graph.value(prop_node, SH.name)),
            description=self._opt_str(graph.value(prop_node, SH.description)),
            allowed_values=allowed,
            pattern=self._opt_str(graph.value(prop_node, SH.pattern)),
            min_inclusive=self._opt_str(graph.value(prop_node, SH.minInclusive)),
            max_inclusive=self._opt_str(graph.value(prop_node, SH.maxInclusive)),
            min_exclusive=self._opt_str(graph.value(prop_node, SH.minExclusive)),
            max_exclusive=self._opt_str(graph.value(prop_node, SH.maxExclusive)),
            min_length=self._opt_int(graph.value(prop_node, SH.minLength)),
            max_length=self._opt_int(graph.value(prop_node, SH.maxLength)),
            less_than=str(less_than) if less_than is not None else None,
            less_than_or_equals=str(less_than_eq) if less_than_eq is not None else None,
            severity=self._opt_str(graph.value(prop_node, SH.severity)),
            order=self._opt_str(graph.value(prop_node, SH.order)),
            group=self._opt_str(graph.value(prop_node, SH.group)),
            message=self._opt_str(graph.value(prop_node, SH.message)),
            sparql=sparql,
            inverse=inverse,
            logical=logical[0] if logical else None,
        )

    def _assign_to_aspect(self, shape: Shape) -> None:
        namespace = namespace_of(shape.target_class)
        aspect = self.aspects.get(namespace)
        if aspect is None:
            prefix = self._prefix_for(namespace)
            aspect = Aspect(prefix=prefix, namespace=namespace)
            self.aspects[namespace] = aspect

        # CGMES spreads constraints for one class across several node shapes.
        # Merge them into a single class so the generated LinkML has exactly one
        # class per target class (and therefore no duplicate keys).
        existing = next(
            (s for s in aspect.shapes if s.target_class == shape.target_class),
            None,
        )
        if existing is None:
            aspect.shapes.append(shape)
            return
        _merge_shapes(existing, shape)

    def _prefix_for(self, namespace: str) -> str:
        for prefix, ns in self.prefixes.items():
            if ns == namespace:
                return prefix
        # Fall back to a synthetic but stable prefix when none is declared.
        return "ns" + str(len(self.aspects) + 1)

    # -- small typed accessors -------------------------------------------------

    @staticmethod
    def _opt_str(value) -> str | None:
        return str(value) if value is not None else None

    @staticmethod
    def _opt_int(value) -> int | None:
        return int(value) if value is not None else None

    @staticmethod
    def _opt_bool(value) -> bool | None:
        if value is None:
            return None
        return bool(value.toPython()) if hasattr(value, "toPython") else None

    @staticmethod
    def _read_list(graph: Graph, list_node) -> list[str]:
        """Read an RDF collection (used by ``sh:in``) into a list of strings."""
        if list_node is None:
            return []
        from rdflib.collection import Collection

        return [str(item) for item in Collection(graph, list_node)]

    @staticmethod
    def _read_sparql_select(graph: Graph, node) -> list[str]:
        """Return the ``sh:select`` query text(s) of any ``sh:sparql`` on node.

        The SPARQL constraint body is kept opaque: only the query string is
        preserved, which is enough to reconstruct the constraint on write-out.
        """
        from rdflib.namespace import SH

        queries: list[str] = []
        for sparql_node in graph.objects(node, SH.sparql):
            select = graph.value(sparql_node, SH.select)
            if select is not None:
                queries.append(str(select))
        return queries

    def _read_logical(self, graph: Graph, node) -> list[LogicalConstraint]:
        """Read ``sh:or`` / ``sh:and`` lists attached to ``node``.

        Each member shape is flattened to a small facet-map. Member paths,
        including inverse paths, are resolved to their IRIs so the structure can
        be rebuilt verbatim on write-out.
        """
        from rdflib.collection import Collection

        result: list[LogicalConstraint] = []
        for kind, pred in (("or", SH["or"]), ("and", SH["and"])):
            for list_node in graph.objects(node, pred):
                members: list[dict[str, str]] = []
                for member in Collection(graph, list_node):
                    members.append(self._flatten_member(graph, member))
                if members:
                    result.append(LogicalConstraint(kind=kind, members=members))
        return result

    def _flatten_member(self, graph: Graph, member) -> dict[str, str]:
        """Flatten one logical-list member shape to a facet-map of strings."""
        facets: dict[str, str] = {}
        for pred, obj in graph.predicate_objects(member):
            key = local_name(str(pred))
            if pred == RDF.type:
                continue
            if pred == SH.path:
                if isinstance(obj, URIRef):
                    facets["path"] = str(obj)
                else:
                    inv = graph.value(obj, SH.inversePath)
                    if isinstance(inv, URIRef):
                        facets["inversePath"] = str(inv)
            else:
                facets[key] = str(obj)
        return facets


def _merge_constraints(target: Constraint, other: Constraint) -> None:
    """Fill gaps in ``target`` from ``other`` (first definition wins).

    Used when two property shapes describe the same path. Only fields that are
    unset on ``target`` are taken from ``other``, keeping the result simple and
    deterministic; the tighter of two cardinalities is kept.
    """
    for attr in (
        "datatype",
        "class_",
        "node_kind",
        "label",
        "description",
        "pattern",
        "min_inclusive",
        "max_inclusive",
        "min_exclusive",
        "max_exclusive",
        "min_length",
        "max_length",
        "less_than",
        "less_than_or_equals",
        "severity",
        "order",
        "group",
        "message",
        "sparql",
    ):
        if getattr(target, attr) is None and getattr(other, attr) is not None:
            setattr(target, attr, getattr(other, attr))
    if not target.allowed_values and other.allowed_values:
        target.allowed_values = other.allowed_values
    if target.logical is None and other.logical is not None:
        target.logical = other.logical
    # Keep the most restrictive cardinality.
    if other.min_count is not None:
        target.min_count = max(target.min_count or 0, other.min_count)
    if other.max_count is not None:
        target.max_count = (
            other.max_count
            if target.max_count is None
            else min(target.max_count, other.max_count)
        )


def _merge_shapes(target: Shape, other: Shape) -> None:
    """Merge ``other`` into ``target`` (same target class).

    Constraints with a new path are appended; constraints sharing a path are
    merged field-by-field. Class-level label/description are filled if missing.
    """
    if target.label is None:
        target.label = other.label
    if target.description is None:
        target.description = other.description
    for attr in ("severity", "order", "group", "message"):
        if getattr(target, attr) is None and getattr(other, attr) is not None:
            setattr(target, attr, getattr(other, attr))
    for query in other.sparql:
        if query not in target.sparql:
            target.sparql.append(query)
    target.logical.extend(other.logical)

    by_name = {c.name: c for c in target.constraints}
    for constraint in other.constraints:
        existing = by_name.get(constraint.name)
        if existing is None:
            target.constraints.append(constraint)
            by_name[constraint.name] = constraint
        else:
            _merge_constraints(existing, constraint)
    target.constraints.sort(key=lambda c: c.name)


def read_shacl(source: str, fmt: str = "turtle") -> ShaclReader:
    """Convenience wrapper: build a reader and run it on ``source``."""
    reader = ShaclReader()
    reader.read(source, fmt=fmt)
    return reader
