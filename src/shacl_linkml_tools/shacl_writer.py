"""Write the intermediate model out as a SHACL TTL graph.

This module is the back end of Program 2. It takes the aspects reconstructed by
:mod:`shacl_linkml_tools.linkml_reader`, builds one ``sh:NodeShape`` per class
and one ``sh:PropertyShape`` per attribute, binds all prefixes, and serialises
the result to Turtle.

The shape IRIs and constraint values are produced to mirror what Program 1
consumes, so a SHACL file converted to LinkML and back lands on a semantically
equivalent graph.
"""

from __future__ import annotations

from rdflib import RDF, BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import SH, XSD

from .model import Aspect, Constraint, Shape
from .namespaces import expand_curie

#: Map LinkML node-kind names back to SHACL node-kind IRIs.
NODE_KINDS = {
    "IRI": SH.IRI,
    "Literal": SH.Literal,
    "BlankNode": SH.BlankNode,
    "BlankNodeOrIRI": SH.BlankNodeOrIRI,
    "IRIOrLiteral": SH.IRIOrLiteral,
}


class ShaclWriter:
    """Build and serialise a SHACL graph from aspects."""

    def __init__(self, prefixes: dict[str, str]) -> None:
        self.prefixes = prefixes
        self.graph = Graph()
        for prefix, namespace in prefixes.items():
            self.graph.bind(prefix, URIRef(namespace), replace=True)
        self.graph.bind("sh", SH, replace=True)
        self.graph.bind("xsd", XSD, replace=True)

    def add_aspect(self, aspect: Aspect) -> None:
        """Add every shape of one aspect to the graph."""
        for shape in aspect.shapes:
            self._add_shape(shape)

    def add_aspects(self, aspects: list[Aspect]) -> None:
        """Add several aspects to the graph."""
        for aspect in aspects:
            self.add_aspect(aspect)

    def _add_shape(self, shape: Shape) -> None:
        target_iri = expand_curie(shape.target_class, self.prefixes)
        shape_iri = self._shape_iri(target_iri)
        shape_ref = URIRef(shape_iri)

        self.graph.add((shape_ref, RDF.type, SH.NodeShape))
        self.graph.add((shape_ref, SH.targetClass, URIRef(target_iri)))
        if shape.label:
            self.graph.add((shape_ref, SH.name, Literal(shape.label)))
        if shape.description:
            self.graph.add((shape_ref, SH.description, Literal(shape.description)))
        if shape.closed:
            self.graph.add((shape_ref, SH.closed, Literal(True)))
        if shape.severity:
            self.graph.add(
                (
                    shape_ref,
                    SH.severity,
                    URIRef(expand_curie(shape.severity, self.prefixes)),
                )
            )
        if shape.order is not None:
            self.graph.add((shape_ref, SH.order, self._typed_literal(shape.order)))
        if shape.group:
            self.graph.add(
                (shape_ref, SH.group, URIRef(expand_curie(shape.group, self.prefixes)))
            )
        if shape.message:
            self.graph.add((shape_ref, SH.message, Literal(shape.message)))
        for query in shape.sparql:
            self._add_sparql(shape_ref, query)
        for block in shape.logical:
            self._add_logical(shape_ref, block)

        for constraint in shape.constraints:
            prop_node = self._build_property(constraint)
            self.graph.add((shape_ref, SH.property, prop_node))

    def _build_property(self, constraint: Constraint) -> BNode:
        node = BNode()
        path_iri = expand_curie(constraint.path, self.prefixes)
        if constraint.inverse:
            # Reconstruct ``sh:path [ sh:inversePath <P> ]``.
            inv_node = BNode()
            self.graph.add((inv_node, SH.inversePath, URIRef(path_iri)))
            self.graph.add((node, SH.path, inv_node))
        else:
            self.graph.add((node, SH.path, URIRef(path_iri)))

        if constraint.datatype is not None:
            dt = expand_curie(constraint.datatype, self.prefixes)
            self.graph.add((node, SH.datatype, URIRef(dt)))
        if constraint.class_ is not None:
            cls = expand_curie(constraint.class_, self.prefixes)
            self.graph.add((node, SH["class"], URIRef(cls)))
        if constraint.min_count is not None:
            self.graph.add(
                (node, SH.minCount, Literal(constraint.min_count, datatype=XSD.integer))
            )
        if constraint.max_count is not None:
            self.graph.add(
                (node, SH.maxCount, Literal(constraint.max_count, datatype=XSD.integer))
            )
        if constraint.node_kind and constraint.node_kind in NODE_KINDS:
            self.graph.add((node, SH.nodeKind, NODE_KINDS[constraint.node_kind]))
        if constraint.label:
            self.graph.add((node, SH.name, Literal(constraint.label)))
        if constraint.description:
            self.graph.add((node, SH.description, Literal(constraint.description)))
        if constraint.pattern:
            self.graph.add((node, SH.pattern, Literal(constraint.pattern)))
        if constraint.min_inclusive is not None:
            self.graph.add(
                (node, SH.minInclusive, self._typed_literal(constraint.min_inclusive))
            )
        if constraint.max_inclusive is not None:
            self.graph.add(
                (node, SH.maxInclusive, self._typed_literal(constraint.max_inclusive))
            )
        if constraint.min_exclusive is not None:
            self.graph.add(
                (node, SH.minExclusive, self._typed_literal(constraint.min_exclusive))
            )
        if constraint.max_exclusive is not None:
            self.graph.add(
                (node, SH.maxExclusive, self._typed_literal(constraint.max_exclusive))
            )
        if constraint.min_length is not None:
            self.graph.add(
                (
                    node,
                    SH.minLength,
                    Literal(constraint.min_length, datatype=XSD.integer),
                )
            )
        if constraint.max_length is not None:
            self.graph.add(
                (
                    node,
                    SH.maxLength,
                    Literal(constraint.max_length, datatype=XSD.integer),
                )
            )
        if constraint.less_than:
            self.graph.add(
                (
                    node,
                    SH.lessThan,
                    URIRef(expand_curie(constraint.less_than, self.prefixes)),
                )
            )
        if constraint.less_than_or_equals:
            self.graph.add(
                (
                    node,
                    SH.lessThanOrEquals,
                    URIRef(expand_curie(constraint.less_than_or_equals, self.prefixes)),
                )
            )
        if constraint.severity:
            self.graph.add(
                (
                    node,
                    SH.severity,
                    URIRef(expand_curie(constraint.severity, self.prefixes)),
                )
            )
        if constraint.order is not None:
            self.graph.add((node, SH.order, self._typed_literal(constraint.order)))
        if constraint.group:
            self.graph.add(
                (node, SH.group, URIRef(expand_curie(constraint.group, self.prefixes)))
            )
        if constraint.message:
            self.graph.add((node, SH.message, Literal(constraint.message)))
        if constraint.sparql:
            self._add_sparql(node, constraint.sparql)
        if constraint.logical is not None:
            self._add_logical(node, constraint.logical)
        if constraint.allowed_values:
            self._add_in_list(node, constraint.allowed_values)
        return node

    def _add_logical(self, node, block) -> None:
        """Rebuild a ``sh:or`` / ``sh:and`` list from a stored combinator."""
        pred = SH["or"] if block.kind == "or" else SH["and"]
        member_nodes = []
        for facets in block.members:
            member = BNode()
            for key, value in facets.items():
                self._add_member_facet(member, key, value)
            member_nodes.append(member)
        list_node = BNode()
        Collection(self.graph, list_node, member_nodes)
        self.graph.add((node, pred, list_node))

    def _add_member_facet(self, member: BNode, key: str, value: str) -> None:
        """Add one facet of a logical-list member back to the graph."""
        iri_facets = {"class", "datatype", "nodeKind", "severity", "group"}
        numeric_facets = {
            "minCount",
            "maxCount",
            "minLength",
            "maxLength",
            "order",
            "minInclusive",
            "maxInclusive",
            "minExclusive",
            "maxExclusive",
        }
        if key == "inversePath":
            inv = BNode()
            target = URIRef(expand_curie(value, self.prefixes))
            self.graph.add((inv, SH.inversePath, target))
            self.graph.add((member, SH.path, inv))
        elif key == "path":
            self.graph.add((member, SH.path, self._uri(value)))
        elif key == "class":
            self.graph.add((member, SH["class"], self._uri(value)))
        elif key in iri_facets:
            self.graph.add((member, SH[key], self._uri(value)))
        elif key in numeric_facets:
            self.graph.add((member, SH[key], self._typed_literal(value)))
        else:
            # name, message, description and any other string facet.
            self.graph.add((member, SH[key], Literal(value)))

    def _uri(self, value: str) -> URIRef:
        """Expand a CURIE/IRI string to a URIRef."""
        return URIRef(expand_curie(value, self.prefixes))

    def _add_sparql(self, node, query: str) -> None:
        """Attach a ``sh:sparql`` constraint carrying only the select query."""
        constraint_node = BNode()
        self.graph.add((node, SH.sparql, constraint_node))
        self.graph.add((constraint_node, SH.select, Literal(query)))

    @staticmethod
    def _typed_literal(value: str) -> Literal:
        """Recreate a typed literal from a stored string.

        Numeric-looking values are restored as integer/decimal literals so the
        regenerated graph matches the typed literals SHACL uses for value and
        order facets; everything else stays a plain string literal.
        """
        try:
            return Literal(int(value), datatype=XSD.integer)
        except ValueError:
            pass
        try:
            return Literal(float(value), datatype=XSD.decimal)
        except ValueError:
            return Literal(value)

    def _add_in_list(self, node: BNode, values: list[str]) -> None:
        list_node = BNode()
        members = [Literal(value) for value in values]
        Collection(self.graph, list_node, members)
        self.graph.add((node, SH["in"], list_node))

    def _shape_iri(self, target_iri: str) -> str:
        """Derive a deterministic shape IRI from a target-class IRI."""
        return f"{target_iri}Shape"

    def serialize(self, fmt: str = "turtle") -> str:
        """Return the serialised graph as a string."""
        return self.graph.serialize(format=fmt)


def write_shacl(
    aspects: list[Aspect],
    prefixes: dict[str, str],
    fmt: str = "turtle",
) -> str:
    """Convenience wrapper: build a writer, add aspects, serialise."""
    writer = ShaclWriter(prefixes)
    writer.add_aspects(aspects)
    return writer.serialize(fmt=fmt)
