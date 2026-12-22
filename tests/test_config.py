"""Tests for the shared config defaults and the connect-path validation.

resolve_ssh_defaults() is the single source of truth for the cloudX/vscode
directory preference that cli.py, core.py and setup.py used to each
implement; these tests pin its preference order, the port bounds connect
enforces, and that the CLI helper does not drift from the shared resolver.
"""

import pytest
from click.testing import CliRunner

from cloudx_proxy.cli import cli, detect_ssh_defaults
from cloudx_proxy.config import (
    DEFAULT_PORT,
    resolve_config_file,
    resolve_ssh_defaults,
    validate_port,
)


class TestResolveSshDefaults:
    def test_prefers_cloudx_when_both_directories_exist(self, tmp_path):
        (tmp_path / ".ssh" / "cloudX").mkdir(parents=True)
        (tmp_path / ".ssh" / "vscode").mkdir(parents=True)

        defaults = resolve_ssh_defaults(home=tmp_path)

        assert defaults.profile == "cloudX"
        assert defaults.ssh_key == "cloudX"
        assert defaults.ssh_dir == tmp_path / ".ssh" / "cloudX"

    def test_falls_back_to_vscode_when_cloudx_is_absent(self, tmp_path):
        (tmp_path / ".ssh" / "vscode").mkdir(parents=True)

        defaults = resolve_ssh_defaults(home=tmp_path)

        assert (defaults.profile, defaults.ssh_key) == ("vscode", "vscode")
        assert defaults.ssh_dir == tmp_path / ".ssh" / "vscode"

    def test_defaults_to_cloudx_for_a_fresh_install(self, tmp_path):
        # No .ssh directory at all
        defaults = resolve_ssh_defaults(home=tmp_path)

        assert (defaults.profile, defaults.ssh_key) == ("cloudX", "cloudX")
        assert defaults.ssh_dir == tmp_path / ".ssh" / "cloudX"

    def test_cli_detect_ssh_defaults_agrees_with_the_resolver(self, tmp_path, monkeypatch):
        """detect_ssh_defaults() is a thin wrapper; it must not drift."""
        monkeypatch.setenv("HOME", str(tmp_path))
        (tmp_path / ".ssh" / "vscode").mkdir(parents=True)

        profile, ssh_key, display = detect_ssh_defaults()

        assert (profile, ssh_key) == ("vscode", "vscode")
        assert display == "~/.ssh/vscode"


class TestResolveConfigFile:
    def _config(self, home, name):
        path = home / ".ssh" / name / "config"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
        return path

    def test_prefers_cloudx_when_both_configs_exist(self, tmp_path):
        self._config(tmp_path, "vscode")
        cloudx = self._config(tmp_path, "cloudX")

        assert resolve_config_file(home=tmp_path) == cloudx

    def test_cloudx_directory_without_config_does_not_hide_the_legacy_config(self, tmp_path):
        legacy = self._config(tmp_path, "vscode")
        (tmp_path / ".ssh" / "cloudX").mkdir()

        assert resolve_config_file(home=tmp_path) == legacy

    def test_defaults_to_cloudx_when_no_config_exists(self, tmp_path):
        assert resolve_config_file(home=tmp_path) == tmp_path / ".ssh" / "cloudX" / "config"

    def test_list_reads_the_legacy_config(self, tmp_path, monkeypatch):
        monkeypatch.setenv("HOME", str(tmp_path))
        self._config(tmp_path, "vscode")
        (tmp_path / ".ssh" / "cloudX").mkdir()

        result = CliRunner().invoke(cli, ["list"])

        assert "SSH config file not found" not in result.output


class TestValidatePort:
    @pytest.mark.parametrize("port", [1, 22, 2222, 65535])
    def test_valid_ports(self, port):
        assert validate_port(port) is True

    @pytest.mark.parametrize("port", [0, -1, 65536, 100000])
    def test_out_of_range_ports(self, port):
        assert validate_port(port) is False


class TestConnectPortValidation:
    def _run(self, port):
        return CliRunner().invoke(cli, ["connect", "i-0123456789abcdef0", str(port), "--dry-run"])

    @pytest.mark.parametrize("port", ["0", "65536"])
    def test_out_of_range_port_is_rejected_before_any_aws_work(self, port):
        result = self._run(port)

        assert result.exit_code == 1
        assert "Invalid SSH port" in result.output

    def test_a_valid_port_reaches_the_connection_workflow(self):
        result = self._run(str(DEFAULT_PORT))

        assert result.exit_code == 0, result.output
        assert "DRY RUN" in result.output
