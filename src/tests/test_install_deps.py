"""Tests for install_deps, which installs a project's Python and Ansible Galaxy requirements."""

from support import (
    COLLECTION_ROLE,
    COLLECTION_ROLE_MESSAGE,
    ENTRYPOINT,
    INSTALL_DEPS,
    ROLE_MESSAGE,
    ROLE_NAME,
    WHEEL_PACKAGE,
    WHEEL_VALUE,
    build_collection,
    build_role,
    build_wheel,
    describe,
    galaxy_requirements_yaml,
    run,
    run_ok,
)


class TestInstallDeps:
    """Checks install_deps installs from both requirements files and fails when it can't."""

    def test_nothing_to_install(self, work_env):
        """With no requirements files in the work dir, there's nothing to do and it succeeds."""
        run_ok([INSTALL_DEPS], env=work_env)

    def test_installs_python_requirements(self, work_dir, work_env, build_dir):
        """Packages listed in requirements.txt are installed into the image's venv."""
        wheel = build_wheel(build_dir)

        # Install the local wheel through requirements.txt
        (work_dir / "requirements.txt").write_text(f"{wheel}\n")
        run_ok([INSTALL_DEPS], env=work_env)

        # The package is now importable from the image's python
        result = run_ok(["python3", "-c", f"import {WHEEL_PACKAGE}; print({WHEEL_PACKAGE}.VALUE)"])
        assert result.stdout.strip() == str(WHEEL_VALUE)

    def test_installs_collections_and_roles(self, work_dir, work_env, build_dir):
        """Collections and roles in requirements.yml are installed under ANSIBLE_HOME."""
        collection_tarball = build_collection(build_dir)
        role_tarball = build_role(build_dir)

        # Install both from requirements.yml
        (work_dir / "requirements.yml").write_text(
            galaxy_requirements_yaml(collection_tarball, role_tarball)
        )
        run_ok([INSTALL_DEPS], env=work_env)

        # Both landed in the work dir's ANSIBLE_HOME, not the image's /work/.ansible
        ansible_home = work_dir / ".ansible"
        assert (ansible_home / "collections" / "ansible_collections" / "abtest" / "sample").is_dir()
        assert (ansible_home / "roles" / ROLE_NAME).is_dir()

    def test_installed_content_usable_from_playbook(self, work_dir, work_env, build_dir):
        """A playbook run through the entrypoint can use the installed collection and role."""
        collection_tarball = build_collection(build_dir)
        role_tarball = build_role(build_dir)

        # Install both, then write a playbook that uses each of them
        (work_dir / "requirements.yml").write_text(
            galaxy_requirements_yaml(collection_tarball, role_tarball)
        )
        run_ok([INSTALL_DEPS], env=work_env)
        playbook = work_dir / "playbook.yml"
        playbook.write_text(
            "- hosts: localhost\n"
            "  gather_facts: false\n"
            "  roles:\n"
            f"    - {COLLECTION_ROLE}\n"
            f"    - {ROLE_NAME}\n"
        )

        result = run_ok([ENTRYPOINT, "ansible-playbook", str(playbook)], env=work_env)

        assert COLLECTION_ROLE_MESSAGE in result.stdout
        assert ROLE_MESSAGE in result.stdout

    def test_python_requirements_failure(self, work_dir, work_env):
        """A requirements.txt entry that can't be installed makes install_deps fail."""
        (work_dir / "requirements.txt").write_text("/nonexistent/package.whl\n")

        result = run([INSTALL_DEPS], env=work_env)

        assert result.returncode != 0, describe(INSTALL_DEPS, result)

    def test_galaxy_requirements_failure(self, work_dir, work_env):
        """A requirements.yml entry that can't be installed makes install_deps fail."""
        (work_dir / "requirements.yml").write_text(
            "collections:\n  - name: /nonexistent/collection.tar.gz\n    type: file\n"
        )

        result = run([INSTALL_DEPS], env=work_env)

        assert result.returncode != 0, describe(INSTALL_DEPS, result)
