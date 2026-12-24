"""coverage（世界の市場の網羅調査）の共通部分。LLM なし。読むだけで、取引・署名・送金はしない（鍵を持たない）。

独立性：quantdesk・bots・live・runner を import しない。RPC は中継（127.0.0.1:8545）を通さず、公開の接続先へ直接聞く
（中継の枠は本番 bot と共有なので、調査が本番の枠を食わないようにするため。中継に無いチェーンも調べるため）。
出力は data/coverage/（.gitignore 済み）だけに書く。

判定の言葉（要件 8。混ぜない）:
  verified     … 根拠（下の basis）で確かめて、できると分かった
  unsupported  … 未対応：市場は動いているが、QuantDesk の今の道具（型・アダプタ・接続先）では扱えない。足す実装を書く
  infeasible   … 実行不可能：仕様か接続の事実で、外からは実行できないと分かった（理由と根拠を書く）
  unexplored   … 未調査：まだ確かめていない（推測で verified にしない）
根拠の種類（basis）:
  official_spec … 公式の仕様（URL）       onchain_state … チェーンの状態・イベントを読んだ
  conn_test     … 接続テストの結果         simulation    … 取引の試算（eth_call など）
  registry      … 外部の一覧に載っているだけ（これだけでは verified にしない）
  code          … このリポジトリのコードにある・無い
"""
import json
import os
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("COVERAGE_OUT", ROOT / "data" / "coverage"))
UA = {"User-Agent": "coverage-audit/1.0", "Accept": "application/json"}
VERIFIED, UNSUPPORTED, INFEASIBLE, UNEXPLORED = "verified", "unsupported", "infeasible", "unexplored"
STRONG = {"official_spec", "onchain_state", "conn_test", "simulation"}   # verified にしてよい根拠


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ev(basis, source, detail=None):
    """根拠 1 件（要件 9：判定根拠・情報源・最終確認日時）。"""
    e = {"basis": basis, "source": source, "checked_at": now()}
    if detail is not None:
        e["detail"] = detail
    return e


def verdict(status, reason, evidence):
    """判定。verified は強い根拠が 1 つも無ければ unexplored に落とす（推測での対応可能判定を機械的に禁じる）。"""
    evidence = [e for e in (evidence or []) if e]
    if status == VERIFIED and not any(e["basis"] in STRONG for e in evidence):
        status, reason = UNEXPLORED, "根拠が一覧（registry）だけ：" + reason
    return {"status": status, "reason": reason, "evidence": evidence, "checked_at": now()}


def load(name, default=None):
    p = OUT / name
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def append(name, row):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / name, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def get_json(url, timeout=60, tries=2, headers=None):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, timeout=timeout, headers={**UA, **(headers or {})})
            if r.status_code == 429:
                time.sleep(20 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1 + i)
    raise RuntimeError(f"GET {url[:120]}: {last}")


def slug(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


# ---------- EVM の JSON-RPC（公開の接続先を順に試す） ----------
class RpcError(Exception):
    pass


class Evm:
    """1 チェーンの接続先の束。失敗した URL は後ろに回す。呼んだ回数を数える（運用コストの実測に使う）。"""

    def __init__(self, urls, timeout=12):
        self.urls = list(urls)
        self.timeout = timeout
        self.calls = 0
        self.errors = 0
        self.lock = threading.Lock()
        self.s = requests.Session()

    def call(self, method, params, tries=None):
        last = None
        for _ in range(tries or min(3, len(self.urls)) or 1):
            if not self.urls:
                break
            url = self.urls[0]
            self.calls += 1
            try:
                r = self.s.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                timeout=self.timeout, headers={"Content-Type": "application/json", **UA})
                j = r.json()
                if isinstance(j, dict) and "result" in j and j.get("error") is None:
                    return j["result"]
                err = j.get("error") if isinstance(j, dict) else j
                msg = json.dumps(err)[:300]
                # 取り消し（revert）は接続先のせいではないので、回さずにそのまま返す
                if isinstance(err, dict) and (err.get("code") in (3, -32000, -32015) or "revert" in msg.lower()) \
                        and method in ("eth_call", "eth_estimateGas"):
                    raise RpcError(msg)
                last = RpcError(msg)
            except RpcError as e:
                if method in ("eth_call", "eth_estimateGas") and ("revert" in str(e).lower() or '"code": 3' in str(e)):
                    raise
                last = e
            except Exception as e:  # noqa: BLE001
                last = RpcError(f"{type(e).__name__}: {str(e)[:120]}")
            self.errors += 1
            with self.lock:
                if self.urls and self.urls[0] == url and len(self.urls) > 1:
                    self.urls.append(self.urls.pop(0))
        raise last or RpcError("no url")

    def eth_call(self, to, data, block="latest", frm=None):
        tx = {"to": to, "data": data}
        if frm:
            tx["from"] = frm
        return self.call("eth_call", [tx, block])

    def block_number(self):
        return int(self.call("eth_blockNumber", []), 16)


def sel(sig):
    from Crypto.Hash import keccak
    return "0x" + keccak.new(digest_bits=256, data=sig.encode()).hexdigest()[:8]


def topic(sig):
    from Crypto.Hash import keccak
    return "0x" + keccak.new(digest_bits=256, data=sig.encode()).hexdigest()


def pad_addr(a):
    return a.lower().replace("0x", "").rjust(64, "0")


def pad_int(n):
    return hex(n)[2:].rjust(64, "0")


def word(hexdata, i):
    """返り値の i 番目の 32 バイト（整数）。足りなければ None。"""
    h = hexdata[2:] if hexdata.startswith("0x") else hexdata
    w = h[64 * i:64 * i + 64]
    return int(w, 16) if len(w) == 64 else None


def addr_word(hexdata, i):
    v = word(hexdata, i)
    return None if v is None else "0x" + hex(v)[2:].rjust(40, "0")[-40:]


def try_call(evm, to, data, block="latest", frm=None):
    """(ok, 返り値 or 取り消しの理由)。接続の失敗は ok=None。"""
    try:
        r = evm.eth_call(to, data, block, frm)
        return True, r
    except RpcError as e:
        s = str(e)
        if "revert" in s.lower() or '"code": 3' in s or "execution" in s.lower():
            return False, s
        return None, s


class Prices:
    """値段：DefiLlama の coins API（外部の情報源。使った箇所には price_source を付ける）。"""

    def __init__(self):
        self.cache = {}
        self.lock = threading.Lock()

    def get(self, keys):
        """keys: ['base:0x..', 'coingecko:ethereum'] → {key: {price, decimals, symbol}}"""
        need = [k for k in dict.fromkeys(keys) if k not in self.cache]
        for i in range(0, len(need), 60):
            part = need[i:i + 60]
            try:
                j = get_json("https://coins.llama.fi/prices/current/" + ",".join(part), timeout=30)
                got = j.get("coins", {})
            except Exception:  # noqa: BLE001
                got = {}
            # 信頼度の低い値段（偽のトークンなど）は使わない
            low = {k.lower(): v for k, v in got.items() if (v.get("confidence") or 0) >= 0.9 and v.get("decimals") is not None
                   or k.startswith("coingecko:")}
            with self.lock:
                for k in part:
                    self.cache[k] = low.get(k.lower())
        return {k: self.cache.get(k) for k in keys}


def rank_urls_for_logs(urls, topics, timeout=12):
    """接続先ごとに、アドレスなしの eth_getLogs が通る幅を実際に試し、広い順に並べる（公開の接続先は制限がばらばら）。
    返り値 [(url, 通った幅)]。1 つも通らなければ空。"""
    out = []
    for u in urls:
        try:
            r = requests.post(u, json={"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}, timeout=timeout, headers=UA).json()
            latest = int(r["result"], 16)
        except Exception:  # noqa: BLE001
            continue
        for span in (5000, 1000, 100):
            try:
                r = requests.post(u, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [
                    {"fromBlock": hex(max(0, latest - span)), "toBlock": hex(latest), "topics": [topics]}]}, timeout=timeout, headers=UA).json()
                if isinstance(r, dict) and isinstance(r.get("result"), list):
                    out.append((u, span))
                    break
            except Exception:  # noqa: BLE001
                continue
    out.sort(key=lambda x: -x[1])
    return out
