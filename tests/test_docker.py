import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from md2pdf import docker


class DockerHelperTests(unittest.TestCase):
    @patch("md2pdf.docker.subprocess.run")
    def test_run_executes_command(self, run_mock) -> None:
        docker._run(["docker", "info"])

        run_mock.assert_called_once_with(["docker", "info"], check=True, text=True)

    @patch(
        "md2pdf.docker.subprocess.run",
        side_effect=subprocess.CalledProcessError(17, ["docker", "build"]),
    )
    def test_run_wraps_command_failure(self, _run_mock) -> None:
        with self.assertRaisesRegex(RuntimeError, "exit code 17"):
            docker._run(["docker", "build"])

    @patch("md2pdf.docker.subprocess.run")
    @patch("md2pdf.docker.shutil.which", return_value=None)
    def test_check_docker_rejects_missing_cli(self, _which_mock, run_mock) -> None:
        with self.assertRaisesRegex(RuntimeError, "Docker CLI is required"):
            docker._check_docker()
        run_mock.assert_not_called()

    @patch("md2pdf.docker.subprocess.run", return_value=SimpleNamespace(returncode=1))
    @patch("md2pdf.docker.shutil.which", return_value="/usr/bin/docker")
    def test_check_docker_rejects_stopped_daemon(self, _which_mock, _run_mock) -> None:
        with self.assertRaisesRegex(RuntimeError, "Docker daemon is not running"):
            docker._check_docker()

    @patch("md2pdf.docker.subprocess.run", return_value=SimpleNamespace(returncode=0))
    @patch("md2pdf.docker.shutil.which", return_value="/usr/bin/docker")
    def test_check_docker_accepts_running_daemon(self, _which_mock, run_mock) -> None:
        docker._check_docker()
        run_mock.assert_called_once_with(
            ["docker", "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )

    @patch("md2pdf.docker._run")
    @patch("md2pdf.docker.subprocess.run", return_value=SimpleNamespace(returncode=0))
    def test_existing_image_is_not_rebuilt(self, inspect_mock, build_mock) -> None:
        docker._build_image(rebuild=False)

        inspect_mock.assert_called_once_with(
            ["docker", "image", "inspect", docker.IMAGE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        build_mock.assert_not_called()

    @patch("md2pdf.docker._run")
    @patch("md2pdf.docker.subprocess.run", return_value=SimpleNamespace(returncode=1))
    def test_missing_image_is_built_with_project_tag(
        self, inspect_mock, build_mock
    ) -> None:
        docker._build_image(rebuild=False)

        build_mock.assert_called_once_with(
            ["docker", "build", "--tag", docker.IMAGE, str(docker.PROJECT_ROOT)]
        )
        self.assertEqual(docker.IMAGE, "md2pdf:0.1.0")

    @patch("md2pdf.docker._run")
    @patch("md2pdf.docker.subprocess.run", return_value=SimpleNamespace(returncode=0))
    def test_rebuild_pulls_base_image_and_disables_cache(
        self, _inspect_mock, build_mock
    ) -> None:
        docker._build_image(rebuild=True)

        build_mock.assert_called_once_with(
            [
                "docker", "build", "--pull", "--no-cache",
                "--tag", docker.IMAGE, str(docker.PROJECT_ROOT),
            ]
        )


class DockerRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source_dir = self.root / "input"
        self.source_dir.mkdir()
        self.source_file = self.source_dir / "guide.md"
        self.source_file.write_text("# Guide\n", encoding="utf-8")
        self.destination = self.root / "output"
        self.destination.mkdir()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    @patch("md2pdf.docker._run")
    @patch("md2pdf.docker._build_image")
    @patch("md2pdf.docker._check_docker")
    @patch("md2pdf.docker.collect_markdown")
    def test_file_input_mounts_parent_and_forwards_options(
        self, collect_mock, check_mock, build_mock, run_mock
    ) -> None:
        docker.run(
            self.source_file,
            self.destination,
            "light",
            True,
            recursive=True,
            overwrite=True,
            verbose=True,
        )

        collect_mock.assert_called_once_with(self.source_file, True)
        check_mock.assert_called_once_with()
        build_mock.assert_called_once_with(True)

        command = run_mock.call_args.args[0]
        self.assertEqual(command[0:3], ["docker", "run", "--rm"])
        self.assertIn(f"{self.source_dir}:/workspace/input:ro", command)
        self.assertIn(f"{self.destination}:/workspace/output", command)
        self.assertIn("/workspace/input/guide.md", command)
        self.assertIn("light", command)
        self.assertIn("--recursive", command)
        self.assertIn("--overwrite", command)
        self.assertIn("--verbose", command)
        self.assertIn(docker.IMAGE, command)
        if hasattr(os, "getuid") and hasattr(os, "getgid"):
            self.assertIn("--user", command)
            self.assertIn(f"{os.getuid()}:{os.getgid()}", command)

    @patch("md2pdf.docker._run")
    @patch("md2pdf.docker._build_image")
    @patch("md2pdf.docker._check_docker")
    @patch("md2pdf.docker.collect_markdown")
    def test_directory_input_uses_workspace_root(
        self, _collect_mock, _check_mock, _build_mock, run_mock
    ) -> None:
        docker.run(
            self.source_dir,
            self.destination,
            "dark",
            False,
        )

        command = run_mock.call_args.args[0]
        self.assertIn(f"{self.source_dir}:/workspace/input:ro", command)
        self.assertIn("/workspace/input", command)
        self.assertNotIn("--recursive", command)
        self.assertNotIn("--overwrite", command)
        self.assertNotIn("--verbose", command)


if __name__ == "__main__":
    unittest.main()
