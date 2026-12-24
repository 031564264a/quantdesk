"""偵察役：V3 型のルーター・NPM に残った通貨（sweepToken／unwrapWETH9／refundETH でだれでも受け取れる形）を
全チェーンで状態だけから読む（2026-12-25 scout-fable-pc）。

読むだけ。チェーンごとに tools/rpc_quick.py を 1 回（Multicall3 の aggregate3・allowFailure）呼ぶ。
見る通貨は live/ai_live.py の CASH（換金できるお金の表）と native。番地は覚えで並べたものなので、
factory()（Pancake は deployer()、UniversalRouter は supportsInterface）が答えた番地だけを「ある」と数える（答えない番地の残高 0 は「無い」と区別する）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_router_leftover.py [--only base,ethereum] [--out 出力.json]
"""
import argparse
import ast
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MC = "0xcA11bde05977b3631167028862bE2a173976CA11"
HOLDERS = {
    "0xE592427A0AEce92De3Edee1F18E0157C05861564": "uni_v3_SwapRouter",
    "0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45": "uni_SwapRouter02",
    "0x2626664c2603336E57B271c5C0b26F421741e481": "uni_SwapRouter02_base",
    "0xC36442b4a4522E871399CD717aBDD847Ab11FE88": "uni_v3_NPM",
    "0x03a520b32C04BF3bEEf7BEb72E919cf822Ed34f1": "uni_v3_NPM_base",
    "0x3fC91A3afd70395Cd496C647d5a6CC9D4B2b7FAD": "uni_UniversalRouter",
    "0x66a9893cC07D91D95644AEDD05D03f95e1dBA8Af": "uni_UniversalRouter_v4",
    "0x6fF5693b99212Da76ad316178A184AB56D299b43": "uni_UniversalRouter_v4_base",
    "0xEf1c6E67703c7BD7107eed8303Fbe6EC2554BF6B": "uni_UniversalRouter_old",
    "0x13f4EA83D0bd40E75C8222255bc855a974568Dd4": "pancake_SmartRouter",
    "0x1b81D678ffb9C0263b24A97847620C99d213eB14": "pancake_v3_SwapRouter",
    "0x46A15B0b27311cedF172AB29E4f4766fbE7F4364": "pancake_v3_NPM",
    "0xBE6D8f0d05cC4be24d5167a3eF062215bE6D18a5": "aero_slipstream_SwapRouter",
    "0x827922686190790b37229fd06084350E74485b72": "aero_slipstream_NPM",
    "0x6Cb442acF35158D5eDa88fe602221b67B400Be3E": "aero_UniversalRouter",
    "0x8eF88E4c7CfbbaC1C163f7eddd4B578792201de6": "quick_v3_NPM",
    "0xf5b509bB0909a69B1c207E495f687a596C168E12": "quick_v3_SwapRouter",
    "0x00c7f3082833e796A5b3e4Bd59f6642FF44DCD15": "camelot_v3_NPM",
    "0x1F721E2E82F6676FCE4eA07A5958cF098D339e18": "camelot_v3_SwapRouter",
}


def cash_table():
    src = open(os.path.join(ROOT, "live", "ai_live.py"), encoding="utf-8").read()
    i = src.index("\nCASH = {") + 1
    j = src.index("\n}\n", i) + 2
    return ast.literal_eval(src[i + len("CASH = "):j])


def enc_agg3(calls):
    # aggregate3((address,bool,bytes)[])
    head = "82ad56cb" + (32).to_bytes(32, "big").hex() + len(calls).to_bytes(32, "big").hex()
    offs, tails, off = [], [], 32 * len(calls)
    for to, data in calls:
        b = bytes.fromhex(data)
        pad = b + b"\x00" * ((32 - len(b) % 32) % 32)
        t = (bytes(12) + bytes.fromhex(to[2:])).hex() + (1).to_bytes(32, "big").hex() + (96).to_bytes(32, "big").hex() \
            + len(b).to_bytes(32, "big").hex() + pad.hex()
        offs.append(off.to_bytes(32, "big").hex())
        tails.append(t)
        off += len(t) // 2
    return "0x" + head + "".join(offs) + "".join(tails)


def dec_agg3(hexs, n):
    b = bytes.fromhex(hexs[2:])
    base = 64
    out = []
    for k in range(n):
        o = int.from_bytes(b[base + 32 * k: base + 32 * k + 32], "big") + base
        ok = int.from_bytes(b[o:o + 32], "big")
        ln = int.from_bytes(b[o + 64 + 0:o + 96], "big")
        out.append((bool(ok), b[o + 96:o + 96 + ln]))
    return out


def one(chain, toks):
    calls, meta = [], []
    for h in HOLDERS:
        calls.append((h, "c45a0155")); meta.append((h, "factory"))
        calls.append((h, "d5f39488")); meta.append((h, "deployer"))
        # UniversalRouter は factory() を持たない。ERC165 の supportsInterface(0x01ffc9a7) に true と答えるかで「ある」を見る
        calls.append((h, "01ffc9a7" + "01ffc9a7".ljust(64, "0"))); meta.append((h, "erc165"))
        calls.append((MC, "4d2301cc" + (bytes(12) + bytes.fromhex(h[2:])).hex())); meta.append((h, "native"))
        for t in toks:
            calls.append((t, "70a08231" + (bytes(12) + bytes.fromhex(h[2:])).hex())); meta.append((h, t))
    for t in toks:
        calls.append((t, "313ce567")); meta.append(("dec", t))
    req = {"chain": chain, "calls": [{"method": "eth_call", "params": [{"to": MC, "data": enc_agg3(calls)}, "latest"]}]}
    fd, p = tempfile.mkstemp(prefix="rl_%s_" % chain, suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(req, f)
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", p], capture_output=True,
                           env=dict(os.environ, PYTHONUTF8="1"), timeout=110, cwd=ROOT)
        d = json.loads(r.stdout.decode("utf-8"))
        res = d["calls"][0].get("result")
        if not isinstance(res, str) or len(res) < 130:
            return chain, None, str(d["calls"][0].get("error") or res)[:120]
        outs = dec_agg3(res, len(calls))
    except Exception as e:  # 読めないチェーンは「未確認」
        return chain, None, repr(e)[:120]
    finally:
        os.unlink(p)
    dec = {m[1]: int.from_bytes(b, "big") for m, (ok, b) in zip(meta, outs) if m[0] == "dec" and ok and b}
    rows = {}
    for (h, k), (ok, b) in zip(meta, outs):
        if h == "dec":
            continue
        r = rows.setdefault(h, {"exists": False, "bal": {}})
        if k in ("factory", "deployer", "erc165"):
            r["exists"] = r["exists"] or (ok and len(b) == 32 and any(b))
        elif ok and b:
            v = int.from_bytes(b[:32], "big")
            if v:
                r["bal"][k] = v / 10 ** (18 if k == "native" else dec.get(k, 18))
    return chain, rows, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    cash = cash_table()
    chains = [c for c in cash if not a.only or c in a.only.split(",")]
    result, unread = {}, {}
    with ThreadPoolExecutor(4) as ex:
        for chain, rows, err in ex.map(lambda c: one(c, list(cash[c])), chains):
            if rows is None:
                unread[chain] = err
                continue
            ex_rows = {h: r for h, r in rows.items() if r["exists"]}
            result[chain] = ex_rows
            for h, r in ex_rows.items():
                kinds = {t: cash[chain].get(t, "native") for t in r["bal"]}
                bal = " ".join("%s(%s)=%.6g" % (t[:10], kinds[t], v) for t, v in r["bal"].items())
                print("%-12s %-28s %s %s" % (chain, HOLDERS[h], h[:10], bal or "-"), flush=True)
    print("読めたチェーン %d・読めない %d：%s" % (len(result), len(unread), json.dumps(unread, ensure_ascii=False)[:1500]))
    if a.out:
        json.dump({"result": result, "unread": unread}, open(a.out, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
