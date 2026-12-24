"""偵察役：Morpho Blue の全市場（CreateMarket の印）で oracle.price() が取り消す・0 を返す市場を、借金の額と並べる（12-24 scout-fable-pc）。

なぜ：Morpho の清算は中で oracle.price() を呼ぶので、係が取り消す市場はだれも清算できない。値段がだれでも押せる形（Pyth など）なら
「押す＋清算」を 1 取引に入れる人だけが取れる。許可制・外された値段の元なら取れない（単位がその市場を見ていても候補は出ない）。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）を通す。1 チェーンにつき、ログ 1 回＋Multicall3 を市場 100 個ごとに 1 回。
公開ノードが全期間のログを 1 回で返すチェーンだけ読める（12-24：flr・katana・plume-mainnet。ほかは断られる → requests/rpc に出す）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_morpho_oracle.py flr katana plume-mainnet [--out 表.md]
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

from eth_abi import decode, encode

HERE = os.path.dirname(os.path.abspath(__file__))
MC3 = "0xca11bde05977b3631167028862be2a173976ca11"
CREATE_MARKET = "0xac4b2400f169220b0c0afdde7a0b32e775ba727ea1cb30b35f935cdaab8683ac"
MORPHO = {  # bots/fb_liq_morpho_*/unit.py の MORPHO と同じ番地
    "arbitrum": "0x6c247b1f6182318877311737bac0844baa518f5e", "arc": "0x34cd04070dd72b14e241112f6d83812df5af7fcd",
    "berachain": "0x24147243f9c08d835c218cda1e135f8dfd0517d0", "ethereum": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb",
    "base": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "flr": "0xf4346f5132e810f80a28487a79c7559d9797e8b0",
    "hyperevm": "0x68e37de8d93d3496ae143f2e900490f6280c57cd", "kaia-mainnet": "0xa8beebdca34d83c697c302a0594f3c41f3994cd2",
    "katana": "0xd50f2dfffd62f94ee4aed9ca05c61d0753268abc", "monad": "0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee",
    "optimism": "0xce95afbb8ea029495c66020883f87aae8864af92", "plume-mainnet": "0x42b18785ce0aed7bf7ca43a39471ed4c0a3e0bb5",
    "polygon": "0x1bf0c2541f820e775182832f06c0b7fc27a25f67", "okb": "0xeb00c490e888286357dc5b0a35d37d9260d11ab5",
    "unichain": "0x8f5ae9cddb9f68de460c77730b018ae7e04a140a",
}


def quick(chain, calls):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf8") as fh:
        json.dump({"chain": chain, "calls": calls}, fh)
        path = fh.name
    try:
        out = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", path], capture_output=True, text=True, encoding="utf8", timeout=110).stdout
        return json.loads(out)["calls"]
    except Exception:  # noqa: BLE001
        return [{} for _ in calls]
    finally:
        os.unlink(path)


def multicall(chain, subs):
    data = "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(a, True, bytes.fromhex(d)) for a, d in subs]]).hex()
    r = quick(chain, [{"method": "eth_call", "params": [{"to": MC3, "data": data}, "latest"]}])[0].get("result")
    if not isinstance(r, str) or len(r) < 130:
        return [None] * len(subs)
    return list(decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0])


def markets(chain):
    """CreateMarket の印から {id: 設定}。読めなければ None。"""
    r = quick(chain, [{"method": "eth_getLogs", "params": [{"address": MORPHO[chain], "topics": [CREATE_MARKET], "fromBlock": "0x0", "toBlock": "latest"}]}])[0].get("result")
    if not isinstance(r, list):
        return None
    out = {}
    for log in r:
        d = log["data"][2:]
        w = [d[64 * k:64 * k + 64] for k in range(5)]
        out[log["topics"][1]] = {"loan": "0x" + w[0][24:], "coll": "0x" + w[1][24:], "oracle": "0x" + w[2][24:], "lltv": int(w[4], 16) / 1e18}
    return out


def sym(x):
    return x[1][64:].replace(b"\0", b"").decode("ascii", "ignore")[:12] if x and x[0] and len(x[1]) > 64 else "?"


def check(chain):
    mk = markets(chain)
    if mk is None:
        return None
    ids, rows = list(mk), []
    for i in range(0, len(ids), 100):
        part = ids[i:i + 100]
        subs = [c for k in part for c in ((MORPHO[chain], "5c60e39a" + k[2:]), (mk[k]["oracle"], "a035b1fe"), (mk[k]["loan"], "313ce567"), (mk[k]["loan"], "95d89b41"), (mk[k]["coll"], "95d89b41"))]
        r = multicall(chain, subs)
        for j, k in enumerate(part):
            g = r[5 * j:5 * j + 5]
            if g[0] is None:
                continue
            ok = g[0][0] and len(g[0][1]) >= 96
            dec = int.from_bytes(g[2][1][:32], "big") if g[2][0] and len(g[2][1]) >= 32 else 18
            if int(mk[k]["oracle"], 16) == 0:
                price = "係なし"
            elif g[1][0] and len(g[1][1]) >= 32:
                price = "ok" if int.from_bytes(g[1][1][:32], "big") else "0"
            else:
                price = "取り消し " + ("0x" + g[1][1][:4].hex() if g[1][1] else "（中身なし）")
            rows.append({"chain": chain, "id": k, "loan": sym(g[3]), "coll": sym(g[4]), "oracle": mk[k]["oracle"], "lltv": mk[k]["lltv"],
                         "borrow": (int.from_bytes(g[0][1][64:96], "big") if ok else 0) / 10 ** dec, "supply": (int.from_bytes(g[0][1][0:32], "big") if ok else 0) / 10 ** dec, "price": price})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chains", nargs="+")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    lines = ["| チェーン | 市場 | 担保／借りる通貨 | 値段の係 | 値段 | 借金 | 預け | LLTV |", "|---|---|---|---|---|---|---|---|"]
    heads = []
    for chain in a.chains:
        rows = check(chain)
        if rows is None:
            heads.append(f"{chain}：ログが読めない")
            continue
        bad = [x for x in rows if x["price"] not in ("ok", "係なし")]
        heads.append(f"{chain}：市場 {len(rows)}、借金あり {sum(1 for x in rows if x['borrow'] > 0)}、値段が取り消し・0 の市場 {len(bad)}（うち借金あり {sum(1 for x in bad if x['borrow'] > 0)}）")
        for x in sorted(bad, key=lambda x: -x["borrow"]):
            lines.append(f"| {chain} | {x['id']} | {x['coll']}／{x['loan']} | {x['oracle']} | {x['price']} | {x['borrow']:,.2f} | {x['supply']:,.2f} | {x['lltv']:.3f} |")
    text = "\n".join(heads) + "\n\n" + "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf8", newline="\n") as fh:
            fh.write(text)
    print(text[:5000])


if __name__ == "__main__":
    main()
