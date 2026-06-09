"""Helpers for working with prefixes, namespaces and IRIs.

Both tools need to split an IRI into a ``(namespace, local name)`` pair and to
match an IRI back to a registered prefix. Centralising this avoids subtle
disagreements between the reader and the writer that would break round-tripping.
"""

from __future__ import annotations

from collections.abc import Iterable


def split_iri(iri: str) -> tuple[str, str]:
    """Split an IRI into ``(namespace, local_name)``.

    The split happens at the last ``#`` or ``/``. The separator stays with the
    namespace part so that ``namespace + local_name == iri`` always holds.

    >>> split_iri("http://example.org/cim#Substation")
    ('http://example.org/cim#', 'Substation')
    >>> split_iri("http://example.org/cim/Substation")
    ('http://example.org/cim/', 'Substation')
    """
    hash_pos = iri.rfind("#")
    slash_pos = iri.rfind("/")
    sep = max(hash_pos, slash_pos)
    if sep == -1:
        return "", iri
    return iri[: sep + 1], iri[sep + 1 :]


def local_name(iri: str) -> str:
    """Return just the local (fragment) part of an IRI."""
    return split_iri(iri)[1]


def namespace_of(iri: str) -> str:
    """Return just the namespace part of an IRI."""
    return split_iri(iri)[0]


def find_prefix(namespace: str, prefixes: dict[str, str]) -> str | None:
    """Return the prefix mapped to ``namespace``, or ``None`` if unmapped.

    ``prefixes`` maps prefix -> namespace IRI.
    """
    for prefix, ns in prefixes.items():
        if ns == namespace:
            return prefix
    return None


class PrefixConflictError(ValueError):
    """Raised when the same prefix maps to two different namespace IRIs."""


def merge_prefixes(
    base: dict[str, str],
    extra: dict[str, str],
) -> dict[str, str]:
    """Merge two prefix maps, raising on conflicting definitions.

    A conflict is the *same* prefix pointing at *different* namespace IRIs.
    Identical re-definitions are accepted silently. This is the policy used by
    Program 2 when combining the prefixes declared inside the LinkML files with
    those given in the separate namespace file.
    """
    merged = dict(base)
    for prefix, ns in extra.items():
        if prefix in merged and merged[prefix] != ns:
            raise PrefixConflictError(
                f"Prefix '{prefix}' is defined with conflicting namespaces: "
                f"'{merged[prefix]}' and '{ns}'."
            )
        merged[prefix] = ns
    return merged


def curie(iri: str, prefixes: dict[str, str]) -> str:
    """Return a CURIE (``prefix:local``) for ``iri`` if a prefix matches.

    Falls back to the full IRI when no registered prefix covers the namespace.
    """
    ns, local = split_iri(iri)
    prefix = find_prefix(ns, prefixes)
    if prefix is None:
        return iri
    return f"{prefix}:{local}"


def expand_curie(value: str, prefixes: dict[str, str]) -> str:
    """Expand a CURIE back to a full IRI; pass through plain IRIs unchanged."""
    if "://" in value:
        return value
    if ":" not in value:
        return value
    prefix, _, local = value.partition(":")
    if prefix in prefixes:
        return f"{prefixes[prefix]}{local}"
    return value


def unique_namespaces(iris: Iterable[str]) -> set[str]:
    """Collect the distinct namespaces appearing in a set of IRIs."""
    return {namespace_of(iri) for iri in iris if namespace_of(iri)}
