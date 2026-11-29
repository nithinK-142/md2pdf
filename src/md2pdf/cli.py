from pathlib import Path
from .worker import process_markdown
import click


@click.command(
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(version="0.1.0", prog_name="md2pdf")
@click.option(
    "--input",
    "source",
    required=True,
    type=click.Path(
        exists=True,
        file_okay=True,
        dir_okay=True,
        readable=True,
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
    help="Theme from palette.toml.",
)
@click.option("--rebuild", is_flag=True, help="Rebuild the Docker image before converting.")
def main(
    source: Path,
    destination: Path,
    theme: str,
    rebuild: bool,
) -> None:
    try:
        process_markdown(source.resolve(), destination.resolve(), theme)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc