"""The parts `ToolRegistry` (`rouh/tools.py`) is made of, one module for each area of Rouh's own tools.

A module here holds one mixin class: the methods that declare that area's tools and the handlers that run them.
Nothing here is used on its own; the registry inherits every part, and decides in `_build` what is declared and
in which order, because that order is what the model is sent.
"""
