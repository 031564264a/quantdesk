"""keeper_paper_pegkeeper（runner の単位）：Curve crvUSD の PegKeeperV2.update() の keeper 報酬の paper。清算以外の手法。

仕組み（docs.curve.finance の PegKeeperV2）：PegKeeper は crvUSD が 1 ドルからずれると、ペアのプール（crvUSD/USDC 等）に
crvUSD を足す・引くことでペッグを戻す。update(_beneficiary) は誰でも呼べ、その操作で出た利益（LP トークン）の
caller_share / 100000（例 20%）が呼んだ人に支払われる。前回の変更から action_delay（12 秒）たつまでは 0 を返す。
利益がない時は "peg unprofitable" で revert するので、失うのはガス代だけ（gas_only）。他人の取引への割り込みではない。
稼いでいる主体：Dune に curve_crvusd_ethereum.PegKeeper_V2_{USDC,USDT,PYUSD,TUSD}_call_update の decoded テーブルがあり、
公開クエリ 3903797「pegkeeperusdc update call」がそれを集計している＝外部からの update 呼び出しが実在。
この単位は撃たずに測る：5 分ごとに PegKeeperRegulator（0x36a04CAffc681fa179558B2Aaba30395CDdd855f、docs の regulator() の値）
から PegKeeper の一覧を読み、各 PegKeeper の estimate_caller_profit()（LP 量、docs いわく控えめな見積もり）× LP の
get_virtual_price を USD とみなし、ガス代を引いて正なら shot。次の周回で last_change が進んで見積もりが消えていれば taken。
自己完結。RPC は中継の paper/ethereum だけ。署名鍵を持たず取引は送らない。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/ethereum"
PRICE_API = "https://coins.llama.fi/prices/current/coingecko:ethereum"
HERE = Path(__file__).resolve().parent
REGULATOR = "0x36a04CAffc681fa179558B2Aaba30395CDdd855f"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
UPDATE_GAS = 350_000
MAX_KEEPERS = 12


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


S = {s: sel(s) for s in ["tryAggregate(bool,(address,bytes)[])", "peg_keepers(uint256)", "estimate_caller_profit()",
                         "caller_share()", "pool()", "debt()", "last_change()", "get_virtual_price()"]}


def rpc(method, params):
    j = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def multicall(calls):
    data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls])
    ret = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
    return decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]


def u(b):
    return decode(["uint256"], b[:32])[0] if len(b) >= 32 else None


def addr(b):
    return decode(["address"], b[:32])[0] if len(b) >= 32 else None


def keepers():
    """PegKeeperRegulator.peg_keepers(i) の先頭の語が PegKeeper のアドレス（構造体の1つ目）。"""
    r = multicall([(REGULATOR, S["peg_keepers(uint256)"] + encode(["uint256"], [i])) for i in range(MAX_KEEPERS)])
    out = [addr(b) for ok, b in r if ok and len(b) >= 32]
    return [a for a in out if a and int(a, 16) != 0]


def caller_usd(profit_lp, vp, eth_usd, gwei):
    """呼んだ人の取り分（LP）を USD にし、ガス代を引く。LP は安定通貨のプールなので 1 LP ≒ virtual_price ドル。"""
    gross = profit_lp / 1e18 * vp / 1e18
    gas = UPDATE_GAS * gwei * 1e-9 * eth_usd if eth_usd else 0
    return gross, gross - gas


def step(state):
    out = {"opportunities": 0, "positive": 0, "est_net_usd": 0.0, "errors": 0}
    now = time.time()
    st = state.setdefault("stats", {"polls": 0, "shots": 0, "taken": 0, "taken_lag_sec": [], "best_net_usd": None,
                                    "max_gross_usd": 0.0})
    open_ = state.setdefault("open", {})
    try:
        if "keepers" not in state or now - state.get("keepers_t", 0) > 86400:
            ks = keepers()
            if not ks:
                raise RuntimeError("no peg keepers from regulator (getter mismatch?)")
            state["keepers"], state["keepers_t"] = ks, now
        ks = state["keepers"]
        r = multicall([(k, S[s]) for k in ks for s in ("estimate_caller_profit()", "caller_share()", "pool()", "debt()",
                                                         "last_change()")])
        pools = [addr(r[5 * i + 2][1]) if r[5 * i + 2][0] else None for i in range(len(ks))]
        vps = multicall([(p, S["get_virtual_price()"]) for p in pools if p])
        vp_by = {p: (u(b) if ok else None) for p, (ok, b) in zip([p for p in pools if p], vps)}
        gwei = int(rpc("eth_gasPrice", []), 16) / 1e9
        try:
            eth_usd = requests.get(PRICE_API, timeout=30).json()["coins"]["coingecko:ethereum"]["price"]
        except Exception:  # noqa: BLE001
            eth_usd = None
        st["polls"] += 1
        rows = {}
        for i, k in enumerate(ks):
            prof, share, debt, last = (u(r[5 * i][1]) if r[5 * i][0] else None), u(r[5 * i + 1][1]), \
                u(r[5 * i + 3][1]), u(r[5 * i + 4][1])
            vp = vp_by.get(pools[i]) or 10**18
            gross, net = caller_usd(prof or 0, vp, eth_usd, gwei)
            rows[k] = {"pool": pools[i], "est_lp": prof, "share": share, "debt": round((debt or 0) / 1e18), "gross_usd": round(gross, 2),
                       "net_usd": round(net, 2), "last_change": last}
            st["max_gross_usd"] = max(st["max_gross_usd"], round(gross, 2))
            st["best_net_usd"] = round(net if st["best_net_usd"] is None else max(st["best_net_usd"], net), 2)
            if k in open_:
                if last and last != open_[k]["last_change"]:      # 誰かが update した
                    o = open_.pop(k)
                    st["taken"] += 1
                    st["taken_lag_sec"] = (st["taken_lag_sec"] + [int(now - o["t"])])[-50:]
                elif net <= 0:                                     # 誰も呼ばずに利益が消えた（価格が戻った）
                    open_.pop(k)
                    st["faded"] = st.get("faded", 0) + 1
                continue
            if eth_usd and net > 0:
                open_[k] = {"t": now, "last_change": last, "net": round(net, 2)}
                st["shots"] += 1
                out["opportunities"] += 1
                out["positive"] += 1
                out["est_net_usd"] += round(net, 2)
                with open(HERE / "paper.jsonl", "a") as f:
                    f.write(json.dumps({"t": int(now), "event": "shot", "keeper": k, **rows[k]}) + "\n")
        st["still_open"] = len(open_)
        st.pop("last_error", None)
        (HERE / "stats.json").write_text(json.dumps({**st, "keepers": rows}, indent=1))
        out["keepers"] = {k[:10]: v["gross_usd"] for k, v in rows.items()}
    except Exception as e:  # noqa: BLE001
        st["last_error"] = str(e)[:200]
        out["errors"] += 1
    out["est_net_usd"] = round(out["est_net_usd"], 2)
    return out
