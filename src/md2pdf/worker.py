import argparse
import codecs
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .config import load_config


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MARKDOWN_EXTENSIONS = {".md", ".markdown"}
BINARY_SIGNATURES = {
    b"%PDF-": "PDF",
    b"PK\x03\x04": "ZIP or Office document",
    b"\x89PNG\r\n\x1a\n": "PNG image",
    b"\xff\xd8\xff": "JPEG image",
    b"GIF87a": "GIF image",
    b"GIF89a": "GIF image",
    b"\x7fELF": "ELF executable",
    b"MZ": "Windows executable",
    b"SQLite format 3": "SQLite database",
}

def collect_markdown(source: Path, recursive: bool = False) -> list[Path]:
    if source.is_file():
        if source.suffix.lower() not in MARKDOWN_EXTENSIONS:
            raise ValueError(f"Input must be a Markdown file: {source}")
        return [source]

    if not source.is_dir():
        raise ValueError(f"Input path does not exist: {source}")

    paths = source.rglob("*") if recursive else source.iterdir()
    files = sorted(
        path
        for path in paths
        if path.is_file() and path.suffix.lower() in MARKDOWN_EXTENSIONS
    )

    if not files:
        raise ValueError(f"No Markdown files found in: {source}")

    output_names = [
        str(path.relative_to(source).with_suffix(".pdf")).casefold()
        for path in files
    ]
    if len(output_names) != len(set(output_names)):
        raise ValueError("Input files map to duplicate PDF output paths.")

    return files


def validate_markdown(source: Path) -> str | None:
    try:
        with source.open("rb") as file:
            decoder = codecs.getincrementaldecoder("utf-8")()

            first_chunk = file.read(8192)

            for signature, file_type in BINARY_SIGNATURES.items():
                if first_chunk.startswith(signature):
                    return f"File appears to be a {file_type}, not Markdown."

            if b"\0" in first_chunk:
                return "File contains binary data."

            decoder.decode(first_chunk)

            while chunk := file.read(65536):
                if b"\0" in chunk:
                    return "File contains binary data."

                decoder.decode(chunk)

            decoder.decode(b"", final=True)

    except UnicodeDecodeError:
        return "File is not valid UTF-8 text."
    except OSError as exc:
        return str(exc)

    return None


def check_dependencies() -> None:
    missing = [
        command
        for command in ("pandoc", "xelatex")
        if shutil.which(command) is None
    ]

    if missing:
        raise RuntimeError(
            f"Missing required dependencies: {', '.join(missing)}"
        )


def render_pdf(
    source: Path,
    destination: Path,
    palette: dict[str, str],
    header: str,
) -> None:
    output = destination / f"{source.stem}.pdf"

    with tempfile.TemporaryDirectory(prefix="md2pdf-") as temp_dir:
        header_path = Path(temp_dir) / "header.tex"
        header_path.write_text(header, encoding="utf-8")

        with tempfile.NamedTemporaryFile(
            prefix=f"{source.stem}-",
            suffix=".pdf",
            dir=destination,
            delete=False,
        ) as temporary_pdf:
            temporary_output = Path(temporary_pdf.name)

        command = [
            "pandoc",
            str(source),
            "--from=markdown-raw_tex+lists_without_preceding_blankline",
            "--to=pdf",
            "--pdf-engine=xelatex",
            "--pdf-engine-opt=-no-shell-escape",
            "--sandbox",
            f"--highlight-style={palette['highlight_style']}",
            f"--include-in-header={header_path}",
            f"--lua-filter={PROJECT_ROOT / 'layout.lua'}",
            "--standalone",
            "--variable=papersize:a4",
            "--variable=geometry:top=0.55in,bottom=0.55in,left=0.7in,right=0.7in",
            "--output",
            str(temporary_output),
        ]

        try:
            subprocess.run(
                command,
                cwd=source.parent,
                check=True,
                text=True,
                capture_output=True,
            )
            temporary_output.chmod(0o644)
            temporary_output.replace(output)
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or "").strip()
            message = f"PDF conversion failed: {source.name}"
            if details:
                message = f"{message}\n{details}"
            raise RuntimeError(message) from exc
        finally:
            temporary_output.unlink(missing_ok=True)


def process_markdown(
    source: Path,
    destination: Path,
    theme: str,
    recursive: bool = False,
    overwrite: bool = False,
) -> None:
    files = collect_markdown(source, recursive)

    valid_files = []
    skipped = 0
    converted = 0

    for markdown_file in files:
        reason = validate_markdown(markdown_file)

        if reason:
            print(f"Skipped {markdown_file.name}: {reason}", file=sys.stderr)
            skipped += 1
        else:
            valid_files.append(markdown_file)

    if not valid_files:
        print(f"\nCompleted: 0 converted, {skipped} skipped.")
        return

    source_root = source if source.is_dir() else source.parent
    jobs = []

    for markdown_file in valid_files:
        relative_directory = markdown_file.parent.relative_to(source_root)
        output_directory = destination / relative_directory
        output_path = output_directory / f"{markdown_file.stem}.pdf"

        if output_path.exists() and not overwrite:
            print(
                f"Skipped {markdown_file.name}: output already exists: {output_path}",
                file=sys.stderr,
            )
            skipped += 1
            continue

        jobs.append((markdown_file, output_directory, output_path))

    if not jobs:
        print(f"\nCompleted: 0 converted, {skipped} skipped.")
        return

    check_dependencies()
    palette, header = load_config(PROJECT_ROOT, theme)
    destination.mkdir(parents=True, exist_ok=True)

    for markdown_file, output_directory, output_path in jobs:
        print(f"Converting {markdown_file.name}...", flush=True)

        try:
            output_directory.mkdir(parents=True, exist_ok=True)
            render_pdf(markdown_file, output_directory, palette, header)

            print(f"Created {output_path}", flush=True)
            converted += 1

        except RuntimeError as exc:
            print(f"Skipped {markdown_file.name}:\n{exc}", file=sys.stderr)
            skipped += 1

    print(f"\nCompleted: {converted} converted, {skipped} skipped.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert Markdown files to PDF.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--theme", default="dark")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    try:
        process_markdown(
            args.input.resolve(),
            args.output.resolve(),
            args.theme,
            args.recursive,
            args.overwrite,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()