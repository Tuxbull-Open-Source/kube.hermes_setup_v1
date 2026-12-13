# Optional skill installation guides

This directory contains instructions for installing useful skills into Hermes Agent
after the application has been deployed. The guides can be reviewed and then supplied
to the intended Hermes agent as installation prompts.

These are optional, manual post-setup steps. The installer does not execute these
files or install their referenced skill collections automatically.

## Available guides

| Guide | Purpose |
| --- | --- |
| [Matt Pocock skills](matt-pocock-setup.md) | Install the skills from `mattpocock/skills` using the skills CLI, with real-file copies and collision handling that preserves existing skills. |

## Before using a guide

- Review the referenced repository and instructions before allowing installation.
- Verify the destination agent's actual `HERMES_HOME`, active profile and skill store.
  Paths stated in a guide are environment assumptions, not universal defaults.
- Check the required tools and network access in that agent's environment.
- Preserve existing skills and category contents. Do not overwrite conflicting files
  or introduce symlinks when the guide requires real-file copies.
- After installation, verify the installed skills and review any skipped items.

Skill collections are maintained externally and may change independently of this
installer. Inclusion here is not a security review or a guarantee of compatibility.
