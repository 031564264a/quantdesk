"""偵察役：決まっているがまだ効いていない「設定の変更」を先に読む（2026-12-25 scout-pc）。

なぜ：値動きも利息も無くても、清算の基準（LTV・清算のしきい値）が下がれば口座は割れる。下がる日時は前もってチェーンに書いてある。
台帳・流し見は起きた後しか出さない。HyperEVM の Euler の金庫 0xf9bb65e1… の清算 60 件は、60 日かけて基準を 0 へ下げている間に起き、下げ終わると止まった。
使い方（clone の根で。読むだけ・tools/rpc_quick.py を通す）:
  PYTHONUTF8=1 python tools/scout_batch_pending.py euler [ethereum,base,…]     いま下げている途中の Euler v2 の金庫（LTVFull）
  PYTHONUTF8=1 python tools/scout_batch_pending.py aave [ethereum,…]           まだ実行されていない Aave の変更の中身（しきい値・金利・値段の係）
  PYTHONUTF8=1 python tools/scout_batch_pending.py queue ethereum 0x<タイムロック>,…  予約された取引を、その時刻に進めて eth_simulateV1 で動かし、出る印を並べる
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

MC = "0xcA11bde05977b3631167028862bE2a173976CA11"
KEEP = 2 ** 256 - 42          # Aave の「変えない」の印（EngineFlags.KEEP_CURRENT）
EULER = {
    "ethereum": ["0x29a56a1b8214D9Cf7c5561811750D5cBDb45CC8e"], "base": ["0x7F321498A801A191a93C840750ed637149dDf8D0"],
    "arbitrum": ["0x78Df1CF5bf06a7f27f2ACc580B934238C1b80D50", "0x4e464edf15188bfa63f836f86546128061e92625"],
    "unichain": ["0xbad8b5bdfb2bcbcd78cc9f1573d3aad6e865e752"], "plasma": ["0x42388213c6f56d7e1477632b58ae6bba9adeeea3"],
    "bsc": ["0x7f53e2755eb3c43824e162f7f6f087832b9c9df6"], "berachain": ["0x5c13fb43ae9bae8470f646ea647784534e9543af"],
    "bob": ["0x046a9837a61d6b6263f54f4e27ee072ba4bdc7e4"], "hyperevm": ["0xcf5552580fd364cdbbfcb5ae345f75674c59273a"],
    "monad": ["0xba4dd672062de8feedb665dd4410658864483f1e"], "sonic": ["0xF075cC8660B51D0b8a4474e3f47eDAC5fA034cFB"]}
AAVE = {
    "ethereum": "0xdAbad81aF85554E9ae636395611C58F7eC1aAEc5", "arbitrum": "0x89644CA1bB8064760312AE4F03ea41b05dA3637C",
    "avalanche": "0x1140CB7CAfAcC745771C2Ea31e7B5C653c5d0B80", "base": "0x2DC219E716793fb4b21548C0f009Ba3Af753ab01",
    "bsc": "0xE5EF2Dd06755A97e975f7E282f828224F2C3e627", "gnosis": "0x9A1F491B86D09fC1484b5fab10041B189B60756b",
    "optimism": "0x0E1a3Af1f9cC76A62eD31eDedca291E63632e7c4", "polygon": "0x401B5D0294E23637c18fcc38b1Bca814CDa2637C",
    "scroll": "0x6b6B41c0f8C223715f712BE83ceC3c37bbfDC3fE", "linea": "0x3BcE23a1363728091bc57A58a226CF2940C2e074",
    "sonic": "0x0846C28Dd54DEA4Fd7Fb31bcc5EB81673D68c695", "celo": "0xE48E10834C04E394A04BF22a565D063D40b9FA42",
    "metis": "0x2233F8A66A728FBa6E1dC95570B25360D07D5524", "plasma": "0xe76EB348E65eF163d85ce282125FF5a7F5712A1d"}
PAYLOAD = "(address,uint8,uint8,uint40,uint40,uint40,uint40,uint40,uint40,uint40,(address,bool,uint8,uint256,string,bytes)[])"
UPDATES = ("collateralsUpdates()", "eModeCategoriesUpdates()", "rateStrategiesUpdates()", "borrowsUpdates()", "capsUpdates()", "newListings()", "assetsEModeUpdates()", "priceFeedsUpdates()")
QUEUE = "QueueTransaction(bytes32,address,uint256,string,bytes,uint256)"


def _k(s):
    from eth_hash.auto import keccak
    return keccak(s.encode())


def data(sig, args=()):
    from eth_abi import encode
    ty = [x for x in sig[sig.index("(") + 1:-1].split(",") if x]
    return "0x" + _k(sig)[:4].hex() + encode(ty, list(args)).hex()


def ramping(ltv, now):
    """LTVFull の答え (借入の基準, 清算の基準, 下げる前, 終わりの時刻, 長さ) が、いま下げている途中か。"""
    _, target, start, end, dur = ltv
    return dur > 0 and end > now and start > target


def ltv_at(ltv, t):
    """時刻 t の清算の基準（1e4 が 100%）。Euler は下げる時だけ、終わりへ向けてまっすぐ下がる。"""
    _, target, start, end, dur = ltv
    return target if t >= end or start <= target or not dur else target + (start - target) * min(end - t, dur) // dur


def ask(chain, calls):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", "-"], input=json.dumps({"calls": calls}).encode(), capture_output=True,
                       env=dict(os.environ, PYTHONUTF8="1"))
    try:
        return json.loads(p.stdout)["calls"]
    except ValueError:
        return [{"error": p.stderr.decode("utf-8", "replace")[-200:]}] * len(calls)


def multi(chain, items, n=200):
    """items：(宛先, 関数, 引数, 返りの型)。読めないものは None。"""
    from eth_abi import decode, encode
    calls = []
    for i in range(0, len(items), n):
        b = [(a, True, bytes.fromhex(data(s, ar)[2:])) for a, s, ar, _ in items[i:i + n]]
        calls.append({"method": "eth_call", "params": [{"to": MC, "data": "0x" + _k("aggregate3((address,bool,bytes)[])")[:4].hex() + encode(["(address,bool,bytes)[]"], [b]).hex()}, "latest"]})
    out = []
    for j in range(0, len(calls), 50):
        for i, c in enumerate(ask(chain, calls[j:j + 50])):
            size = len(items[(j + i) * n:(j + i + 1) * n])
            v = c.get("result")
            out += decode(["(bool,bytes)[]"], bytes.fromhex(v[2:]))[0] if v and v != "0x" else [(False, b"")] * size
    res = []
    for (ok, b), it in zip(out, items):
        try:
            x = decode(it[3], b) if ok and it[3] else (b if ok else None)
            res.append(x[0] if isinstance(x, tuple) and len(x) == 1 else x)
        except Exception:
            res.append(None)
    return res


def euler(chain):
    now, lines = time.time(), []
    for f in EULER[chain]:
        n = multi(chain, [(f, "getProxyListLength()", (), ["uint256"])])[0]
        if n is None:
            lines.append(f"{chain} {f} 読めない")
            continue
        vs = [v for p in multi(chain, [(f, "getProxyListSlice(uint256,uint256)", (i, min(n, i + 200)), ["address[]"]) for i in range(0, n, 200)], 1) for v in p or ()]
        ls = multi(chain, [(v, "LTVList()", (), ["address[]"]) for v in vs], 100)
        it = [(v, c) for v, l in zip(vs, ls) for c in l or ()]
        r = multi(chain, [(v, "LTVFull(address)", (c,), ["uint16", "uint16", "uint16", "uint48", "uint32"]) for v, c in it])
        act = [(v, c, x) for (v, c), x in zip(it, r) if x and ramping(x, now)]
        debt = dict(zip([v for v, _, _ in act], multi(chain, [(v, "totalBorrows()", (), ["uint256"]) for v, _, _ in act]))) if act else {}
        lines.append(f"{chain} {f} 金庫 {len(vs)}/{n}・組 {len(it)}（読めない {sum(x is None for x in r)}）・下げている途中 {len(act)}")
        lines += [f"  金庫 {v} 担保 {c} いま {ltv_at(x, now)} → {x[1]}、終わり {time.strftime('%Y-%m-%d %H:%M', time.gmtime(x[3]))} UTC、借金（最小の単位）{debt.get(v)}" for v, c, x in act]
    return lines


def aave(chain, look=60):
    pc = AAVE[chain]
    n = multi(chain, [(pc, "getPayloadsCount()", (), ["uint40"])])[0]
    if n is None:
        return [f"{chain} 読めない"]
    ids = list(range(max(0, n - look), n))
    ps = multi(chain, [(pc, "getPayloadById(uint40)", (i,), [PAYLOAD]) for i in ids], 15)
    todo = [(i, p, a[0]) for i, p in zip(ids, ps) if p and p[2] in (1, 2) and p[9 - 2] > time.time() for a in p[10]]
    r = multi(chain, [(t, u, (), None) for _, _, t in todo for u in UPDATES], 60)
    lines = [f"{chain} 全部 {n}・まだ実行されていない契約 {len(todo)}（読めない {sum(p is None for p in ps)}）"]
    for j, (i, p, t) in enumerate(todo):
        got = [u for u, b in zip(UPDATES, r[j * len(UPDATES):]) if b and len(b) > 64]
        lines.append(f"  {i} 状態 {p[2]}（1＝投票の前か途中、2＝予約済み）作成 {time.strftime('%m-%d %H:%M', time.gmtime(p[3]))} 予約 {p[4]} {t} {' '.join(got) or '（中身の一覧なし）'}")
    return lines


def queue(chain, locks):
    from eth_abi import decode
    head = int(ask(chain, [{"method": "eth_blockNumber", "params": []}])[0]["result"], 16)
    cs = ask(chain, [{"method": "eth_getLogs", "params": [{"address": locks, "topics": ["0x" + _k(QUEUE).hex()], "fromBlock": hex(head - (i + 1) * 1000 + 1), "toBlock": hex(head - i * 1000)}]} for i in range(50)])
    print(f"{chain} 予約のログ：読めた区間 {sum(isinstance(c.get('result'), list) for c in cs)}/50（1,000 ブロックずつ）")
    by = {}
    for lg in (x for c in cs for x in c.get("result") or ()):
        v, s, d, eta = decode(["uint256", "string", "bytes", "uint256"], bytes.fromhex(lg["data"][2:]))
        if eta > time.time():
            by.setdefault((lg["address"], eta), []).append((int(lg["logIndex"], 16), "0x" + lg["topics"][2][-40:], v, s, d))
    for (lock, eta), q in sorted(by.items(), key=lambda z: z[0][1]):
        adm = multi(chain, [(lock, "admin()", (), ["address"])])[0]
        calls = [{"from": adm, "to": lock, "gas": hex(8_000_000), "data": data("executeTransaction(address,uint256,string,bytes,uint256)", (t, v, s, d, eta))} for _, t, v, s, d in sorted(q)]
        r = ask(chain, [{"method": "eth_simulateV1", "params": [{"blockStateCalls": [{"blockOverrides": {"time": hex(eta + 60)}, "stateOverrides": {adm: {"balance": hex(10 ** 20)}}, "calls": calls}]}, "latest"]}])[0].get("result")
        print(f"{lock} {time.strftime('%Y-%m-%d %H:%M', time.gmtime(eta))} UTC から {len(q)} 件")
        for (_, t, v, s, d), c in zip(sorted(q), r[0]["calls"] if r else [{}] * len(q)):
            print(f"  {t} {s[:60]} 試し {c.get('status', '読めない')} 印 {len(c.get('logs', []))} {(c.get('error') or {}).get('message', '')[:120]}")
            for lg in c.get("logs", [])[:80]:
                print(f"    {lg['address']} {lg['topics'][0]} {lg['data'][:200]}")


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    if kind == "queue" and len(sys.argv) == 4:
        return queue(sys.argv[2], sys.argv[3].lower().split(","))
    table = {"euler": (euler, EULER), "aave": (aave, AAVE)}.get(kind)
    if not table:
        sys.exit(__doc__)
    chains = sys.argv[2].split(",") if len(sys.argv) > 2 else list(table[1])
    with ThreadPoolExecutor(4) as ex:
        for lines in ex.map(table[0], chains):
            print("\n".join(lines))


if __name__ == "__main__":
    main()
