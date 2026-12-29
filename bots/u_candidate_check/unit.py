"""u_candidate_check（runner の単位）：放置された清算候補（推定 +53ドルの2件）を、資産ごとの実際の値で検証する。

各候補について、借り手の担保・借入を資産ごとに読み、清算ボーナス・清算しきい値・凍結/停止フラグ・残高・価格を出す。
結果は wiki/status/candidates_check.json（qd-sync が GitHub の wiki ブランチへ送る）。読むだけで、取引は送らない。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
ROOT = Path(__file__).resolve().parents[2]
POOL = "0x794a61358D6845594F94dc1DB02A252b5b4814aD"  # Aave v3 Pool（Arbitrum・Polygon 共通）
CANDIDATES = [
    ("arbitrum", "0x9647793d5f9917098c66e7f629e28469f44cb9af"),
    ("polygon", "0x3360b113c0228c3c57954efac9a25476e2e1c0ff"),
]


def sel(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return h.digest()[:4]


def call(chain, to, data):
    j = requests.post(f"{RELAY}/paper/{chain}", json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                                     "params": [{"to": to, "data": "0x" + data.hex()}, "latest"]},
                      timeout=30).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:150])
    return bytes.fromhex(j["result"][2:])


def check(chain, user):
    u = encode(["address"], [user])
    coll, debt, _, lt, ltv, hf = decode(["uint256"] * 6, call(chain, POOL, sel("getUserAccountData(address)") + u))
    cfg = decode(["uint256"], call(chain, POOL, sel("getUserConfiguration(address)") + u))[0]
    prov = decode(["address"], call(chain, POOL, sel("ADDRESSES_PROVIDER()")))[0]
    oracle = decode(["address"], call(chain, prov, sel("getPriceOracle()")))[0]
    assets = []
    # 12-27：設定ビットは準備金の ID の順。getReservesList の並びは欠番があると ID とずれるので、ID から番地を引く
    for i in range((cfg.bit_length() + 1) // 2):
        borrowing, as_coll = (cfg >> (2 * i)) & 1, (cfg >> (2 * i + 1)) & 1
        if not (borrowing or as_coll):
            continue
        a = decode(["address"], call(chain, POOL, sel("getReserveAddressById(uint16)") + encode(["uint16"], [i])))[0]
        if int(a, 16) == 0:
            continue
        w = decode(["uint256"] * 15, call(chain, POOL, sel("getReserveData(address)") + encode(["address"], [a]))[:480])
        c = w[0]
        dec = (c >> 48) & 0xFF
        atoken, vdebt = "0x" + w[8].to_bytes(32, "big")[-20:].hex(), "0x" + w[10].to_bytes(32, "big")[-20:].hex()
        price = decode(["uint256"], call(chain, oracle, sel("getAssetPrice(address)") + encode(["address"], [a])))[0] / 1e8
        bal = lambda t: decode(["uint256"], call(chain, t, sel("balanceOf(address)") + u))[0] / 10 ** dec  # noqa: E731
        try:
            sym = decode(["string"], call(chain, a, sel("symbol()")))[0]
        except Exception:  # noqa: BLE001
            sym = a[:10]
        supplied, borrowed = bal(atoken), bal(vdebt)     # 12-27：残高は 1 回だけ読み、数量とドルの両方に使う
        assets.append({
            "symbol": sym, "asset": a, "collateral_enabled": bool(as_coll), "borrowing": bool(borrowing),
            "supplied": round(supplied, 6), "borrowed": round(borrowed, 6), "price_usd": price,
            "supplied_usd": round(supplied * price, 2), "borrowed_usd": round(borrowed * price, 2),
            "ltv": (c & 0xFFFF) / 1e4, "liq_threshold": ((c >> 16) & 0xFFFF) / 1e4,
            "liq_bonus": ((c >> 32) & 0xFFFF) / 1e4 - 1 if ((c >> 32) & 0xFFFF) else 0,
            "active": bool((c >> 56) & 1), "frozen": bool((c >> 57) & 1), "paused": bool((c >> 60) & 1),
        })
    seizable = [x for x in assets if x["collateral_enabled"] and x["liq_threshold"] > 0 and x["supplied_usd"] > 0
                and not x["paused"]]
    best = max(seizable, key=lambda x: x["supplied_usd"], default=None)
    debts = [x for x in assets if x["borrowed_usd"] > 0]
    big_debt = max(debts, key=lambda x: x["borrowed_usd"], default=None)
    hfv = hf / 1e18
    repay = 0.0
    if best and big_debt and hfv < 1:
        close = 1.0 if hfv < 0.95 else 0.5
        repay = min(big_debt["borrowed_usd"] * close, best["supplied_usd"] / (1 + best["liq_bonus"]))
    return {"chain": chain, "user": user, "hf": round(hfv, 4), "collateral_usd": coll / 1e8, "debt_usd": debt / 1e8,
            "assets": assets, "liquidatable_now": hfv < 1 and bool(best) and bool(big_debt),
            "seize_asset": best and best["symbol"], "repay_asset": big_debt and big_debt["symbol"],
            "real_bonus": best and best["liq_bonus"], "max_repay_usd": round(repay, 2),
            "gross_bonus_usd": round(repay * (best["liq_bonus"] if best else 0), 2)}


def step(state):
    out = {"checked_at": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(time.time() + 9 * 3600)),
           "results": []}
    errors = 0
    for chain, user in CANDIDATES:
        try:
            out["results"].append(check(chain, user))
        except Exception as e:  # noqa: BLE001
            errors += 1
            out["results"].append({"chain": chain, "user": user, "error": str(e)[:200]})
    dest = ROOT / "wiki" / "status"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "candidates_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return {"errors": errors, "checked": len(out["results"])}
