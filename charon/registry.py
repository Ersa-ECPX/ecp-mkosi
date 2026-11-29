"""Providers: one class per way of doing a thing, found by name. A kind says which device.toml field selects its provider."""
from dataclasses import dataclass


class CharonError(Exception):
    pass


@dataclass(frozen=True)
class Kind:
    name: str
    selector: str          # dotted device.toml field whose value names the provider, e.g. "boot.method"
    what: str              # for error messages


class Registry:
    def __init__(self):
        self.kinds = {}
        self.providers = {}

    def kind(self, name, selector, what):
        self.kinds[name] = Kind(name, selector, what)
        self.providers[name] = {}

    def provides(self, kind, name):
        def register(cls):
            if name in self.providers[kind]:
                raise CharonError(f"two providers for {kind} {name!r}")
            self.providers[kind][name] = cls
            return cls
        return register

    def get(self, kind, name):
        known = self.providers[kind]
        if name not in known:
            raise CharonError(f"{self.kinds[kind].what} {name!r} has no provider (known: {', '.join(sorted(known)) or 'none'})")
        return known[name]()


registry = Registry()
registry.kind("boot", "boot.method", "boot.method")
registry.kind("layout", "layout.kind", "layout.kind")
registry.kind("source", "source", "package source")
registry.kind("initrd", "boot.initrd", "boot.initrd")
registry.kind("delivery", "delivery.method", "delivery.method")
registry.kind("test", "test.suites", "test.suites")
