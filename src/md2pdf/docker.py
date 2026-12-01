import os
import shutil
import subprocess
import tomllib
from pathlib import Path
from .worker import collect_markdown


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROJECT_VERSION = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
IMAGE = f"md2pdf:{PROJECT_VERSION}"

def _run(command: list[str]) -> None:
    try:
        subprocess.run(command, check=True, text=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"Docker command failed with exit code {exc.returncode}."
        ) from exc


def _check_docker() -> None:
    if not shutil.which("docker"):
        raise RuntimeError("Docker CLI is required. Install Docker and start the daemon.")

    result = subprocess.run(
        ["docker", "info"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("Docker daemon is not running.")


def _build_image(rebuild: bool) -> None:
    image_exists = subprocess.run(
        ["docker", "image", "inspect", IMAGE],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    ).returncode == 0

    if rebuild or not image_exists:
        command = ["docker", "build"]
        if rebuild:
            command.extend(["--pull", "--no-cache"])
        command.extend(["--tag", IMAGE, str(PROJECT_ROOT)])
        _run(command)


def run(
    source: Path,
    destination: Path,
    theme: str,
    rebuild: bool,
    recursive: bool = False,
    overwrite: bool = False,
    verbose: bool = False,
) -> None:
    collect_markdown(source, recursive)
    _check_docker()
    _build_image(rebuild)

    if source.is_file():
        input_directory = source.parent
        container_input = f"/workspace/input/{source.name}"
    else:
        input_directory = source
        container_input = "/workspace/input"

    command = ["docker", "run", "--rm"]

    if hasattr(os, "getuid") and hasattr(os, "getgid"):
        command.extend(["--user", f"{os.getuid()}:{os.getgid()}"])

    command.extend(
        [
            "--env",
            "HOME=/tmp",
            "--volume",
            f"{input_directory}:/workspace/input:ro",
            "--volume",
            f"{destination}:/workspace/output",
            "--volume",
            f"{PROJECT_ROOT / 'palette.toml'}:/app/palette.toml:ro",
            "--volume",
            f"{PROJECT_ROOT / 'template.tex'}:/app/template.tex:ro",
            "--volume",
            f"{PROJECT_ROOT / 'layout.lua'}:/app/layout.lua:ro",
            IMAGE,
            "--input",
            container_input,
            "--output",
            "/workspace/output",
            "--theme",
            theme,
        ]
    )

    if recursive:
        command.append("--recursive")
    if overwrite:
        command.append("--overwrite")
    if verbose:
        command.append("--verbose")

    _run(command)
