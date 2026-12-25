"""取引 1 件の本当の手残りを、受領書のログ（WETH など）と、前後のブロックの native の残高の両方から出す（読むだけ）。

なぜ（12-25、earner-pc）：Ethereum の 0x6e3559b7…（BOLD の償還）を、WETH の増え +0.1145 だけを見て「約 168 ドル」と記録していた。
  同じ契約は native の ETH を 0.1119 出していて、本当の手残りは 約 +0.0016 ETH（約 2.3 ドル）。受領書のログには native の出入りが出ない。
使い方（tools/rpc_quick.py と同じ公開ノード・同じ上限。1 件 8 回なので 1 度に 7 件まで。残りはもう一度呼ぶ）：
  PYTHONUTF8=1 python tools/net_native.py ethereum 0x…,0x…
  PYTHONUTF8=1 python tools/net_native.py ethereum 0x… 0x<利益の送り先>      （第三の口座も見る。1 件 10 回）
出るもの（単位は native）：
  accounts     … 口座ごと（from＝送り主、to＝宛先、also＝足した口座）の wrapped（ラップした native の増え）・native（前後のブロックの残高の差）・net（合計）
                 送り主のガス代は from の native に入っている。other にほかのトークンがあれば、それは別に数える
  wrapped_only … 全口座の wrapped の合計（前の数え方）
  net_own      … 全口座の net の合計。**宛先が相手の自作の契約のときだけ、これが手残り**
  net_sender   … 送り主だけの net。**宛先がプロトコルのとき（報酬を呼んだ人に払う形）はこちら**（合計すると、払った側と受け取った側が消し合って 0 に見える）
  note         … 送り主が同じブロックで 2 本以上送っていると、差にほかの取引が混ざる（その時だけ出す）
弱いところ：宛先の契約が同じブロックで別の取引にも触られていれば混ざる。利益を第三の口座へ送る相手は、その口座を 3 つ目の引数で渡さないと見えない。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_quick import DEADLINE_SEC, MAX_CALLS, make_rpc, nodes  # noqa: E402
from rpc_requests import Budget, tx_flows  # noqa: E402

PER_TX, PER_ALSO = 8, 2
WRAPPED = {
    "ethereum": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006", "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270", "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "avalanche": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7", "gnosis": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d",
}


def _int(r):
    return int(r["result"], 16) if isinstance(r, dict) and isinstance(r.get("result"), str) else None


def net_of(rpc, chain, txh, also=None):
    f = tx_flows(rpc, txh)
    if "error" in f:
        return f
    b, who = f["block"], {f["from"]: "from"}
    for role, a in (("to", f["to"]), ("also", (also or "").lower())):
        if a:
            who.setdefault(a, role)
    wrapped = {WRAPPED[chain]} if chain in WRAPPED else {t for d in f["wrap_net"].values() for t in d}
    acc = {}
    for a, role in who.items():
        x, y = (_int(rpc("eth_getBalance", [a, hex(n)])) for n in (b - 1, b))
        if x is None or y is None:
            return {"tx": txh, "block": b, "error": f"残高を読めない（{a}。古いブロックを持つノードが無い）"}
        wrap, other = 0, {}
        for src in (f["erc20_net"], f["wrap_net"]):
            for t, v in src.get(a, {}).items():
                if t in wrapped:
                    wrap += int(v)
                else:
                    other[t] = other.get(t, 0) + int(v)
        acc[role] = {"address": a, "wrapped": wrap, "native": y - x, "net": wrap + y - x, "other": {t: str(v) for t, v in other.items() if v}}
    n0, n1 = (_int(rpc("eth_getTransactionCount", [f["from"], hex(n)])) for n in (b - 1, b))
    out = {"tx": txh, "block": b, "status": f["status"], "gas": int(f["gas_cost_wei"]) / 1e18,
           "wrapped_only": sum(v["wrapped"] for v in acc.values()) / 1e18, "net_own": sum(v["net"] for v in acc.values()) / 1e18,
           "net_sender": acc["from"]["net"] / 1e18,
           "accounts": {r: {k: (v / 1e18 if isinstance(v, int) else v) for k, v in d.items()} for r, d in acc.items()}}
    if n0 is None or n1 is None or n1 - n0 != 1:
        out["note"] = "送り主が同じブロックで 1 本以外を送っている（か、数えられない）＝差にほかの取引が混ざる"
    return out


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    if len(a) not in (2, 3) or not re.fullmatch(r"[a-z0-9\-]{1,40}", a[0]) or (len(a) == 3 and not re.fullmatch(r"0x[0-9a-fA-F]{40}", a[2])):
        raise SystemExit("使い方：net_native.py <チェーン> 0x…,0x… [利益の送り先]")
    txs = [t for t in a[1].split(",") if t]
    if not txs or any(not re.fullmatch(r"0x[0-9a-fA-F]{64}", t) for t in txs):
        raise SystemExit("取引の番号が正しくない")
    per = PER_TX + (PER_ALSO if len(a) == 3 else 0)
    if len(txs) * per > MAX_CALLS:
        raise SystemExit(f"多すぎる（1 度に {MAX_CALLS // per} 件まで）")
    urls = nodes(a[0])
    if not urls:
        raise SystemExit("公開ノードが無いチェーン")
    rpc = make_rpc(urls, Budget(MAX_CALLS, DEADLINE_SEC))
    for t in txs:
        print(json.dumps(net_of(rpc, a[0], t, a[2] if len(a) == 3 else None), ensure_ascii=False))


if __name__ == "__main__":
    main()
