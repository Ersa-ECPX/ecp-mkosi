"""Package sources selected by each package or group's source field."""
from ..registry import registry


@registry.provides("source", "tumbleweed")
class Tumbleweed:
    note = None


@registry.provides("source", "ecp")
class Ecp:
    note = "Compiled by scripts/build-rpms from Ersa-ECPX/packages"


@registry.provides("source", "local")
class Local:
    note = "Built into mkosi.packages/ by their own scripts"
