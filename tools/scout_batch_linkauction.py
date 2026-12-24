"""偵察役：Chainlink の手数料の競売（ethereum 0x8f3b89e0…、GPV2CompatibleAuction 1.0.0。USDC を LINK で売る）を、昔のブロックで測る（2026-12-25 scout-pc）。

ブロックごとに「USDC を amount だけ取るのに要る LINK」を bid(…, maxIn=1) の断りの中身（0x6b733cfb の 2 つ目の数）から読み、
同じブロックの Uniswap V3 で同じ USDC から買える LINK（USDC→WETH 0.05%→LINK 0.3%、QuoterV2）と比べる。差がプラスなら、その場で黒字（ガスの前）。
読むだけ。RPC は tools/rpc_quick.py だけ。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_linkauction.py <始めのブロック> <終わりのブロック> <刻み> [USDC の額,…]
"""
import json
import subprocess
import sys

from eth_abi import encode
from eth_utils import keccak

AUCTION = "0x8f3b89e0a78d16eab1493cc8bbc6f6f33339bc70"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
LINK = "0x514910771af9ca656af840dff83e8264ecf986ca"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"
ANY = "0x00000000000000000000000000000000000c0ffe"


def sel(s):
    return keccak(text=s)[:4].hex()


def need_call(amount, block):
    d = "0x" + sel("bid(address,uint256,uint256,bytes)") + encode(["address", "uint256", "uint256", "bytes"], [USDC, amount, 1, b""]).hex()
    return ["eth_call", [{"from": ANY, "to": AUCTION, "data": d}, hex(block)]]


def quote_call(amount, block):
    path = bytes.fromhex(USDC[2:]) + (500).to_bytes(3, "big") + bytes.fromhex(WETH[2:]) + (3000).to_bytes(3, "big") + bytes.fromhex(LINK[2:])
    d = "0x" + sel("quoteExactInput(bytes,uint256)") + encode(["bytes", "uint256"], [path, amount]).hex()
    return ["eth_call", [{"to": QUOTER, "data": d}, hex(block)]]


def need_of(answer):
    """断りの中身から要る LINK（wei）。競売が無い・残りが足りないときは None。"""
    d = (answer.get("error") or {}).get("data") if isinstance(answer.get("error"), dict) else None
    return int(d[74:138], 16) if d and d.startswith("0x6b733cfb") and len(d) >= 138 else None


def quote_of(answer):
    r = answer.get("result")
    return int(r[2:66], 16) if isinstance(r, str) and len(r) >= 66 else None


def rpc(calls):
    out = []
    for i in range(0, len(calls), 50):
        a = [sys.executable, "tools/rpc_quick.py", "ethereum"]
        for m, p in calls[i:i + 50]:
            a += ["--call", m, json.dumps(p)]
        out += json.loads(subprocess.run(a, capture_output=True, text=True, encoding="utf-8").stdout)["calls"]
    return out


def main(argv):
    lo, hi, step = (int(x) for x in argv[:3])
    amounts = [int(float(x) * 1e6) for x in (argv[3].split(",") if len(argv) > 3 else ["5000", "25000"])]
    jobs = [(b, a) for b in range(lo, hi + 1, step) for a in amounts]
    ans = rpc([c for b, a in jobs for c in (need_call(a, b), quote_call(a, b))])
    for i, (b, a) in enumerate(jobs):
        n, q = need_of(ans[2 * i]), quote_of(ans[2 * i + 1])
        diff = f"{(q - n) / 1e18:+.3f}" if n and q else "—"
        print(b, a / 1e6, "要る LINK", n and round(n / 1e18, 3), "買える LINK", q and round(q / 1e18, 3), "差", diff)


if __name__ == "__main__":
    main(sys.argv[1:])
