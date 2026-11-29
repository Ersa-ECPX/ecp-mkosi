"""Importing a module here registers its providers."""
import importlib
import pkgutil


def load():
    for m in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{m.name}")
