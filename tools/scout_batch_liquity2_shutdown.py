"""偵察役：調査の表（wiki status/llama_survey）の CDP・Lending の番地を Liquity v2 型として読み、
枝（TroveManager）ごとの shutdownTime・借金・Trove の数を並べる（12-24 scout-fable-pc）。

なぜ：Liquity v2 型は、枝が shutdown すると urgentRedemption（だれでも・手数料なし・担保を 2% 多く受け取る）が開く。
清算でも普通の償還でもないので、台帳の印（清算・Redemption）からは「shutdown した枝に借金が残っているか」が見えない。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）を通し、Multicall3 で 1 チェーン 3 回にまとめる。

使い方（clone の根で）:
  git archive -o <一時>/wiki.zip origin/wiki status/llama_survey
  PYTHONUTF8=1 python tools/scout_batch_liquity2_shutdown.py <一時>/wiki.zip [--chains a,b] [--extra chain:0x..,chain:0x..] [--out 表.md]
"""
import argparse
import collections
import json
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor

from eth_utils import keccak

sys.path.insert(0, __import__("os").path.dirname(__file__))
from scout_batch_staleoracle_survey import multicall  # noqa: E402


def sel(sig):
    return keccak(text=sig)[:4].hex()


S_TOTAL, S_GETTM, S_BOLD = sel("totalCollaterals()"), sel("getTroveManager(uint256)"), sel("boldToken()")
S_SHUT, S_DEBT, S_N, S_TMADDR = sel("shutdownTime()"), sel("getEntireBranchDebt()"), sel("getTroveIdsCount()"), sel("troveManagerAddress()")
S_REG = sel("collateralRegistryAddress()")  # 安定通貨（BoldToken）の番地からも registry にたどる


def rows(path):
    z = zipfile.ZipFile(path)
    out = collections.defaultdict(dict)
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
                    if isinstance(a, str) and a.startswith("0x") and len(a) == 42:
                        out[chain][a.lower()] = (part.get("slug") or p.get("slug"), p.get("tvl_chain") or 0)
    return out


def u(r):
    return int.from_bytes(r[1][:32], "big") if r and r[0] and len(r[1]) >= 32 else None


def addr(r):
    v = u(r)
    return None if not v or v >> 160 else "0x%040x" % v


def one(chain, addrs):
    al = list(addrs)
    r1 = multicall(chain, [(a, s) for a in al for s in (S_TOTAL, S_SHUT, S_TMADDR, S_REG)])
    if not r1 or all(x is None for x in r1):
        return chain, None
    tms, regs, viareg = {}, [], []
    for i, a in enumerate(al):
        tot, shut, tma, reg = r1[4 * i:4 * i + 4]
        if addr(reg):
            viareg.append((addr(reg), a))
        if u(tot) is not None and 0 < u(tot) <= 30:
            regs.append((a, u(tot)))
        if u(shut) is not None and (u(shut) == 0 or 1_600_000_000 < u(shut) < 2_000_000_000):
            tms[a] = a
        if addr(tma):
            tms[addr(tma)] = a
    if viareg:
        rr = multicall(chain, [(g, S_TOTAL) for g, _ in viareg])
        for (g, src), r in zip(viareg, rr):
            if u(r) is not None and 0 < u(r) <= 30:
                regs.append((g, u(r)))
                addrs.setdefault(g, addrs.get(src, ("extra", 0)))
    if regs:
        subs = [(a, S_GETTM + "%064x" % i) for a, n in regs for i in range(n)]
        r2 = multicall(chain, subs)
        for (a, _), r in zip(subs, r2):
            if addr(r):
                tms[addr(r)] = a
    tl = list(tms)
    out = []
    if tl:
        r3 = multicall(chain, [(t, s) for t in tl for s in (S_SHUT, S_DEBT, S_N)])
        for i, t in enumerate(tl):
            shut, debt, n = (u(x) for x in r3[3 * i:3 * i + 3])
            if shut is None or debt is None:
                continue
            out.append((t, tms[t], addrs.get(tms[t], ("extra", 0))[0], shut, debt / 1e18, n))
    return chain, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("--chains", default="")
    ap.add_argument("--extra", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rs = rows(a.zip)
    for e in filter(None, a.extra.split(",")):
        c, x = e.split(":")
        rs[c][x.lower()] = ("extra", 0)
    want = set(filter(None, a.chains.split(",")))
    chains = [c for c in rs if c and (not want or c in want)]
    lines = ["| チェーン | 調査の表の行 | TroveManager | 元の番地 | shutdownTime | 借金（枚） | Trove の数 |", "|---|---|---|---|---|---|---|"]
    unread, nbranch, nshut = [], 0, 0
    with ThreadPoolExecutor(6) as ex:
        for chain, out in ex.map(lambda c: one(c, rs[c]), chains):
            if out is None:
                unread.append(chain)
                continue
            for t, src, slug, shut, debt, n in sorted(out, key=lambda x: -x[4]):
                nbranch += 1
                nshut += 1 if shut else 0
                lines.append(f"| {chain} | {slug} | {t} | {src} | {shut} | {debt:,.0f} | {n} |")
    head = f"番地 {sum(len(rs[c]) for c in chains)} 個・{len(chains)} チェーン（読めない {len(unread)}：{', '.join(sorted(unread))}）、Liquity v2 型の枝 {nbranch}、うち shutdown 済み {nshut}"
    text = head + "\n\n" + "\n".join(lines) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf8", newline="\n").write(text)
    print(text if len(lines) < 80 else head + "\n" + "\n".join(l for l in lines if "| 0 |" not in l[-60:])[:6000])


if __name__ == "__main__":
    main()
