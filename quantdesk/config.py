from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import yaml

from . import __version__


def load_config(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["_path"] = str(path)
    cfg["_root"] = str(Path(path).resolve().parent.parent)
    return cfg


def release_id(cfg: dict, bot: str) -> str:
    """Code version + strategy config + instrument specs, hashed together (section 10)."""
    s = cfg["strategies"][bot]
    syms = sorted({v for k, v in s.items() if k in ("symbol", "spot", "perp", "a", "b")})
    payload = {
        "code": __version__,
        "tag": cfg["desk"].get("release_tag"),
        "strategy": s,
        "instruments": {k: cfg["instruments"][k] for k in syms if k in cfg["instruments"]},
        "execution": cfg["execution"],
    }
    h = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:10]
    return f"{bot}@{__version__}-{h}"


def with_overrides(cfg: dict, bot: str | None = None, **params) -> dict:
    c = copy.deepcopy(cfg)
    if bot:
        c["strategies"][bot].update(params)
    return c


def only_bots(cfg: dict, bots: list[str]) -> dict:
    c = copy.deepcopy(cfg)
    for name, s in c["strategies"].items():
        s["enabled"] = name in bots
    return c
