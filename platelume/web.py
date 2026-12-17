"""Build the portable browser edition from local, versioned assets and synthetic data."""

from __future__ import annotations

import argparse
import base64
import json
import logging
import tempfile
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .demo import simulate
from .design import PLACEHOLDERS, TREATED
from .io import DESCRIPTORS, FIELDS, MAP_FIELDS, ROLES, SETTINGS, digest
from .pipeline import ASSETS, report_template
from .qc import Policy

LOG = logging.getLogger(__name__)


def build_html(*, examples: Path) -> str:
    """Assemble a single HTML file, using only the two named example workbooks.

    Args:
        examples: Distribution folder containing the synthetic XLSX fixtures.

    Returns:
        Offline application with demo inputs, parsers, statistics and report renderer.
    """
    paths = [examples / f"synthetic_{name}.xlsx" for name in ("metadata", "endpoint")]
    with tempfile.TemporaryDirectory() as temp:
        manifest = simulate(directory=Path(temp) / "demo")
        demo = {
            p.name: p.read_text(encoding="utf-8") for p in sorted(manifest.parent.glob("*.tsv"))
        }
    settings = dict(
        report=base64.b64encode(report_template().encode()).decode(),
        version=__version__,
        workbooks={p.name: base64.b64encode(p.read_bytes()).decode() for p in paths},
        examples=[digest(path=p) for p in paths],
        demo=demo,
        fields=FIELDS,
        mapFields=MAP_FIELDS,
        descriptors=DESCRIPTORS,
        roles=ROLES,
        settings=SETTINGS,
        policy=asdict(Policy()),
        treated=sorted(TREATED),
        placeholders=sorted(PLACEHOLDERS),
    )
    config = json.dumps(settings, separators=(",", ":")).replace("<", r"\u003c")
    html = (ASSETS / "app.html").read_text(encoding="utf-8")
    style = "\n".join(
        (ASSETS / f"{name}.css").read_text(encoding="utf-8") for name in ("report", "app")
    )
    scripts = "\n".join(
        (ASSETS / f"{name}.js").read_text(encoding="utf-8")
        for name in ("reader", "design", "analysis", "models", "app")
    )
    return (
        html.replace("@@STYLE@@", style)
        .replace("@@VERSION@@", __version__)
        .replace("@@CONFIG@@", config)
        .replace("@@SCRIPT@@", scripts)
    )


def main(*, argv: list[str] | None = None) -> None:
    """Build an offline application without replacing an existing file."""
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--examples-dir", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    source = build_html(examples=args.examples_dir)
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    LOG.info("Created %s", args.output)


if __name__ == "__main__":
    main()
