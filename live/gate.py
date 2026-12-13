#!/usr/bin/env python3
"""本番 bot の起動前の関門（systemd の ExecStartPre で実行）。通らなければ exit 1 で起動しない。

確認すること:
1. 停止スイッチ /etc/quantdesk/KILL が無い
2. オーナーの承認ファイル /etc/quantdesk/live-approved/<bot>.json があり、root 所有で他人が書けない
3. live/limits.yaml の上限が 0 でなく、承認ファイルの上限が limits.yaml を超えない
4. bot の manifest.yaml に guarantor（損失の上限を保証する仕組み）がある
"""
import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def fail(msg):
    print(f"live gate: 起動できません：{msg}", file=sys.stderr)
    sys.exit(1)


def load_yaml(p):
    out = {}
    for line in p.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" in line and not line.endswith(":"):
            k, v = line.split(":", 1)
            v = v.strip()
            try:
                out[k.strip()] = float(v)
            except ValueError:
                out[k.strip()] = v
    return out


def main(bot):
    if Path("/etc/quantdesk/KILL").exists():
        fail("停止スイッチ /etc/quantdesk/KILL がある")
    ap = Path(f"/etc/quantdesk/live-approved/{bot}.json")
    if not ap.exists():
        fail(f"承認ファイル {ap} が無い（オーナーが作る）")
    st = ap.stat()
    if st.st_uid != 0 or st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        fail("承認ファイルは root 所有で、他人が書けないこと")
    appr = json.loads(ap.read_text())
    lim = load_yaml(ROOT / "limits.yaml")
    for k in ("X_total_at_risk_usd", "x_per_tx_usd", "n_daily_loss_usd"):
        if not lim.get(k):
            fail(f"live/limits.yaml の {k} が 0")
        if float(appr.get(k, 1e18)) > lim[k]:
            fail(f"承認ファイルの {k} が live/limits.yaml を超えている")
    man = ROOT / "bots" / bot / "manifest.yaml"
    if not man.exists() or "guarantor:" not in man.read_text():
        fail("manifest.yaml に guarantor が無い")
    print(f"live gate: {bot} OK")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        fail("使い方: gate.py <bot>")
    main(sys.argv[1])
