#!/usr/bin/env python3
"""手元の無料 LLM（DeepSeek-R1 8B、PC の Ollama を Tailscale 経由）で、ds_・cx_ の単位に「稼ぎ方のラベル」を付ける。

なぜ（12-15 19:20 Opus、オーナー指示「Tailscale の PC の DeepSeek-R1 8B を無料 AI として動かす」）：
- あいかわさんの記事（2026-10-20）：単位にラベル（タイプ・一回きり/継続・相手のコントラクトの状態・競争相手の有無）を
  付けて、ラベルごとの paper→本番→黒字の歩留まりを見ている。清算 117/180 ドル、一回きりが稼ぎの半分、
  放置されたコントラクト・競争なしの歩留まりが高い（66% 対 27%）。
- 8B は unit.py を書くには弱い（記事も「無料モデルは安いけど使えない」寄り）。決まった選択肢から選ぶ分類だけを任せる。
- 判定役は wiki/status/unit_labels.json と runner_ds の成績を突き合わせ、ラベル別の歩留まりで次に作らせる型を決める。
安全：読むのは bots/*/manifest.yaml と README.md だけ。書くのは agents_local/labels.json だけ。送信・鍵・RPC なし。
"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "agents_local" / "labels.json"
CHOICES = {
    "type": ["liquidation", "dex_arb", "backrun", "bridge_lag", "keeper_reward", "claim_or_dust", "scout_only", "other"],
    "persistence": ["one_shot", "slow_refill", "continuous", "unknown"],
    "contract_state": ["active", "legacy", "stopped", "unknown"],
    "competitor": ["none_seen", "present", "unknown"],
    "guarantor": ["atomic_revert", "flashloan_revert", "own_funds", "observe_only", "unknown"],
}
PER_RUN = 12  # 1 回に新しく付けるのは 12 単位まで（PC の負荷）


def cfg():
    d = {}
    for line in (ROOT / "config" / "local_llm.yaml").read_text().splitlines():
        m = re.match(r'^(\w+):\s*"?([^"#]*)"?', line)
        if m:
            d[m.group(1)] = m.group(2).strip()
    return d


def ask(url, model, text):
    prompt = ("Classify this paper-trading bot. Answer ONLY one JSON object with these keys and one value each from the lists:\n"
              + json.dumps(CHOICES) + "\nBOT DESCRIPTION:\n" + text[:3000])
    r = requests.post(url.rstrip("/") + "/api/chat", timeout=180, json={
        "model": model, "stream": False, "format": "json", "think": False, "keep_alive": "60m",   # 12-15 20:05：既定では毎回モデルを読み直し（1 件 75 秒）
        "options": {"temperature": 0, "num_ctx": 4096},
        "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    s = r.json()["message"]["content"]
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S)
    m = re.search(r"\{.*\}", s, re.S)
    d = json.loads(m.group(0)) if m else {}
    if d.get("type") not in CHOICES["type"]:
        raise ValueError("bad_output")   # 12-15 20:30：8B は 63 件中 11 件で空・壊れた文を返した。ラベルにせず次の回に回す
    return {k: (d.get(k) if d.get(k) in v else "unknown" if "unknown" in v else "other") for k, v in CHOICES.items()}


def main():
    c = cfg()
    if not c.get("url"):
        print("config/local_llm.yaml の url が空。何もしない")
        return 0
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    labels = old.get("units", {})
    # 12-15 20:10：Claude が PC の Ollama を直接呼んで付けたラベル（agents_local/labels_seed.json、manifest の sha1 付き）を取り込む
    seed = ROOT / "agents_local" / "labels_seed.json"
    if seed.exists():
        for n, lab in json.loads(seed.read_text()).get("units", {}).items():
            mf = ROOT / "bots" / n / "manifest.yaml"
            if n not in labels and mf.exists() and hashlib.sha1(mf.read_bytes()).hexdigest()[:12] == lab.get("sha"):
                labels[n] = {**lab, "mtime": int(mf.stat().st_mtime)}
    done, errors = 0, []
    for d in sorted((ROOT / "bots").glob("*_*/")):
        if not d.name.startswith(("ds_", "cx_")) or done >= PER_RUN:
            continue
        mf = d / "manifest.yaml"
        if not mf.exists():
            continue
        mt = int(mf.stat().st_mtime)
        if labels.get(d.name, {}).get("mtime") == mt:
            continue
        text = mf.read_text() + "\n" + ((d / "README.md").read_text()[:1500] if (d / "README.md").exists() else "")
        try:
            lab = ask(c["url"], c.get("model") or "deepseek-r1:8b", text)
            lab.update(mtime=mt, disabled=(d / "DISABLED").exists(), at=int(time.time()))
            labels[d.name] = lab
            done += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"{d.name}: {type(e).__name__}: {str(e)[:120]}")
            if len(errors) >= 10:
                break
    OUT.write_text(json.dumps({"updated": int(time.time()), "model": c.get("model"), "labeled_now": done,
                               "errors": errors, "units": labels}, ensure_ascii=False, indent=1))
    print(f"labeled {done}, errors {len(errors)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
