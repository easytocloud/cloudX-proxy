"""Shared defaults for cloudX-proxy.

Single source of truth for the values that used to be repeated as magic
strings across cli.py, core.py and setup.py: the ~/.ssh directory preference
order, the default profile and key names, the fallback AWS region, and the
SSH port bounds enforced on the connect path.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Fallback AWS region when the profile does not define one.
DEFAULT_REGION = "eu-west-1"

# Directory names under ~/.ssh, in preference order: the current product
# spelling first, the pre-cloudX legacy layout second.
SSH_DIR_PREFERENCE = ("cloudX", "vscode")
DEFAULT_SSH_DIR_NAME = SSH_DIR_PREFERENCE[0]
LEGACY_SSH_DIR_NAME = SSH_DIR_PREFERENCE[1]

# The AWS profile and SSH key name share the directory's name.
DEFAULT_PROFILE = DEFAULT_SSH_DIR_NAME
DEFAULT_SSH_KEY = DEFAULT_SSH_DIR_NAME

# SSH port bounds enforced on the connect path.
DEFAULT_PORT = 22
MIN_PORT = 1
MAX_PORT = 65535


@dataclass(frozen=True)
class SshDefaults:
    """The (profile, ssh_key, ssh_dir) triple for unset --profile/--ssh-key/--ssh-dir.

    Attributes:
        profile: AWS profile name to use
        ssh_key: SSH key name to use
        ssh_dir: Directory under ~/.ssh holding the keys and config
    """

    profile: str
    ssh_key: str
    ssh_dir: Path


def resolve_ssh_defaults(home: str | Path | None = None) -> SshDefaults:
    """Resolve the defaults for an unset --profile, --ssh-key or --ssh-dir.

    Preference order: ~/.ssh/cloudX if it exists, else ~/.ssh/vscode if it
    exists, else ~/.ssh/cloudX for a fresh install. setup, connect and cleanup
    all detect through this one function; list uses resolve_config_file().

    Args:
        home: Absolute home directory to look under; defaults to the user's
            real home. Tests pass a temporary directory.
    """
    root = Path(home) if home is not None else Path(os.path.expanduser("~"))
    ssh_root = root / ".ssh"

    for name in SSH_DIR_PREFERENCE:
        candidate = ssh_root / name
        if candidate.exists():
            return SshDefaults(profile=name, ssh_key=name, ssh_dir=candidate)

    return SshDefaults(
        profile=DEFAULT_SSH_DIR_NAME,
        ssh_key=DEFAULT_SSH_DIR_NAME,
        ssh_dir=ssh_root / DEFAULT_SSH_DIR_NAME,
    )


def resolve_config_file(home: str | Path | None = None) -> Path:
    """Resolve the SSH config file to read when --ssh-config is unset.

    Looks for the config file rather than its directory: ~/.ssh/cloudX can
    exist without a config while the hosts still live in ~/.ssh/vscode/config.
    With no config file anywhere, returns the cloudX path.

    Args:
        home: Absolute home directory to look under; defaults to the user's
            real home. Tests pass a temporary directory.
    """
    root = Path(home) if home is not None else Path(os.path.expanduser("~"))
    candidates = [root / ".ssh" / name / "config" for name in SSH_DIR_PREFERENCE]
    return next((path for path in candidates if path.exists()), candidates[0])


def validate_port(port: int) -> bool:
    """True when port is a valid TCP port (1-65535).

    click's ``type=int`` only rejects non-numbers; 0, negatives and values
    above 65535 would otherwise reach the AWS CLI and fail there with a
    less obvious error.
    """
    return MIN_PORT <= port <= MAX_PORT
