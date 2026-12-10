"""Helpers shared by the ansible-base image tests.

Covers running commands inside the image and building small local artifacts (a
Python wheel, an Ansible collection and an Ansible role) for install_deps to
install, so none of the tests need PyPI or Ansible Galaxy.
"""

import base64
import hashlib
import os
import pathlib
import subprocess
import tarfile
import zipfile

ENTRYPOINT = "/work/bin/entrypoint"
INSTALL_DEPS = "/work/bin/install_deps"
ENV_SETUP = "/work/bin/env_setup"
ENV_VAULT = "/work/bin/env_vault"
IMAGE_ANSIBLE_CONFIG = "/work/ansible.cfg"

COLLECTION_NAMESPACE = "abtest"
COLLECTION_NAME = "sample"
COLLECTION_VERSION = "1.0.0"
COLLECTION_ROLE = f"{COLLECTION_NAMESPACE}.{COLLECTION_NAME}.hello"
COLLECTION_ROLE_MESSAGE = "hello from collection"

ROLE_NAME = "abtest_role"
ROLE_MESSAGE = "hello from role"

WHEEL_PACKAGE = "abtest_pkg"
WHEEL_DIST = "abtest-pkg"
WHEEL_VERSION = "1.0.0"
WHEEL_VALUE = 42


def run(args, env=None, cwd=None):
    """Run a command to completion, capturing its output as text, without raising on failure."""
    return subprocess.run(args, env=env, cwd=cwd, capture_output=True, text=True, check=False)


def run_ok(args, env=None, cwd=None):
    """Run a command and fail the test, showing its output, if it exits non-zero."""
    result = run(args, env=env, cwd=cwd)
    assert result.returncode == 0, describe(args, result)
    return result


def describe(args, result):
    """Format a command's exit code and output for an assertion message."""
    return (
        f"{args} exited {result.returncode}\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )


def clean_env(**overrides):
    """Return the current environment without any ANSIBLE* variables, plus the given overrides.

    Tests start from this so each one controls exactly which ansible-base and
    ansible settings are in play, rather than inheriting them from the runner.
    """
    env = {key: value for key, value in os.environ.items() if not key.startswith("ANSIBLE")}
    env.update(overrides)
    return env


def debug_tasks_yaml(message):
    """Return a tasks file that prints the given message with the debug module."""
    return f"- name: Print message\n  ansible.builtin.debug:\n    msg: {message}\n"


def build_collection(dest_dir: pathlib.Path) -> pathlib.Path:
    """Build a collection tarball holding one role that prints COLLECTION_ROLE_MESSAGE."""
    collection_dir = dest_dir / COLLECTION_NAMESPACE / COLLECTION_NAME

    # Scaffold the collection and add the role to it
    run_ok(
        [
            "ansible-galaxy",
            "collection",
            "init",
            f"{COLLECTION_NAMESPACE}.{COLLECTION_NAME}",
            "--init-path",
            str(dest_dir),
        ]
    )
    tasks_dir = collection_dir / "roles" / "hello" / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    (tasks_dir / "main.yml").write_text(debug_tasks_yaml(COLLECTION_ROLE_MESSAGE))

    # Package it as a tarball for ansible-galaxy to install from
    run_ok(
        [
            "ansible-galaxy",
            "collection",
            "build",
            str(collection_dir),
            "--output-path",
            str(dest_dir),
        ]
    )
    return dest_dir / f"{COLLECTION_NAMESPACE}-{COLLECTION_NAME}-{COLLECTION_VERSION}.tar.gz"


def build_role(dest_dir: pathlib.Path) -> pathlib.Path:
    """Build a role tarball whose only task prints ROLE_MESSAGE."""
    role_dir = dest_dir / "localrole"
    tarball = dest_dir / "localrole.tar.gz"

    # Write the role's tasks and the metadata ansible-galaxy expects
    (role_dir / "tasks").mkdir(parents=True)
    (role_dir / "meta").mkdir()
    (role_dir / "tasks" / "main.yml").write_text(debug_tasks_yaml(ROLE_MESSAGE))
    (role_dir / "meta" / "main.yml").write_text(
        "galaxy_info:\n"
        "  author: test\n"
        "  description: test\n"
        "  license: MIT\n"
        '  min_ansible_version: "2.9"\n'
        "  platforms: []\n"
        "dependencies: []\n"
    )

    # Package it with the role directory at the top of the archive
    with tarfile.open(tarball, "w:gz") as archive:
        archive.add(role_dir, arcname=role_dir.name)
    return tarball


def wheel_record_line(name, data):
    """Return a wheel RECORD entry for a file: its name, sha256 digest and size."""
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(data)}"


def build_wheel(dest_dir: pathlib.Path) -> pathlib.Path:
    """Build a minimal pure-Python wheel whose package exposes VALUE = WHEEL_VALUE.

    Written directly as a zip rather than with a build backend, which would
    need to download setuptools or similar from PyPI.
    """
    dist_info = f"{WHEEL_PACKAGE}-{WHEEL_VERSION}.dist-info"
    wheel_path = dest_dir / f"{WHEEL_PACKAGE}-{WHEEL_VERSION}-py3-none-any.whl"
    files = {
        f"{WHEEL_PACKAGE}/__init__.py": f"VALUE = {WHEEL_VALUE}\n".encode(),
        f"{dist_info}/METADATA": (
            f"Metadata-Version: 2.1\nName: {WHEEL_DIST}\nVersion: {WHEEL_VERSION}\n"
        ).encode(),
        f"{dist_info}/WHEEL": (
            b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
        ),
    }

    # List every file with its hash, then the RECORD itself, which has none
    record_lines = [wheel_record_line(name, data) for name, data in files.items()]
    record_lines.append(f"{dist_info}/RECORD,,")

    # Write the files and RECORD into the wheel archive
    with zipfile.ZipFile(wheel_path, "w") as wheel:
        for name, data in files.items():
            wheel.writestr(name, data)
        wheel.writestr(f"{dist_info}/RECORD", "\n".join(record_lines) + "\n")
    return wheel_path


def galaxy_requirements_yaml(collection_tarball, role_tarball):
    """Return a requirements.yml installing the given local collection and role tarballs."""
    return (
        "collections:\n"
        f"  - name: {collection_tarball}\n"
        "    type: file\n"
        "roles:\n"
        f"  - src: file://{role_tarball}\n"
        f"    name: {ROLE_NAME}\n"
    )
