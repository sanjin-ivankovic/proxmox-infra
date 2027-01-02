# Contributing to Proxmox Infrastructure

Thank you for your interest in contributing! This project is a portfolio
demonstration of infrastructure-as-code best practices using OpenTofu and
Ansible for Proxmox homelab management. While it's primarily a personal
project, I welcome contributions that improve documentation, fix bugs, or
enhance the overall quality.

## Table of Contents

- [How Can I Contribute?](#how-can-i-contribute)
- [Development Setup](#development-setup)
- [Contribution Workflow](#contribution-workflow)
- [Style Guidelines](#style-guidelines)
- [Commit Message Conventions](#commit-message-conventions)
- [Testing Requirements](#testing-requirements)
- [License](#license)

## How Can I Contribute?

### Reporting Issues

If you find a bug, documentation error, or have a suggestion:

1. **Check existing issues** to avoid duplicates
2. **Create a new issue** with:
   - Clear, descriptive title
   - Detailed description of the problem or suggestion
   - Steps to reproduce (for bugs)
   - Expected vs actual behavior
   - Environment details (if applicable)

### Suggesting Enhancements

Enhancement suggestions are welcome! Please provide:

- **Use case**: Why this enhancement would be useful
- **Proposed solution**: How you envision it working
- **Alternatives**: Any alternative approaches you've considered

### Merge Requests

I welcome merge requests for:

- Documentation improvements
- Bug fixes
- Ansible role enhancements
- OpenTofu module improvements
- CI/CD improvements

## Development Setup

### Prerequisites

- OpenTofu >= 1.10.0
- Ansible >= 2.15
- `ansible-lint`
- `yamllint`
- `markdownlint-cli2`
- `shellcheck`
- `gitleaks`
- `pre-commit`
- `molecule` and Docker (role tests)
- Python 3.x (for dynamic inventory scripts)

### Local Environment

```bash
# Clone the repository
git clone <repo-url>
cd proxmox-infra

# Install pre-commit hooks
cd ansible && make setup

# Install the Ansible collections (from GitHub)
cd ansible && make update-roles

# Validate Ansible playbooks
cd ansible && make lint

# Initialize OpenTofu
cd terraform/lxc && make init
```

## Contribution Workflow

1. **Create a feature branch**

   ```bash
   git checkout -b feat/short-description
   ```

2. **Make your changes**
   - Follow existing patterns and conventions
   - Update documentation if needed
   - Test your changes locally

3. **Validate your changes**

   ```bash
   # Lint Ansible playbooks
   cd ansible && make lint

   # Format, check
   cd terraform/<project> && make fmt
   cd terraform/<project> && make validate

   # Plan
   cd terraform/<project> && make plan
   ```

4. **Commit with meaningful messages** (see [Commit
   Conventions](#commit-message-conventions))

5. **Push the branch**

   ```bash
   git push origin feat/short-description
   ```

6. **Open a Merge Request**
   - Reference any related issues
   - Describe what changed and why
   - Include plan output for OpenTofu changes

## Style Guidelines

### OpenTofu

- Use `tofu fmt` (`make fmt`) for consistent formatting
- Pin provider versions in each unit's `providers.tf` and each module's
  `versions.tf`
- Use variables with descriptions and type constraints
- Use locals for computed values
- Follow the module structure in each project directory

### Ansible

- Follow idempotent design principles
- Use `ansible-lint` with the production profile
- Organize with roles for reusable configurations
- Use `group_vars` and `host_vars` for environment-specific configs
- Keep secrets in HashiCorp Vault (`docs/VAULT.md`), read through `kv_<service>`
- Use tags for flexible task execution

### Shell Scripts

- Use `shellcheck` for validation
- Write modular scripts with functions
- Include comments for each major section
- Validate all inputs
- Use `trap` for error handling and cleanup

### Documentation

- Use Markdown for all documentation
- Include code examples where helpful
- Update the main README if adding significant features
- Keep line length reasonable (~80 characters max)
- Use proper headings hierarchy

## Commit Message Conventions

Follow conventional commit format:

```text
<type>(<scope>): <subject>

<body>

<footer>
```

### Types

- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `refactor`: Code refactoring
- `chore`: Maintenance tasks
- `test`: Testing improvements
- `ci`: CI/CD changes
- `build`: Build system changes

### Examples

```text
feat(ansible): add Docker role for LXC containers

- Create role for Docker CE installation
- Add handler for Docker service restart
- Support configurable storage driver
```

```text
fix(terraform): correct LXC memory allocation

The memory parameter was set in bytes instead of MB,
causing OOM kills on container startup.
```

```text
chore(ansible): update collection versions

Raise the community.general and community.docker
ranges to the current releases.
```

## Testing Requirements

Before submitting an MR:

1. **Validate Ansible** (lint, yamllint, syntax check)

   ```bash
   cd ansible && make validate
   ```

2. **Test changed roles** that have a Molecule scenario

   ```bash
   cd ansible && make molecule-scenario S=<role>
   ```

3. **Validate OpenTofu**

   ```bash
   cd terraform/<project> && make validate
   ```

4. **Check shell scripts**

   ```bash
   pre-commit run shellcheck --all-files
   ```

5. **Update documentation** if you changed:
   - Role variables
   - OpenTofu variables
   - Infrastructure architecture
   - Prerequisites

## License

By contributing, you agree that your contributions will be licensed under the
MIT License.
