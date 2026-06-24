# monitor/__init__.py
# Makes 'monitor' a Python package. No imports here — modules are imported
# explicitly in the files that need them to keep dependencies visible. The
# monitor is the measurement layer; it reads session logs written by 'village'
# but is a separate top-level package because they are separate layers.
