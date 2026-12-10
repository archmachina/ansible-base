"""Tests for running Ansible itself in the image: ad-hoc commands, playbooks and vault."""

import pytest

from support import ENTRYPOINT, ENV_VAULT, clean_env, describe, run, run_ok

VAULT_SECRET = "secret-value"

# Passwords env_vault must hand to ansible unchanged, including ones an
# unquoted shell expansion would alter (collapsed whitespace, glob matches)
VAULT_PASSWORDS = ["simplepass", "two  spaces", "star*glob", "dollar$HOME"]


def vault_vars_file(work_dir, password):
    """Write a vars file holding VAULT_SECRET encrypted with password, and return its path.

    It's encrypted from a plain password file rather than env_vault, so a
    password env_vault mangles can't still round-trip by being mangled the
    same way on both sides.
    """
    password_file = work_dir / "vault-pass"
    vars_file = work_dir / "vault-vars.yml"

    # Encrypt the secret into a vars file using the exact password
    password_file.write_text(f"{password}\n")
    result = run_ok(
        [
            "ansible-vault",
            "encrypt_string",
            "--vault-password-file",
            str(password_file),
            "--name",
            "vault_secret",
            VAULT_SECRET,
        ],
        env=clean_env(),
    )
    vars_file.write_text(result.stdout)
    return vars_file


def vault_playbook(work_dir, vars_file):
    """Write a playbook asserting the vaulted variable decrypts to VAULT_SECRET, and return its path."""
    playbook = work_dir / "vault-playbook.yml"
    playbook.write_text(
        "- hosts: localhost\n"
        "  gather_facts: false\n"
        f"  vars_files: [{vars_file}]\n"
        "  tasks:\n"
        "    - name: Check the vaulted variable decrypted\n"
        "      ansible.builtin.assert:\n"
        f"        that: vault_secret == '{VAULT_SECRET}'\n"
    )
    return playbook


class TestAnsible:
    """Checks ansible runs against localhost through the entrypoint."""

    def test_gathers_local_facts(self):
        """The setup module can gather facts from localhost."""
        run_ok([ENTRYPOINT, "ansible", "-m", "setup", "localhost"], env=clean_env())

    def test_runs_playbook(self, work_dir):
        """A playbook can run tasks on localhost and write files with them."""
        output_file = work_dir / "output.txt"
        playbook = work_dir / "playbook.yml"

        # Write a playbook that templates a variable into a file
        playbook.write_text(
            "- hosts: localhost\n"
            "  gather_facts: false\n"
            "  vars:\n"
            "    greeting: hello from playbook\n"
            "  tasks:\n"
            "    - name: Write greeting\n"
            "      ansible.builtin.copy:\n"
            "        content: '{{ greeting }}'\n"
            f"        dest: {output_file}\n"
        )

        run_ok([ENTRYPOINT, "ansible-playbook", str(playbook)], env=clean_env())

        assert output_file.read_text() == "hello from playbook"


class TestEnvVault:
    """Checks env_vault hands VAULT_PASS to ansible-vault exactly, and refuses an empty one."""

    @pytest.mark.parametrize("password", VAULT_PASSWORDS)
    def test_prints_password_verbatim(self, work_dir, password):
        """env_vault prints VAULT_PASS exactly, whatever characters it contains.

        Runs from a directory holding a file the glob password would match,
        so an unquoted expansion would visibly change it.
        """
        (work_dir / "starXglob").touch()

        result = run_ok([ENV_VAULT], env=clean_env(VAULT_PASS=password), cwd=work_dir)

        assert result.stdout == f"{password}\n"

    @pytest.mark.parametrize("password", VAULT_PASSWORDS)
    def test_playbook_decrypts_with_env_vault(self, work_dir, password):
        """A playbook using env_vault as its password file decrypts vaulted variables."""
        vars_file = vault_vars_file(work_dir, password)
        playbook = vault_playbook(work_dir, vars_file)
        (work_dir / "starXglob").touch()

        run_ok(
            [ENTRYPOINT, "ansible-playbook", "--vault-password-file", ENV_VAULT, str(playbook)],
            env=clean_env(VAULT_PASS=password),
            cwd=work_dir,
        )

    def test_wrong_password_fails(self, work_dir):
        """A playbook fails when VAULT_PASS doesn't match the password the vars were encrypted with."""
        vars_file = vault_vars_file(work_dir, "rightpass")
        playbook = vault_playbook(work_dir, vars_file)

        result = run(
            [ENTRYPOINT, "ansible-playbook", "--vault-password-file", ENV_VAULT, str(playbook)],
            env=clean_env(VAULT_PASS="wrongpass"),
        )

        assert result.returncode != 0, describe("ansible-playbook", result)

    @pytest.mark.parametrize("overrides", [{}, {"VAULT_PASS": ""}], ids=["unset", "empty"])
    def test_fails_without_password(self, overrides):
        """env_vault fails rather than printing an empty password."""
        result = run([ENV_VAULT], env=clean_env(**overrides))

        assert result.returncode != 0
        assert result.stdout == ""
