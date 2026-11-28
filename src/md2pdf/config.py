import re
import tomllib
from pathlib import Path
from string import Template


COLOR_KEYS = {
    "page_bg",
    "panel_bg",
    "alt_row",
    "body_text",
    "muted_text",
    "rule_color",
    "link_text",
}

HEX_COLOR = re.compile(r"^[0-9A-Fa-f]{6}$")


def load_palette(config_dir: Path, theme: str) -> dict[str, str]:
    path = config_dir / "palette.toml"
    themes = tomllib.loads(path.read_text(encoding="utf-8"))

    if theme not in themes:
        raise ValueError(f"Unknown theme: {theme}")

    palette = themes[theme]

    for key in COLOR_KEYS:
        value = palette.get(key, "").removeprefix("#")

        if not HEX_COLOR.fullmatch(value):
            raise ValueError(f"Invalid or missing color '{key}' in theme '{theme}'.")

        palette[key] = value.upper()

    if not palette.get("highlight_style"):
        raise ValueError(f"Missing highlight_style in theme '{theme}'.")

    return palette


def load_template(project_root: Path, palette: dict[str, str]) -> str:
    path = project_root / "template.tex"

    try:
        return Template(path.read_text(encoding="utf-8")).substitute(palette)
    except KeyError as exc:
        raise ValueError(f"Missing template value: {exc.args[0]}") from exc


def load_config(project_root: Path, theme: str = "dark") -> tuple[dict[str, str], str]:
    palette = load_palette(project_root, theme)
    template = load_template(project_root, palette)
    return palette, template
