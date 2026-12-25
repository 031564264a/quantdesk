"""この PC から公開 RPC に直接聞く、小さな確認用の道具（読むだけ）。

なぜ（12-22 オーナー許可「稼ぎ手が小さな確認だけ、この PC から公開 RPC に直接聞く」「許可ボタンを押さなくても済むように」）：
  requests/rpc の依頼は答えまで最大約 30 分かかり、稼ぎ手が 55 分のうち約 40 分を待っていた。
使い方（依頼の形は requests/rpc/<id>.json と同じ。txs と calls）：
  PYTHONUTF8=1 python tools/rpc_quick.py base --tx 0x…,0x…
  PYTHONUTF8=1 python tools/rpc_quick.py ethereum --call eth_getCode '["0x…","latest"]'
  PYTHONUTF8=1 python tools/rpc_quick.py ethereum --file 依頼.json      （--file - で標準入力）
守り：
  - 読むだけの method だけ（tools/rpc_requests.py の READ_METHODS と同じ。送信・署名はできない）。鍵は使わない・読まない。
  - 宛先は確かめ済みの公開ノードの一覧（wiki の status/public_rpcs.json）・中継の設定（config/agentdesk.yaml）の鍵なしの公開ノード・publicnode の https だけ。宛先を引数で指定できない。
  - 1 回 60 呼び出し・50 秒・1 秒 4 回まで。超える分は requests/rpc に出す（サーバーが数千件を読む）。
  - 空のログは別のノードでもう 1 回確かめる（公開ノードは読めない時に空で返すことがある）。確かめられなければ unconfirmed_empty を付ける。
"""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_requests import LOG_CHUNK, READ_METHODS, Budget, get_logs_split, tx_flows  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MAX_CALLS, DEADLINE_SEC, GAP_SEC, TIMEOUT = 60, 50, 0.25, 8
# 過去のブロックを指定しても、黙って今の状態で答えるノード（12-23：0x3294c49 を指定した getBlockNumber() に今の 0x3414d7b を返した）。過去の再現には使わない
LATEST_ONLY = ("rpc.hyperliquid.xyz",
               "rpc.degenprotocol.io")   # 12-25（pls）：引き出しの 1 つ前のブロック 28067477 を指定しても、引き出した後の残高 0 を返した
STATE_AT = {"eth_call": 1, "eth_estimateGas": 1, "eth_getBalance": 1, "eth_getCode": 1, "eth_getTransactionCount": 1, "eth_getStorageAt": 2}
PUBLICNODE = {"ethereum": "ethereum-rpc", "base": "base-rpc", "arbitrum": "arbitrum-one-rpc", "optimism": "optimism-rpc", "polygon": "polygon-bor-rpc",
              "bsc": "bsc-rpc", "avalanche": "avalanche-c-chain-rpc", "gnosis": "gnosis-rpc", "scroll": "scroll-rpc", "sonic": "sonic-rpc"}


def nodes(chain, text=None):
    """そのチェーンの公開ノード（publicnode が先）。"""
    if text is None:
        p = subprocess.run(["git", "-C", str(ROOT), "show", "origin/wiki:status/public_rpcs.json"], capture_output=True)
        text = p.stdout.decode("utf-8") if p.returncode == 0 else "[]"
    out = [f"https://{PUBLICNODE[chain]}.publicnode.com"] if chain in PUBLICNODE else []
    # 中継の設定にある鍵なしの公開ノード（${…} の入った鍵付きの行は使わない）
    for ln in (ROOT / "config" / "agentdesk.yaml").read_text(encoding="utf-8").splitlines():
        m = re.search(r'chains: \[([^\]]*)\], url: "(https://[^"$]+)"', ln)
        if m and chain in [x.strip() for x in m.group(1).split(",")] and m.group(2) not in out:
            out.append(m.group(2))
    for c in json.loads(text):
        if c.get("name") == chain:
            out += [e["url"] for e in c.get("endpoints", []) if str(e.get("url", "")).startswith("https://") and e["url"] not in out]
    return out


def _post(url, body, timeout=TIMEOUT):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def is_revert(err):
    # 12-25：古い状態を持たないノードの断り「insufficient changesets to revert to block …」を契約の取り消しと取り違え、次のノードを試していなかった
    m = str(err.get("message", "")).lower() if isinstance(err, dict) else ""
    return isinstance(err, dict) and (err.get("code") == 3 or "revert" in m) and "changeset" not in m


def make_rpc(urls, budget, post=_post, sleep=time.sleep):
    """ノードを順に試す。契約の取り消しは答えなのでそのまま返す。"""
    bad = {}

    def rpc(method, params):
        if method not in READ_METHODS:
            return {"error": f"method_not_allowed:{method}"}
        last, empty = {"error": "no_node"}, None
        at = STATE_AT.get(method)
        past = at is not None and len(params) > at and not (isinstance(params[at], str) and not params[at].startswith("0x"))
        for u in sorted((x for x in urls if not (past and x.split("/")[2] in LATEST_ONLY)), key=lambda x: bad.get(x, 0)):
            if not budget.take():
                return empty or {"error": "budget_exhausted"}
            sleep(GAP_SEC)
            try:
                j = post(u, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            except Exception as e:  # noqa: BLE001
                bad[u] = bad.get(u, 0) + 1
                last = {"error": f"{type(e).__name__}: {str(e)[:120]}"}
                continue
            if not isinstance(j, dict) or ("error" in j and not is_revert(j["error"])) or ("error" not in j and "result" not in j):
                bad[u] = bad.get(u, 0) + 1
                last = {"error": j.get("error") if isinstance(j, dict) else "bad_response"}
                continue
            host = u.split("/")[2]
            if "error" in j:
                return {"error": j["error"], "node": host}
            r = {"result": j["result"], "node": host}
            if j["result"] is None or (method == "eth_getLogs" and j["result"] == []):
                if empty is None:
                    empty = {**r, "unconfirmed_empty": True}
                    continue
                return {**r, "confirmed_by": empty["node"]}
            return r
        return empty or last
    return rpc


MAX_WIDE_TRIES, WIDE_TIMEOUT = 4, 20


def _post_wide(url, body):
    return _post(url, body, WIDE_TIMEOUT)


def get_logs_wide(rpc, params, urls, budget, post=_post_wide, sleep=time.sleep):
    """契約を指定したログで範囲が広いときは、まず 1 回で全部聞く（12-22：Silo v1 の借り手は数年前から居て、5,000 ブロックずつでは読めない）。
    ノードごとに 1 回だけ試し、どれも断れば刻んで読む（刻んでも予算の中で読み切れない広さなら、読まずにエラーを返す）。空の答えは信用せず、2 つのノードが空と言ったときだけ空とする。"""
    f = params[0] if params and isinstance(params[0], dict) else {}
    try:
        wide = bool(f.get("address")) and int(f["toBlock"], 16) - int(f["fromBlock"], 16) >= LOG_CHUNK
    except Exception:  # noqa: BLE001
        wide = False
    empty, last = None, None
    for u in (urls[:MAX_WIDE_TRIES] if wide else []):
        if not budget.take():
            break
        sleep(GAP_SEC)
        try:
            j = post(u, {"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": params})
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {str(e)[:120]}"
            continue
        host = u.split("/")[2]
        last = (j.get("error") if isinstance(j, dict) else None) or last
        if isinstance(j, dict) and isinstance(j.get("result"), list):
            if j["result"]:
                return {"result": j["result"], "node": host, "chunks": 1}
            if empty:
                return {"result": [], "node": host, "confirmed_by": empty, "chunks": 1}
            empty = host
    if wide and int(f["toBlock"], 16) - int(f["fromBlock"], 16) >= MAX_CALLS * LOG_CHUNK:
        return {"result": [], "node": empty, "unconfirmed_empty": True} if empty else {"error": last or "budget_exhausted"}
    return get_logs_split(rpc, params)


def run(chain, txs, calls, rpc, wide=None):
    out = {"chain": chain, "at": int(time.time())}
    if txs:
        out["txs"] = [tx_flows(rpc, t) for t in txs]
    if calls:
        out["calls"] = [{"method": c["method"], "params": c.get("params", []),
                         **((wide or get_logs_split) if c["method"] == "eth_getLogs" else lambda r, p, m=c["method"]: r(m, p))(rpc, c.get("params", []))}
                        for c in calls]
    return out


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("chain")
    a.add_argument("--tx", default="")
    a.add_argument("--call", nargs=2, action="append", default=[], metavar=("METHOD", "PARAMS_JSON"))
    a.add_argument("--file")
    o = a.parse_args(argv)
    if not re.fullmatch(r"[a-z0-9\-]{1,40}", o.chain):
        raise SystemExit("チェーン名が正しくない")
    req = json.loads(sys.stdin.read() if o.file == "-" else Path(o.file).read_text(encoding="utf-8")) if o.file else {}
    txs = [t for t in o.tx.split(",") if t] + list(req.get("txs") or [])
    calls = [{"method": m, "params": json.loads(p)} for m, p in o.call] + list(req.get("calls") or [])
    if 2 * len(txs) + len(calls) > MAX_CALLS:
        raise SystemExit(f"多すぎる（取引は 2 回、呼び出しは 1 回と数えて {MAX_CALLS} まで）。requests/rpc に依頼を出す")
    urls = nodes(o.chain)
    if not urls:
        raise SystemExit("公開ノードが無いチェーン。requests/rpc に依頼を出す")
    budget = Budget(MAX_CALLS, DEADLINE_SEC)
    wide_ok = ("arbitrum.io", "fastnode.io", "pocket.network", "optimism.io", "base.org")   # 広い範囲を返すノードを先に（12-22 に Arbitrum で 1 回 1,000 万ブロックまで確かめた）
    order = sorted(urls, key=lambda u: not any(w in u for w in wide_ok))
    print(json.dumps(run(o.chain, txs, calls, make_rpc(urls, budget), lambda r, p: get_logs_wide(r, p, order, budget)), ensure_ascii=False, indent=1))



if __name__ == "__main__":
    main()
