import os
import click
from pathlib import Path
from .docker import run


@click.command(
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(version="0.1.0", prog_name="md2pdf")
@click.option(
    "--input",
    "source",
    required=True,
    type=click.Path(
        exists=False,
        file_okay=True,
        dir_okay=True,
        readable=False,
        path_type=Path,
    ),
    metavar="PATH",
    help="Path to a Markdown file or directory containing Markdown files.",
)
@click.option(
    "--output",
    "destination",
    required=True,
    type=click.Path(
        file_okay=False,
        dir_okay=True,
        path_type=Path,
    ),
    metavar="DIR",
    help="Directory where generated PDF files will be saved.",
)
@click.option(
    "--theme",
    default="dark",
    show_default=True,
    metavar="NAME",
    help="Theme defined in palette.toml.",
)
@click.option(
    "--recursive",
    is_flag=True,
    help="Include Markdown files in subdirectories.",
)
@click.option(
    "--overwrite",
    is_flag=True,
    help="Replace existing PDF files.",
)
@click.option(
    "--verbose",
    is_flag=True,
    help="Show detailed conversion information.",
)
@click.option(
    "--rebuild",
    is_flag=True,
    help="Rebuild the Docker image before converting.",
)
def main(
    source: Path,
    destination: Path,
    theme: str,
    recursive: bool,
    overwrite: bool,
    verbose: bool,
    rebuild: bool,
) -> None:
    source = source.expanduser().resolve()
    destination = destination.expanduser().resolve()

    try:
        if not source.exists():
            path_type = (
                "file" if source.suffix.lower() in {".md", ".markdown"} else "directory"
            )
            raise ValueError(f"Input {path_type} does not exist: {source}")

        if not os.access(source, os.R_OK):
            raise ValueError(f"Input is not readable: {source}")

        if destination.exists() and not destination.is_dir():
            raise ValueError(f"Output is not a directory: {destination}")

        destination.mkdir(parents=True, exist_ok=True)
        run(
            source,
            destination,
            theme,
            rebuild,
            recursive=recursive,
            overwrite=overwrite,
            verbose=verbose,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
