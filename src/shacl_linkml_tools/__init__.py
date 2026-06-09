"""shacl-linkml-tools: convert between SHACL constraints and LinkML schemas.

The package provides two command-line tools that are inverse to each other:

* ``shacl2linkml`` reads a SHACL TTL file and writes one human-readable LinkML
  schema per namespace, plus an index schema that imports them all.
* ``linkml2shacl`` reads a list of LinkML schemas and a namespace file and
  writes a single combined SHACL TTL file.

Both share the intermediate model in :mod:`shacl_linkml_tools.model`, which is
what keeps the round-trip faithful.
"""

from __future__ import annotations

__version__ = "0.0.5"

from .model import Aspect, Constraint, Shape

__all__ = ["Aspect", "Constraint", "Shape", "__version__"]
