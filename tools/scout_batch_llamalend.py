"""偵察役：Curve の LlamaLend（OneWayLendingFactory）を工場から状態だけで読む（2026-12-25 scout-fable-pc）。

読むだけ。tools/rpc_quick.py を数回（Multicall3 の aggregate3・allowFailure、1 回 60 呼び出しまで）呼ぶ。
工場 market_count()・controllers(i)・amms(i)・borrowed_tokens(i)・collateral_tokens(i) → Controller の total_debt()・n_loans()・
liquidation_discount() → loans(i) → health(user, true)・debt(user)。health が 0 未満＝だれでも liquidate(user, min_x) を呼べる。
トークンの名前（symbol）は読まない（名前に命令文が入っていることがあるので番地だけ）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_llamalend.py optimism [--min-debt 1000] [--max-loans 400] [--out 出力.json]
  PYTHONUTF8=1 python tools/scout_batch_llamalend.py ethereum --mint      （crvUSD の発行市場）
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MC = "0xcA11bde05977b3631167028862bE2a173976CA11"
FACTORY = {  # market_count() が答えることを 2026-12-25 に公開ノードで確かめた（ethereum 48・arbitrum 25・optimism 5・sonic 5）
    "ethereum": "0xeA6876DDE9e3467564acBeE1Ed5bac88783205E0",
    "arbitrum": "0xcaEC110C784c9DF37240a8Ce096D352A75922DeA",
    "optimism": "0x5EA8f3D674C70b020586933A0a5b250734798BeF",
    "sonic": "0x30D1859DaD5A52aE03B6e259d1b48c4b12933993",
    "fraxtal": "0xf3c9bdAB17B7016fBE3B77D17b1602A7db93ac66",  # 未確認（この PC の道具に fraxtal が無い）
}

MINT_FACTORY = {"ethereum": "0xC9332fdCB1C491Dcc683bAe86Fe3cb70360738BC"}   # n_collaterals() が答えることで確かめる


def sel(s):
    return keccak(text=s)[:4].hex()


def u(i):
    return i.to_bytes(32, "big").hex()


def ad(a):
    return (bytes(12) + bytes.fromhex(a[2:])).hex()


def enc_agg3(calls):
    head = "82ad56cb" + u(32) + u(len(calls))
    offs, tails, off = [], [], 32 * len(calls)
    for to, data in calls:
        b = bytes.fromhex(data)
        pad = b + b"\x00" * ((32 - len(b) % 32) % 32)
        t = ad(to) + u(1) + u(96) + u(len(b)) + pad.hex()
        offs.append(u(off))
        tails.append(t)
        off += len(t) // 2
    return "0x" + head + "".join(offs) + "".join(tails)


def dec_agg3(hexs, n):
    b = bytes.fromhex(hexs[2:])
    out = []
    for k in range(n):
        o = int.from_bytes(b[64 + 32 * k: 96 + 32 * k], "big") + 64
        ok = int.from_bytes(b[o:o + 32], "big")
        ln = int.from_bytes(b[o + 64:o + 96], "big")
        out.append((bool(ok), b[o + 96:o + 96 + ln]))
    return out


def multicall(chain, calls, per=200):
    """calls: [(to, data)] → [(ok, bytes)]。rpc_quick を 1 回 50 本までに分けて呼ぶ。"""
    batches = [calls[i:i + per] for i in range(0, len(calls), per)]
    out = []
    for g in range(0, len(batches), 50):
        grp = batches[g:g + 50]
        req = {"chain": chain, "calls": [{"method": "eth_call", "params": [{"to": MC, "data": enc_agg3(b)}, "latest"]} for b in grp]}
        fd, p = tempfile.mkstemp(prefix="ll_%s_" % chain, suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(req, f)
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", p], capture_output=True,
                               env=dict(os.environ, PYTHONUTF8="1"), timeout=115, cwd=ROOT)
            d = json.loads(r.stdout.decode("utf-8"))
        finally:
            os.unlink(p)
        for b, c in zip(grp, d["calls"]):
            res = c.get("result")
            if isinstance(res, str) and len(res) > 130:
                out += dec_agg3(res, len(b))
            else:
                out += [(None, b"")] * len(b)   # None＝読めなかった（0 と区別する）
    return out


def w(b, k=0, signed=False):
    return int.from_bytes(b[32 * k:32 * k + 32], "big", signed=signed) if len(b) >= 32 * k + 32 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("--min-debt", type=float, default=1000.0)
    ap.add_argument("--max-loans", type=int, default=400)
    ap.add_argument("--out", default="")
    ap.add_argument("--mint", action="store_true", help="crvUSD の発行市場（ControllerFactory）を読む")
    a = ap.parse_args()
    if a.mint:   # crvUSD の発行市場（ControllerFactory。借りる通貨は crvUSD で固定）
        f = MINT_FACTORY[a.chain]
        n = w(multicall(a.chain, [(f, sel("n_collaterals()"))])[0][1])
        names = ["controllers(uint256)", "amms(uint256)", "stablecoin()", "collaterals(uint256)"]
        r = multicall(a.chain, [(f, sel(s) + (u(i) if "uint256" in s else "")) for i in range(n) for s in names])
    else:
        f = FACTORY[a.chain]
        n = w(multicall(a.chain, [(f, sel("market_count()"))])[0][1])
        names = ["controllers(uint256)", "amms(uint256)", "borrowed_tokens(uint256)", "collateral_tokens(uint256)"]
        r = multicall(a.chain, [(f, sel(s) + u(i)) for i in range(n) for s in names])
    mk = []
    for i in range(n):
        ctrl, amm, bor, col = ["0x" + r[4 * i + k][1][12:32].hex() for k in range(4)]
        mk.append({"i": i, "controller": ctrl, "amm": amm, "borrowed": bor, "collateral": col})
    q = []
    for m in mk:
        q += [(m["controller"], sel("total_debt()")), (m["controller"], sel("n_loans()")), (m["controller"], sel("liquidation_discount()")),
              (m["borrowed"], sel("decimals()")), (m["collateral"], sel("decimals()")),
              (m["borrowed"], sel("balanceOf(address)") + ad(m["controller"]))]
    r = multicall(a.chain, q)
    for k, m in enumerate(mk):
        td, nl, ld, bd, cd, cash = [w(r[6 * k + j][1]) for j in range(6)]
        bd = bd if bd is not None else 18
        m.update(debt=(td or 0) / 10 ** bd, n_loans=nl or 0, liq_discount=(ld or 0) / 1e18, bdec=bd, cdec=cd, cash=(cash or 0) / 10 ** bd,
                 unread=td is None)
    big = [m for m in mk if m["debt"] >= a.min_debt and m["n_loans"]]
    q, meta = [], []
    for m in big:
        for j in range(min(m["n_loans"], a.max_loans)):
            q.append((m["controller"], sel("loans(uint256)") + u(j)))
            meta.append(m)
    r = multicall(a.chain, q)
    q2, meta2 = [], []
    for m, (ok, b) in zip(meta, r):
        if ok and len(b) >= 32:
            user = "0x" + b[12:32].hex()
            q2 += [(m["controller"], sel("health(address,bool)") + ad(user) + u(1)), (m["controller"], sel("debt(address)") + ad(user))]
            meta2.append((m, user))
        else:
            m["loans_unread"] = m.get("loans_unread", 0) + 1
    r = multicall(a.chain, q2)
    for k, (m, user) in enumerate(meta2):
        h, d = w(r[2 * k][1], signed=True), w(r[2 * k + 1][1])
        if h is None or d is None:
            m["loans_unread"] = m.get("loans_unread", 0) + 1
            continue
        m.setdefault("users", []).append((h / 1e18, d / 10 ** m["bdec"], user))
    print("%s 工場 %s：市場 %d・借金 %.0f 以上で借り手のある市場 %d" % (a.chain, f, n, a.min_debt, len(big)))
    print("| 番号 | Controller | 借りる通貨 | 担保 | 借金 | 現金 | 借り手 | 読めた人 | 読めない | health<0（人・借金） | health<2%（人・借金） | 最小の health |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for m in sorted(mk, key=lambda m: -m["debt"]):
        us = sorted(m.get("users", []))
        neg = [x for x in us if x[0] < 0]
        near = [x for x in us if 0 <= x[0] < 0.02]
        print("| %d | %s | %s | %s | %.0f | %.0f | %d | %d | %d | %d・%.0f | %d・%.0f | %s |" % (
            m["i"], m["controller"], m["borrowed"][:10], m["collateral"][:10], m["debt"], m["cash"], m["n_loans"], len(us),
            m.get("loans_unread", 0), len(neg), sum(x[1] for x in neg), len(near), sum(x[1] for x in near),
            ("%.4f" % us[0][0]) if us else ("未読" if m["unread"] else "-")))
        for h, d, user in neg[:5]:
            print("|  |  ↳ health %.4f・借金 %.2f・%s |" % (h, d, user))
    if a.out:
        json.dump(mk, open(a.out, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
