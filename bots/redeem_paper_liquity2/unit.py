"""redeem_paper_liquity2（runner の単位）：Liquity v2 型ステーブル（BOLD など）の「償還裁定」の paper。清算以外の手法。

仕組み：Liquity v2 では誰でも BOLD を CollateralRegistry.redeemCollateral に渡すと、1 BOLD = 1 ドル分の担保（オラクル価格）を
受け取れる（手数料 = 0.5% + baseRate、6 時間の半減期で下がる）。DEX で BOLD が 1 ドルより安く買えて、
  割引 > 償還手数料 + 担保の売却コスト + ガス代
なら、DEX で BOLD を買う → 償還 → 担保を売る、で差額が取れる。フラッシュスワップで1取引にまとめれば、損が出る時は
取引ごと巻き戻る（atomic_revert）。他人の取引への割り込みではなく、プロトコルが公開している償還の仕組みをそのまま使う。

この単位は撃たずに測る：
  1) CollateralRegistry.getRedemptionRateWithDecay()（今の償還手数料）
  2) Curve の BOLD/USDC プールで 10,000 USDC → BOLD の get_dy（BOLD の実際の買値）
  3) 推定純益 = BOLD 受取量 ×(1 − 手数料 − 担保売却コスト) − 10,000 − ガス代（USD）。正なら shot として記録
  4) CollateralRegistry の BaseRateUpdated ログ（償還のたびに出る）から、償還した取引の送り主（＝稼いでいる主体）と回数
稼いでいる主体の確認：Dune の Liquity 公式クエリ 5156867「Redemptions」（2026-12-13 08:39Z 時点で 2026-12-05 に rETH の償還）。
アドレス出典：https://docs.liquity.org/llms-full.txt（Technical Docs & Audits > Contract addresses、現行の mainnet）。
フォーク（Felix・Nerite・Quill・Ebisu・Ēnosys など）は TARGETS に1行足して広げる（アドレスはオンチェーンで確認してから）。
自己完結。RPC は中継の paper/<chain> だけ。署名鍵を持たず取引は送らない。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/"
PRICE_API = "https://coins.llama.fi/prices/current/"
HERE = Path(__file__).resolve().parent
TRADE_USDC = 10_000            # 試算の大きさ（USDC）
SELL_COST = 0.001              # 担保（WETH・wstETH・rETH）を売る時のコスト（手数料＋滑り）の見込み
REDEEM_GAS = 900_000           # 償還＋スワップ2回の取引のガスの見込み（改善ループが実測で直す）
TARGETS = {  # name: chain, CollateralRegistry, Curve の安定通貨/USDC プール, USDC, ネイティブの価格キー, ログ1回の最大ブロック数
    "liquity_v2_ethereum": {
        "chain": "ethereum",
        "registry": "0xf949982b91c8c61e952b3ba942cbbfaef5386684",
        "pool": "0xefc6516323fbd28e80b85a497b65a86243a54b3e",
        "usdc": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
        "native": "coingecko:ethereum",
        "max_range": 2000,
    },
}


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()


TOPIC_BASE_RATE = "0x" + sel("BaseRateUpdated(uint256)").hex()


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def call(chain, to, sig, types=(), args=()):
    data = sel(sig)[:4] + (encode(list(types), list(args)) if types else b"")
    r = rpc(chain, "eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"])
    return bytes.fromhex(r[2:])


def uint(b):
    return decode(["uint256"], b[:32])[0] if len(b) >= 32 else None


def price(keys):
    try:
        r = requests.get(PRICE_API + ",".join(keys), timeout=30).json()["coins"]
        return {k: v["price"] for k, v in r.items()}
    except Exception:  # noqa: BLE001
        return {}


def evaluate(bold_out, rate, trade_usdc, gas_usd, sell_cost=SELL_COST):
    """BOLD を trade_usdc で買って償還し、担保を売った時の推定純益（USD）。bold_out は受け取る BOLD の量。"""
    return bold_out * (1 - rate - sell_cost) - trade_usdc - gas_usd


def step(state):
    out = {"opportunities": 0, "positive": 0, "est_net_usd": 0.0, "errors": 0}
    summary = {}
    px = price([t["native"] for t in TARGETS.values()])
    for name, t in TARGETS.items():
        chain, reg = t["chain"], t["registry"]
        cs = state.setdefault(name, {"polls": 0, "shots": 0, "best_net_usd": None, "min_rate": None,
                                     "redeems": 0, "redeemers": {}, "discount_max": None})
        try:
            if "coins" not in cs:   # プールのどちらが USDC かを確かめる（違えば止める）
                c0 = "0x" + call(chain, t["pool"], "coins(uint256)", ["uint256"], [0])[12:32].hex()
                c1 = "0x" + call(chain, t["pool"], "coins(uint256)", ["uint256"], [1])[12:32].hex()
                if t["usdc"].lower() not in (c0, c1):
                    raise RuntimeError(f"pool coins mismatch {c0} {c1}")
                cs["coins"] = [c0, c1]
            iu = cs["coins"].index(t["usdc"].lower())
            rate = uint(call(chain, reg, "getRedemptionRateWithDecay()")) / 1e18
            bold_out = uint(call(chain, t["pool"], "get_dy(int128,int128,uint256)", ["int128", "int128", "uint256"],
                                 [iu, 1 - iu, TRADE_USDC * 10**6])) / 1e18
            gwei = int(rpc(chain, "eth_gasPrice", []), 16) / 1e9
            nat = px.get(t["native"])
            gas_usd = REDEEM_GAS * gwei * 1e-9 * nat if nat else None
            buy_px = TRADE_USDC / bold_out if bold_out else None
            net = evaluate(bold_out, rate, TRADE_USDC, gas_usd or 0)
            cs["polls"] += 1
            cs["last"] = {"t": int(time.time()), "rate": round(rate, 5), "bold_buy_px": round(buy_px, 5) if buy_px else None,
                          "gas_usd": round(gas_usd, 2) if gas_usd else None, "est_net_usd": round(net, 2)}
            cs["min_rate"] = rate if cs["min_rate"] is None else min(cs["min_rate"], rate)
            disc = 1 - buy_px if buy_px else None
            if disc is not None:
                cs["discount_max"] = disc if cs["discount_max"] is None else max(cs["discount_max"], disc)
            cs["best_net_usd"] = net if cs["best_net_usd"] is None else max(cs["best_net_usd"], net)
            if gas_usd is not None and net > 0:
                cs["shots"] += 1
                out["opportunities"] += 1
                out["positive"] += 1
                out["est_net_usd"] += round(net, 2)
                with open(HERE / "paper.jsonl", "a") as f:
                    f.write(json.dumps({"t": int(time.time()), "event": "shot", "target": name, **cs["last"]}) + "\n")
            # 実際に償還している主体（BaseRateUpdated は償還のたびに出る）
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            frm = max(cs.get("last_block", head - t["max_range"]), head - t["max_range"]) + 1
            if frm <= head:
                logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head), "address": reg,
                                                   "topics": [TOPIC_BASE_RATE]}])
                for h in list({lg["transactionHash"] for lg in logs})[:10]:
                    tx = rpc(chain, "eth_getTransactionByHash", [h]) or {}
                    who = (tx.get("from") or "?").lower()
                    cs["redeemers"][who] = cs["redeemers"].get(who, 0) + 1
                    cs["redeems"] += 1
            cs["last_block"] = head
            cs.pop("last_error", None)
        except Exception as e:  # noqa: BLE001
            cs["last_error"] = str(e)[:200]
            out["errors"] += 1
        summary[name] = {k: v for k, v in cs.items() if k not in ("coins",)}
        summary[name]["redeemers"] = dict(sorted(cs["redeemers"].items(), key=lambda kv: -kv[1])[:5])
    (HERE / "stats.json").write_text(json.dumps(summary, indent=1))
    out["est_net_usd"] = round(out["est_net_usd"], 2)
    out["targets"] = {n: (s.get("last") or {}) | {"err": s.get("last_error")} for n, s in summary.items()}
    return out
