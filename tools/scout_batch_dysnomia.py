"""PulseChain の定額の売り場（Purchase(address,uint256)・Redeem・GetMarketRate を持つトークン。AFFECTION の系統）を、PulseX の全部の池から探す（12-25 earner-pc）。

なぜ：0x515367edd1ff94dbd0156e0058ab38717e4b2add が、この口で定額で受け取ったコインを池で売り、約 33 分に 11 取引で +548,390 WPLS を取った。
やり方：仮の契約（tools/scout_probe/D.sol、state override）で 1 回の eth_call に池 2,000 個。読むだけ・公開 RPC・同時 4 本まで。結果は --out の JSON。
使い方：(cd tools/scout_probe && forge build)、PYTHONUTF8=1 python tools/scout_batch_dysnomia.py pairs|doors --out <dir>
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from Crypto.Hash import keccak
from eth_abi import decode, encode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_quick import _post, nodes  # noqa: E402

ME = "0x00000000000000000000000000000000000fb3f3"
SENDER = "0x515367edd1ff94dbd0156e0058ab38717e4b2add"   # 番地 0 のままだと tx.origin を見る口が全部取り消しになる
FACT = {"px1": "0x1715a3e4a142d8b698131108995174f37aeba10d", "px2": "0x29ea7545def87022badc76323f373ea1e707c523"}
AFF = "0x24f0154c1dce548adf15da2098fdd8b8a3b8151d"
CODE = json.loads((Path(__file__).resolve().parent / "scout_probe/out/D.sol/D.json").read_text())["deployedBytecode"]["object"]
URLS = sorted(nodes("pls"), key=lambda u: "publicnode" not in u)   # publicnode は 500 個の読みに 0.1 秒、ほかは 1〜2 秒（12-25）


def sel(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()[:4]


def call(data, k=0, gas=48_000_000, to=ME, ov=None):
    err = None
    for i in range(6):
        u = URLS[i % min(4, len(URLS))]
        try:
            j = _post(u, {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"from": SENDER, "to": to, "gas": hex(gas), "data": "0x" + data.hex()}, "latest", ov or {ME: {"code": CODE}}]}, 25)
            if isinstance(j.get("result"), str) and len(j["result"]) > 66:
                return bytes.fromhex(j["result"][2:])
            err = j.get("error")
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}:{str(e)[:80]}"
        time.sleep(0.3)
    return err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("pairs", "doors"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=2000)
    a = ap.parse_args()
    out, t0 = Path(a.out), time.time()
    if a.what == "pairs":
        jobs = [(f, s) for f, m in (("px1", 66_000), ("px2", 196_000)) for s in range(0, m, a.n)]

        def one(x):
            i, (f, s) = x
            return f, s, call(sel("pairs(address,uint256,uint256)") + encode(["address", "uint256", "uint256"], [FACT[f], s, a.n]), i)
        with ThreadPoolExecutor(4) as ex:
            rs = list(ex.map(one, enumerate(jobs)))
        rows, bad = [], []
        for f, s, r in rs:
            if not isinstance(r, bytes):
                bad.append((f, s, str(r)[:150]))
                continue
            b = decode(["bytes"], r)[0]
            for i in range(0, len(b), 60):
                if any(b[i + 40:i + 60]):
                    rows.append((f, "0x" + b[i:i + 20].hex(), "0x" + b[i + 20:i + 40].hex(), "0x" + b[i + 40:i + 60].hex()))
        (out / "pairs.json").write_text(json.dumps(rows))
        print("池", len(rows), "読めない区間", len(bad), bad[:3], f"{time.time() - t0:.0f} 秒")
        return
    rows = json.loads((out / "pairs.json").read_text())
    toks = sorted({t for r in rows for t in r[1:3]})
    jobs = [toks[i:i + 500] for i in range(0, len(toks), 500)]
    with ThreadPoolExecutor(4) as ex:
        rs = list(ex.map(lambda x: call(sel("doors(address[],address,bytes4)") + encode(["address[]", "address", "bytes4"], [x[1], AFF, sel("GetMarketRate(address)")]), x[0], 30_000_000), enumerate(jobs)))
    got, bad = [], 0
    for part, r in zip(jobs, rs):
        if not isinstance(r, bytes):
            bad += len(part)
            print("!!", str(r)[:150])
            continue
        v = decode(["uint256[]"], r)[0]
        got += [(t, str(v[3 * i + 1]), str(v[3 * i + 2])) for i, t in enumerate(part) if v[3 * i]]
    (out / "doors.json").write_text(json.dumps(got))
    print("トークン", len(toks), "口を持つもの", len(got), "AFFECTION で買えるもの", sum(g[1] != "0" for g in got), "読めない", bad, f"{time.time() - t0:.0f} 秒")


if __name__ == "__main__":
    main()
