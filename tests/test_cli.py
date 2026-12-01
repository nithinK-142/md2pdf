import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from md2pdf.cli import main


class CLITests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "input.md"
        self.source.write_text("# Test\n", encoding="utf-8")
        self.destination = self.root / "output"
        self.runner = CliRunner()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_help_lists_supported_options(self) -> None:
        result = self.runner.invoke(main, ["--help"])

        self.assertEqual(result.exit_code, 0, result.output)
        options = (
            "--input",
            "--output",
            "--theme",
            "--recursive",
            "--overwrite",
            "--verbose",
            "--rebuild",
        )
        for option in options:
            self.assertIn(option, result.output)

    def test_version_reports_package_version(self) -> None:
        result = self.runner.invoke(main, ["--version"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("0.1.0", result.output)

    @patch("md2pdf.cli.run")
    def test_forwards_resolved_paths_and_options(self, run_mock) -> None:
        result = self.runner.invoke(
            main,
            [
                "--input", str(self.source),
                "--output", str(self.destination),
                "--theme", "light",
                "--recursive",
                "--overwrite",
                "--verbose",
                "--rebuild",
            ],
        )

        self.assertEqual(result.exit_code, 0, result.output)
        run_mock.assert_called_once_with(
            self.source.resolve(),
            self.destination.resolve(),
            "light",
            True,
            recursive=True,
            overwrite=True,
            verbose=True,
        )
        self.assertTrue(self.destination.is_dir())

    def test_missing_input_is_reported(self) -> None:
        missing = self.root / "missing.md"
        result = self.runner.invoke(
            main,
            ["--input", str(missing), "--output", str(self.destination)],
        )

        self.assertEqual(result.exit_code, 1)
        self.assertIn("Input file does not exist", result.output)

    def test_output_file_is_rejected(self) -> None:
        output_file = self.root / "output.pdf"
        output_file.write_text("not a directory", encoding="utf-8")
        result = self.runner.invoke(
            main,
            ["--input", str(self.source), "--output", str(output_file)],
        )

        self.assertEqual(result.exit_code, 2)
        self.assertIn("is a file", result.output)

    @patch("md2pdf.cli.run", side_effect=RuntimeError("Docker is unavailable"))
    def test_runtime_errors_are_reported_as_click_errors(self, _run_mock) -> None:
        result = self.runner.invoke(
            main,
            ["--input", str(self.source), "--output", str(self.destination)],
        )

        self.assertEqual(result.exit_code, 1)
        self.assertIn("Docker is unavailable", result.output)


if __name__ == "__main__":
    unittest.main()
