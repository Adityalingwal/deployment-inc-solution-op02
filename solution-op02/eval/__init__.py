"""The suite of checks this repository runs over a run folder.

The modules here are invoked by file path (`python3 solution-op02/eval/
suite.py …`) because the parent folder name is not a valid package name, so
they import each other flat. This file marks the folder as a package for the
tests, which put it on `sys.path` and import the modules by name.
"""
