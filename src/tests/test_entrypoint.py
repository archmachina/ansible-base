"""Tests for the image entrypoint and the env_setup script it sources."""

from support import (
    ENTRYPOINT,
    ENV_SETUP,
    ROLE_NAME,
    build_role,
    clean_env,
    describe,
    run,
    run_ok,
)

ENV_SETUP_VARS = [
    "ANSIBLE_BASE_WORK_DIR",
    "ANSIBLE_HOME",
    "ANSIBLE_CONFIG",
    "ANSIBLE_BASE_VENV_DIR",
]


def env_setup_values(env):
    """Source env_setup under the given environment and return the variables it exports."""
    printf_args = " ".join(f'"${name}"' for name in ENV_SETUP_VARS)
    script = f". {ENV_SETUP} && printf '%s\\n' {printf_args}"
    result = run_ok(["bash", "-c", script], env=env)

    return dict(zip(ENV_SETUP_VARS, result.stdout.splitlines()))


class TestEnvSetup:
    """Checks the defaults env_setup applies and that it keeps caller overrides."""

    def test_defaults(self):
        """With nothing set, everything is rooted at /work."""
        values = env_setup_values(clean_env())

        assert values == {
            "ANSIBLE_BASE_WORK_DIR": "/work",
            "ANSIBLE_HOME": "/work/.ansible",
            "ANSIBLE_CONFIG": "/work/ansible.cfg",
            "ANSIBLE_BASE_VENV_DIR": "/work/env",
        }

    def test_work_dir_override_moves_derived_paths(self):
        """Overriding the work dir moves every path derived from it."""
        values = env_setup_values(clean_env(ANSIBLE_BASE_WORK_DIR="/srv/app"))

        assert values == {
            "ANSIBLE_BASE_WORK_DIR": "/srv/app",
            "ANSIBLE_HOME": "/srv/app/.ansible",
            "ANSIBLE_CONFIG": "/srv/app/ansible.cfg",
            "ANSIBLE_BASE_VENV_DIR": "/srv/app/env",
        }

    def test_explicit_values_kept(self):
        """Values the caller already set are left as they are."""
        env = clean_env(ANSIBLE_HOME="/opt/ansible", ANSIBLE_CONFIG="/opt/ansible.cfg")
        values = env_setup_values(env)

        assert values["ANSIBLE_HOME"] == "/opt/ansible"
        assert values["ANSIBLE_CONFIG"] == "/opt/ansible.cfg"


class TestEntrypoint:
    """Checks the entrypoint runs its command correctly and applies the image's config."""

    def test_passes_arguments_through_intact(self):
        """Arguments reach the command unchanged, including ones with spaces."""
        check_args = "import sys; sys.exit(0 if sys.argv[1:] == ['a b', 'c'] else 1)"

        run_ok([ENTRYPOINT, "python3", "-c", check_args, "a b", "c"], env=clean_env())

    def test_returns_command_exit_code(self):
        """The command's exit code is the entrypoint's exit code."""
        result = run([ENTRYPOINT, "sh", "-c", "exit 3"], env=clean_env())

        assert result.returncode == 3

    def test_fails_without_command(self):
        """Running with no command is an error rather than a silent success."""
        result = run([ENTRYPOINT], env=clean_env())

        assert result.returncode != 0

    def test_applies_image_ansible_config(self):
        """Through the entrypoint, ansible uses /work/ansible.cfg.

        /work is world-writable, so ansible ignores an ansible.cfg found there
        through the current directory; only the ANSIBLE_CONFIG env_setup
        exports makes it apply.
        """
        result = run_ok(
            [ENTRYPOINT, "ansible-config", "dump", "--only-changed"],
            env=clean_env(),
            cwd="/work",
        )

        assert "CONFIG_FILE() = /work/ansible.cfg" in result.stdout
        assert "DEFAULT_TIMEOUT(/work/ansible.cfg) = 30" in result.stdout

    def test_ansible_config_is_valid(self):
        """ansible.cfg has no keys or sections this ansible-core doesn't recognise."""
        run_ok([ENTRYPOINT, "ansible-config", "validate"], env=clean_env())

    def test_skips_install_deps_by_default(self, work_dir, work_env):
        """Without ANSIBLE_BASE_INSTALL_DEPS=1, requirements files are left alone."""
        (work_dir / "requirements.txt").write_text("/nonexistent/package.whl\n")

        run_ok([ENTRYPOINT, "true"], env=work_env)

    def test_install_deps_runs_before_command(self, work_dir, work_env, build_dir):
        """With ANSIBLE_BASE_INSTALL_DEPS=1, dependencies are installed before the command runs."""
        role_tarball = build_role(build_dir)

        # Ask for a local role, then list roles from the command the entrypoint runs
        (work_dir / "requirements.yml").write_text(
            f"roles:\n  - src: file://{role_tarball}\n    name: {ROLE_NAME}\n"
        )
        work_env["ANSIBLE_BASE_INSTALL_DEPS"] = "1"
        result = run_ok([ENTRYPOINT, "ansible-galaxy", "role", "list"], env=work_env)

        assert ROLE_NAME in result.stdout

    def test_install_deps_failure_stops_command(self, work_dir, work_env):
        """If installing dependencies fails, the entrypoint fails without running the command."""
        marker = work_dir / "command-ran"

        # Point at a package that can't be installed, then try a command that leaves a marker
        (work_dir / "requirements.txt").write_text("/nonexistent/package.whl\n")
        work_env["ANSIBLE_BASE_INSTALL_DEPS"] = "1"
        result = run([ENTRYPOINT, "touch", str(marker)], env=work_env)

        assert result.returncode != 0, describe("entrypoint", result)
        assert not marker.exists()
