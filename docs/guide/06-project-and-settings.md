# Project and settings

## Project

**Project** (Files → Project) shows what NeuroFlow found in the project folder:

- **Configuration files:** cameras, frame configurations, agents and workflows, with the names of their entries. *not found* means the file does not exist yet; saving the first entry on the [Config](configuration.md) or [Workflows](workflows.md) page creates it.
- **Recordings:** the `.h5` and `.raw` files in the project folder and its subfolders.

The versions and the computer are in the [settings](#settings) (About, Computer).

**Reload** reads the folder again, for instance after copying recordings or models into it.

The project name at the bottom of the navigation shows its full path when you point at it.

## Settings

![Settings: the computer](../settings.png)

The gear at the bottom left opens the settings, with a menu on the left:

- **Appearance:** light, dark, or *system* (follows the operating system).
- **About:** the versions of NeuroFlow, openNVE and Python, the platform, the project and the settings file.
- **Computer:** the computer as openNVE sees it:

  ```text
  macOS 27.2.1 (arm64), Python 3.14.10, openNVE 1.3.0 (build 335.2026)
    model       Mac Studio (2025) (Mac16,9)
    processor   Apple M4 Max
    CPU         16 logical CPUs, 16 physical cores, openNVE uses 16
    RAM         48.0 GB
    GPU         Apple M4 Max (40 cores)
    NPU         Apple Neural Engine
    LiteRT      2.4.1: GPU via Metal
  ```

  *model* is the computer: on a Mac the name of “About This Mac” and Apple's identifier (needs openNVE 1.3), on a Raspberry Pi or Kria board the board. *openNVE uses* is the number of CPU threads openNVE takes for `auto` (set `OPENNVE_CPUS` to change it). *LiteRT* shows how `.tflite` models reach the GPU and which NPUs it supports. The copy button copies all of it, for instance for a bug report; the arrows search again after you connect a device. The same as `opennve system` in a terminal.

- **Plugins:** the openNVE plugins. *Installed* shows each with its version, whether it is active or cannot be loaded (with the reason), its package, backends, model files and commands. *Available* lists the plugins openNVE can install (Hailo, Kria DPU) with the command to copy (`opennve plugin install hailo`, in a terminal with the Python of NeuroFlow; restart NeuroFlow afterwards) and its notes; plugins for another operating system say so. The arrows search again.

  ![Settings: plugins](../settings-plugins.png)

- **Compilers:** whether the compilers for [Models → Compile](models.md#compile) are installed: the **Hailo Dataflow Compiler** (`.hef` for Hailo-8L / 8 with version 3.x, Hailo-10H / 15 with 5.x) and **Vitis AI 3.5** (`.xmodel` for the DPU of Kria boards), with version and the Python they are installed in. For a missing compiler it says how to install it and which Pythons were searched. On macOS and Windows it says that the compilers exist only for Linux x86_64. The arrows search again.

  ![Settings: compilers](../settings-compilers.png)

Settings belong to you, not to the project: they are stored in `settings.json` in your user folder (macOS `~/Library/Application Support/NeuroFlow`, Windows `%APPDATA%\NeuroFlow`, Linux `~/.config/neuroflow`).
