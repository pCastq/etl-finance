"""Command-line interface for QuickDataLoader."""

import sys

import click

from quickdataloader.exceptions import FileReadError, QuickDataLoaderError
from quickdataloader.processor import process_file


@click.command()
@click.argument("file_path", type=click.Path(exists=True))
@click.option("--verbose", "-v", is_flag=True, help="Show detailed progress per row.")
@click.option(
    "--delay",
    "-d",
    default=0.5,
    type=float,
    help="Seconds between API requests (default: 0.5).",
)
def main(file_path: str, verbose: bool, delay: float) -> None:
    """QuickDataLoader: Update stock prices in an Excel portfolio file."""
    def on_progress(row_idx, total, company):
        if verbose:
            click.echo(f"  [{row_idx + 1}/{total}] Fetching: {company}...")

    click.echo(f"Processing: {file_path}")

    try:
        result = process_file(file_path, delay=delay, on_progress=on_progress)
    except FileReadError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(2)
    except QuickDataLoaderError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(2)

    click.echo(f"Done. {result.rows_ok}/{result.rows_total} succeeded.")

    if result.failures:
        click.echo("Failures:")
        for f in result.failures:
            click.echo(f"  Row {f.row} ({f.company}): {f.reason}")

    sys.exit(1 if result.failures else 0)
