# Project and settings

## Project

**Project** shows what NeuroFlow found in the project folder:

- **Configuration files:** cameras, frame configurations, agents and workflows, with the names of their entries. *not found* means the file does not exist yet; saving the first entry on the [Config](configuration.md) or [Workflows](workflows.md) page creates it.
- **Recordings:** the `.h5` and `.raw` files in the project folder and its subfolders.
- **System:** the versions of NeuroFlow, openNVE and Python, and the platform. Name them when you report a problem.

**Reload** reads the folder again, for instance after copying recordings or models into it.

The project name at the bottom of the navigation shows its full path when you point at it.

## Settings

The gear at the bottom left opens the settings:

- **Theme:** light, dark, or *system* (follows the operating system).
- **About:** versions.

Settings belong to you, not to the project: they are stored in `settings.json` in your user folder (macOS `~/Library/Application Support/NeuroFlow`, Windows `%APPDATA%\NeuroFlow`, Linux `~/.config/neuroflow`).
