# md2pdf

Convert Markdown files to PDF.

## Requirements

- Python 3.15+
- uv
- Docker Engine (running)

## Installation

```bash
git clone https://github.com/nithinK-142/md2pdf.git
cd md2pdf
uv tool install --editable .
```

## Usage

Input and output paths can be absolute or relative to the current working directory.

### Convert Markdown

Single file:

```bash
md2pdf --input /home/user/input/text.md --output /home/user/output
```

Directory:

```bash
md2pdf --input /home/user/input --output /home/user/output
```

Directory input processes `.md` and `.markdown` files directly inside the directory.

### Themes

Built-in themes: `dark` (default), `light`.

```bash
md2pdf --input /home/user/input --output /home/user/output --theme light
```

Custom themes can also be defined in `palette.toml` and selected using `--theme <name>`.

### Docker

The Docker image is built automatically on the first run.

To rebuild the image:

```bash
md2pdf --input /home/user/input --output /home/user/output --rebuild
```

## Configuration

- `palette.toml` — Theme colors and syntax highlighting.
- `template.tex` — PDF layout and formatting.

Run `md2pdf --help` for available options.