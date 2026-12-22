"""「呼んだ人への報酬」「競売・期限切れ」によくあるイベントの名前から、契約の番地を知らなくてもチェーン全体のログを一度に探す（読むだけ。RPC は呼ばない）。

  PYTHONUTF8=1 python tools/scout_batch_reward_names.py query <チェーン> <終わりのブロック> <1 本の幅> <本数> [reward|auction]   → rpc_quick.py / requests/rpc の依頼の形
  PYTHONUTF8=1 python tools/scout_batch_reward_names.py read <答え.json>…                                      → 契約ごとの回数・証拠の取引
名前は推測なので、0 件でも「仕組みが無い」とは言えない（12-23 earner）。
"""
import json
import sys

from Crypto.Hash import keccak

REWARD = """GasRefunded(address,uint256,address)
Incentivization(address,uint256)
Incentive(address,uint256)
IncentivePaid(address,uint256)
KeeperReward(address,uint256)
KeeperRewarded(address,uint256)
KeeperRewardPaid(address,uint256)
KeeperPaid(address,uint256)
KeeperFeePaid(address,uint256)
KeeperFee(address,uint256)
KeeperIncentive(address,uint256)
CallerReward(address,uint256)
CallerRewarded(address,uint256)
CallerRewardPaid(address,uint256)
CallerFeePaid(address,uint256)
CallIncentive(address,uint256)
CallFee(address,uint256)
BountyPaid(address,uint256)
BountyClaimed(address,uint256)
Bounty(address,uint256)
HarvestBounty(address,uint256)
TipPaid(address,uint256)
ExecutionFeePaid(address,uint256)
ExecutorRewarded(address,uint256)
ExecutorPaid(address,uint256)
ExecutorReward(address,uint256)
LiquidatorRewarded(address,uint256)
LiquidatorReward(address,uint256)
LiquidatorPaid(address,uint256)
LiquidationRewardPaid(address,uint256)
RebalanceReward(address,uint256)
RebalanceIncentive(address,uint256)
SettlementReward(address,uint256)
ResolverPaid(address,uint256)
PokeReward(address,uint256)
UpkeepReward(address,uint256)
RewardIssued(address,uint256)
CompounderReward(address,uint256)
AutoCompoundReward(address,uint256)
ProcessorRewarded(address,uint256)""".split("\n")
AUCTION = """AuctionStarted(uint256)
AuctionStarted(uint256,uint256)
AuctionStarted(address,uint256)
AuctionStarted(address,uint256,uint256)
AuctionStarted(uint256,uint256,uint256)
AuctionStarted(uint256,address,uint256)
AuctionKicked(address,uint256)
AuctionKicked(bytes32,uint256)
AuctionCreated(uint256,uint256,uint256)
AuctionCreated(uint256,address,uint256)
AuctionCreated(address,uint256)
AuctionOpened(uint256)
AuctionOpened(uint256,uint256)
AuctionSettled(uint256,address,uint256)
AuctionSettled(uint256,uint256)
AuctionSettled(address,uint256)
AuctionBought(address,uint256,uint256)
AuctionPurchase(address,uint256,uint256)
AuctionTaken(address,uint256,uint256)
AuctionTake(address,uint256,uint256)
AuctionEnded(uint256,address,uint256)
AuctionEnded(uint256)
AuctionFinalized(uint256)
DutchAuctionStarted(address,uint256)
DutchAuctionCreated(uint256,address,uint256)
Buy(address,address,uint256,uint256)
Kick(address,uint256)
Kicked(address,uint256)
Take(address,uint256,uint256)
Taken(address,uint256,uint256)
AuctionExecuted(address,uint256,uint256)
AuctionBuy(address,uint256,uint256)
CollateralAuctionStarted(uint256,address,uint256)
SurplusAuctionStarted(uint256,uint256)
LoanDefaulted(uint256)
LoanLiquidated(uint256)
LoanForeclosed(uint256)
LoanExpired(uint256)
Defaulted(uint256)
CollateralSeized(uint256,address)
Foreclosed(uint256)
Expired(uint256)""".split("\n")
SETS = {"reward": REWARD, "auction": AUCTION}
SIGS = REWARD + AUCTION


def topic(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return "0x" + h.hexdigest()


def query(chain, end, width, n, kind="reward"):
    t = [topic(s) for s in SETS[kind]]
    return {"chain": chain, "calls": [{"method": "eth_getLogs", "params": [{"topics": [t], "fromBlock": hex(end - (i + 1) * width + 1), "toBlock": hex(end - i * width)}]} for i in range(n)]}


def main(a):
    if a[0] == "query":
        return print(json.dumps(query(a[1], int(a[2]), int(a[3]), int(a[4]), *a[5:6])))
    names, out = {topic(s): s for s in SIGS}, {}
    for p in a[1:]:
        d = json.load(open(p, encoding="utf-8"))
        ok = bad = 0
        for c in d["calls"]:
            if not isinstance(c.get("result"), list):
                bad += 1
                continue
            ok += 1
            for lg in c["result"]:
                e = out.setdefault((d["chain"], lg["address"].lower(), names.get(lg["topics"][0], "?")), {"n": 0, "blocks": set(), "tx": lg["transactionHash"], "data": lg["data"][:130], "topics": lg["topics"][1:]})
                e["n"] += 1
                e["blocks"].add(int(lg["blockNumber"], 16))
        print(d["chain"], "読めた区間", ok, "読めない区間", bad)
    for (chain, addr, s), e in sorted(out.items(), key=lambda kv: -kv[1]["n"]):
        print(chain, addr, s, e["n"], "ブロック", min(e["blocks"]), max(e["blocks"]), e["tx"], e["topics"], e["data"])


if __name__ == "__main__":
    main(sys.argv[1:])
