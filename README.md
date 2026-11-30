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

### Formatting

- Long words, inline code, URLs and code lines wrap within the page.
- Links are underlined.
- Lists do not need a preceding blank line.
- Code blocks with no or unknown language are styled like other code blocks.

### Themes

Built-in themes: `dark` (default), `light`.

```bash
md2pdf --input /home/user/input --output /home/user/output --theme light
```

Custom themes can also be defined in `palette.toml` and selected using `--theme <name>`.

### Docker

The Docker image is built automatically on the first run.

Rebuild after changing the `Dockerfile` or source code:

```bash
md2pdf --input /home/user/input --output /home/user/output --rebuild
```

Changes to `palette.toml`, `template.tex` and `layout.lua` apply without a rebuild.

## Configuration

- `palette.toml` — Theme colors and syntax highlighting.
- `template.tex` — PDF styling.
- `layout.lua` — Text wrapping, links, code blocks and heading page breaks.
  - `LONG_WORD` — Words longer than this can break.
  - `HEADING_SPACE` — Space required to start a heading on the current page, per heading level.

## Limitations

- Tables with many columns may overflow.
- Inline code over 25 characters in headings is missing from PDF bookmarks.

Run `md2pdf --help` for available options.