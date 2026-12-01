import tempfile
import unittest
from pathlib import Path

from md2pdf.config import load_config, load_palette, load_template


VALID_PALETTE = """
[test]
page_bg = "#abcdef"
panel_bg = "123456"
alt_row = "234567"
body_text = "345678"
muted_text = "456789"
rule_color = "56789a"
link_text = "6789ab"
highlight_style = "zenburn"
"""


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "palette.toml").write_text(VALID_PALETTE, encoding="utf-8")
        template = (
            r"\definecolor{PageBG}{HTML}{$page_bg}" "\n"
            r"\definecolor{BodyText}{HTML}{$body_text}"
        )
        (self.root / "template.tex").write_text(template, encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_load_palette_normalizes_hex_colors(self) -> None:
        palette = load_palette(self.root, "test")

        self.assertEqual(palette["page_bg"], "ABCDEF")
        self.assertEqual(palette["panel_bg"], "123456")
        self.assertEqual(palette["highlight_style"], "zenburn")

    def test_unknown_theme_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown theme: missing"):
            load_palette(self.root, "missing")

    def test_invalid_color_is_rejected(self) -> None:
        palette_path = self.root / "palette.toml"
        invalid_palette = VALID_PALETTE.replace("abcdef", "xyzxyz")
        palette_path.write_text(invalid_palette, encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "Invalid or missing color 'page_bg'"):
            load_palette(self.root, "test")

    def test_missing_color_is_rejected(self) -> None:
        palette_path = self.root / "palette.toml"
        invalid_palette = VALID_PALETTE.replace('link_text = "6789ab"\n', "")
        palette_path.write_text(invalid_palette, encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "Invalid or missing color 'link_text'"):
            load_palette(self.root, "test")

    def test_missing_highlight_style_is_rejected(self) -> None:
        palette_path = self.root / "palette.toml"
        invalid_palette = VALID_PALETTE.replace('highlight_style = "zenburn"\n', "")
        palette_path.write_text(invalid_palette, encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "Missing highlight_style"):
            load_palette(self.root, "test")

    def test_load_template_substitutes_palette(self) -> None:
        template = load_template(
            self.root,
            {"page_bg": "ABCDEF", "body_text": "123456"},
        )

        self.assertIn("ABCDEF", template)
        self.assertIn("123456", template)

    def test_missing_template_value_is_reported(self) -> None:
        with self.assertRaisesRegex(ValueError, "Missing template value: body_text"):
            load_template(self.root, {"page_bg": "ABCDEF"})

    def test_load_config_returns_palette_and_template(self) -> None:
        palette, template = load_config(self.root, "test")

        self.assertEqual(palette["page_bg"], "ABCDEF")
        self.assertIn("ABCDEF", template)
        self.assertIn("345678", template)


if __name__ == "__main__":
    unittest.main()
