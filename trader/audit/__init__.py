"""Moved to the top-level `auditor` package (2026-11-29). `trader.audit.X` is an alias of `auditor.X`
(the same module object), so old imports and saved commands keep working."""

import importlib
import importlib.abc
import importlib.util
import sys

_PREFIX = __name__ + "."


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        return importlib.util.spec_from_loader(name, self) if name.startswith(_PREFIX) else None

    def create_module(self, spec):
        m = importlib.import_module("auditor." + spec.name[len(_PREFIX):])
        self._spec = m.__spec__
        return m

    def exec_module(self, module):
        module.__spec__ = self._spec        # the import system overwrote it with the alias spec


sys.meta_path.insert(0, _Alias())
