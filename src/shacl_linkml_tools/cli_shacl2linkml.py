"""Command-line entry point for Program 1 (``shacl2linkml``).

Reads a SHACL TTL file (from a path or a URL) and writes one LinkML schema per
namespace into an output directory, together with an ``index`` schema that
imports every per-namespace file.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from .linkml_writer import LinkmlWriter
from .shacl_reader import ShaclReader


@click.command(name="shacl2linkml")
@click.argument("source", metavar="SHACL_FILE_OR_URL")
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("linkml_out"),
    show_default=True,
    help="Directory to write the generated LinkML schema files into.",
)
@click.option(
    "--base-uri",
    default="https://example.org/schema/",
    show_default=True,
    help="Base URI used to build the 'id' of each generated schema.",
)
@click.option(
    "--format",
    "input_format",
    default="turtle",
    show_default=True,
    help="RDF serialisation of the input (passed to rdflib).",
)
@click.option(
    "--strict/--no-strict",
    default=False,
    show_default=True,
    help="Fail if any SHACL construct cannot be translated.",
)
def main(
    source: str,
    output_dir: Path,
    base_uri: str,
    input_format: str,
    strict: bool,
) -> None:
    """Convert a SHACL file into per-namespace LinkML schemas."""
    reader = ShaclReader()
    try:
        aspects = reader.read(source, fmt=input_format)
    except Exception as exc:  # noqa: BLE001 - surface any rdflib error cleanly
        raise click.ClickException(f"Failed to read SHACL source: {exc}") from exc

    if not aspects:
        raise click.ClickException(
            "No node shapes with sh:targetClass were found in the input."
        )

    if reader.unsupported:
        for note in reader.unsupported:
            click.echo(f"warning: {note}", err=True)
        if strict:
            raise click.ClickException(
                "Unsupported SHACL constructs were found and --strict is set."
            )

    output_dir.mkdir(parents=True, exist_ok=True)
    writer = LinkmlWriter(base_uri=base_uri)
    aspect_list = list(aspects.values())

    for aspect in aspect_list:
        content = writer.write_aspect(aspect, reader.prefixes)
        target = output_dir / f"{aspect.prefix}.yaml"
        target.write_text(content, encoding="utf-8")
        click.echo(f"wrote {target}")

    index = writer.write_index(aspect_list)
    index_path = output_dir / "index.yaml"
    index_path.write_text(index, encoding="utf-8")
    click.echo(f"wrote {index_path}")


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
