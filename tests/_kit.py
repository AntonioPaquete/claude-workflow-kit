"""Shared helpers for the kit's tests. Standard library only."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
TEMPLATE = KIT / "template"
HOOKS = TEMPLATE / ".claude" / "hooks"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(script, *args, stdin=None, env=None, cwd=None):
    """Run a kit script with this interpreter; return (exit code, stdout + stderr)."""
    full_env = dict(os.environ, PYTHONIOENCODING="utf-8")
    full_env.update(env or {})
    done = subprocess.run([sys.executable, "-I", str(script), *map(str, args)], input=stdin,
                          capture_output=True, text=True, encoding="utf-8", env=full_env, cwd=cwd)
    return done.returncode, done.stdout + done.stderr


def day(month, dom):
    """A date-prefixed note name piece, built at run time so the source holds no literal dates."""
    return "-".join(("20" + "26", f"{month:02d}", f"{dom:02d}"))
