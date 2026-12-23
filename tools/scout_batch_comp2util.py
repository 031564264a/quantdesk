"""偵察役：Compound v2 型の貸し借りを「市場の中身」（借金・現金・値段）で一度に並べる（12-24 scout-fable-pc）。

なぜ：台帳は清算の印が出た cToken しか載せない。同じ Comptroller のほかの市場、現金が尽きた市場（取った cToken を
      引き出せない＝畳まれた市場。Cronos の Annex・Avalanche の Joe Lend）、使用率が 100% に近く利息だけで割れる市場は、
      中身を読まないと分からない。notes/coverage_axes.md の「借入年利が異常に高い市場」「現金の尽きた貸し借り」の続き。
読むだけ。この道具は RPC を呼ばない。
  --make  Comptroller ごとの市場の一覧（JSON：{chain: {comptroller: {"markets": [...], "oracle": "0x…"}}}。
          getAllMarkets() と oracle() を tools/rpc_quick.py で読んで作る）から、チェーンごとの依頼を requests/rpc に書く。
          1 市場 4 呼び出し：totalBorrows()・getCash()・oracle.getUnderlyingPrice(cToken)・symbol()
  --read  答え（wiki の status/rpc_answers/<prefix>-<chain>.json、または --local の rpc_quick の出力）を読み、
          Comptroller ごとの借金の合計（ドル）と、現金が借金の 2% 未満の市場を並べる。
          値段は getUnderlyingPrice（1e36 ÷ 原資産の桁）なので、借金 × 値段 ÷ 1e36 がドル（Compound の決まり。
          分家によっては違う基準のことがある＝額は目安。読めない市場は「読めない」と数える）。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_comp2util.py --make --markets comps.json --prefix scout-20261224-0230-comp2util
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_comp2util.py --read --prefix scout-20261224-0230-comp2util [--local 出力.json --chain base]
"""
import argparse
import glob
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELS = ("0x47bd3718", "0x3b1d21a2", None, "0x95d89b41")  # totalBorrows, getCash, (price), symbol


def calls_for(markets):
    out = []
    for comp, m, orc in markets:
        out.append({"method": "eth_call", "params": [{"to": m, "data": SELS[0]}, "latest"]})
        out.append({"method": "eth_call", "params": [{"to": m, "data": SELS[1]}, "latest"]})
        out.append({"method": "eth_call", "params": [{"to": orc, "data": "0xfc57d4df" + m[2:].rjust(64, "0")}, "latest"]})
        out.append({"method": "eth_call", "params": [{"to": m, "data": SELS[3]}, "latest"]})
    return out


def flat(comps):
    return [[c, m, v["oracle"]] for c, v in comps.items() for m in v["markets"]]


def make(a):
    data = json.load(open(a.markets, encoding="utf8"))
    only = set(a.only.split(",")) if a.only else None
    for chain, comps in sorted(data.items()):
        if only and chain not in only:
            continue
        markets = flat(comps)
        if not markets:
            continue
        rid = f"{a.prefix}-{chain}"
        req = {"id": rid, "by": "scout-fable-pc", "chain": chain, "txs": [],
               "why": "Compound v2 型の全市場の借金・現金・値段（現金の尽きた市場と利息で割れる市場を並べる）",
               "comp2_markets": markets, "calls": calls_for(markets)}
        p = ROOT / "requests" / "rpc" / f"{rid}.json"
        if not a.dry:
            p.write_text(json.dumps(req, ensure_ascii=False), encoding="utf8")
        print(f"{chain}: 市場 {len(markets)}・呼び出し {len(req['calls'])} → {p.name}")


def num(c):
    r = c.get("result")
    if not isinstance(r, str) or len(r) < 3:
        return None
    try:
        return int(r[:66], 16)
    except ValueError:
        return None


def sym(c):
    r = c.get("result")
    if not isinstance(r, str) or len(r) < 130:
        return "?"
    try:
        b = bytes.fromhex(r[2:])
        n = int.from_bytes(b[32:64], "big")
        return b[64:64 + min(n, 24)].decode("utf8", "replace")
    except ValueError:
        return "?"


def table(chain, markets, calls):
    """markets: [[comptroller, market, oracle]]、calls: 1 市場 4 件の順の答え。行の list を返す。"""
    rows = []
    for i, (comp, m, _orc) in enumerate(markets):
        o = calls[4 * i:4 * i + 4]
        if len(o) < 4:
            rows.append({"chain": chain, "comp": comp, "market": m, "ok": False})
            continue
        tb, cash, px = num(o[0]), num(o[1]), num(o[2])
        ok = tb is not None and cash is not None
        usd = tb * px / 1e36 if ok and px else None
        rows.append({"chain": chain, "comp": comp, "market": m, "sym": sym(o[3]), "ok": ok,
                     "borrows": tb, "cash": cash, "price": px, "usd": usd,
                     "empty": bool(ok and tb > 0 and cash * 50 < tb)})
    return rows


def git_json(path):
    try:
        out = subprocess.run(["git", "show", f"origin/wiki:{path}"], cwd=ROOT, capture_output=True).stdout
        return json.loads(out.decode("utf8")) if out else None
    except (ValueError, OSError):
        return None


def report(rows):
    by = {}
    for r in rows:
        by.setdefault((r["chain"], r["comp"]), []).append(r)
    print("| チェーン | Comptroller | 市場 | 読めない | 借金の合計(USD・目安) | 現金が 2% 未満の市場（借金 USD） |")
    print("|---|---|---|---|---|---|")
    for (chain, comp), rs in sorted(by.items(), key=lambda kv: -sum((r.get("usd") or 0) for r in kv[1])):
        bad = sum(1 for r in rs if not r["ok"])
        tot = sum((r.get("usd") or 0) for r in rs)
        emp = [r for r in rs if r.get("empty")]
        emp_s = "、".join(f"{r['sym']} {r['market'][:10]}（{(r['usd'] or 0):,.0f}）" for r in sorted(emp, key=lambda r: -(r.get("usd") or 0))[:6])
        print(f"| {chain} | {comp} | {len(rs)} | {bad} | {tot:,.0f} | {len(emp)}：{emp_s} |")


def read(a):
    rows = []
    if a.local:
        d = json.load(open(a.local, encoding="utf8"))
        req = json.load(open(ROOT / "requests" / "rpc" / f"{a.prefix}-{a.chain}.json", encoding="utf8"))
        rows += table(a.chain, req["comp2_markets"], d.get("calls") or [])
    else:
        waiting = []
        for f in sorted(glob.glob(str(ROOT / "requests" / "rpc" / f"{a.prefix}-*.json"))):
            req = json.load(open(f, encoding="utf8"))
            ans = git_json(f"status/rpc_answers/{req['id']}.json")
            if not ans:
                waiting.append(req["chain"])
                continue
            rows += table(req["chain"], req["comp2_markets"], ans.get("calls") or [])
        if waiting:
            print(f"答え待ち：{', '.join(waiting)}")
    report(rows)
    if a.json_out:
        json.dump(rows, open(a.json_out, "w", encoding="utf8"))


def main():
    q = argparse.ArgumentParser()
    q.add_argument("--make", action="store_true")
    q.add_argument("--read", action="store_true")
    q.add_argument("--markets")
    q.add_argument("--prefix", required=True)
    q.add_argument("--only", default="")
    q.add_argument("--dry", action="store_true")
    q.add_argument("--local")
    q.add_argument("--chain")
    q.add_argument("--json-out")
    a = q.parse_args()
    if a.make:
        make(a)
    if a.read:
        read(a)


if __name__ == "__main__":
    main()
