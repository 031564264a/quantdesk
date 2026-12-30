#!/usr/bin/env python3
"""機会カードを型に当てはめる（作り手の新しい仕事。12-16 06:30 Opus、オーナー指示「bot 作りを 0 から作らない形に」）。

前（〜12-16）：作り手（DeepSeek・Codex・無料 AI）が 10 分ごとに unit.py を 0 から書いていた。材料は約 37,000 字、
  市場選び・RPC の読み方・利益計算・paper の評価を毎回作り直し、2 日で本番相当の試算がプラスになった単位は 0。
今：
  1. 探索（機械）：tools/wiki_digest.py が u_liq_missed の 24 時間から「狙う市場」を選び、機会カード（wiki status/cards.json）にする。
  2. 実装（LLM）：作り手は 1 枚のカードについて、型（agents/templates/code/registry.json）の設定 1 行だけを返す。文脈は約 5,000 字。
  3. 受け入れ（機械）：その行をオンチェーンで確かめ（コードがある・ルーターの WETH9 が一致・予備の資産一覧が読める）、
     証拠の取引の直前のブロックで自分の契約でも取れたか（再現）を eth_call で試す。1 件もプラスにならなければ足さない。
  4. 通ったら target_file に足して main に push。qd-sync が試し打ちを再起動し、新しい市場を見始める。
カードが無ければ何もしない（LLM を呼ばない）。同じカードで 2 回 skip・却下されたら wiki_digest が blocked にする（見送りの記憶）。
"""
import fcntl
import importlib.util
import json
import os
import re
import subprocess
import time
from pathlib import Path

import requests
from eth_abi import decode

ROOT = Path(__file__).resolve().parent.parent
ST = ROOT / "wiki" / "status"
LOG = ROOT / "agents" / "cardfill_log.jsonl"
RELAY = os.environ.get("QD_RELAY", "http://127.0.0.1:8545/paper/")
CLAIM_SEC = 1800          # 同じカードを 30 分のあいだは別の作り手に渡さない
REPLAY_MAX_PATHS = 8
EVIDENCE_KEYS = ("coll", "debt", "user", "debt_amt", "block")


def jst():
    return time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(time.time() + 9 * 3600))


def log(rec):
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": int(time.time()), "at": jst(), **rec}, ensure_ascii=False) + "\n")


def load(p, d=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:  # noqa: BLE001
        return d


def recently_claimed():
    out = set()
    if LOG.exists():
        for line in LOG.read_text().splitlines()[-300:]:
            try:
                j = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if time.time() - j.get("ts", 0) < CLAIM_SEC and j.get("card"):
                out.add(j["card"])
    return out


def has_evidence(c):
    """再現に使える証拠（担保・借入・借り手・額・ブロックが揃った取引）が 1 件でもあるか。"""
    return any(all(ev.get(k) for k in EVIDENCE_KEYS) for ev in c.get("evidence") or [])


def pick_card():
    reg = load(ROOT / "agents" / "templates" / "code" / "registry.json", {}) or {}
    cards = (load(ST / "cards.json", {}) or {}).get("cards", [])
    busy = recently_claimed()
    for c in cards:
        if c.get("status") == "ready" and reg.get(c.get("template"), {}).get("status") == "ready" and c["id"] not in busy:
            if c["template"] in CHECKS and not has_evidence(c):
                continue          # 12-25 meta（P219）：再現できないカードは、証拠の取引が付くまで待つ（LLM も呼ばない）
            return c, reg[c["template"]]
    return None, None


SYSTEM = """あなたは quantdesk の作り手です。コードは書きません。機会カード 1 枚を、決まった型の設定 1 行に当てはめます。
JSON だけを返します：{"kind":"fill|skip","card":"<カードの id>","key":"<target_file のキー>","entry":{...型の fields...},"why":"日本語1文"}
- 値はあなたが確かに知っている公式の配置（Uniswap の公式の配置一覧など）だけ。推測で埋めない。わからない欄があれば kind を skip にし、why に何が足りないか書く。
- pool と wnative はカードの値をそのまま使う。chain_id・block_sec は受け入れ側がオンチェーンで確かめて上書きする。
- 受け入れ側が必ずオンチェーンで確かめる（コードがあるか、ルーターの WETH9() が wnative と一致するか、証拠の取引を直前のブロックで再現できるか）。
- 取引の送信・署名・鍵には関わらない。"""


def related_pages(card, limit_chars=12000):
    """カードのキー（清算者のアドレス・チェーン・市場）で wiki から関連ページを選ぶ。文字数で先頭から切らない。"""
    pages = []
    ed = ROOT / "notes" / "earners"
    for a in card.get("liquidators") or []:
        k = re.sub(r"[^0-9a-f]", "", str(a or "")[2:10].lower())
        for f in (ed.glob(f"*{k}*.md") if k else []):
            pages.append(f)
    # 12-16 22:20：market や chain が空文字のカード（稼ぎ手のカードなど）で glob("**.md") になり、Python 3.13 が ValueError
    # （20:32〜22:15 の作り手が毎分ここで止まっていた）。空や記号だけの値は使わない
    mk = re.sub(r"[^A-Za-z0-9_.@-]", "", str(card.get("market") or ""))
    ch = re.sub(r"[^A-Za-z0-9_-]", "", str(card.get("chain") or ""))
    for f in ((ROOT / "notes").glob(f"*{mk}*.md") if mk else []):
        pages.append(f)
    for d in ((ROOT / "bots").glob(f"*{ch}*") if ch else []):
        if (d / "DISABLED").exists():
            pages.append(d / "DISABLED")
    out, used, n = [], [], 0
    for f in dict.fromkeys(pages):
        t = f.read_text()
        if n + len(t) > limit_chars:
            continue
        out.append(f"## {f.relative_to(ROOT)}\n{t}")
        used.append(str(f.relative_to(ROOT)))
        n += len(t)
    att = []
    if LOG.exists():
        for line in LOG.read_text().splitlines()[-500:]:
            try:
                j = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if j.get("card") == card["id"] and j.get("result") in ("skip", "rejected"):
                att.append(f"- {j.get('at')} {j.get('llm')} {j.get('result')}：{j.get('reason')}")
    if att:
        out.append("## このカードの前回までの見送り・却下（同じ理由で失敗しない）\n" + "\n".join(att[-6:]))
    return "\n\n".join(out), used


def prompt(card, tpl):
    status = (ST / "STATUS.md").read_text() if (ST / "STATUS.md").exists() else ""
    tf = ROOT / tpl["target_file"]
    keys = list((load(tf, {}) or {}).keys())
    rel, used = related_pages(card)
    prompt.used = used
    return (f"# 固定の文脈（STATUS.md）\n{status}\n\n# 型\n{json.dumps(tpl, ensure_ascii=False, indent=1)}\n\n"
            f"# 今の {tpl['target_file']} のキー\n{keys}\n\n# 機会カード\n{json.dumps(card, ensure_ascii=False, indent=1)}\n\n"
            f"# 関連する wiki のページ（キーで選んだもの）\n{rel or 'なし'}\n")


prompt.used = []


# ---------- オンチェーンの確認（中継の paper レーン） ----------
def rpc(chain, method, params, timeout=15):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": "cardfill"}, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:300])
    return j["result"]


def kec(b):
    from Crypto.Hash import keccak
    k = keccak.new(digest_bits=256)
    k.update(b if isinstance(b, bytes) else b.encode())
    return k.digest()


def ecall(chain, to, sig, block="latest"):
    return bytes.fromhex(rpc(chain, "eth_call", [{"to": to, "data": "0x" + kec(sig)[:4].hex()}, block])[2:])


def has_code(chain, a):
    return len(rpc(chain, "eth_getCode", [a, "latest"])) > 4


def addr_of(b):
    return "0x" + b[12:32].hex() if len(b) >= 32 else ""


def block_sec(chain):
    h = int(rpc(chain, "eth_blockNumber", []), 16)
    a = rpc(chain, "eth_getBlockByNumber", [hex(h), False])
    b = rpc(chain, "eth_getBlockByNumber", [hex(h - 100), False])
    return round(max(0.1, (int(a["timestamp"], 16) - int(b["timestamp"], 16)) / 100), 2)


def lfl2():
    s = importlib.util.spec_from_file_location("lfl2", ROOT / "live" / "bots" / "liq_flash_l2" / "bot.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def check_liq_aave_fork(card, key, entry):
    """設定 1 行を確かめて、足す形に整える。問題の一覧と、整えた行を返す。"""
    chain = key.split("@")[0]
    problems = []
    if not re.fullmatch(r"[a-z0-9_]+(@[a-z0-9_]+)?", key or ""):
        return ["key の形が違う"], None
    if chain != card["chain"]:
        problems.append(f"key のチェーン {chain} がカードの {card['chain']} と違う")
    e = {k: entry.get(k) for k in ("router", "usdc", "log_chunk")}
    e.update({"pool": card["pool"], "wnative": card["wnative"], "card": card["id"], "added": jst()})
    for k in ("router",):
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", str(e.get(k) or "")):
            problems.append(f"{k} がアドレスでない")
    if problems:
        return problems, None
    try:
        e["chain_id"] = int(rpc(chain, "eth_chainId", []), 16)
        e["block_sec"] = block_sec(chain)
        e["log_chunk"] = int(e.get("log_chunk") or 2000)
        if not has_code(chain, e["pool"]):
            problems.append("pool にコードが無い")
        else:
            res = decode(["address[]"], ecall(chain, e["pool"], "getReservesList()"))[0]
            if not res:
                problems.append("pool の資産一覧が空")
            if not addr_of(ecall(chain, e["pool"], "ADDRESSES_PROVIDER()")):
                problems.append("pool に ADDRESSES_PROVIDER が無い（Aave v3 の形でない）")
        if not has_code(chain, e["router"]):
            problems.append("router にコードが無い")
        else:
            w = addr_of(ecall(chain, e["router"], "WETH9()"))
            if not e.get("wnative"):
                # 12-16 20:10：署名で見つけた市場（決め打ちの一覧に無い）は wnative を持たない → ルーターの WETH9() を使い、
                # それが pool の資産一覧に入っていることで確かめる（Uniswap v3 の SwapRouter02 と同じチェーンのラップ通貨）
                e["wnative"] = w
                if not w or w.lower() not in {x.lower() for x in res}:
                    problems.append(f"router の WETH9() {w} が pool の資産に無い")
            if w.lower() != e["wnative"].lower():
                problems.append(f"router の WETH9() {w} が wnative と違う（Uniswap v3 の SwapRouter02 でない）")
            fac = addr_of(ecall(chain, e["router"], "factory()"))
            if not fac or not has_code(chain, fac):
                problems.append("router の factory にコードが無い")
        if e.get("usdc"):
            if decode(["uint8"], ecall(chain, e["usdc"], "decimals()"))[0] != 6:
                problems.append("usdc の decimals が 6 でない")
        else:
            e.pop("usdc")
    except Exception as ex:  # noqa: BLE001
        problems.append(f"オンチェーンの確認に失敗：{str(ex)[:160]}")
    return problems, e


UNAVAILABLE = re.compile(r"missing trie|state.*not available|archive|pruned|header not found|no capacity|beyond|historical", re.I)


def replay_liq_aave_fork(card, key, e):
    """証拠の取引の 1 ブロック前に、自分の FlashLiquidator（仮のアドレス）で同じ清算を eth_call する。"""
    m = lfl2()
    chain = key.split("@")[0]
    out = []
    for ev in card.get("evidence") or []:
        if not all(ev.get(k) for k in EVIDENCE_KEYS):
            continue
        r = {"tx": ev.get("tx"), "result": None}
        for name, path in m.routes(ev["coll"], ev["debt"], e, key)[:REPLAY_MAX_PATHS]:
            data = m.liq_data(ev["coll"], ev["debt"], ev["user"], int(ev["debt_amt"]), path, 0)
            try:
                ret = rpc(chain, "eth_call", [{"from": m.OWNER, "to": m.DRY_ADDR, "data": "0x" + data.hex()},
                                              hex(int(ev["block"]) - 1), m.dry_override(e)], 20)
                r["result"], r["route"] = "positive", name
                r["profit_raw"] = int(ret, 16) if isinstance(ret, str) and ret.startswith("0x") and len(ret) <= 66 else None
                break
            except RuntimeError as ex:
                msg = str(ex)
                if UNAVAILABLE.search(msg):
                    r["result"] = "unavailable"
                    break
                r["result"] = "revert"
                r["last"] = msg[:120]
        out.append(r)
    return out


CHECKS = {"liq_aave_fork": (check_liq_aave_fork, replay_liq_aave_fork)}


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)


def run(ask, llm_name):
    """ask(system, user) -> dict。カードが無ければ LLM を呼ばずに False を返す。"""
    with open("/tmp/qd-cardfill.lock", "w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        card, tpl = pick_card()
        if not card:
            return False
        # 12-16 06:50：型が公式の配置（known_routers）を持っていれば LLM を呼ばずに埋める（速く・費用 0・推測が入らない）。確認と再現は同じ
        kr = (tpl.get("known_routers") or {}).get(card.get("chain") or "")
        if kr and card["template"] == "liq_aave_fork":
            cur = load(ROOT / tpl["target_file"], {}) or {}
            taken = set(cur) | set(load_chains_taken())
            key = card["chain"] if card["chain"] not in taken else f"{card['chain']}@{card['market']}"
            return _apply(card, tpl, {"kind": "fill", "key": key, "entry": {"router": kr}, "why": "公式の配置一覧"}, "auto")
        text = prompt(card, tpl)
        log({"card": card["id"], "llm": llm_name, "result": "claimed", "context_chars": len(text), "context_pages": prompt.used})
        try:
            out = ask(SYSTEM, text) or {}
        except Exception as ex:  # noqa: BLE001
            log({"card": card["id"], "llm": llm_name, "result": "error", "reason": str(ex)[:200]})
            raise
        return _apply(card, tpl, out, llm_name)


def load_chains_taken():
    """liq_flash_l2 の CHAINS に既にあるチェーン名（targets.json のキーと重ねない）。"""
    try:
        return list(lfl2().CHAINS)
    except Exception:  # noqa: BLE001
        return []


def _apply(card, tpl, out, llm_name):
    if out.get("kind") != "fill":
        log({"card": card["id"], "llm": llm_name, "result": "skip", "reason": str(out.get("why", ""))[:200]})
        return True
    key = str(out.get("key") or card["chain"])
    check, replay = CHECKS[card["template"]]
    problems, entry = check(card, key, out.get("entry") or {})
    tf = ROOT / tpl["target_file"]
    cur = load(tf, {}) or {}
    if key in cur:
        problems.append(f"{key} は既に {tpl['target_file']} にある")
    if problems:
        log({"card": card["id"], "llm": llm_name, "result": "rejected", "reason": problems[:5], "entry": entry})
        return True
    rp = replay(card, key, entry)
    entry["replay"] = [{k: x.get(k) for k in ("tx", "result", "route")} for x in rp]
    if rp and all(x["result"] == "revert" for x in rp):
        log({"card": card["id"], "llm": llm_name, "result": "rejected", "reason": ["証拠の清算を直前のブロックで再現できない（全部リバート）"],
             "replay": rp})
        return True
    if not any(x["result"] == "positive" for x in rp):
        # 12-25 meta（P219）：CLAUDE.md 2 章「直前のブロックでの再現を通ったものだけ push」。前は証拠 0 件・古い状態が読めない時も足していた（13 市場中 11）。
        # rejected にすると 2 回で blocked になり、後で証拠が付いても試さなくなるので、名前を分ける
        log({"card": card["id"], "llm": llm_name, "result": "unconfirmed", "reason": ["再現で確かめられない（証拠なし・古い状態が読めない）"], "replay": rp})
        return True
    if card["template"] == "liq_aave_fork" and not (ROOT / "live" / "prospects" / f"{key}.json").exists():
        # 12-31 オーナー決定：常駐の清算 bot に市場を足すのも、見込みの票が先（票が通るかは tools/prospect.py と live/auto_release.py が見る）
        log({"card": card["id"], "llm": llm_name, "result": "unconfirmed", "reason": [f"見込みの票（live/prospects/{key}.json）が無い"], "replay": rp})
        return True
    git("pull", "-q", "--rebase", "origin", "main")
    cur = load(tf, {}) or {}
    cur[key] = entry
    tf.write_text(json.dumps(cur, indent=1) + "\n")
    git("add", str(tf))
    git("-c", f"user.name={llm_name} card filler", "-c", "user.email=cardfill@quantdesk.local", "commit", "-qm",
        f"earn/{llm_name}: {card['id']} を {tpl['target_file']} に（再現 {[x['result'] for x in rp]}）")
    p = git("push", "-q", "origin", "HEAD:main")
    if p.returncode != 0:
        git("pull", "-q", "--rebase", "origin", "main")
        p = git("push", "-q", "origin", "HEAD:main")
    log({"card": card["id"], "llm": llm_name, "result": "pushed" if p.returncode == 0 else "push_failed", "key": key,
         "replay": [x["result"] for x in rp]})
    return True
