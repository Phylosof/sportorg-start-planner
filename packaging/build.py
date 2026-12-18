"""Build a single-file executable of the plugin with PyInstaller.

Run from the repository root: ``python packaging/build.py``.
"""

import os
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    os.chdir(ROOT)
    PyInstaller.__main__.run(
        [
            str(ROOT / "packaging" / "launcher.py"),
            "--name",
            "sportorg-start-planner",
            "--onefile",
            # No console window: SportOrg talks to the plugin over pipes, and
            # the plugin reopens them itself when the windowed build has no
            # sys.stdin/sys.stdout.
            "--windowed",
            "--noconfirm",
            "--clean",
            "--paths",
            str(ROOT),
            "--add-data",
            "{}{}{}".format(ROOT / "start_planner" / "ui.html", os.pathsep, "start_planner"),
        ]
        + sys.argv[1:]
    )


if __name__ == "__main__":
    main()
