"""Read LinkML YAML schemas into the intermediate model.

This module is the front end of Program 2. It parses one or more LinkML schema
files, collects their prefix declarations, and reconstructs the same
:class:`Aspect` / :class:`Shape` / :class:`Constraint` structures that Program 1
produces. Because both tools share that model, a schema written by Program 1
reads back into an equivalent structure here, which is what makes the
round-trip faithful.

The reader understands the LinkML subset emitted by
:mod:`shacl_linkml_tools.linkml_writer`: ``classes`` with inline ``attributes``,
``range``, ``required``, ``multivalued``, ``pattern``, ``permissible_values``,
``class_uri`` and ``slot_uri``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

from .linkml_writer import XSD_TO_LINKML
from .model import Aspect, Constraint, LogicalConstraint, Shape
from .namespaces import PrefixConflictError, expand_curie, merge_prefixes

#: Reverse of the writer's datatype table: LinkML type -> XSD IRI.
LINKML_TO_XSD = {v: k for k, v in XSD_TO_LINKML.items()}


@dataclass
class LinkmlReader:
    """Parse LinkML schemas and merge them into a single set of aspects.

    Attributes:
        prefixes: combined prefix map across all loaded schemas.
        aspects: prefix -> :class:`Aspect`.
    """

    prefixes: dict[str, str] = field(default_factory=dict)
    aspects: dict[str, Aspect] = field(default_factory=dict)
    _enum_values: dict[str, list[str]] = field(default_factory=dict)

    def read_files(self, paths: list[str]) -> dict[str, Aspect]:
        """Load and merge several LinkML YAML files."""
        for path in paths:
            with open(path, encoding="utf-8") as handle:
                document = yaml.safe_load(handle)
            if document is None:
                continue
            self._read_document(document, source=path)
        return self.aspects

    def read_text(self, text: str, source: str = "<string>") -> dict[str, Aspect]:
        """Parse a single LinkML schema given as a string."""
        document = yaml.safe_load(text)
        if document is not None:
            self._read_document(document, source=source)
        return self.aspects

    def _read_document(self, document: dict[str, Any], source: str) -> None:
        # Index files only carry imports and no classes; nothing to extract.
        local_prefixes = {
            str(p): str(ns) for p, ns in (document.get("prefixes") or {}).items()
        }
        try:
            self.prefixes = merge_prefixes(self.prefixes, local_prefixes)
        except PrefixConflictError as exc:
            raise PrefixConflictError(f"In '{source}': {exc}") from exc

        default_prefix = document.get("default_prefix")
        classes = document.get("classes") or {}
        enums = document.get("enums") or {}
        # Map enum name -> list of permissible value strings, used to turn an
        # enum-ranged slot back into a ``sh:in`` constraint.
        self._enum_values = {
            str(name): list((body or {}).get("permissible_values", {}).keys())
            for name, body in enums.items()
        }
        if not classes:
            return

        namespace = local_prefixes.get(default_prefix, "")
        aspect = self.aspects.get(default_prefix)
        if aspect is None:
            aspect = Aspect(
                prefix=default_prefix or "ns",
                namespace=namespace,
            )
            self.aspects[default_prefix] = aspect

        for class_name, class_body in classes.items():
            aspect.shapes.append(self._read_class(str(class_name), class_body or {}))

    def _read_class(self, name: str, body: dict[str, Any]) -> Shape:
        class_uri = body.get("class_uri", name)
        target = expand_curie(class_uri, self.prefixes)
        annotations = body.get("annotations") or {}
        sparql = [
            str(v)
            for k, v in annotations.items()
            if k == "shacl_sparql" or k.startswith("shacl_sparql_")
        ]
        shape = Shape(
            name=name,
            shape_iri=target + "Shape",
            target_class=target,
            label=body.get("title"),
            description=body.get("description"),
            severity=self._expand_opt(annotations.get("shacl_severity")),
            order=self._opt(annotations.get("shacl_order")),
            group=self._expand_opt(annotations.get("shacl_group")),
            message=self._opt(annotations.get("shacl_message")),
            sparql=sparql,
            logical=self._read_logical(annotations.get("shacl_logical")),
        )
        attributes = body.get("attributes") or {}
        for attr_name, attr_body in attributes.items():
            shape.constraints.append(
                self._read_attribute(str(attr_name), attr_body or {})
            )
        shape.constraints.sort(key=lambda c: c.name)
        return shape

    def _opt(self, value: Any) -> str | None:
        return str(value) if value is not None else None

    def _expand_opt(self, value: Any) -> str | None:
        return expand_curie(str(value), self.prefixes) if value is not None else None

    def _read_logical(self, value: Any) -> list[LogicalConstraint]:
        """Parse a ``shacl_logical`` annotation value into combinators.

        Member facet values that are CURIEs are expanded back to full IRIs.
        """
        if not value:
            return []
        result: list[LogicalConstraint] = []
        for block in value:
            members = []
            for member in block.get("members", []):
                facets = {}
                for k, v in member.items():
                    sval = str(v)
                    facets[k] = (
                        expand_curie(sval, self.prefixes) if ":" in sval else sval
                    )
                members.append(facets)
            result.append(
                LogicalConstraint(kind=str(block.get("kind", "or")), members=members)
            )
        return result

    def _read_attribute(self, name: str, body: dict[str, Any]) -> Constraint:
        rng = body.get("range")
        datatype = None
        class_ = None
        allowed_values: list[str] = []

        annotations = body.get("annotations") or {}
        shacl_class = annotations.get("shacl_class")
        enum_values = getattr(self, "_enum_values", {})

        if shacl_class is not None:
            # Object-valued slot: the annotation preserves the full class IRI.
            class_ = expand_curie(str(shacl_class), self.prefixes)
        elif rng is not None and rng in enum_values:
            # Enum-ranged slot: reconstruct the ``sh:in`` value list.
            allowed_values = [str(v) for v in enum_values[rng]]
            datatype = LINKML_TO_XSD["string"]
        elif rng is not None:
            if rng in LINKML_TO_XSD:
                datatype = LINKML_TO_XSD[rng]
            else:
                datatype = LINKML_TO_XSD["string"]

        required = bool(body.get("required", False))
        multivalued = bool(body.get("multivalued", False))
        slot_uri = body.get("slot_uri", name)
        node_kind = annotations.get("shacl_node_kind")

        def ann(key: str) -> str | None:
            v = annotations.get(key)
            return str(v) if v is not None else None

        def ann_int(key: str) -> int | None:
            v = annotations.get(key)
            return int(v) if v is not None else None

        def ann_curie(key: str) -> str | None:
            v = annotations.get(key)
            return expand_curie(str(v), self.prefixes) if v is not None else None

        inverse = bool(annotations.get("shacl_inverse_path"))
        logical = self._read_logical(annotations.get("shacl_logical"))

        return Constraint(
            name=name,
            path=expand_curie(slot_uri, self.prefixes),
            datatype=datatype,
            class_=class_,
            min_count=1 if required else None,
            max_count=None if multivalued else 1,
            node_kind=str(node_kind) if node_kind is not None else None,
            label=body.get("title"),
            description=body.get("description"),
            allowed_values=allowed_values,
            pattern=body.get("pattern"),
            min_inclusive=self._opt(body.get("minimum_value")),
            max_inclusive=self._opt(body.get("maximum_value")),
            min_exclusive=ann("shacl_min_exclusive"),
            max_exclusive=ann("shacl_max_exclusive"),
            min_length=ann_int("shacl_min_length"),
            max_length=ann_int("shacl_max_length"),
            less_than=ann_curie("shacl_less_than"),
            less_than_or_equals=ann_curie("shacl_less_than_or_equals"),
            severity=ann_curie("shacl_severity"),
            order=ann("shacl_order"),
            group=ann_curie("shacl_group"),
            message=ann("shacl_message"),
            sparql=ann("shacl_sparql"),
            inverse=inverse,
            logical=logical[0] if logical else None,
        )


def read_linkml(paths: list[str]) -> LinkmlReader:
    """Convenience wrapper: build a reader and load ``paths``."""
    reader = LinkmlReader()
    reader.read_files(paths)
    return reader
