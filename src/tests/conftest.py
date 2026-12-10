"""Shared fixtures for the ansible-base image tests."""

import pathlib

import pytest

from support import IMAGE_ANSIBLE_CONFIG, clean_env


@pytest.fixture
def work_dir(tmp_path) -> pathlib.Path:
    """An empty directory to use as ANSIBLE_BASE_WORK_DIR in place of /work."""
    path = tmp_path / "work"
    path.mkdir()
    return path


@pytest.fixture
def build_dir(tmp_path) -> pathlib.Path:
    """An empty directory to build local artifacts (wheel, collection, role) in."""
    path = tmp_path / "build"
    path.mkdir()
    return path


@pytest.fixture
def work_env(work_dir):
    """An environment pointing ansible-base at work_dir, still using the image's ansible.cfg.

    ANSIBLE_HOME then defaults to work_dir/.ansible, so anything installed
    stays inside the test's temporary directory rather than /work/.ansible.
    """
    return clean_env(
        ANSIBLE_BASE_WORK_DIR=str(work_dir),
        ANSIBLE_CONFIG=IMAGE_ANSIBLE_CONFIG,
    )
