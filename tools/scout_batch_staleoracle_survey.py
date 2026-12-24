"""偵察役：調査の表（wiki status/llama_survey）の Lending・CDP の行の番地のうち、台帳（event_ledger の top）に無いものへ、
Aave 型の読み取り（Pool → 番地の係 → 値段の係 → getAssetPrice を全通貨）を流し、値段の係が取り消す Pool を並べる（12-24 scout-fable-pc）。

なぜ：台帳は清算の印が出た契約だけ。値段が押し込み式（Pyth）で、だれも押さない間は清算が 0 件に見える Pool は台帳に出ない
（Core の Colend、notes/protocols/core-colend.md）。tools/scout_batch_staleoracle.py は台帳の行だけを見た（止まっている 0）。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）を通し、Multicall3 の aggregate3 で 1 チェーン 3〜6 回にまとめる。

Compound v2 型は --comp（番地 → getAllMarkets()・oracle() → getUnderlyingPrice・totalBorrows・getCash）。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  git archive -o <一時>/wiki.zip origin/wiki status/llama_survey status/event_ledger.json
  PYTHONUTF8=1 python tools/scout_batch_staleoracle_survey.py <一時>/wiki.zip [--chains core,mantle] [--out 表.md]
"""
import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor

from eth_abi import decode, encode

HERE = os.path.dirname(os.path.abspath(__file__))
MC3 = "0xca11bde05977b3631167028862be2a173976ca11"
SEL_PROVIDER_V3, SEL_PROVIDER_V2, SEL_ORACLE, SEL_LIST, SEL_PRICE = "0542975c", "fe65acfe", "fca513a8", "d1946dbc", "b3596f07"
SEL_GETPOOL, SEL_GETLP = "026b1d5f", "0261bf8b"
CHUNK = 150


def rows_from_zip(path):
    """(チェーン, 行の名前, TVL, 番地) の並び。台帳にある番地は除く。"""
    z = zipfile.ZipFile(path)
    ledger = {r["addr"].lower() for r in json.loads(z.read("status/event_ledger.json")).get("top", [])}
    out = []
    for n in z.namelist():
        if not n.startswith("status/llama_survey/") or n.endswith("index.json") or not n.endswith(".json"):
            continue
        d = json.loads(z.read(n))
        chain = d.get("relay_chain") or d.get("chain")
        for p in d.get("protocols", []):
            for part in (p.get("parts") or [p]):
                if (part.get("category") or p.get("category")) not in ("Lending", "CDP"):
                    continue
                for a in part.get("contracts_live") or []:
                    if isinstance(a, str) and a.startswith("0x") and len(a) == 42 and a.lower() not in ledger:
                        out.append((chain, part.get("slug") or p.get("slug"), p.get("tvl_chain") or 0, a.lower()))
    return out


def quick(chain, calls):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf8") as fh:
        json.dump({"chain": chain, "calls": calls}, fh)
        path = fh.name
    try:
        out = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", path], capture_output=True, text=True, encoding="utf8", timeout=110).stdout
        return [c.get("result") for c in json.loads(out)["calls"]]
    except Exception:  # noqa: BLE001  読めないチェーンは None
        return [None] * len(calls)
    finally:
        os.unlink(path)


def multicall(chain, subs):
    """subs: (番地, data の 16 進) の並び → (成功, 戻り値の bytes) の並び。読めなければ None。"""
    res = []
    reqs = []
    for i in range(0, len(subs), CHUNK):
        part = subs[i:i + CHUNK]
        data = "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(a, True, bytes.fromhex(d)) for a, d in part]]).hex()
        reqs.append({"method": "eth_call", "params": [{"to": MC3, "data": data}, "latest"]})
    outs = quick(chain, reqs) if reqs else []
    for i, o in enumerate(outs):
        n = len(subs[i * CHUNK:(i + 1) * CHUNK])
        if not isinstance(o, str) or len(o) < 130:
            res.extend([None] * n)
            continue
        try:
            res.extend(decode(["(bool,bytes)[]"], bytes.fromhex(o[2:]))[0])
        except Exception:  # noqa: BLE001
            res.extend([None] * n)
    return res


def as_addr(r):
    if not r or not r[0] or len(r[1]) != 32 or r[1][:12] != b"\0" * 12 or int.from_bytes(r[1], "big") == 0:
        return None
    return "0x" + r[1][12:].hex()


def as_list(r):
    if not r or not r[0] or len(r[1]) < 96:
        return []
    try:
        return [a.lower() for a in decode(["address[]"], r[1])[0]][:40]
    except Exception:  # noqa: BLE001
        return []


def scan_chain(chain, addrs):
    """addrs: 番地の並び → {pool: (値段の係, [(通貨, 状態)])}。状態は ok・zero・取り消しの先頭 4 バイト・unread。"""
    sels = (SEL_PROVIDER_V3, SEL_PROVIDER_V2, SEL_LIST, SEL_GETPOOL, SEL_GETLP, SEL_ORACLE)
    o = multicall(chain, [(a, s) for a in addrs for s in sels])
    if all(x is None for x in o):
        return None
    pools, need = {}, {}
    for i, a in enumerate(addrs):
        g = o[6 * i:6 * i + 6]
        prov = as_addr(g[0]) or as_addr(g[1])
        res = as_list(g[2])
        if prov and res:  # 番地が Pool そのもの
            pools[a] = (prov, res)
        elif prov:  # 読み取り用の契約（DataProvider など）：番地の係から Pool へ
            need[prov] = None
        elif (as_addr(g[3]) or as_addr(g[4])) and as_addr(g[5]):  # 番地が番地の係そのもの
            need[a] = as_addr(g[3]) or as_addr(g[4])
    todo = [p for p, v in need.items() if v is None]
    o1 = multicall(chain, [(p, s) for p in todo for s in (SEL_GETPOOL, SEL_GETLP)])
    for i, p in enumerate(todo):
        need[p] = as_addr(o1[2 * i]) or as_addr(o1[2 * i + 1])
    provs = [(p, v) for p, v in need.items() if v and v not in pools]
    o1 = multicall(chain, [(v, SEL_LIST) for _, v in provs])
    for (p, v), x in zip(provs, o1):
        if as_list(x):
            pools[v] = (p, as_list(x))
    if not pools:
        return {}
    keys = list(pools)
    o2 = multicall(chain, [(pools[k][0], SEL_ORACLE) for k in keys])
    orc = {k: as_addr(x) for k, x in zip(keys, o2)}
    subs3 = [(orc[k], SEL_PRICE + r[2:].rjust(64, "0")) for k in keys if orc[k] for r in pools[k][1]]
    o3 = multicall(chain, subs3)
    out, j = {}, 0
    for k in keys:
        if not orc[k]:
            out[k] = ("", [])
            continue
        st = []
        for r in pools[k][1]:
            x = o3[j]
            j += 1
            if x is None:
                st.append((r, "unread"))
            elif x[0]:
                st.append((r, "ok" if int.from_bytes(x[1][:32], "big") else "zero"))
            else:
                st.append((r, "0x" + x[1][:4].hex() if x[1] else "revert"))
        out[k] = (orc[k], st)
    return out


SEL_MARKETS, SEL_COMP_ORACLE, SEL_UPRICE, SEL_BORROWS, SEL_CASH = "b0772d0b", "7dc0d1d0", "fc57d4df", "47bd3718", "3b1d21a2"


def scan_chain_comp(chain, addrs):
    """Compound v2 型：番地 → getAllMarkets()・oracle() → getUnderlyingPrice(cToken)・totalBorrows・getCash。
    戻り値は {comptroller: (値段の係, [(cToken, 状態, 借金, 現金)])}。借金・現金は cToken の元の通貨の最小単位。"""
    o = multicall(chain, [(a, s) for a in addrs for s in (SEL_MARKETS, SEL_COMP_ORACLE)])
    if all(x is None for x in o):
        return None
    comps = {}
    for i, a in enumerate(addrs):
        mk, orc = as_list(o[2 * i]), as_addr(o[2 * i + 1])
        if mk and orc:
            comps[a] = (orc, mk)
    subs = [(t, d) for k, (orc, mk) in comps.items() for m in mk for t, d in ((orc, SEL_UPRICE + m[2:].rjust(64, "0")), (m, SEL_BORROWS), (m, SEL_CASH))]
    o3 = multicall(chain, subs)
    out, j = {}, 0
    num = lambda x: int.from_bytes(x[1][:32], "big") if x and x[0] and len(x[1]) >= 32 else None  # noqa: E731
    for k, (orc, mk) in comps.items():
        st = []
        for m in mk:
            x, b, c = o3[j:j + 3]
            j += 3
            if x is None:
                state = "unread"
            elif x[0]:
                state = "ok" if num(x) else "zero"
            else:
                state = "0x" + x[1][:4].hex() if x[1] else "revert"
            st.append((m, state, num(b), num(c)))
        out[k] = (orc, st)
    return out


def main_comp(a):
    rows = rows_from_zip(a.zip)
    by = collections.defaultdict(dict)
    for chain, slug, tvl, addr in rows:
        by[chain].setdefault(addr, (slug, tvl))
    if a.chains:
        by = {c: v for c, v in by.items() if c in a.chains.split(",")}
    with ThreadPoolExecutor(5) as ex:
        res = dict(zip(by, ex.map(lambda c: scan_chain_comp(c, sorted(by[c])), by)))
    lines = ["| チェーン | 行 | TVL(USD) | Comptroller | 値段の係 | 市場 | ok | 値段 0 | 取り消し | 取り消しの中身 | 取り消し・0 の市場（借金あり） |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    unread, n_comp, n_bad = [], 0, 0
    for chain in sorted(by):
        r = res[chain]
        if r is None:
            unread.append(chain)
            continue
        for comp, (orc, st) in sorted(r.items(), key=lambda kv: -by[chain][kv[0]][1]):
            n_comp += 1
            c = collections.Counter(s for _, s, _, _ in st)
            bad = {k: v for k, v in c.items() if k not in ("ok", "zero", "unread")}
            if bad or c.get("zero"):
                n_bad += 1
            hot = [m for m, s, b, _ in st if s not in ("ok", "unread") and b]
            slug, tvl = by[chain][comp]
            lines.append(f"| {chain} | {slug} | {tvl:,.0f} | {comp} | {orc} | {len(st)} | {c.get('ok', 0)} | {c.get('zero', 0)} | {sum(bad.values())} | {' '.join(f'{k}×{v}' for k, v in bad.items())} | {' '.join(hot[:6])} |")
    head = f"番地 {sum(len(v) for v in by.values())} 個（{len(by)} チェーン）、Compound v2 型の Comptroller と読めたもの {n_comp}、値段が取り消し・0 の市場のあるもの {n_bad}、読めないチェーン {len(unread)}（{', '.join(unread)}）"
    text = head + "\n\n" + "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf8", newline="\n") as fh:
            fh.write(text)
    print(head)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("--chains", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--comp", action="store_true", help="Compound v2 型（getAllMarkets・oracle・getUnderlyingPrice）を読む")
    a = ap.parse_args()
    if a.comp:
        return main_comp(a)
    rows = rows_from_zip(a.zip)
    by = collections.defaultdict(dict)
    for chain, slug, tvl, addr in rows:
        by[chain].setdefault(addr, (slug, tvl))
    if a.chains:
        by = {c: v for c, v in by.items() if c in a.chains.split(",")}
    with ThreadPoolExecutor(5) as ex:
        res = dict(zip(by, ex.map(lambda c: scan_chain(c, sorted(by[c])), by)))
    lines = ["| チェーン | 行 | TVL(USD) | Pool | 値段の係 | 通貨 | ok | 値段 0 | 取り消し | 取り消しの中身 |", "|---|---|---|---|---|---|---|---|---|---|"]
    unread, n_addr, n_pool, n_bad = [], 0, 0, 0
    for chain in sorted(by):
        n_addr += len(by[chain])
        r = res[chain]
        if r is None:
            unread.append(chain)
            continue
        for pool, (orc, st) in sorted(r.items(), key=lambda kv: -by[chain].get(kv[0], ("", 0))[1]):
            n_pool += 1
            c = collections.Counter(s for _, s in st)
            bad = {k: v for k, v in c.items() if k not in ("ok", "zero", "unread")}
            if bad or c.get("zero") or not orc:
                n_bad += 1
            slug, tvl = by[chain].get(pool, ("（番地の係から）", 0))
            lines.append(f"| {chain} | {slug} | {tvl:,.0f} | {pool} | {orc} | {len(st)} | {c.get('ok', 0)} | {c.get('zero', 0)} | {sum(bad.values())} | {' '.join(f'{k}×{v}' for k, v in bad.items())} |")
    head = f"番地 {n_addr} 個（{len(by)} チェーン）、Aave 型の Pool と読めたもの {n_pool}、値段が取り消し・0 のある Pool {n_bad}、読めないチェーン {len(unread)}（{', '.join(unread)}）"
    text = head + "\n\n" + "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf8", newline="\n") as fh:
            fh.write(text)
    print(head)
    print("\n".join(x for x in lines[2:] if not x.rstrip(" |").endswith("| 0 | 0 |") ) [:6000])


if __name__ == "__main__":
    main()
