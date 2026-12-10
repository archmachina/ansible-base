"""Tests for the ansible-base image's runtime environment: user, paths, tools and metadata."""

import os
import pathlib
import shutil
import sys

import pytest

from support import IMAGE_ANSIBLE_CONFIG, run_ok


class TestImage:
    """Checks how the image is laid out and what it has installed."""

    def test_runs_as_unprivileged_user(self):
        """The image runs as the uid/gid 1000 user, not root."""
        assert os.getuid() == 1000
        assert os.getgid() == 1000

    def test_home_is_work_dir(self):
        """HOME points at /work, where the image keeps its ansible state."""
        assert os.environ["HOME"] == "/work"

    def test_python_is_image_venv(self):
        """python3 on PATH is the image's own venv, which holds ansible-core."""
        assert shutil.which("python3") == "/work/env/bin/python3"
        assert sys.prefix == "/work/env"

    @pytest.mark.parametrize("script", ["entrypoint", "env_setup", "env_vault", "install_deps"])
    def test_helper_scripts_on_path(self, script):
        """Each helper script is executable and found on PATH from /work/bin."""
        assert shutil.which(script) == f"/work/bin/{script}"

    @pytest.mark.parametrize(
        "command",
        [
            ["ansible", "--version"],
            ["ansible-playbook", "--version"],
            ["ansible-galaxy", "--version"],
            ["ansible-vault", "--help"],
            ["ssh", "-V"],
            ["sshpass", "-V"],
            ["curl", "--version"],
            ["gpg", "--version"],
        ],
        ids=lambda command: command[0],
    )
    def test_tool_installed(self, command):
        """Each tool the image is meant to provide is installed and runs."""
        run_ok(command)

    @pytest.mark.parametrize("subdir", ["roles", "collections"])
    def test_ansible_home_dirs_writable(self, subdir):
        """The default ANSIBLE_HOME roles/collections directories exist and are writable."""
        path = pathlib.Path("/work/.ansible") / subdir

        assert path.is_dir()
        assert os.access(path, os.W_OK)

    def test_ansible_config_present(self):
        """The image ships its ansible.cfg at the path env_setup points ANSIBLE_CONFIG to."""
        assert pathlib.Path(IMAGE_ANSIBLE_CONFIG).is_file()

    def test_build_metadata_recorded(self):
        """The final stage recorded the build version and date for the image.

        The version file is only checked for existence: the test gate builds
        without a VERSION build arg (only build() passes one), so it's empty
        here. The date is always set, so it must be non-empty.
        """
        build_date = pathlib.Path("/work/build_date.txt").read_text(encoding="utf-8")

        assert pathlib.Path("/work/build_version.txt").is_file()
        assert build_date.strip() != ""
