"""偵察役：Taiko の L2→L1 の伝言のうち、前払いの手数料が付いたまま L1 でまだ届けられていないもの（ガスが高かった時代の置き去り）を数える（2026-12-25 scout-pc）。

なぜ：届ける人は「手数料 > その時の L1 のガス」のときだけ届ける。昔ガスに負けて置かれた伝言は、今のガスなら黒字かもしれない。
読むもの：依頼の答え（L2 の橋の MessageSent の eth_getLogs）と、L1 の橋の messageStatus（0 ＝ 未配達、2 ＝ 済み）。読むだけ。
使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_oldmessages.py <依頼の id>
注意：未配達でも、届けるには L2 の状態の証明が要る。残っていたら eth_getProof が取れるかを次に見る。
"""
import collections
import json
import os
import subprocess
import sys

from eth_abi import decode
from eth_utils import keccak

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_staleoracle_survey as V  # noqa: E402

BRIDGE_L1 = "0xd60247c6848b7ca29eddf63aa924e53db6ddd8ec"
MSG = "(uint64,uint64,uint32,address,uint64,address,uint64,address,address,uint256,bytes)"
STATUS = keccak(text="messageStatus(bytes32)")[:4].hex()


def parse(log):
    """MessageSent の印 → (伝言の hash, 手数料 wei, ガスの上限, 宛てのチェーン, 送る額 wei)。"""
    m = decode([MSG], bytes.fromhex(log["data"][2:]))[0]
    return log["topics"][1], m[1], m[2], m[6], m[9]


def main(rid):
    raw = subprocess.run(["git", "show", f"origin/wiki:status/rpc_answers/{rid}.json"], capture_output=True, text=True, encoding="utf-8").stdout
    calls = json.loads(raw)["calls"]
    logs = [x for c in calls if isinstance(c.get("result"), list) for x in c["result"]]
    bad = sum(1 for c in calls if not isinstance(c.get("result"), list))
    rows = [parse(x) for x in logs]
    fee = [r for r in rows if r[1] > 0 and r[2] > 0 and r[3] == 1]
    print("伝言", len(rows), "読めない窓", bad, "/", len(calls), "L1 行き・手数料つき・ガスの上限つき", len(fee))
    st = []
    for i in range(0, len(fee), 3000):  # 1 回の道具の上限（60 呼び出し）に収める
        st += V.multicall("ethereum", [(BRIDGE_L1, STATUS + r[0][2:]) for r in fee[i:i + 3000]])
    val = [int.from_bytes(x[1][:32], "big") if x and x[0] else None for x in st]
    print("状態", dict(collections.Counter(val)))
    left = sorted((r for r, v in zip(fee, val) if v == 0), key=lambda r: -r[1])
    print("未配達", len(left), "手数料の合計 ETH", sum(r[1] for r in left) / 1e18)
    for r in left[:20]:
        print(r[0], "手数料", r[1] / 1e18, "ガスの上限", r[2], "送る額", r[4] / 1e18)


if __name__ == "__main__":
    main(sys.argv[1])
