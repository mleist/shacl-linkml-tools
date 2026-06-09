"""Command-line entry point for Program 2 (``linkml2shacl``).

Reads a list of LinkML schema files plus a separate namespace file, merges
their prefixes (failing on conflicts), and writes a single combined SHACL TTL
file.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click
import yaml

from .linkml_reader import LinkmlReader
from .namespaces import PrefixConflictError, merge_prefixes
from .shacl_writer import ShaclWriter


def _load_namespace_file(path: Path) -> dict[str, str]:
    """Load a YAML file of ``prefix: namespace`` pairs."""
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise click.ClickException(
            f"Namespace file '{path}' must be a mapping of prefix to namespace."
        )
    return {str(prefix): str(ns) for prefix, ns in data.items()}


@click.command(name="linkml2shacl")
@click.argument(
    "linkml_files",
    nargs=-1,
    required=True,
    metavar="LINKML_YAML...",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
)
@click.option(
    "-n",
    "--namespaces",
    "namespace_file",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="YAML file of additional 'prefix: namespace' pairs to merge in.",
)
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("shapes.ttl"),
    show_default=True,
    help="Path of the combined SHACL TTL file to write.",
)
def main(
    linkml_files: tuple[Path, ...],
    namespace_file: Path,
    output: Path,
) -> None:
    """Combine LinkML schemas into one SHACL TTL file."""
    reader = LinkmlReader()
    try:
        reader.read_files([str(p) for p in linkml_files])
    except PrefixConflictError as exc:
        raise click.ClickException(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(f"Failed to read LinkML files: {exc}") from exc

    extra_prefixes = _load_namespace_file(namespace_file)
    try:
        # The namespace file augments the prefixes declared in the schemas;
        # a clashing definition is an error, per the agreed policy.
        prefixes = merge_prefixes(reader.prefixes, extra_prefixes)
    except PrefixConflictError as exc:
        raise click.ClickException(str(exc)) from exc

    aspects = list(reader.aspects.values())
    if not aspects:
        raise click.ClickException("No classes were found in the LinkML inputs.")

    writer = ShaclWriter(prefixes)
    writer.add_aspects(aspects)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(writer.serialize(), encoding="utf-8")
    click.echo(f"wrote {output}")


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
