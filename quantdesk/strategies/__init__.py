from .basis_clip import BasisClip
from .flush_recovery import FlushRecovery
from .pair_spread import PairSpread
from .range_trap import RangeTrap
from .vwap_reclaim import VWAPReclaim

REGISTRY = {
    "range_trap": RangeTrap,
    "vwap_reclaim": VWAPReclaim,
    "basis_clip": BasisClip,
    "pair_spread": PairSpread,
    "flush_recovery": FlushRecovery,
}


def build(cfg: dict, names: list[str] | None = None):
    out = []
    for name, scfg in cfg["strategies"].items():
        if names is not None and name not in names:
            continue
        if names is None and not scfg.get("enabled", True):
            continue
        out.append(REGISTRY[name](scfg, cfg))
    return out
