# Offline library maintenance guide

This guide explains how to **download and keep up to date** the Python packages stored in `offline/libraries/`.

Those files are used by `launch-offline-libraries.sh` to install dependencies without PyPI. When the project maintainer updates `requirements.txt`, refresh your local copy of the libraries as described below.

## Folder layout

```
offline/
├── README-OFFLINE.md
├── README-OFFLINE-it.md
└── libraries/          ← put downloaded libraries here (.whl files)
    ├── copykitten-2.1.0-cp38-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
    ├── pillow-13.0.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
    ├── pyusb-1.3.1-py3-none-any.whl
    └── tkinterdnd2-0.5.0-py3-none-any.whl
```

Files must sit **directly** in `offline/libraries/`, not in nested subfolders.

## Prerequisites

- Internet access (only needed on the machine where you run `pip download`)
- Python and `pip` installed
- Use the **same Python version** as the environment where the app will run (e.g. 3.11)

Run all commands below from the **project root**.

## Initial download

Download every dependency listed in `requirements.txt`, including transitive ones:

```bash
pip download -r requirements.txt -d offline/libraries
```

Check the result:

```bash
ls -1 offline/libraries/
```

You should see at least one file per direct dependency in `requirements.txt`.

## When requirements change

`requirements.txt` is maintained by the **project maintainer** (for example after you pull a new version from GitHub). You do not need to edit that file yourself.

If dependencies have changed, remove the old libraries and download the new ones:

```bash
rm -f offline/libraries/*
pip download -r requirements.txt -d offline/libraries
```

Then recreate the virtual environment and run the app:

```bash
rm -rf .venv
./launch-offline-libraries.sh
```

If the application starts without errors, your offline libraries match the current project requirements.

## Troubleshooting downloads

| Problem | Likely cause | What to do |
|---------|--------------|------------|
| Empty `offline/libraries/` after download | Wrong working directory or failed command | Run from project root; check `pip` errors |
| Extra library files after an update | Old libraries not removed | Delete `offline/libraries/*` and run `pip download` again |
| App works online (`launch.sh`) but not offline | `offline/libraries/` out of sync with the repo | Pull the latest project files, then refresh the libraries (see above) |

## Related files

| File | Role |
|------|------|
| `requirements.txt` | Dependency list defined by the project maintainer |
| `offline/libraries/` | Local cache installed by the launch script |
| `launch-offline-libraries.sh` | Installs from `offline/libraries/` and runs the app |
| `launch.sh` | Online install from PyPI (does not update `offline/libraries/`) |

