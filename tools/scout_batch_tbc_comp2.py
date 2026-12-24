"""偵察役：型 × チェーンの表の「Compound v2 型・単位 無し」の行を、Comptroller の番地 1 つから状態だけで読む（12-24 scout-pc）。

なぜ：表（notes/coverage/type_by_chain.md）の金額は集計サイトの借入の残高で、「終わった市場」（借金 > 預け・現金 0・清算の停止・担保の割合 0）でも大きく出る。
作り手が 1 行ずつ番地から調べ直していたので、清算が成り立つかを先に数字で並べる。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。1 つの Comptroller につき 3 呼び出し（Multicall3 の aggregate3 でまとめる）。
出力：市場ごとの借金・現金・担保の割合、合計、seizeGuardianPaused・closeFactor・liquidationIncentive。
額は 借金 × getUnderlyingPrice ÷ 1e36（Compound の決まり。分家で違うことがある＝目安）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_tbc_comp2.py --aave base:RadiantV2:0x3079…     （Aave v2・v3 型）
  PYTHONUTF8=1 python tools/scout_batch_tbc_comp2.py arbitrum:Tender:0xeed2… polygon:Keom:0x5b71… [--json 出力.json]
"""
import argparse
import importlib.util
import json
import os
from concurrent.futures import ThreadPoolExecutor

from eth_abi import decode, encode

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("dc", os.path.join(HERE, "scout_batch_debtcover.py"))
dc = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dc)
sel, multi = dc.sel, dc.multi


def num(r, i=0):
    ok, d = r
    return int.from_bytes(d[32 * i:32 * i + 32], "big") if ok and len(d) >= 32 * (i + 1) else None


def text(r):
    ok, d = r
    if not ok:
        return "?"
    try:
        return decode(["string"], d)[0]
    except Exception:
        return d[:32].rstrip(b"\0").decode("utf-8", "replace")


def read(row):
    chain, name, comp = row.split(":")
    out = {"chain": chain, "name": name, "comptroller": comp}
    try:
        head = multi(chain, [(comp, sel(s)) for s in ("getAllMarkets()", "oracle()", "seizeGuardianPaused()", "closeFactorMantissa()", "liquidationIncentiveMantissa()")])
        if not head[0][0] or len(head[0][1]) < 96:
            return {**out, "error": "getAllMarkets が読めない（番地違いか別の型）"}
        mk = list(decode(["address[]"], head[0][1])[0])
        orc = dc.addr(head[1][1]) if head[1][0] and len(head[1][1]) >= 32 else None
        out.update(oracle=orc, seize_paused=num(head[2]), close_factor=num(head[3]), incentive=num(head[4]))
        rows = []
        for i in range(0, len(mk), 25):
            part = mk[i:i + 25]
            calls = []
            for m in part:
                calls += [(m, sel("totalBorrows()")), (m, sel("getCash()")), (orc or comp, sel("getUnderlyingPrice(address)") + encode(["address"], [m])),
                          (m, sel("symbol()")), (comp, sel("markets(address)") + encode(["address"], [m])), (m, sel("underlying()"))]
            r = multi(chain, calls)
            for j, m in enumerate(part):
                b, c, p, s, k, u = r[6 * j:6 * j + 6]
                b, c, p = num(b), num(c), num(p)
                rows.append({"market": m, "symbol": text(s), "borrow": b, "cash": c, "price": p, "cf": num(k, 1),
                             "underlying": dc.addr(u[1]) if u[0] and len(u[1]) >= 32 else None,
                             "borrow_usd": b * p / 1e36 if b is not None and p else None, "cash_usd": c * p / 1e36 if c is not None and p else None})
        out["markets"] = sorted(rows, key=lambda x: -(x["borrow_usd"] or 0))
        out["borrow_usd"] = sum(x["borrow_usd"] or 0 for x in rows)
        # 清算して引き出せる担保：担保の割合が 0 でなく、現金が残る市場の現金
        out["usable_cash_usd"] = sum(x["cash_usd"] or 0 for x in rows if x["cf"])
        out["no_price"] = sum(1 for x in rows if not x["price"])
    except Exception as e:
        out["error"] = str(e)[:200]
    return out


def read_aave(row):
    """Aave v2・v3 型：Pool の番地 1 つから、資産ごとの借金・現金（預かり証の番地の残高）・清算の線・frozen・active。"""
    chain, name, pool = row.split(":")
    out = {"chain": chain, "name": name, "pool": pool}
    try:
        h = multi(chain, [(pool, sel(s)) for s in ("getReservesList()", "getAddressesProvider()", "ADDRESSES_PROVIDER()", "paused()")])
        assets = list(decode(["address[]"], h[0][1])[0])
        v2 = h[1][0] and len(h[1][1]) >= 32
        prov = dc.addr((h[1] if v2 else h[2])[1][:32])
        orc = dc.addr(multi(chain, [(prov, sel("getPriceOracle()"))])[0][1][:32])
        r = multi(chain, [(orc, sel("BASE_CURRENCY_UNIT()"))] + [(pool, sel("getReserveData(address)") + encode(["address"], [a])) for a in assets])
        ai, di = (7, 9) if v2 else (8, 10)
        res = [(a, d) for a, (ok, d) in zip(assets, r[1:]) if ok and len(d) >= 32 * (di + 1)]
        calls = []
        for a, d in res:
            at, dt = dc.addr(d[32 * ai:32 * ai + 32]), dc.addr(d[32 * di:32 * di + 32])
            calls += [(dt, sel("totalSupply()")), (a, sel("balanceOf(address)") + encode(["address"], [at])), (orc, sel("getAssetPrice(address)") + encode(["address"], [a])),
                      (a, sel("decimals()")), (a, sel("symbol()"))]
        x = multi(chain, calls)
        out.update(paused=num(h[3]), type="v2" if v2 else "v3", base_unit=num(r[0]), assets=[])
        for i, (a, d) in enumerate(res):
            b, c, p, dec, s = x[5 * i:5 * i + 5]
            cfg, k = int.from_bytes(d[:32], "big"), 10 ** (num(dec) or 18)
            out["assets"].append({"asset": a, "symbol": text(s), "debt": (num(b) or 0) / k, "cash": (num(c) or 0) / k, "price": num(p), "lt": cfg >> 16 & 0xFFFF, "bonus": cfg >> 32 & 0xFFFF,
                                  "active": cfg >> 56 & 1, "frozen": cfg >> 57 & 1, "paused": None if v2 else cfg >> 60 & 1})
    except Exception as e:
        out["error"] = str(e)[:200]
    return out


def show_aave(r):
    if "error" in r:
        print(f"{r['chain']} {r['name']} {r['pool']}: {r['error']}")
        return
    print(f"{r['chain']} {r['name']} {r['pool']}: {r['type']} 型・paused {r['paused']}・値段の単位 {r['base_unit']}")
    for x in r["assets"]:
        print(f"    {x['symbol']:<10} {x['asset'][:10]} 借金 {x['debt']:,.4f} 現金 {x['cash']:,.4f} 値段 {x['price']} 清算の線 {x['lt']} 上乗せ {x['bonus']} active {x['active']} frozen {x['frozen']} paused {x['paused']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--aave", action="store_true", help="行の番地を Aave v2・v3 型の Pool として読む")
    a = ap.parse_args()
    if a.aave:
        with ThreadPoolExecutor(5) as ex:
            res = list(ex.map(read_aave, a.rows))
        for r in res:
            show_aave(r)
        if a.json:
            json.dump(res, open(a.json, "w", encoding="utf8"), ensure_ascii=False, indent=1)
        return
    with ThreadPoolExecutor(5) as ex:
        res = list(ex.map(read, a.rows))
    for r in res:
        if "error" in r:
            print(f"{r['chain']} {r['name']} {r['comptroller']}: {r['error']}")
            continue
        print(f"{r['chain']} {r['name']} {r['comptroller']}: 借金 {r['borrow_usd']:,.0f}・担保に使える市場の現金 {r['usable_cash_usd']:,.0f}・市場 {len(r['markets'])}（値段なし {r['no_price']}）・seize停止 {r['seize_paused']}・closeFactor {(r['close_factor'] or 0) / 1e18:.2f}・報酬 {(r['incentive'] or 0) / 1e18:.3f}")
        for x in r["markets"][:6]:
            if x["borrow_usd"] or x["cash_usd"]:
                print(f"    {x['symbol']:<14} {x['market'][:10]} 借金 {x['borrow_usd'] or 0:,.0f} 現金 {x['cash_usd'] or 0:,.0f} 担保率 {(x['cf'] or 0) / 1e18:.2f}")
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
