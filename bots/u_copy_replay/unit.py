"""u_copy_replay（runner の単位）：プラスだった稼ぎ手の取引を「自分が出していたら」で試し、すぐまねられるかを分ける。

なぜ（12-16 14:03 オーナー指示）：
  「エッジは何度も現れない。利益が取れる方法があればすぐに真似をする。どんなに小さな利益でもコツコツ積み上げる」。
  これまでは稼ぎ手を見つけても、まねる型が無く、誰も作っていなかった（機会カードが needs_template のまま）。
やり方（1 回 50 秒の予算。読むだけ、取引は送らない。中継の research レーンだけ）：
  1. u_earner_verify が plausible（1 件でもガス代を引いてプラス）にした稼ぎ手のノートから、証拠の取引を読む。
  2. 元の取引をその 1 ブロック前で eth_call する（再現できるか。古いブロックを読めない RPC なら no_archive）。
  3. 同じ呼び出しを、試し打ち用の契約 CopyProbe（contracts/CopyProbe.sol、state override で置くだけ）から出す。
     calldata の中の稼ぎ手のアドレスは CopyProbe のアドレスに置き換える（受取人を自分にする）。
     CopyProbe が返す残高の増減（その取引で動いたトークンと ETH）を DeFiLlama の価格で USD にし、元の取引のガス代を引く。
  4. 判定：copy_ok（そのまま出してプラス）/ copy_no_profit（通るがプラスでない）/ copy_revert（相手専用の契約か、元手が要る）/
     orig_fail（元の取引も再現できない）/ no_archive。
  copy_ok は「1 回の取引でそのまままねられる」もの。本番は同じ呼び出しを、利益が出なければ取り消す契約から出す形（atomic_revert）になる。
まねる相手：notes/earners の plausible の稼ぎ手（u_earner_verify の cumulative.plausible）。
割り込み（サンドイッチ・フロントラン）はしない：見るのは確定した過去の取引だけ。公開の待ち行列は読まない。
"""
import json
import re
import time
from pathlib import Path

import requests
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_copy_replay"}
STEP_BUDGET_SEC = 50
TX_PER_EARNER = 3
EARNERS = Path(__file__).resolve().parents[2] / "notes" / "earners"
SB = Path(__file__).resolve().parents[2] / "runner" / "scoreboard.json"
PROBE = "0x00000000000000000000000000000000c0b1e5"[:2] + "0" * 34 + "c0b1e5"   # 試し打ちの契約を置く仮のアドレス
CALLER = "0x00000000000000000000000000000000000ca11e"
RUNTIME = "0x608060405260043610610020575f3560e01c8063959475351461002b575f80fd5b3661002757005b5f80fd5b348015610036575f80fd5b5061004a61004536600461036c565b610063565b60405161005a949392919061043d565b60405180910390f35b5f6060808284818167ffffffffffffffff811115610083576100836104c8565b6040519080825280602002602001820160405280156100ac578160200160208202803683370190505b5090505f5b8281101561010d576100e88989838181106100ce576100ce6104dc565b90506020020160208101906100e391906104f0565b61023c565b8282815181106100fa576100fa6104dc565b60209081029190910101526001016100b1565b505f4790508c6001600160a01b03168a8d8d60405161012d929190610510565b5f6040518083038185875af1925050503d805f8114610167576040519150601f19603f3d011682016040523d82523d5f602084013e61016c565b606091505b5090975095508267ffffffffffffffff81111561018b5761018b6104c8565b6040519080825280602002602001820160405280156101b4578160200160208202803683370190505b5094505f5b8381101561021f578281815181106101d3576101d36104dc565b60200260200101516101f08b8b848181106100ce576100ce6104dc565b6101fa919061051f565b86828151811061020c5761020c6104dc565b60209081029190910101526001016101b9565b5061022a814761051f565b93505050509650965096509692505050565b604080513060248083019190915282518083039091018152604490910182526020810180516001600160e01b03166370a0823160e01b17905290515f91829182916001600160a01b038616916102929190610551565b5f60405180830381855afa9150503d805f81146102ca576040519150601f19603f3d011682016040523d82523d5f602084013e6102cf565b606091505b50915091508180156102e357506020815110155b6102ed575f610301565b80806020019051810190610301919061056c565b949350505050565b80356001600160a01b038116811461031f575f80fd5b919050565b5f8083601f840112610334575f80fd5b50813567ffffffffffffffff81111561034b575f80fd5b6020830191508360208260051b8501011115610365575f80fd5b9250929050565b5f805f805f8060808789031215610381575f80fd5b61038a87610309565b9550602087013567ffffffffffffffff808211156103a6575f80fd5b818901915089601f8301126103b9575f80fd5b8135818111156103c7575f80fd5b8a60208285010111156103d8575f80fd5b602083019750809650506040890135945060608901359150808211156103fc575f80fd5b5061040989828a01610324565b979a9699509497509295939492505050565b5f5b8381101561043557818101518382015260200161041d565b50505f910152565b84151581525f60206080602084015285518060808501526104658160a0860160208a0161041b565b601f01601f1916830183810360a09081016040860152865190820181905260208701915f9160c0909101905b808310156104b15783518252928401926001929092019190840190610491565b508094505050505082606083015295945050505050565b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215610500575f80fd5b61050982610309565b9392505050565b818382375f9101908152919050565b8181035f83128015838313168383128216171561054a57634e487b7160e01b5f52601160045260245ffd5b5092915050565b5f825161056281846020870161041b565b9190910192915050565b5f6020828403121561057c575f80fd5b505191905056fea2646970667358221220dcefff5df14105bf0d382c41986230c020769140d15fb6f44bb6b6466e0331dc64736f6c63430008180033"
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
PROBE_SIG = bytes.fromhex("95947535")   # probe(address,bytes,uint256,address[])
NATIVE = {"polygon": "coingecko:polygon-ecosystem-token", "bsc": "coingecko:binancecoin", "avalanche": "coingecko:avalanche-2",
          "gnosis": "coingecko:xdai", "celo": "coingecko:celo", "mantle": "coingecko:mantle", "sonic": "coingecko:sonic-3",
          "fantom": "coingecko:fantom", "hyperevm": "coingecko:hyperliquid", "metis": "coingecko:metis-token"}
LLAMA_CHAIN = {"bnb": "bsc", "avalanche": "avax", "zksync": "era", "hyperevm": "hyperliquid"}


def rpc(chain, method, params, timeout=30):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def prices(keys, cache):
    need = [k for k in keys if k not in cache]
    for i in range(0, len(need), 40):
        try:
            j = requests.get(LLAMA + ",".join(need[i:i + 40]), timeout=30).json().get("coins", {})
        except Exception:  # noqa: BLE001
            j = {}
        for k in need[i:i + 40]:
            v = j.get(k) or j.get(k.lower()) or {}
            cache[k] = (v.get("price"), v.get("decimals"))
    return cache


def plausible_notes():
    try:
        b = json.loads(SB.read_text()).get("board", {})
    except Exception:  # noqa: BLE001
        return []
    cum = (((b.get("u_earner_verify") or {}).get("latest") or {}).get("cumulative") or {})
    # 12-16 14:25：プロトコルのイベント（清算・オークション・harvest・償還）で裏付けのある稼ぎ手だけを試す（オーナー指示）
    return list(cum.get("plausible_evented") or [])


def note_txs(name):
    t = (EARNERS / name).read_text()
    head = re.match(r"# (\S+) (0x[0-9a-fA-F]{40})", t)
    if not head:
        return None, None, []
    return head.group(1).lower(), head.group(2).lower(), re.findall(r"0x[0-9a-fA-F]{64}", t.split("証拠の取引：", 1)[-1])[:TX_PER_EARNER]


def swap_addr(data_hex, olds, new):
    """calldata の中の 32 バイトに詰めたアドレス（olds）を new に置き換える。"""
    d = data_hex.lower()
    pad_new = "0" * 24 + new.lower()[2:]
    n = 0
    for o in olds:
        p = "0" * 24 + o.lower()[2:]
        n += d.count(p)
        d = d.replace(p, pad_new)
    return d, n


def replay(chain, txh, earner, pcache):
    t = rpc(chain, "eth_getTransactionByHash", [txh])
    r = rpc(chain, "eth_getTransactionReceipt", [txh])
    if not t or not r or not t.get("to"):
        return {"tx": txh, "verdict": "orig_fail", "why": "no_tx"}
    blk = int(r["blockNumber"], 16) - 1
    frm, to, data = t["from"].lower(), t["to"].lower(), t.get("input") or "0x"
    value = int(t.get("value") or "0x0", 16)
    wallet = {frm, to, earner}
    tokens = []
    for lg in r.get("logs", []):
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0] == T_TRANSFER and ("0x" + tp[1][-40:] in wallet or "0x" + tp[2][-40:] in wallet):
            if lg["address"].lower() not in tokens:
                tokens.append(lg["address"].lower())
    out = {"tx": txh, "chain": chain, "to": to, "sel": data[:10], "block": blk + 1, "tokens": len(tokens)}
    # 2. 元の取引の再現
    try:
        rpc(chain, "eth_call", [{"from": frm, "to": to, "data": data, "value": hex(value)}, hex(blk)])
        out["orig_ok"] = True
    except Exception as ex:  # noqa: BLE001
        msg = str(ex).lower()
        if any(k in msg for k in ("missing trie", "historical", "archive", "not available", "pruned", "header not found")):
            return {**out, "verdict": "no_archive", "why": str(ex)[:120]}
        out["orig_ok"] = False
        out["orig_err"] = str(ex)[:120]
    # 3. 自分（CopyProbe）から同じ呼び出し
    d2, n_sub = swap_addr(data[2:], [frm, earner], PROBE)
    out["addr_substituted"] = n_sub
    call = PROBE_SIG + encode(["address", "bytes", "uint256", "address[]"], [to, bytes.fromhex(d2), value, tokens])
    ov = {PROBE: {"code": RUNTIME, "balance": hex(value + 10 ** 18)}}
    try:
        ret = rpc(chain, "eth_call", [{"from": CALLER, "to": PROBE, "data": "0x" + call.hex(), "gas": hex(30_000_000)}, hex(blk), ov])
    except Exception as ex:  # noqa: BLE001
        return {**out, "verdict": "orig_fail" if not out.get("orig_ok") else "copy_revert", "why": str(ex)[:120]}
    ok, _ret, deltas, eth_delta = decode(["bool", "bytes", "int256[]", "int256"], bytes.fromhex(ret[2:]))
    if not ok:
        return {**out, "verdict": "copy_revert" if out.get("orig_ok") else "orig_fail", "why": _ret[:4].hex()}
    lc = LLAMA_CHAIN.get(chain, chain)
    nat = NATIVE.get(chain, "coingecko:ethereum")
    prices([f"{lc}:{x}" for x in tokens] + [nat], pcache)
    usd, unpriced, unpriced_out = 0.0, 0, 0
    for tok, dlt in zip(tokens, deltas):
        if dlt == 0:
            continue
        p, dec = pcache.get(f"{lc}:{tok}", (None, None))
        if p is None or dec is None:
            unpriced += 1
            unpriced_out += dlt < 0
            continue
        usd += dlt / 10 ** dec * p
    npx = pcache.get(nat, (None, None))[0] or 0
    usd += eth_delta / 1e18 * npx   # 送った value（出金）と受け取った ETH の差
    gas = (int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16) + int(r.get("l1Fee") or "0x0", 16)) / 1e18 * npx
    if unpriced_out or not npx:     # 12-27：払った分・ガス代がドルにできない回は判定を保留（6 時間後にやり直す）
        return {**out, "verdict": "no_price", "why": "unpriced_out=%d native=%s" % (unpriced_out, npx or None), "unpriced": unpriced}
    net = usd - gas
    return {**out, "verdict": "copy_ok" if net > 0 else "copy_no_profit", "copy_net_usd": round(net, 4),
            "gas_usd": round(gas, 4), "unpriced": unpriced}


def step(state):
    t0 = time.time()
    done = state.setdefault("done", {})
    pcache = {}
    errors, new_ok, new_net = 0, 0, 0.0
    results = []
    for name in plausible_notes():
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        if name in done:
            continue
        try:
            chain, earner, txs = note_txs(name)
        except Exception:  # noqa: BLE001
            continue
        if not txs:
            done[name] = {"verdict": "no_tx", "t": int(t0)}
            continue
        rows = []
        for tx in txs:
            try:
                rows.append(replay(chain, tx, earner, pcache))
            except Exception as ex:  # noqa: BLE001
                errors += 1
                rows.append({"tx": tx, "verdict": "error", "why": str(ex)[:120]})
        order = ["copy_ok", "no_price", "copy_no_profit", "copy_revert", "orig_fail", "no_archive", "error"]
        # 12-27：同じ判定なら純益の大きい取引を代表にする（前は先頭）
        best = min(rows, key=lambda x: (order.index(x["verdict"]) if x["verdict"] in order else 9, -(x.get("copy_net_usd") or 0)))
        done[name] = {"verdict": best["verdict"], "t": int(t0), "chain": chain, "best": best,
                      "copy_ok_txs": [x["tx"] for x in rows if x["verdict"] == "copy_ok"]}
        results.append({"note": name, **done[name]})
        if best["verdict"] == "copy_ok":
            new_ok += 1
            new_net += best.get("copy_net_usd") or 0
    # error・no_archive・no_price は 6 時間後にやり直す
    for k in list(done):
        if done[k]["verdict"] in ("error", "no_archive", "no_price") and t0 - done[k]["t"] > 6 * 3600:
            del done[k]
    tally = {}
    for d in done.values():
        tally[d["verdict"]] = tally.get(d["verdict"], 0) + 1
    copy_ok = sorted([{"note": k, "chain": d.get("chain"), "net_usd": (d.get("best") or {}).get("copy_net_usd"),
                       "to": (d.get("best") or {}).get("to"), "sel": (d.get("best") or {}).get("sel"), "txs": d.get("copy_ok_txs")}
                      for k, d in done.items() if d["verdict"] == "copy_ok"], key=lambda x: -(x["net_usd"] or 0))
    return {"opportunities": new_ok, "est_net_usd": round(new_net, 4), "positive": new_ok, "errors": errors,
            "checked_this_run": len(results), "tally": tally, "copy_ok": copy_ok[:100], "recent": results[-20:],
            "note": "copy_ok＝稼ぎ手と同じ呼び出しを自分の契約から 1 ブロック前に出したらガス代を引いてプラス（そのまままねられる）。"
                    "copy_revert＝相手専用の契約か元手が要る（中身を読んで作り直す）。価格は今の値。読むだけ。"}
