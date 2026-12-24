"""偵察役：Splits の Swapper（溜まった通貨を、値段の係の値から割引で売る口。だれでも flash() を呼べる）を、工場の作成の番号から全部並べて中身を読む（2026-12-25 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。ログは読まない：
  工場の nonce（eth_getTransactionCount）＝作った数、番地＝CREATE(工場, 番号)。Multicall3 で 1 回 400 個ずつ読む。
出すもの：native か主な通貨の残高があるもの（番地・払う通貨・受取人・割引の係数・止まっているか・残高）。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_swapper.py base --tokens 0x…,0x… [--block 0x…] [--out x.json]
"""
import argparse
import json
import subprocess
import sys

import rlp
from Crypto.Hash import keccak
from eth_abi import decode, encode

FACTORY = "0xa244bbe019cf1ba177ee5a532250be2663fb55ca"
MC3 = "0xca11bde05977b3631167028862be2a173976ca11"


def kec(b):
    return keccak.new(digest_bits=256, data=b).digest()


def sel(sig):
    return kec(sig.encode())[:4]


def create_addr(factory, nonce):
    return "0x" + kec(rlp.encode([bytes.fromhex(factory[2:]), nonce]))[12:].hex()


def quick(chain, calls):
    """calls: [(method, params)] → 結果の並び（読めないものは None）。1 回 12 本ずつ。"""
    out = []
    for i in range(0, len(calls), 12):
        q = {"id": "x", "chain": chain, "calls": [{"method": m, "params": p} for m, p in calls[i:i + 12]]}
        p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", "-"], input=json.dumps(q), capture_output=True, text=True, encoding="utf-8")
        try:
            got = json.loads(p.stdout)["calls"]
        except Exception:
            print("読めない", (p.stdout + p.stderr)[-200:], file=sys.stderr)
            got = [{}] * len(q["calls"])
        out += [g.get("result") if isinstance(g.get("result"), str) else None for g in got]
    return out


def multicall(chain, items, block="latest", size=400):
    """items: [(to, data bytes)] → [(ok, bytes) か None]"""
    calls = []
    for i in range(0, len(items), size):
        d = sel("aggregate3((address,bool,bytes)[])") + encode(["(address,bool,bytes)[]"], [[(t, True, b) for t, b in items[i:i + size]]])
        calls.append(("eth_call", [{"to": MC3, "data": "0x" + d.hex()}, block]))
    out = []
    for i, r in enumerate(quick(chain, calls)):
        n = len(items[i * size:(i + 1) * size])
        out += list(decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]) if r and len(r) > 2 else [None] * n
    return out


def word(x):
    return int.from_bytes(x[1][:32], "big") if x and x[0] and len(x[1]) >= 32 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("--tokens", default="")
    ap.add_argument("--block", default="latest")
    ap.add_argument("--factory", default=FACTORY)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    n = int(quick(a.chain, [("eth_getTransactionCount", [a.factory, a.block])])[0], 16)
    ad = [create_addr(a.factory, i) for i in range(1, n)]
    toks = [t.lower() for t in a.tokens.split(",") if t]
    rows = {x: {"addr": x, "n": i + 1, "bal": {}} for i, x in enumerate(ad)}
    miss = 0
    cols = [("native", [(MC3, sel("getEthBalance(address)") + encode(["address"], [x])) for x in ad])]
    cols += [(t, [(t, sel("balanceOf(address)") + encode(["address"], [x])) for x in ad]) for t in toks]
    for name, items in cols:
        for x, r in zip(ad, multicall(a.chain, items, a.block)):
            v = word(r)
            if v is None:
                miss += 1
            elif v:
                rows[x]["bal"][name] = v
    hot = [x for x in ad if rows[x]["bal"]]
    for f in ("tokenToBeneficiary()", "beneficiary()", "oracle()", "defaultScaledOfferFactor()", "paused()", "owner()"):
        for x, r in zip(hot, multicall(a.chain, [(x, sel(f)) for x in hot], a.block)):
            v = word(r)
            rows[x][f[:-2]] = v if v is None or f[:-2] in ("defaultScaledOfferFactor", "paused") else f"0x{v:040x}"
    print(json.dumps({"chain": a.chain, "made": n - 1, "with_balance": len(hot), "unread": miss}, ensure_ascii=False))
    out = [rows[x] for x in hot]
    if a.out:
        json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    main()
