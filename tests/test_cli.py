"""End-to-end tests of the two command-line entry points."""

from __future__ import annotations

from click.testing import CliRunner

from shacl_linkml_tools.cli_linkml2shacl import main as linkml2shacl
from shacl_linkml_tools.cli_shacl2linkml import main as shacl2linkml


def test_shacl2linkml_writes_expected_files(simple_shacl_path, tmp_path):
    runner = CliRunner()
    out = tmp_path / "out"
    result = runner.invoke(shacl2linkml, [str(simple_shacl_path), "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert (out / "cim.yaml").exists()
    assert (out / "eu.yaml").exists()
    assert (out / "index.yaml").exists()


def test_shacl2linkml_errors_when_no_shapes(tmp_path):
    empty = tmp_path / "empty.ttl"
    empty.write_text("@prefix ex: <https://ex.org/> .\n", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(shacl2linkml, [str(empty), "-o", str(tmp_path / "o")])
    assert result.exit_code != 0
    assert "No node shapes" in result.output


def test_linkml2shacl_combines_into_single_ttl(simple_shacl_path, tmp_path):
    # First produce LinkML files with Program 1.
    runner = CliRunner()
    out = tmp_path / "out"
    runner.invoke(shacl2linkml, [str(simple_shacl_path), "-o", str(out)])

    ns_file = tmp_path / "ns.yaml"
    ns_file.write_text(
        "cim: https://cim.example.org/CIM#\neu: https://cim.example.org/eu#\n",
        encoding="utf-8",
    )
    ttl_path = tmp_path / "shapes.ttl"
    result = runner.invoke(
        linkml2shacl,
        [
            str(out / "cim.yaml"),
            str(out / "eu.yaml"),
            "-n",
            str(ns_file),
            "-o",
            str(ttl_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert ttl_path.exists()
    assert "sh:NodeShape" in ttl_path.read_text(encoding="utf-8")


def test_linkml2shacl_aborts_on_prefix_conflict(tmp_path):
    schema = tmp_path / "cim.yaml"
    schema.write_text(
        "id: https://ex.org/cim\nname: cim\n"
        "prefixes:\n  cim: https://cim.example.org/CIM#\n"
        "default_prefix: cim\n"
        'classes:\n  Thing:\n    class_uri: "cim:Thing"\n    attributes: {}\n',
        encoding="utf-8",
    )
    ns_file = tmp_path / "ns.yaml"
    ns_file.write_text("cim: https://different.example.org/CIM#\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        linkml2shacl,
        [str(schema), "-n", str(ns_file), "-o", str(tmp_path / "x.ttl")],
    )
    assert result.exit_code != 0
    assert "conflicting" in result.output.lower()
