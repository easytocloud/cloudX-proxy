"""Tests for the shared config defaults.

resolve_ssh_defaults() is the single source of truth for the cloudX/vscode
directory preference that cli.py, core.py and setup.py used to each
implement; these tests pin its preference order and that the CLI helper
does not drift from it.
"""

from cloudx_proxy.cli import detect_ssh_defaults
from cloudx_proxy.config import resolve_ssh_defaults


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