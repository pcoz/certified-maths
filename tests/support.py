"""Where the repository is, and the environment for the tests that start a Python process.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.
"""
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def python_env(**extra):
    env = dict(os.environ)
    env.pop("CERTIFIED_MATHS_HOME", None)
    env.update(extra)
    return env
