import inspect
import io
import stat
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import call, patch

from md2pdf import worker


class CollectMarkdownTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_single_markdown_file_is_returned(self) -> None:
        source = self.root / "guide.MD"
        source.write_text("# Guide", encoding="utf-8")

        self.assertEqual(worker.collect_markdown(source), [source])

    def test_single_non_markdown_file_is_rejected(self) -> None:
        source = self.root / "guide.txt"
        source.write_text("text", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "Input must be a Markdown file"):
            worker.collect_markdown(source)

    def test_missing_source_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Input path does not exist"):
            worker.collect_markdown(self.root / "missing")

    def test_empty_directory_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "No Markdown files found"):
            worker.collect_markdown(self.root)

    def test_non_recursive_search_only_returns_direct_children(self) -> None:
        top_level = self.root / "top.md"
        nested = self.root / "nested" / "child.md"
        nested.parent.mkdir()
        top_level.write_text("top", encoding="utf-8")
        nested.write_text("nested", encoding="utf-8")

        self.assertEqual(worker.collect_markdown(self.root), [top_level])

    def test_recursive_search_preserves_sorted_paths(self) -> None:
        paths = [
            self.root / "z.md",
            self.root / "nested" / "b.markdown",
            self.root / "a.md",
        ]
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("content", encoding="utf-8")

        self.assertEqual(
            worker.collect_markdown(self.root, recursive=True),
            sorted(paths),
        )

    def test_duplicate_pdf_output_names_are_rejected_case_insensitively(self) -> None:
        (self.root / "Guide.md").write_text("one", encoding="utf-8")
        (self.root / "guide.markdown").write_text("two", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "duplicate PDF output paths"):
            worker.collect_markdown(self.root)


class ValidateMarkdownTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_valid_utf8_markdown_passes(self) -> None:
        source = self.root / "valid.md"
        source.write_text("# Café\n", encoding="utf-8")

        self.assertIsNone(worker.validate_markdown(source))

    def test_pdf_signature_is_rejected(self) -> None:
        source = self.root / "document.md"
        source.write_bytes(b"%PDF-1.7\n")

        self.assertEqual(
            worker.validate_markdown(source),
            "File appears to be a PDF, not Markdown.",
        )

    def test_zip_signature_is_rejected(self) -> None:
        source = self.root / "archive.md"
        source.write_bytes(b"PK\x03\x04binary")

        self.assertEqual(
            worker.validate_markdown(source),
            "File appears to be a ZIP or Office document, not Markdown.",
        )

    def test_null_byte_is_rejected(self) -> None:
        source = self.root / "binary.md"
        source.write_bytes(b"# Text\n\0binary")

        self.assertEqual(worker.validate_markdown(source), "File contains binary data.")

    def test_null_byte_in_later_chunk_is_rejected(self) -> None:
        source = self.root / "binary.md"
        source.write_bytes(b"a" * 8192 + b"\0")

        self.assertEqual(worker.validate_markdown(source), "File contains binary data.")

    def test_invalid_utf8_is_rejected(self) -> None:
        source = self.root / "invalid.md"
        source.write_bytes(b"# Invalid \xff")

        self.assertEqual(
            worker.validate_markdown(source),
            "File is not valid UTF-8 text.",
        )

    def test_missing_file_returns_os_error(self) -> None:
        result = worker.validate_markdown(self.root / "missing.md")

        self.assertIsInstance(result, str)
        self.assertTrue(result)


class DependencyTests(unittest.TestCase):
    @patch(
        "md2pdf.worker.shutil.which",
        side_effect=lambda command: f"/usr/bin/{command}",
    )
    def test_check_dependencies_accepts_available_tools(self, which_mock) -> None:
        worker.check_dependencies()

        self.assertEqual(which_mock.call_args_list, [call("pandoc"), call("xelatex")])

    @patch("md2pdf.worker.shutil.which", return_value=None)
    def test_check_dependencies_reports_missing_tools(self, _which_mock) -> None:
        with self.assertRaisesRegex(RuntimeError, "pandoc, xelatex"):
            worker.check_dependencies()


class RenderPDFTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "guide.md"
        self.source.write_text("# Guide", encoding="utf-8")
        self.destination = self.root / "output"
        self.destination.mkdir()
        self.palette = {"highlight_style": "zenburn"}
        self.header = "\\usepackage{xcolor}\n"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_render_pdf_does_not_accept_unused_verbose_argument(self) -> None:
        self.assertNotIn("verbose", inspect.signature(worker.render_pdf).parameters)

    @patch("md2pdf.worker.subprocess.run")
    def test_render_pdf_moves_temporary_pdf_to_expected_destination(
        self, run_mock
    ) -> None:
        def create_pdf(command, **kwargs):
            output_index = command.index("--output") + 1
            Path(command[output_index]).write_bytes(b"%PDF-test")
            header_arg = next(
                arg for arg in command if arg.startswith("--include-in-header=")
            )
            header_path = Path(header_arg.split("=", 1)[1])
            self.assertEqual(header_path.read_text(encoding="utf-8"), self.header)

        run_mock.side_effect = create_pdf

        worker.render_pdf(self.source, self.destination, self.palette, self.header)

        output = self.destination / "guide.pdf"
        self.assertEqual(output.read_bytes(), b"%PDF-test")
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o644)
        command = run_mock.call_args.args[0]
        self.assertIn("--sandbox", command)
        self.assertIn("--pdf-engine-opt=-no-shell-escape", command)
        self.assertNotIn("--verbose", command)

    @patch("md2pdf.worker.subprocess.run")
    def test_render_pdf_replaces_existing_output_only_after_success(
        self, run_mock
    ) -> None:
        output = self.destination / "guide.pdf"
        output.write_bytes(b"old-pdf")

        def create_pdf(command, **kwargs):
            Path(command[command.index("--output") + 1]).write_bytes(b"new-pdf")

        run_mock.side_effect = create_pdf
        worker.render_pdf(self.source, self.destination, self.palette, self.header)

        self.assertEqual(output.read_bytes(), b"new-pdf")

    @patch(
        "md2pdf.worker.subprocess.run",
        side_effect=subprocess.CalledProcessError(
            1, ["pandoc"], stderr="XeLaTeX failed"
        ),
    )
    def test_render_pdf_reports_pandoc_failure(self, _run_mock) -> None:
        output = self.destination / "guide.pdf"
        output.write_bytes(b"previous-pdf")

        message = r"PDF conversion failed: guide.md\nXeLaTeX failed"
        with self.assertRaisesRegex(RuntimeError, message):
            worker.render_pdf(self.source, self.destination, self.palette, self.header)

        self.assertEqual(output.read_bytes(), b"previous-pdf")
        self.assertEqual(list(self.destination.iterdir()), [output])

    @patch(
        "md2pdf.worker.subprocess.run",
        side_effect=subprocess.CalledProcessError(1, ["pandoc"]),
    )
    def test_render_pdf_reports_failure_without_details(self, _run_mock) -> None:
        with self.assertRaisesRegex(RuntimeError, "PDF conversion failed: guide.md"):
            worker.render_pdf(self.source, self.destination, self.palette, self.header)


class ProcessMarkdownTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "input"
        self.source.mkdir()
        self.destination = self.root / "output"
        self.first = self.source / "guide.md"
        self.first.write_text("# Guide", encoding="utf-8")
        self.nested = self.source / "child" / "nested.markdown"
        self.nested.parent.mkdir()
        self.nested.write_text("# Nested", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _render(self, source, destination, _palette, _header):
        (destination / f"{source.stem}.pdf").write_bytes(b"%PDF-test")

    def _run_silently(self, *args, **kwargs):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            worker.process_markdown(*args, **kwargs)

    @patch("md2pdf.worker.render_pdf")
    @patch(
        "md2pdf.worker.load_config",
        return_value=({"highlight_style": "zenburn"}, "header"),
    )
    @patch("md2pdf.worker.check_dependencies")
    def test_recursive_conversion_preserves_relative_directories(
        self, dependency_mock, config_mock, render_mock
    ) -> None:
        render_mock.side_effect = self._render

        self._run_silently(
            self.source,
            self.destination,
            "dark",
            recursive=True,
        )

        self.assertTrue((self.destination / "guide.pdf").is_file())
        self.assertTrue((self.destination / "child" / "nested.pdf").is_file())
        self.assertEqual(render_mock.call_count, 2)
        dependency_mock.assert_called_once_with()
        config_mock.assert_called_once()

    @patch("md2pdf.worker.render_pdf")
    @patch(
        "md2pdf.worker.load_config",
        return_value=({"highlight_style": "zenburn"}, "header"),
    )
    @patch("md2pdf.worker.check_dependencies")
    def test_non_recursive_conversion_ignores_nested_files(
        self, dependency_mock, config_mock, render_mock
    ) -> None:
        render_mock.side_effect = self._render

        self._run_silently(self.source, self.destination, "dark")

        self.assertTrue((self.destination / "guide.pdf").is_file())
        self.assertFalse((self.destination / "child" / "nested.pdf").exists())
        self.assertEqual(render_mock.call_count, 1)
        dependency_mock.assert_called_once_with()
        config_mock.assert_called_once()

    @patch("md2pdf.worker.render_pdf")
    @patch("md2pdf.worker.load_config")
    @patch("md2pdf.worker.check_dependencies")
    def test_existing_output_is_skipped_without_overwrite(
        self, dependency_mock, config_mock, render_mock
    ) -> None:
        self.destination.mkdir()
        output = self.destination / "guide.pdf"
        output.write_bytes(b"existing")

        self._run_silently(self.first, self.destination, "dark")

        self.assertEqual(output.read_bytes(), b"existing")
        render_mock.assert_not_called()
        dependency_mock.assert_not_called()
        config_mock.assert_not_called()

    @patch("md2pdf.worker.render_pdf")
    @patch(
        "md2pdf.worker.load_config",
        return_value=({"highlight_style": "zenburn"}, "header"),
    )
    @patch("md2pdf.worker.check_dependencies")
    def test_overwrite_replaces_existing_output(
        self, _dependency_mock, _config_mock, render_mock
    ) -> None:
        self.destination.mkdir()
        output = self.destination / "guide.pdf"
        output.write_bytes(b"existing")
        render_mock.side_effect = self._render

        self._run_silently(self.first, self.destination, "dark", overwrite=True)

        self.assertEqual(output.read_bytes(), b"%PDF-test")
        render_mock.assert_called_once()

    @patch("md2pdf.worker.render_pdf")
    @patch(
        "md2pdf.worker.load_config",
        return_value=({"highlight_style": "zenburn"}, "header"),
    )
    @patch("md2pdf.worker.check_dependencies")
    def test_invalid_markdown_is_skipped_and_valid_file_converts(
        self, _dependency_mock, _config_mock, render_mock
    ) -> None:
        invalid = self.source / "invalid.md"
        invalid.write_bytes(b"%PDF-1.7")
        render_mock.side_effect = self._render

        self._run_silently(self.source, self.destination, "dark")

        self.assertTrue((self.destination / "guide.pdf").exists())
        self.assertEqual(render_mock.call_count, 1)

    @patch("md2pdf.worker.render_pdf")
    @patch(
        "md2pdf.worker.load_config",
        return_value=({"highlight_style": "zenburn"}, "header"),
    )
    @patch("md2pdf.worker.check_dependencies")
    def test_conversion_failure_does_not_stop_remaining_files(
        self, _dependency_mock, _config_mock, render_mock
    ) -> None:
        calls = 0

        def render(source, destination, palette, header):
            nonlocal calls
            calls += 1
            if source.name == "guide.md":
                raise RuntimeError("render failed")
            self._render(source, destination, palette, header)

        render_mock.side_effect = render

        self._run_silently(self.source, self.destination, "dark", recursive=True)

        self.assertFalse((self.destination / "guide.pdf").exists())
        self.assertTrue((self.destination / "child" / "nested.pdf").exists())
        self.assertEqual(calls, 2)

    @patch("md2pdf.worker.load_config")
    @patch("md2pdf.worker.check_dependencies")
    def test_all_invalid_files_skip_dependency_and_config_loading(
        self, dependency_mock, config_mock
    ) -> None:
        for path in self.source.glob("*.md"):
            path.unlink()
        (self.source / "invalid.md").write_bytes(b"%PDF-1.7")

        self._run_silently(self.source, self.destination, "dark")

        dependency_mock.assert_not_called()
        config_mock.assert_not_called()

    @patch("md2pdf.worker.render_pdf")
    @patch(
        "md2pdf.worker.load_config",
        return_value=({"highlight_style": "zenburn"}, "header"),
    )
    @patch("md2pdf.worker.check_dependencies")
    def test_verbose_mode_emits_additional_diagnostics(
        self, _dependency_mock, _config_mock, render_mock
    ) -> None:
        render_mock.side_effect = self._render
        stderr = io.StringIO()

        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            worker.process_markdown(
                self.first,
                self.destination,
                "dark",
                verbose=True,
            )

        self.assertIn("[verbose] Input:", stderr.getvalue())
        self.assertIn("[verbose] Target:", stderr.getvalue())
        self.assertIn("[verbose] Total execution time:", stderr.getvalue())

    @patch("md2pdf.worker.render_pdf")
    @patch(
        "md2pdf.worker.load_config",
        return_value=({"highlight_style": "zenburn"}, "header"),
    )
    @patch("md2pdf.worker.check_dependencies")
    def test_normal_mode_does_not_emit_verbose_diagnostics(
        self, _dependency_mock, _config_mock, render_mock
    ) -> None:
        render_mock.side_effect = self._render
        stderr = io.StringIO()

        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            worker.process_markdown(self.first, self.destination, "dark")

        self.assertNotIn("[verbose]", stderr.getvalue())


class WorkerMainTests(unittest.TestCase):
    @patch("md2pdf.worker.process_markdown")
    def test_main_forwards_worker_options(self, process_mock) -> None:
        arguments = [
            "md2pdf-worker",
            "--input", "/tmp/input.md",
            "--output", "/tmp/output",
            "--theme", "light",
            "--recursive",
            "--overwrite",
            "--verbose",
        ]
        with patch("sys.argv", arguments):
            worker.main()

        process_mock.assert_called_once_with(
            Path("/tmp/input.md").resolve(),
            Path("/tmp/output").resolve(),
            "light",
            True,
            True,
            True,
        )

    @patch(
        "md2pdf.worker.process_markdown",
        side_effect=RuntimeError("conversion failed"),
    )
    def test_main_exits_nonzero_for_runtime_errors(self, _process_mock) -> None:
        arguments = [
            "md2pdf-worker",
            "--input", "/tmp/input.md",
            "--output", "/tmp/output",
        ]

        with patch("sys.argv", arguments), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                worker.main()

        self.assertEqual(raised.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
