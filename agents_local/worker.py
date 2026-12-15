#!/usr/bin/env python3
"""手元の無料 LLM（PC の Ollama、Tailscale）に、仕事を途切れなく振る（12-15 20:25 オーナー指示「LLM は起動しっぱなしにするので、タスクを定期的に振り続けて」）。

1 回の起動で、時間の予算（既定 17 分）いっぱいまで、優先順に片付ける：
  1. 単位のラベル付け（agents_local/label.py と同じ。新しい・変わった ds_・cx_ の単位）
  2. 止めた単位の失敗理由のタグ付け（bots/*/DISABLED の文 → 決まったタグ 1 つ）→ agents_local/failure_tags.json
  3. 稼ぎ手ノートの一次ふるい（notes/earners/*.md → 手口の種類と、まねられそうか）→ agents_local/earner_kinds.json
     Polygon の Claim（報酬の受け取り）を利益と数えた失敗（P19）のような偽物を、上位モデルに回す前に機械的に分ける。
決まった選択肢から選ぶ分類だけ（コードは書かせない）。読むのはリポジトリの文書だけ、書くのは agents_local/*.json だけ。送信・鍵・RPC なし。
"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import label  # noqa: E402

BUDGET_SEC = 17 * 60
FAIL_TAGS = ["no_source", "source_no_edge", "third_party_profit", "model_only", "price_unreliable", "rpc_denied",
             "rpc_method_missing", "race_lost", "no_opportunity", "code_bug", "dup_of_existing", "owner_stopped", "other"]
EARNER_KIND = {
    "kind": ["trade_profit", "liquidation", "arbitrage", "backrun", "keeper_reward", "claim_or_withdraw",
             "deposit_or_borrow", "transfer_or_airdrop", "unknown"],
    "copyable": ["likely", "unlikely", "unknown"],
}


def chat(c, prompt, choices):
    r = requests.post(c["url"].rstrip("/") + "/api/chat", timeout=180, json={
        "model": c.get("model") or "deepseek-r1:8b", "stream": False, "format": "json", "think": False, "keep_alive": "60m",
        "options": {"temperature": 0, "num_ctx": 4096}, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    s = re.sub(r"<think>.*?</think>", "", r.json()["message"]["content"], flags=re.S)
    m = re.search(r"\{.*\}", s, re.S)
    d = json.loads(m.group(0)) if m else {}
    return {k: (d.get(k) if d.get(k) in v else ("unknown" if "unknown" in v else "other")) for k, v in choices.items()}


def load(p):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return {}


def save(p, items, extra=None):
    p.write_text(json.dumps({"updated": int(time.time()), **(extra or {}), "items": items}, ensure_ascii=False, indent=1))


def sha(b):
    return hashlib.sha1(b).hexdigest()[:12]


def failure_tags(c, deadline):
    out = ROOT / "agents_local" / "failure_tags.json"
    items = load(out).get("items", {})
    n = 0
    for d in sorted((ROOT / "bots").glob("*/DISABLED")):
        if time.time() > deadline:
            break
        b = d.read_bytes()
        name = d.parent.name
        if items.get(name, {}).get("sha") == sha(b):
            continue
        prompt = ("A paper-trading bot was stopped. Pick ONE failure tag for why it was stopped. Answer ONLY JSON {\"tag\": ...}.\n"
                  f"Tags: {json.dumps(FAIL_TAGS)}\n"
                  "no_source=no real earner to copy; source_no_edge=the copied earner does not actually profit; "
                  "third_party_profit=counted someone else's profit as ours; model_only=formula estimate, not a real simulation; "
                  "price_unreliable=bad prices/units; rpc_denied/rpc_method_missing=node limits; race_lost=others were faster; "
                  "no_opportunity=nothing happened; code_bug; dup_of_existing; owner_stopped=the owner decided.\n"
                  "STOP REASON:\n" + b.decode("utf-8", "replace")[:1500])
        try:
            items[name] = {**chat(c, prompt, {"tag": FAIL_TAGS}), "sha": sha(b), "at": int(time.time())}
            n += 1
        except Exception as e:  # noqa: BLE001
            print("failure_tags error", name, str(e)[:120])
            break
    save(out, items, {"model": c.get("model"), "tags": FAIL_TAGS})
    return n


def earner_kinds(c, deadline):
    out = ROOT / "agents_local" / "earner_kinds.json"
    items = load(out).get("items", {})
    n = 0
    notes = sorted((ROOT / "notes" / "earners").glob("*.md"), key=lambda p: -p.stat().st_mtime)   # 新しいノートから
    for p in notes:
        if time.time() > deadline:
            break
        b = p.read_bytes()
        if items.get(p.name, {}).get("sha") == sha(b):
            continue
        prompt = ("This note describes an on-chain address that some scanner thought was earning money. Classify HOW it gets money. "
                  "Answer ONLY one JSON object with one value per key from the lists:\n" + json.dumps(EARNER_KIND) + "\n"
                  "claim_or_withdraw = it only takes back its own deposit or rewards (claim, withdraw, unstake, harvest, redeem) -> copyable unlikely. "
                  "deposit_or_borrow = money comes from depositing or borrowing, not profit -> copyable unlikely. "
                  "copyable likely only for trading/arbitrage/liquidation/backrun/keeper where anyone could send the same kind of call.\n"
                  "NOTE:\n" + b.decode("utf-8", "replace")[:1800])
        try:
            items[p.name] = {**chat(c, prompt, EARNER_KIND), "sha": sha(b), "at": int(time.time())}
            n += 1
        except Exception as e:  # noqa: BLE001
            print("earner_kinds error", p.name, str(e)[:120])
            break
        if n % 20 == 0:
            save(out, items, {"model": c.get("model")})
    save(out, items, {"model": c.get("model")})
    return n


def main():
    c = label.cfg()
    if not c.get("url"):
        print("config/local_llm.yaml の url が空。何もしない")
        return 0
    try:
        requests.get(c["url"].rstrip("/") + "/api/tags", timeout=5).raise_for_status()
    except Exception as e:  # noqa: BLE001
        print("PC の LLM に届かない（PC が寝ている・Ollama が止まっている）:", str(e)[:120])
        return 0
    t0 = time.time()
    deadline = t0 + BUDGET_SEC
    label.PER_RUN = 50
    label.main()
    a = failure_tags(c, deadline)
    b = earner_kinds(c, deadline)
    st = {"at": int(time.time()), "sec": int(time.time() - t0), "failure_tags_new": a, "earner_kinds_new": b}
    (ROOT / "agents_local" / "worker_last.json").write_text(json.dumps(st))
    print(st)
    return 0


if __name__ == "__main__":
    sys.exit(main())
