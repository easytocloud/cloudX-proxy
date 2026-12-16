import os
import sys
from pathlib import Path

import click

from . import __version__
from .colors import error as color_error
from .colors import format_command, format_hostname, header, info, secondary, success
from .config import (
    DEFAULT_PORT,
    DEFAULT_PROFILE,
    DEFAULT_SSH_KEY,
    MAX_PORT,
    MIN_PORT,
    resolve_ssh_defaults,
    validate_port,
)
from .core import CloudXProxy, configure_logging, logger
from .setup import CloudXSetup


def detect_ssh_defaults() -> tuple[str, str, str]:
    """Detect SSH configuration defaults based on directory existence.

    Returns:
        tuple: (profile, ssh_key, detected_ssh_dir_display)
        - If ~/.ssh/cloudX exists: ("cloudX", "cloudX", "~/.ssh/cloudX")
        - Elif ~/.ssh/vscode exists: ("vscode", "vscode", "~/.ssh/vscode")
        - Else: ("cloudX", "cloudX", "~/.ssh/cloudX") [new default]
    """
    defaults = resolve_ssh_defaults()
    return defaults.profile, defaults.ssh_key, f"~/.ssh/{defaults.ssh_dir.name}"


def prefix_from_command_name() -> str:
    """The host prefix implied by the command name that was invoked.

    On Windows a console script is an .exe, so sys.argv[0] ends in one and a
    bare basename never equals 'cloudX-proxy' - every Windows user silently
    got the lowercase prefix whichever command they typed. Compare the stem.

    Returns:
        str: 'cloudX' when invoked as cloudX-proxy, otherwise 'cloudx'
    """
    stem = os.path.splitext(os.path.basename(sys.argv[0]))[0]
    return 'cloudX' if stem == 'cloudX-proxy' else 'cloudx'


def short_host_name(host: str, host_prefix: str) -> str:
    """Strip '<prefix>-<env>-' off a host entry to get its short name.

    The environment name is used rather than a fixed segment count, because
    environment names may contain hyphens (e.g. 'pre-prod').

    Args:
        host: Full SSH host name (e.g. 'cloudx-pre-prod-web1')
        host_prefix: The '<prefix>-<env>-' string to remove

    Returns:
        str: The short name, or the full host if the prefix doesn't match
    """
    if host.lower().startswith(host_prefix.lower()):
        return host[len(host_prefix):]
    return host


@click.group()
@click.version_option(version=__version__)
def cli():
    """cloudx-proxy - SSH proxy to connect VSCode Remote SSH to EC2 instances using SSM.

This tool enables seamless SSH connections from VSCode to EC2 instances (see https://github.com/easytocloud/cloudX) using AWS Systems Manager,
eliminating the need for direct SSH access or public IP addresses.

\b
Main commands:
\b
  setup     - Configure AWS profile, SSH keys, and SSH configuration
  connect   - Connect to an EC2 instance via SSM
  list      - List configured SSH hosts
  cleanup   - Clean up and reorganize SSH configuration
  migrate   - Migrate from legacy vscode directory to cloudX"""
    pass

@cli.command()
@click.argument('instance_id')
@click.argument('port', type=int, default=DEFAULT_PORT)
@click.option('--profile', default=None, help='AWS profile to use')
@click.option('--region', help='AWS region (default: from profile, or eu-west-1 if not set)')
@click.option('--ssh-key', default=None, help='SSH key name to use')
@click.option('--ssh-config', help='SSH config file to use')
@click.option('--ssh-dir', help='Directory for SSH keys and config')
@click.option('--aws-env', help='AWS environment directory (default: ~/.aws, use name of directory in ~/.aws/aws-envs/)')
@click.option('--dry-run', is_flag=True, help='Preview connection workflow without executing')
@click.option('--verbose', '-v', is_flag=True, help='Enable debug-level logging')
def connect(instance_id: str, port: int, profile: str, region: str, ssh_key: str, ssh_config: str, ssh_dir: str, aws_env: str, dry_run: bool, verbose: bool):
    """Connect to an EC2 instance via SSM.

    INSTANCE_ID is the EC2 instance ID to connect to (e.g., i-0123456789abcdef0)

    SSH config location is auto-detected:
    - Uses ~/.ssh/cloudX if it exists (profile=cloudX, ssh-key=cloudX)
    - Falls back to ~/.ssh/vscode if it exists (profile=vscode, ssh-key=vscode)
    - Defaults to ~/.ssh/cloudX otherwise

    \b
    Example usage:
    \b
    cloudx-proxy connect i-0123456789abcdef0 22
    cloudx-proxy connect i-0123456789abcdef0 22 --profile myprofile --region eu-west-1
    cloudx-proxy connect i-0123456789abcdef0 22 --ssh-config ~/.ssh/cloudx/config
    cloudx-proxy connect i-0123456789abcdef0 22 --aws-env prod
    """
    configure_logging(verbose)

    try:
        # Auto-detect defaults from config directory
        default_profile, default_ssh_key, _detected_dir = detect_ssh_defaults()

        # Use detected defaults if options not provided
        if not profile:
            profile = default_profile
        if not ssh_key:
            ssh_key = default_ssh_key

        # Validate instance ID format
        if not CloudXSetup.validate_instance_id(instance_id):
            print(color_error(f"Error: Invalid EC2 instance ID format: {instance_id}"), file=sys.stderr)
            print("Instance IDs must start with 'i-' followed by 8 or 17 hexadecimal characters", file=sys.stderr)
            print("Examples: i-1234567890abcdef0 or i-12345678", file=sys.stderr)
            sys.exit(1)

        # Validate the SSH port before any AWS work: click's type=int only
        # rejects non-numbers, so 0 or 70000 would otherwise reach the AWS
        # CLI and fail there with a less obvious error
        if not validate_port(port):
            print(color_error(f"Error: Invalid SSH port: {port}"), file=sys.stderr)
            print(f"Port must be between {MIN_PORT} and {MAX_PORT}", file=sys.stderr)
            sys.exit(1)

        client = CloudXProxy(
            instance_id=instance_id,
            port=port,
            profile=profile,
            region=region,
            ssh_key=ssh_key,
            ssh_config=ssh_config,
            ssh_dir=ssh_dir,
            aws_env=aws_env,
            dry_run=dry_run
        )

        logger.info(f"cloudx-proxy@{__version__} Connecting to instance {instance_id} on port {port}...")

        if not client.connect():
            sys.exit(1)

    except Exception as e:
        print(color_error(f"Error: {e!s}"), file=sys.stderr)
        sys.exit(1)

@cli.command()
@click.option('--profile', default=DEFAULT_PROFILE, help='AWS profile to use (default: cloudX)')
@click.option('--ssh-key', default=DEFAULT_SSH_KEY, help='SSH key name to use (default: cloudX)')
@click.option('--ssh-config', help='SSH config file to use (default: ~/.ssh/cloudX/config)')
@click.option('--ssh-dir', help='Directory for SSH keys and config (default: ~/.ssh/cloudX)')
@click.option('--aws-env', help='AWS environment directory (default: ~/.aws, use name of directory in ~/.aws/aws-envs/)')
@click.option(
    '--1password',
    # The flag keeps the product's name; the variable behind it is op_* like
    # every other 1Password identifier - see the naming rule in _op.py
    'op_vault',
    # Click's optional-value form: absent -> None, bare -> flag_value,
    # given a value -> that value
    is_flag=False,
    flag_value='Private',
    default=None,
    metavar='[VAULT]',
    help='Use 1Password SSH agent for SSH authentication. Without a value the "Private" vault is used; optionally specify a vault name.'
)
@click.option('--instance', help='EC2 instance ID to set up connection for')
@click.option('--hostname', help='Hostname to use for SSH configuration')
@click.option('--environment', help='cloudX environment (default: from the instance Name tag)')
@click.option('--ssh-host-prefix', help='Prefix for SSH hosts (default: cloudx or cloudX depending on command name)')
@click.option('--yes', 'non_interactive', is_flag=True, help='Non-interactive mode, use default values for all prompts')
@click.option('--dry-run', is_flag=True, help='Preview setup changes without executing')
def setup(profile: str, ssh_key: str, ssh_config: str, ssh_dir: str, aws_env: str, op_vault: str,
          instance: str, hostname: str, environment: str, ssh_host_prefix: str,
          non_interactive: bool, dry_run: bool):
    """Set up AWS profile, SSH keys, and configuration for CloudX.
    
    \b
    This command will:
    \b
    1. Set up AWS profile with credentials
    2. Create or use existing SSH key
    3. Configure SSH for CloudX instances
    4. Check instance setup status
    
    \b
    Example usage:
    \b
    cloudx-proxy setup
    cloudx-proxy setup --profile myprofile --ssh-key mykey
    cloudx-proxy setup --ssh-config ~/.ssh/cloudx/config
    cloudx-proxy setup --1password
    cloudx-proxy setup --1password Work
    cloudx-proxy setup --instance i-0123456789abcdef0 --hostname myserver --yes
    cloudx-proxy setup --instance i-0123456789abcdef0 --hostname myserver --environment dev --yes --dry-run
    """
    try:
        # Determine default prefix based on command name if not provided
        if not ssh_host_prefix:
            ssh_host_prefix = prefix_from_command_name()

        setup = CloudXSetup(
            profile=profile,
            ssh_key=ssh_key,
            ssh_config=ssh_config,
            ssh_dir=ssh_dir,
            aws_env=aws_env,
            op_vault=op_vault,
            instance_id=instance,
            ssh_host_prefix=ssh_host_prefix,
            non_interactive=non_interactive,
            dry_run=dry_run
        )
        
        if dry_run:
            print(f"\n{header('=== cloudX-proxy Setup (DRY RUN) ===')}")
        else:
            print(f"\n{header('=== cloudX-proxy Setup ===')}")
        
        # Report missing tooling up front rather than from inside a
        # ProxyCommand, where the error is easy to miss
        setup.check_prerequisites()

        # Check for migration
        setup.check_and_perform_migration()
        
        # Set up AWS profile
        if not setup.setup_aws_profile():
            sys.exit(1)
        
        # Set up SSH key
        if not setup.setup_ssh_key():
            sys.exit(1)
        
        # Get instance ID first, then fetch tags to auto-populate environment and hostname
        instance_id = instance or setup.prompt("Enter EC2 instance ID (e.g., i-0123456789abcdef0)")

        # Validate instance ID format
        if not CloudXSetup.validate_instance_id(instance_id):
            setup.print_status(
                f"Invalid EC2 instance ID format: {instance_id}",
                False,
                2
            )
            setup.print_status(
                "Instance IDs must start with 'i-' followed by 8 or 17 hexadecimal characters",
                None,
                2
            )
            setup.print_status(
                "Examples: i-1234567890abcdef0 or i-12345678",
                None,
                2
            )
            sys.exit(1)

        # Fetch instance tags to get environment and hostname defaults
        # (skipped under --dry-run, which must not call AWS)
        tag_env, tag_hostname = setup.get_instance_tags(instance_id)

        # Environment: --environment wins, then the Name tag, then the AWS user
        if environment:
            setup.print_status(f"Using provided environment: {environment}", True, 2)
            cloudx_env = environment
        else:
            env_default = tag_env or getattr(setup, 'default_env', None)
            if non_interactive and not env_default:
                setup.print_status("Could not determine the environment", False, 2)
                setup.print_status(
                    "Pass --environment, or tag the instance 'cloudX-{env}-{hostname}'",
                    None,
                    2
                )
                sys.exit(1)
            cloudx_env = setup.prompt("Enter environment", env_default)

        # Reuse the case already in the SSH config so 'Dev' does not create a
        # second section beside an existing 'dev' one
        cloudx_env = setup.resolve_environment_name(cloudx_env)

        # Use --hostname if provided, otherwise use tag-based default
        if hostname:
            # If hostname is explicitly provided, use it directly
            setup.print_status(f"Using provided hostname: {hostname}", True, 2)
        else:
            # Use hostname from tag, or generate default based on instance ID for non-interactive mode
            hostname_default = tag_hostname or (f"instance-{instance_id[-7:]}" if non_interactive else None)
            hostname = setup.prompt("Enter hostname for the instance", hostname_default)

        # Both are written into a Host line, and the hostname default comes
        # from an EC2 tag rather than from the user, so validate before use
        for label, value in (("environment", cloudx_env), ("hostname", hostname)):
            if not CloudXSetup.validate_ssh_name(value):
                setup.print_status(f"Invalid {label}: {value!r}", False, 2)
                setup.print_status(
                    "Use letters, digits, dots, hyphens and underscores only, "
                    "starting with a letter or digit",
                    None,
                    2
                )
                sys.exit(1)

        # Set up SSH config
        if not setup.setup_ssh_config(cloudx_env, instance_id, hostname):
            sys.exit(1)
        
        # Check instance setup status
        if not setup.wait_for_setup_completion(instance_id, hostname, cloudx_env):
            sys.exit(1)
        
    except Exception as e:
        print(f"\n{color_error(f'Error: {e!s}')}", file=sys.stderr)
        sys.exit(1)

@cli.command('list')
@click.option('--ssh-config', help='SSH config file to use (default: ~/.ssh/cloudX/config)')
@click.option('--environment', help='Filter hosts by environment (e.g., dev, prod)')
@click.option('--detailed', is_flag=True, help='Show detailed information including instance IDs')
@click.option('--dry-run', is_flag=True, help='Preview list output format')
def list_hosts(ssh_config: str, environment: str, detailed: bool, dry_run: bool):
    """List configured cloudx-proxy SSH hosts.
    
    This command parses the SSH configuration file and displays all configured cloudx-proxy hosts.
    Hosts are grouped by environment for easier navigation.
    
    \b
    Example usage:
    \b
    cloudx-proxy list
    cloudx-proxy list --environment dev
    cloudx-proxy list --ssh-config ~/.ssh/cloudx/config
    cloudx-proxy list --detailed
    """
    try:
        # Determine SSH config file path. Without --ssh-config, use the same
        # directory-based detection connect and cleanup use.
        config_file = (
            Path(os.path.expanduser(ssh_config))
            if ssh_config
            else resolve_ssh_defaults().ssh_dir / "config"
        )
        
        if dry_run:
            print(f"\n{header('=== cloudX-proxy List (DRY RUN) ===')}\n")
            print(f"[DRY RUN] Would read SSH config from: {config_file}")
            if environment:
                print(f"[DRY RUN] Would filter hosts by environment: {environment}")
            if detailed:
                print("[DRY RUN] Would show detailed information including instance IDs")
            print("[DRY RUN] Would parse SSH configuration and display grouped hosts")
            return
        
        if not config_file.exists():
            print(f"SSH config file not found: {config_file}")
            print("Run 'cloudx-proxy setup' to create a configuration.")
            sys.exit(1)

        # Detect ssh_host_prefix from command name
        ssh_host_prefix = prefix_from_command_name()

        # Use shared parser from CloudXSetup
        setup = CloudXSetup(ssh_config=str(config_file), ssh_host_prefix=ssh_host_prefix)
        config_content = config_file.read_text()
        parsed = setup._parse_ssh_config(config_content)

        # Extract hosts from parsed structure
        environments: dict[str, list[tuple[str, str, str, str | None]]] = {}
        generic_hosts = []

        # Patterns are shown in the preferred spelling whichever command name
        # was typed. A configured host keeps whatever case its owner gave it
        # and is listed under that name; a pattern has no owner, so there is
        # no reason to show 'cloudx-dev-*' to someone who ran cloudX-proxy.
        display_prefix = setup.preferred_host_prefix

        # Add global pattern if present
        if parsed['global']:
            generic_hosts.append((f"{display_prefix}-*", "N/A"))

        # Process each environment
        for env_key, env_data in parsed['environments'].items():
            # Use original case name for display, fallback to key if not present
            display_name = env_data.get('name', env_key)

            # Add environment pattern to generic hosts. Environments with no
            # hosts of their own appear here and nowhere else, since the
            # listing below is built from host entries.
            generic_hosts.append((f"{display_prefix}-{display_name}-*", "N/A"))

            # Filter by environment if specified
            if environment and env_key.lower() != environment.lower():
                continue

            host_prefix = f"{ssh_host_prefix}-{display_name}-"

            # Parse host entries from environment lines
            current_host = None
            current_instance_id = None
            current_comment = None

            for line in env_data['lines']:
                if line.startswith('Host ') and '*' not in line:
                    # Save previous host if exists
                    if current_host:
                        short_name = short_host_name(current_host, host_prefix)
                        if display_name not in environments:
                            environments[display_name] = []
                        environments[display_name].append((current_host, short_name, current_instance_id or "N/A", current_comment))

                    # Extract hostname and inline comment
                    host_part = line.replace('Host ', '', 1).strip()
                    if '#' in host_part:
                        current_host = host_part.split('#')[0].strip()
                        current_comment = host_part.split('#', 1)[1].strip()
                    else:
                        current_host = host_part
                        current_comment = None
                    current_instance_id = None
                elif current_host and 'HostName' in line:
                    # Extract instance ID
                    current_instance_id = line.split()[-1].strip()

            # Don't forget the last host
            if current_host:
                short_name = short_host_name(current_host, host_prefix)
                if display_name not in environments:
                    environments[display_name] = []
                environments[display_name].append((current_host, short_name, current_instance_id or "N/A", current_comment))
        
        # Display results
        if not environments and not generic_hosts:
            print("No cloudx-proxy hosts configured.")
            print("Run 'cloudx-proxy setup' to configure a host.")
            return
            
        # Print header
        print(f"\n{header('=== cloudX-proxy Configured Hosts ===')}\n")

        # Print generic patterns if any and detailed mode
        if generic_hosts and detailed:
            print(info("Generic Patterns:"))
            for hostname, _instance_id in generic_hosts:
                print(f"  {format_hostname(hostname)}")
            print()

        # Print environments and hosts
        for env, hosts in sorted(environments.items()):
            print(info(f"Environment: {env}"))
            for hostname, name, instance_id, comment in sorted(hosts, key=lambda x: x[1]):
                # Build the output line with instance ID and optional comment in brackets
                bracket_content = f"{hostname}, {instance_id}, {comment}" if comment else f"{hostname}, {instance_id}"
                print(f"  {name} {secondary(f'({bracket_content})')}")
            print()

        # Print usage hint
        print(info("Usage:"))
        print(f"  Connect with SSH:  {format_command('ssh <hostname>')}")
        print("  Connect with VSCode: Use Remote Explorer in VSCode")
        
    except Exception as e:
        print(color_error(f"Error: {e!s}"), file=sys.stderr)
        sys.exit(1)

@cli.command()
@click.option('--target-dir', help='Target directory for migration (default: ~/.ssh/cloudX)')
@click.option('--dry-run', is_flag=True, help='Preview migration without executing')
def migrate(target_dir: str, dry_run: bool):
    """Migrate from legacy vscode directory to cloudX.

    This command moves the configuration from ~/.ssh/vscode to ~/.ssh/cloudX
    (or another specified directory) and updates ~/.ssh/config.
    """
    try:
        setup = CloudXSetup(dry_run=dry_run)

        target_path = Path(os.path.expanduser(target_dir)) if target_dir else None

        if setup.migrate_to_cloudx(target_path):
            print(f"\n{success('Migration completed successfully!')}")
        else:
            sys.exit(1)

    except Exception as e:
        print(color_error(f"Error: {e!s}"), file=sys.stderr)
        sys.exit(1)

@cli.command()
@click.option('--ssh-config', default=None, help='SSH config file to use')
@click.option('--ssh-host-prefix', help='Prefix for SSH hosts (default: cloudx or cloudX depending on command name)')
@click.option('--dry-run', is_flag=True, help='Preview cleanup without executing')
def cleanup(ssh_config: str, ssh_host_prefix: str, dry_run: bool):
    """Clean up and reorganize SSH configuration file.

    This command:
    - Removes duplicate environment and host entries
    - Reorganizes the config with proper structure and ASCII banners
    - Writes the file completely fresh (full rewrite)
    - Auto-detects SSH config location and matching ssh-host-prefix

    SSH config location is auto-detected:
    - Uses ~/.ssh/cloudX/config if ~/.ssh/cloudX exists
    - Falls back to ~/.ssh/vscode/config if ~/.ssh/vscode exists
    - Defaults to ~/.ssh/cloudX/config otherwise

    SSH host prefix is auto-detected from command name:
    - If invoked as 'cloudX-proxy cleanup', uses 'cloudX' prefix
    - If invoked as 'cloudx-proxy cleanup', uses 'cloudx' prefix

    \b
    Example usage:
    \b
    cloudx-proxy cleanup
    cloudX-proxy cleanup
    cloudx-proxy cleanup --ssh-config ~/.ssh/cloudx/config
    cloudx-proxy cleanup --dry-run
    """
    try:
        # Auto-detect SSH config location if not provided
        if not ssh_config:
            _default_profile, _default_ssh_key, detected_dir = detect_ssh_defaults()
            ssh_config = f"{detected_dir}/config"

        # Determine default prefix based on command name if not provided
        if not ssh_host_prefix:
            ssh_host_prefix = prefix_from_command_name()

        setup = CloudXSetup(ssh_config=ssh_config, ssh_host_prefix=ssh_host_prefix, dry_run=dry_run)

        if setup.cleanup_config():
            print(f"\n{success('Cleanup completed successfully!')}")
        else:
            sys.exit(1)

    except Exception as e:
        print(color_error(f"Error: {e!s}"), file=sys.stderr)
        sys.exit(1)

if __name__ == '__main__':
    cli()
