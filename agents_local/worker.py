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
import small  # noqa: E402

BUDGET_SEC = 17 * 60
FAIL_TAGS = ["no_source", "source_no_edge", "third_party_profit", "model_only", "price_unreliable", "rpc_denied",
             "rpc_method_missing", "race_lost", "no_opportunity", "code_bug", "dup_of_existing", "owner_stopped", "other"]
FAIL_OPTS = [("no_source", "no real earning address to copy"), ("source_no_edge", "the copied address does not really make profit"),
             ("third_party_profit", "counted someone else's profit as our profit"), ("model_only", "only a formula estimate, no real simulation"),
             ("price_unreliable", "wrong prices, decimals or units"), ("rpc_denied", "node/RPC refused or limited the requests"),
             ("race_lost", "other bots were faster"), ("no_opportunity", "no opportunities happened"), ("code_bug", "a bug in the code"),
             ("dup_of_existing", "same as another existing bot"), ("owner_stopped", "the owner decided to stop it"), ("other", "none of these")]
KIND_OPTS = [("trade_profit", "buys and sells tokens for profit"), ("liquidation", "liquidates loans on a lending protocol"),
             ("arbitrage", "price difference between pools or chains"), ("backrun", "trades right after another big trade"),
             ("keeper_reward", "gets paid for calling harvest/keeper functions"),
             ("claim_or_withdraw", "only claims rewards or withdraws its own deposit"), ("deposit_or_borrow", "just deposits or borrows"),
             ("transfer_or_airdrop", "receives transfers or airdrops"), ("unknown", "cannot tell")]
COPYABLE = {"trade_profit", "liquidation", "arbitrage", "backrun", "keeper_reward"}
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
        if items.get(name, {}).get("sha") == sha(b) and items[name].get("v") == 2:   # 22:25：前の聞き方（v1）の答えは付け直す
            continue
        try:
            # 22:25 オーナー指示「短い資料を1つだけ見せて、選択肢から1つ選ばせる」（agents_local/small.py）
            tag = small.pick(c, "Why was this paper-trading bot stopped?", FAIL_OPTS, b.decode("utf-8", "replace"))
            if tag is None:
                raise ValueError("bad_output")
            items[name] = {"tag": tag, "sha": sha(b), "at": int(time.time()), "v": 2}
            n += 1
        except Exception as e:  # noqa: BLE001
            print("failure_tags error", name, str(e)[:120])
            items[name] = {"tag": None, "sha": sha(b), "at": int(time.time()), "v": 2, "error": str(e)[:80]}   # 同じ文で詰まらないよう次へ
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
        if items.get(p.name, {}).get("sha") == sha(b) and items[p.name].get("v") == 2:
            continue
        try:
            kind = small.pick(c, "How does this on-chain address get money?", KIND_OPTS, b.decode("utf-8", "replace"))
            if kind is None:
                raise ValueError("bad_output")
            cp = "unknown" if kind == "unknown" else ("likely" if kind in COPYABLE else "unlikely")
            items[p.name] = {"kind": kind, "copyable": cp, "sha": sha(b), "at": int(time.time()), "v": 2}
            n += 1
        except Exception as e:  # noqa: BLE001
            print("earner_kinds error", p.name, str(e)[:120])
            items[p.name] = {"kind": None, "copyable": "unknown", "sha": sha(b), "at": int(time.time()), "v": 2, "error": str(e)[:80]}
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
