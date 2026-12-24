"""偵察役：「許可した人だけが清算できる」と閉じた仕組みが、今は開いていないかを状態だけで見る（2026-12-25 scout-pc）。

なぜ：XDC の Silo V3 は清算が許可制だった間に 2 日分たまり、役の入れ替えで開いた 5 時間 48 分後に 1 者が 216 USDC を取った。
「許可制＝取れない」で閉じたものは、開いた瞬間を誰も見ていない。毎回 2 分で全部読み直せるようにする。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）の Multicall3 だけ。

GMX V1 型：調査の表（wiki status/llama_survey）の全部の番地に inPrivateLiquidationMode()・liquidationFeeUsd()・isLeverageEnabled() を聞く。
  0（＝誰でも清算できる）と答えた金庫だけが候補。
決まった番地（FIXED）：無関係の番地から清算を呼び、前に見た「許可なし」の印で断られるかを見る。別の断り方に変わったら「変わった」と出す。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_gatecheck.py [--chains a,b] [--out x.json]
"""
import argparse
import concurrent.futures as cf
import importlib.util
import json
import os
import subprocess
import sys
import tarfile
import io

from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("so", os.path.join(HERE, "scout_batch_staleoracle_survey.py"))
so = importlib.util.module_from_spec(_s)
_s.loader.exec_module(so)

GETTERS = ("inPrivateLiquidationMode()", "liquidationFeeUsd()", "isLeverageEnabled()")

NOBODY = "0x1111111111111111111111111111111111111111"
DEAD = "%064x" % 0xdead
# (名前, チェーン, 番地, data, 許可なしの印)。印は 2026-12-18〜25 に無関係の番地で見たもの
FIXED = (
    ("Exactly exaUSDC", "base", "0x61edacb54aa8a689013682529df8914c87692e4b", "0x4914c008" + DEAD + "%064x" % 1 + "0" * 24 + "61edacb54aa8a689013682529df8914c87692e4b", "fa5cd00f"),
    ("Avalon USDa", "ethereum", "0x3f390dd6ef69f68f9877aacc086856a200808693", "0x" + keccak(text="liquidate(address)")[:4].hex() + DEAD, "e2517d3f"),
    ("Alpha Homora v2 の accrue(WAVAX)（貸し手 Iron Bank の信用枠が 1 で止まっている。通ったら清算できる位置が 29 以上）", "avalanche", "0x376d16C7dE138B01455a51dA79AD65806E9cd694", "0x" + keccak(text="accrue(address)")[:4].hex() + "0" * 24 + "b31f66aa3c1e785363f0875a1b74e27b85fd66c7", "insufficient credit limit"),
    ("Beracana の BERA の金庫の kill（718 番。割れた 16 個・畳む額 約 184 BERA がたまっている。名簿の人だけ）", "berachain", "0x768670bead85b4383940f60afd8492ac76b2ba28", "0x" + keccak(text="kill(uint256)")[:4].hex() + "%064x" % 718, "not liquidator"),
    ("Beracana の NECT の金庫の kill（134 番。割れた 12 個・畳む額 約 1,826 NECT がたまっている。名簿の人だけ）", "berachain", "0x439c84851bb1edd8db3dd94809ebbea6670682f3", "0x" + keccak(text="kill(uint256)")[:4].hex() + "%064x" % 134, "not liquidator"),
    ("Sovryn の清算（2026-11-01 から停止中。通る・別の断りになったら、たまった借金 14 件が開いている。係の値段で 約 7,000 ドル、止まる前の売り場の深さで取れるのは 約 200 ドル）", "rsk", "0x5A0D867e0D70Fcc6Ade25C3F1B89d618b5B4Eaa7", "0x" + keccak(text="liquidate(bytes32,address,uint256)")[:4].hex() + "11d58b3fb62b8f324fe68ecc9cd04c6c1a7dfb93ea2a1558d190c9363a717a8c" + DEAD + "%064x" % 10 ** 18, "Paused"),
)


def fixed_state(res, mark):
    """呼び出しの答え（result か error）→ 'private'（前と同じ断り）／'changed'（別の答え）／'unread'"""
    if "result" in res and res["result"] is not None:
        return "changed"
    e = res.get("error")
    if isinstance(e, dict) and (e.get("code") == 3 or "revert" in str(e.get("message", "")).lower()):
        return "private" if mark in str(e.get("data", "")) + str(e.get("message", "")) else "changed"
    return "unread"


def fixed():
    for name, chain, to, data, mark in FIXED:
        q = {"id": "x", "chain": chain, "calls": [{"method": "eth_call", "params": [{"from": NOBODY, "to": to, "data": data}, "latest"]}]}
        try:
            p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"], input=json.dumps(q), capture_output=True, text=True, encoding="utf-8", timeout=110)
            r = json.loads(p.stdout)["calls"][0]
        except Exception:  # noqa: BLE001  読めないときは unread
            r = {}
        print("fixed", fixed_state(r, mark), chain, name, to, str(r.get("error") or r.get("result"))[:120])


def sel(sig):
    return keccak(text=sig)[:4].hex()


def survey_rows():
    """(チェーン, 番地) → 行の名前。調査の表の全部の分類"""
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
                    for a in part.get("contracts_live") or []:
                        if isinstance(a, str) and len(a) == 42 and a.startswith("0x"):
                            out.setdefault((c, a.lower()), part.get("slug") or p.get("slug"))
    return out


def as_uint(r):
    """(成功, bytes) → 整数。32 バイトちょうどの答えだけ（空の契約・別の型を落とす）"""
    return int.from_bytes(r[1], "big") if r and r[0] and len(r[1]) == 32 else None


def judge(v):
    """GETTERS の 3 つの値 → 'open'／'private'／None（この型でない）"""
    if v[0] not in (0, 1) or v[1] is None or v[2] not in (0, 1):
        return None
    return "private" if v[0] else "open"


def scan(chain, addrs):
    subs = [(a, sel(g)) for a in addrs for g in GETTERS]
    res = []
    for i in range(0, len(subs), so.CHUNK * 40):
        res += so.multicall(chain, subs[i:i + so.CHUNK * 40])
    rows, unread = [], 0
    for i, a in enumerate(addrs):
        part = res[i * 3:i * 3 + 3]
        if len(part) < 3 or part[0] is None:
            unread += 1
            continue
        v = [as_uint(x) for x in part]
        j = judge(v)
        if j:
            rows.append({"chain": chain, "addr": a, "gate": j, "fee_usd": v[1] / 1e30, "leverage": v[2]})
    return rows, unread


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    fixed()
    names = survey_rows()
    by = {}
    for (c, x) in names:
        by.setdefault(c, []).append(x)
    want = [c for c in a.chains.split(",") if c] or sorted(k for k in by if k)
    allrows, unread = [], {}
    with cf.ThreadPoolExecutor(10) as ex:
        for c, (rows, u) in zip(want, ex.map(lambda c: scan(c, by.get(c, [])), want)):
            allrows += rows
            if u:
                unread[c] = (u, len(by.get(c, [])))
    for r in sorted(allrows, key=lambda r: (r["gate"], r["chain"])):
        r["name"] = names[(r["chain"], r["addr"])]
        print(r["gate"], r["chain"], r["name"], r["addr"], "報酬", r["fee_usd"], "建玉", r["leverage"])
    print("番地", sum(len(by.get(c, [])) for c in want), "チェーン", len(want), "読めない番地", sum(u for u, _ in unread.values()), "全部読めないチェーン", sum(1 for u, n in unread.values() if u == n))
    if a.out:
        json.dump({"rows": allrows, "unread": unread}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main())
