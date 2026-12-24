"""偵察役：調査の表の貸し借り・CDP の番地に「位置・借金の数」を答える関数を聞き、番号や一覧で借り手を全部並べられる契約を探す（2026-12-25 scout-pc）。

なぜ：Rari Fuse・Alpha Homora・bZx は、ログが読めなくても契約が自分で一覧を持っていて、割れたまま残る位置が全部見えた。
同じ性質の契約を名前の思いつきでなく、関数で全部拾う。読むだけ。RPC は tools/rpc_quick.py（公開ノード）の Multicall3 だけ。
0 より大きく 1 億未満の整数（数）か、配列（一覧）が返った番地だけを出し、notes・bots・requests に番地（0x＋8 桁）が無いものに「未見」を付ける。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_enumerable.py [--chains a,b] [--out x.json] [--new-only]
"""
import argparse
import concurrent.futures as cf
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("gc", os.path.join(HERE, "scout_batch_gatecheck.py"))
gc = importlib.util.module_from_spec(_s)
_s.loader.exec_module(gc)
so = gc.so

COUNTS = (
    "nextPositionId()", "positionCount()", "positionsCount()", "getPositionsCount()", "positionsLength()", "totalPositions()", "nextPositionID()", "lastPositionId()",
    "loanCount()", "loansCount()", "nextLoanId()", "totalLoans()", "numLoans()", "getLoanCount()", "getLoansCount()", "lastLoanId()", "loanId()", "loanCounter()", "loansLength()",
    "getTroveOwnersCount()", "getTroveIdsCount()", "cdpCount()", "getCdpsCount()", "getActiveCdpsCount()", "cdpi()", "vaultCount()", "vaultIdCounter()", "nextVaultId()", "vaultsCount()", "vaultIDCount()", "vaultId()",
    "accountsLength()", "getAccountsLength()", "getAccountsCount()", "getBorrowersCount()", "borrowersLength()", "borrowerCount()", "getBorrowerCount()", "numBorrowers()", "totalBorrowers()",
    "auctionsCount()", "nextAuctionId()", "auctionCount()", "totalOpenPositions()", "totalDebtors()",
)
LISTS = ("getAllAccounts()", "getAllLoans()", "getAllBorrowers()", "getAllCdps()", "getBorrowers()", "getActiveLoans()", "openPositionsIndexes()", "getAllPositions()", "getAccounts()", "getActiveVaults()", "getAllOwnedAccounts()", "getAllUsers()", "getPositionManagers()", "getAllAuctions()", "getActiveAuctions()", "getLiquidatablePositions()")
SIGS = COUNTS + LISTS


# 借り手・位置を持つ分類だけ読む（全部の分類だと 1.5 万番地 × 60 関数で公開ノードに重い）
CATS = {"Lending", "CDP", "Leveraged Farming", "NFT Lending", "Synthetics", "Uncollateralized Lending", "Algo-Stables", "Partially Algorithmic Stablecoin", "Liquidations", "Secondary Debt Markets", "NftFi", "Basis Trading", "OTC Marketplace"}


def list_len(r):
    """(成功, bytes) → 動的な配列の数。先頭 32 バイトが 0x20 の形だけ"""
    if not r or not r[0] or len(r[1]) < 64 or int.from_bytes(r[1][:32], "big") != 32:
        return None
    n = int.from_bytes(r[1][32:64], "big")
    return n if len(r[1]) >= 64 + 32 * n else None


CH = so.CHUNK = 400  # 小さい読み取りだけなので束を大きくして呼び出しの数を減らす


def value(sig, r):
    if sig in LISTS:
        n = list_len(r)
        return n if n else None
    v = gc.as_uint(r)
    return v if v and v < 10 ** 8 else None


def scan(chain, addrs):
    subs = [(a, gc.sel(g)) for a in addrs for g in SIGS]
    res = []
    for i in range(0, len(subs), CH * 30):
        res += so.multicall(chain, subs[i:i + CH * 30])
    rows, unread, n = [], 0, len(SIGS)
    for i, a in enumerate(addrs):
        part = res[i * n:i * n + n]
        if len(part) < n or all(x is None for x in part):
            unread += 1
            continue
        got = {g: value(g, x) for g, x in zip(SIGS, part)}
        got = {g: v for g, v in got.items() if v}
        # どの関数にも同じ数を返す番地（fallback が何でも答える物）は落とす
        if got and not (len(got) > 8 and len(set(got.values())) == 1):
            rows.append({"chain": chain, "addr": a, "got": got})
    return rows, unread


def survey_rows(cats):
    raw = subprocess.run(["git", "archive", "origin/wiki", "status/llama_survey"], capture_output=True).stdout
    out = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        for m in t.getmembers():
            if not m.name.endswith(".json") or m.name.endswith("index.json"):
                continue
            d = json.loads(t.extractfile(m).read())
            c = d.get("relay_chain") or d.get("chain")
            for p in d.get("protocols", []):
                for part in (p.get("parts") or [p]):
                    if (part.get("category") or p.get("category")) not in cats:
                        continue
                    for a in part.get("contracts_live") or []:
                        if isinstance(a, str) and len(a) == 42 and a.startswith("0x"):
                            out.setdefault((c, a.lower()), part.get("slug") or p.get("slug"))
    return out


def known():
    out = set()
    pat = re.compile(r"0x[0-9a-fA-F]{8}")
    for d in ("notes", "bots", "requests"):
        for dp, _x, fn in os.walk(d):
            for f in fn:
                if f.endswith((".md", ".py", ".json", ".sol", ".yaml")):
                    with open(os.path.join(dp, f), encoding="utf-8", errors="ignore") as fh:
                        out.update(m.lower() for m in pat.findall(fh.read()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--new-only", action="store_true")
    a = ap.parse_args()
    names = survey_rows(CATS)
    by = {}
    for (c, x) in names:
        by.setdefault(c, []).append(x)
    want = [c for c in a.chains.split(",") if c] or sorted(k for k in by if k)
    rows, unread = [], {}
    with cf.ThreadPoolExecutor(8) as ex:
        for c, (r, u) in zip(want, ex.map(lambda c: scan(c, by.get(c, [])), want)):
            rows += r
            if u:
                unread[c] = (u, len(by.get(c, [])))
    seen = known()
    for r in rows:
        r["name"], r["new"] = names[(r["chain"], r["addr"])], r["addr"][:10] not in seen
    if a.out:
        json.dump({"rows": rows, "unread": unread}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in sorted(rows, key=lambda r: (not r["new"], r["chain"], str(r["name"]))):
        if r["new"] or not a.new_only:
            print("未見" if r["new"] else "既出", r["chain"], r["name"], r["addr"], " ".join(f"{g[:-2]}={v}" for g, v in r["got"].items()))
    print("番地", sum(len(by.get(c, [])) for c in want), "当たり", len(rows), "未見", sum(r["new"] for r in rows), "読めない番地", sum(u for u, _ in unread.values()), {c: u for c, u in unread.items() if u[0] > 20})


if __name__ == "__main__":
    sys.exit(main())
