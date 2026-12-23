"""偵察役：流し見の当たり（wiki status/scout_tx_hits/*.jsonl）の関数番号を、keeper らしい関数名の辞書と突き合わせ、ノートに無い契約だけを出す（12-23 scout-pc）。

なぜ：hits の判定は純益の順で並ぶので、1 回が小さい・回数の少ない「誰でも呼べて報酬が出る仕事」が下に沈む。関数の名前から引けば額に関係なく見つかる。
読むだけ。RPC は呼ばない。名前は推測なので、0 件でも「仕組みが無い」とは言えない。同じ番号の別の関数もありうる。
使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_selectors.py [--all]      （--all はノートにあるものも出す）
"""
import collections
import glob
import io
import itertools
import json
import subprocess
import sys
import zipfile

from Crypto.Hash import keccak

VERBS = """harvest compound rebalance settle distribute kick poke tend work exec execute rebase drip sync flush sweep liquidate liquidateBatch
clear close closeExpired expire claimFees collectFees convertFees buyback swapFees swapAndDistribute takeFees process processQueue finalize finalizeEpoch
advance advanceEpoch startEpoch endEpoch nextEpoch updateEpoch settleEpoch rollover roll performUpkeep upkeep earn reinvest autoCompound harvestAll harvestAndReport
bark bite cat flip flap flop deal take redo snip buy bid bidOnLot settleAuction settleLot kickAuction startAuction auction claimAuction recollateralize refill replenish
forceReplenish ripcord delever deleverage reduce burn burnFees convert convertToken redeemExpired claimDefaulted repossess foreclose seize defaultLoan markDefaulted
heartbeat beat update updatePool updateReward updateRewards updateIndex accrue checkpoint checkpointAll crank trigger triggerEpoch triggerRebalance pokeAll
earmarkRewards processIdleRewards kickExpiredLocks processExpiredLocks notifyReward notifyRewardAmount distributeRewards distributeFees disburse release unlock
liquidateAccount liquidatePosition liquidatePositions liquidateVault liquidateCdp liquidateTrove liquidateTroves batchLiquidateTroves flagAndLiquidate forceLiquidate forceClose
absorb buyCollateral buyReserves sellReserve purchase arb arbitrage peg stabilize expand contract mintBond commitAuction dissolve cancelExpired cancelExpiredOrders
settleExpired settlePosition settleFunding settleTrade settleTrades executeOrder executeOrders fillOrder executeLimitOrder executeTrigger executePosition""".split()
ARGS = ["", "address", "uint256", "address,uint256", "uint256,address", "address,address", "uint256,uint256", "address[]", "uint256[]", "bytes32", "address,address,uint256",
        "uint256,uint256,address", "address,uint256,uint256", "address,uint256,address", "bool", "address,bool", "uint256,bool", "bytes", "address,bytes", "address[],address",
        "address[],uint256[]", "uint256[],address", "address,address,address", "uint256,uint256,uint256", "address,address,uint256,uint256", "string", "uint64", "uint32", "uint8", "uint128"]


def main():
    """突き合わせて表を出す。"""
    names = {}
    for v, a in itertools.product(VERBS, ARGS):
        s = f"{v}({a})"
        names[keccak.new(digest_bits=256, data=s.encode()).hexdigest()[:8]] = s
    z = zipfile.ZipFile(io.BytesIO(subprocess.run(["git", "archive", "--format=zip", "origin/wiki", "status/scout_tx_hits"], capture_output=True, check=True).stdout))
    g = collections.defaultdict(lambda: [0, 0.0, 0.0, set(), "", 0, 0])
    n = 0
    for f in z.namelist():
        if not f.endswith(".jsonl") or "/scan-" in f:
            continue
        for ln in z.read(f).decode("utf8", "ignore").splitlines():
            try:
                h = json.loads(ln)
            except ValueError:
                continue
            n += 1
            s = str(h.get("selector") or h.get("sel") or "")[2:10]
            if s not in names:
                continue
            q = g[(h.get("chain"), h.get("to"), s)]
            q[0] += 1
            q[1] += float(h.get("net_usd") or 0)
            q[2] += float(h.get("gas_usd") or 0)
            q[3].add(h.get("from"))
            q[4] = h.get("tx") or q[4]
    text = "\n".join(open(p, encoding="utf8", errors="ignore").read().lower() for p in glob.glob("notes/**/*.md", recursive=True) + glob.glob("bots/*/unit.py"))
    print(f"当たり {n} 件、辞書 {len(names)} 個、当てはまった組 {len(g)}")
    for (c, to, s), q in sorted(g.items(), key=lambda x: -(x[1][1] - x[1][2])):
        known = bool(to) and to[:10].lower() in text
        if known and "--all" not in sys.argv:
            continue
        print(c, to, names[s], "回", q[0], "者", len(q[3]), "net", round(q[1], 2), "gas", round(q[2], 2), q[4])


if __name__ == "__main__":
    main()
