"""Makes the package importable.

By default the reference package in this folder is used. To run the same tests
against your own implementation, set LANDING_PATH to the folder that contains
your `landing` package (PowerShell):

    $env:LANDING_PATH = "C:/path/to/my_work"
    python -m pytest
"""
import os
import sys

root = os.environ.get("LANDING_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.abspath(root))
