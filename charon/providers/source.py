"""Package sources selected by each package or group's source field."""
from ..registry import registry


@registry.provides("source", "tumbleweed")
class Tumbleweed:
    note = None


@registry.provides("source", "ecp")
class Ecp:
    note = "Compiled by tools/build/build-rpms from Ersa-ECPX/packages"


@registry.provides("source", "local")
class Local:
    note = "Built into mkosi.packages/ by their own scripts"


@registry.provides("source", "community")
class Community:
    note = "A third-party repository named by the layer's mkosi.sandbox/etc/zypp/repos.d/; not signed or built by us"
