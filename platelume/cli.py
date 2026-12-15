"""Named command-line options and atomic result publication."""

from __future__ import annotations

import argparse
import csv
import logging
import shutil
import tempfile
from pathlib import Path

from . import __version__
from .demo import simulate
from .design import study
from .pipeline import save
from .qc import Policy

LOG = logging.getLogger(__name__)


def parser() -> argparse.ArgumentParser:
    """Build a CLI with explicit input modes, plate design and review limits."""
    cli = argparse.ArgumentParser(
        prog="platelume",
        allow_abbrev=False,
        description="Offline QC for 96- and 384-well endpoints.",
    )
    cli.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", nargs="+", type=Path, help="Raw .xlsx or long .tsv files")
    source.add_argument(
        "--manifest", type=Path, help="Study TSV or Excel Plates tab, one row per acquisition"
    )
    source.add_argument(
        "--demo", action="store_true", help="Generate and analyse paired synthetic data"
    )
    cli.add_argument("--output-dir", required=True, type=Path, help="New results directory")
    cli.add_argument("--title", help="Study name for the report")
    cli.add_argument("--reference", type=Path, help="Separate HiBiT protocol workbook to compare")
    cli.add_argument("--verbose", action="store_true", help="Include debugging details")
    layout = cli.add_argument_group("layout for --input only")
    layout.add_argument("--layout", type=Path, help="Shared well map TSV or Excel Layout tab")
    layout.add_argument("--dmso-wells", nargs="+", help="Confirmed wells or ranges, e.g. A1:H1")
    layout.add_argument("--pattern", choices=("blocks", "interleaved"), help="96-to-384 transfer")
    for part in ("top-left", "bottom-left", "bottom-right"):
        layout.add_argument(f"--{part}-um", type=float, help=f"Concentration in µM for {part}")
    limits = cli.add_argument_group("QC limits")
    for name, default in vars(Policy()).items():
        limits.add_argument(
            f"--{name.replace('_', '-')}",
            type=type(default),
            default=default,
            help=f"Default {default}",
        )
    return cli


def execute(*, args: argparse.Namespace) -> Path:
    """Stage outputs beside their destination and publish only a complete analysis."""
    doses = [args.top_left_um, args.bottom_left_um, args.bottom_right_um]
    if any(d is not None for d in doses) and not args.pattern:
        raise ValueError("Named doses require --pattern")
    if args.layout and (args.dmso_wells or args.pattern):
        raise ValueError("Use a layout or explicit ranges and transfer settings, not both")
    if not args.input and (args.layout or args.dmso_wells or args.pattern):
        raise ValueError("Use design flags with --input or include layouts in your manifest")
    if args.demo and args.reference:
        raise ValueError("A reference cannot be used with --demo")
    policy = Policy(**{k: getattr(args, k) for k in vars(Policy())})
    target = args.output_dir.absolute()
    if target.exists() or target.is_symlink():
        raise ValueError(f"Output already exists. Choose a new directory: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".platelume-", dir=target.parent))
    try:
        manifest = simulate(directory=stage / "synthetic") if args.demo else args.manifest
        plates = study(
            files=args.input or [],
            manifest=manifest,
            layout=args.layout,
            dmso=args.dmso_wells,
            pattern=args.pattern or "",
            doses=doses,
        )
        title = args.title or ("Synthetic dose series" if args.demo else "Endpoint plate review")
        save(
            plates=plates,
            policy=policy,
            reference=args.reference,
            manifest=manifest,
            output=stage,
            demo=args.demo,
            title=title,
        )
        stage.rename(target)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return target / "index.html"


def main(*, argv: list[str] | None = None) -> int:
    """Run a complete study and return a non-zero exit status for invalid inputs."""
    args = parser().parse_args(argv)
    logging.basicConfig(
        format="%(levelname)s %(message)s", level=logging.DEBUG if args.verbose else logging.INFO
    )
    try:
        report = execute(args=args)
    except (ValueError, OSError, csv.Error) as exc:
        LOG.error("%s", exc, exc_info=args.verbose)
        return 2
    LOG.info("Open %s", report)
    return 0
