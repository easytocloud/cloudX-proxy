# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Context & Documentation

**IMPORTANT**: Before starting any task, consult the detailed documentation in `.ai/context/`:
- [Project Overview](.ai/context/project-overview.md)
- [Architecture](.ai/context/architecture.md)
- [Development & Contributing](.ai/context/development.md)

See also `.ai/roadmap/` for known issues and planned improvements.

## Development Commands

### Building and Installing

```bash
# Install in development mode
pip install -e .

# Build package
python -m build

# Install from built package
pip install dist/cloudx_proxy-*.whl
```

### Testing and Linting

```bash
# Run the test suite
uv run pytest

# Lint (config in pyproject.toml under [tool.ruff])
uv run ruff check cloudx_proxy tests

# Type-check (config in pyproject.toml under [tool.mypy])
uv run mypy cloudx_proxy

# Tests with coverage; CI fails below the fail_under floor in pyproject.toml
uv run pytest --cov=cloudx_proxy --cov-report=term-missing
```

`tests/test_backward_compat.py` pins the behaviour existing installations
depend on; see CONTRIBUTING.md before changing those fixtures.

### Running the Application

The application is designed to be run via `uvx` (from the `uv` package manager):

```bash
# Setup (interactive)
uvx cloudX-proxy setup

# Setup (non-interactive with parameters)
uvx cloudX-proxy setup --profile myprofile --ssh-key mykey --instance i-123456789 --hostname myserver --yes

# Connect (typically called by SSH ProxyCommand, not directly)
uvx cloudX-proxy connect i-123456789 22 --profile myprofile

# List configured hosts
uvx cloudX-proxy list
```

## Development Standards

When working on this codebase, prioritize:
1. **Type safety** - Add complete type hints to new code
2. **Single responsibility** - Keep classes and methods focused
3. **Error handling** - Use specific exceptions with context
4. **Testing** - Write tests for new functionality; run `uv run pytest` and `uv run ruff check`
5. **Security** - Validate all inputs and sanitize subprocess calls

## Release Process

The project uses semantic-release with GitHub Actions:
- **Automatic versioning**: Based on conventional commit messages
- **Release triggers**: Pushes to `main` branch
- **Artifacts**: GitHub releases, PyPI packages, CHANGELOG.md updates

Commit message format affects version bumps:
- `type!:` or a `BREAKING CHANGE:` footer on any type → major version (note: from 0.x this becomes 1.0.0)
- `feat:` → minor version
- `fix:`, `perf:`, `refactor:` → patch version
- `docs:`, `style:`, `test:`, `build:`, `ci:`, `chore:` → no release; they ride along in the next release's changelog
- Dependabot: runtime dependency updates are `fix(deps)` (release), dev-only dependency updates and GitHub Actions updates are `chore(deps-dev)` / `ci(deps)` (no release)
