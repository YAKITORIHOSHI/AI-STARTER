"""Environment for programs launched outside the PyInstaller bundle."""

import os
import sys


def runtime_environment():
    env = os.environ.copy()
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        # Earlier update restarts could leave the bundle in the saved path too.
        bundle = getattr(sys, "_MEIPASS", None)
        original = env.pop("LD_LIBRARY_PATH_ORIG", "").split(os.pathsep)
        paths = [path for path in original if path and os.path.normpath(path) != bundle]
        if paths:
            env["LD_LIBRARY_PATH"] = os.pathsep.join(paths)
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env
