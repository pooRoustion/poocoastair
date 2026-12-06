# -*- coding: utf-8 -*-
"""stairtools - pure logic helpers for the PooCoastAir pyRevit extension.

Everything in this package is deliberately free of Revit API imports so it
can be unit tested outside Revit (CPython 3) while still running under
IronPython 2.7 inside pyRevit. Keep the code py2/py3 compatible: no
f-strings, no walrus operator, no type hints.
"""

__version__ = "0.3.1"
__all__ = ["convert", "params", "csvio"]
