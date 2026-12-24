"""偵察役：調査の表の全部の番地で、keeper の入口（harvest・compound・rebase・distribute など、引数なし）を試しに呼び、呼んだ人の残高が増えるものを拾う（12-24 scout-pc）。

なぜ：報酬の額を答える関数（tools/scout_batch_bounty_views.py）が無い契約でも、呼んだ人に手数料を払う作りがある。イベントから探すと、
だれも呼ばなくなった古い場所は見えない。ここは状態だけで見る。
読むだけ：宛先の無い eth_call（作成コードの試し実行）で、何も送らない・何も残らない。keeper の仕事として用意された名前だけを呼ぶ
（引き出し・所有者の変更・初期化などの名前は入れない。それで増えるものは報酬ではなく不具合で、まねない）。
増えたかは、そのチェーンの主な通貨と、契約が答える通貨（token・want・rewardToken・underlying・asset・cake・CAKE・reward）の残高の差で見る。
tx.origin と msg.sender が同じことを求める契約（notContract）は、ここでは断られる＝見えない。

使い方：PYTHONUTF8=1 python tools/scout_batch_bounty_calls.py [--chains bsc,polygon] [--out x.json]
"""
import argparse
import collections
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from eth_abi import encode
from eth_utils import keccak

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_bounty_views as V  # noqa: E402

CALLS = ["harvest()", "harvest(address)", "compound()", "compound(address)", "reinvest()", "rebase()", "distribute()", "distributeRewards()", "distributeReward()",
         "earn()", "work()", "poke()", "tend()", "autoCompound()", "harvestAndCompound()", "claimAndCompound()", "compoundRewards()", "doHardWork()",
         "advance()", "advanceEpoch()", "updateEpoch()", "harvestAll()", "convert()", "buyback()", "buyBack()", "notifyRewards()", "distributeFees()",
         "collectFees()", "harvestRewards()", "processRewards()", "settle()", "upkeep()", "keep()", "crank()", "executeEpoch()", "startNextEpoch()", "allocateSeigniorage()"]
PID_CALLS = ["harvest(uint256)", "earn(uint256)", "compound(uint256)", "earmarkRewards(uint256)", "distribute(uint256)", "work(uint256)", "reinvest(uint256)", "autoCompound(uint256)",
             "harvestAndCompound(uint256)", "compoundPool(uint256)", "harvestPool(uint256)", "distributeRewards(uint256)", "harvestStrategy(uint256)", "rebalance(uint256)", "claimAndDistribute(uint256)"]
# 番地を広げる：契約が指す先（戦略・配布の係など）と、一覧の i 番目（金庫・農場）
LINKS = ["zzNoSuchFunctionQd()", "strategy()", "controller()", "vault()", "farm()", "masterChef()", "masterchef()", "chef()", "staking()", "stakingContract()", "rewardPool()", "distributor()",
         "feeDistributor()", "rewardsDistributor()", "harvester()", "gauge()", "minter()", "voter()", "booster()", "compounder()", "autoCompounder()", "treasury()", "rewarder()", "feeCollector()", "splitter()"]
LISTS = ["zzNoSuchFunctionQd()", "allVaults(uint256)", "vaults(uint256)", "vaultAt(uint256)", "strategies(uint256)", "allStrategies(uint256)", "farms(uint256)", "allFarms(uint256)", "pools(uint256)", "vaultList(uint256)",
         "strategyList(uint256)", "allCompounders(uint256)", "getVault(uint256)", "deployedVaults(uint256)", "allGauges(uint256)", "allSets(uint256)", "stakingPools(uint256)", "poolInfo(uint256)", "poolList(uint256)", "autoCompounders(uint256)"]
GETTERS = ["token()", "want()", "rewardToken()", "underlying()", "asset()", "cake()", "CAKE()", "reward()", "rewardsToken()", "native()", "output()"]
MAIN = {"ethereum": "c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2 a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48 dac17f958d2ee523a2206206994597c13d831ec7 6b175474e89094c44da98b954eedeac495271d0f d533a949740bb3306d119cc777fa900ba034cd52",
        "arbitrum": "82af49447d8a07e3bd95bd0d56f35241523fbab1 af88d065e77c8cc2239327c5edb3a432268e5831 fd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9 912ce59144191c1204e64559fe8253a0e49e6548",
        "base": "4200000000000000000000000000000000000006 833589fcd6edb6e08f4c7c32d4f71b54bda02913 940181a94a35a4569e4529a3cdfb74e38fd98631",
        "optimism": "4200000000000000000000000000000000000006 0b2c639c533813f4aa9d7837caf62653d097ff85 4200000000000000000000000000000000000042",
        "bsc": "bb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c 55d398326f99059ff775485246999027b3197955 e9e7cea3dedca5984780bafc599bd69add087d56 0e09fabb73bd3ade0a17ecc321fd13a19e81ce82",
        "polygon": "0d500b1d8e8ef31e21c99d1db9a6444d3adf1270 7ceb23fd6bc0add59e62ac25578270cff1b9f619 2791bca1f2de4661ed88a30c99a7a9449aa84174 3c499c542cef5e3811e1192ce70d8cc03d5c3359",
        "avalanche": "b31f66aa3c1e785363f0875a1b74e27b85fd66c7 b97ef9ef8734c71904d8002f8b6bc66dd9c48a6e",
        "fantom": "21be370d5312f44cb42ce377bc9b8a0cef1a4c83", "sonic": "039e2fb66102314ce7b64ce5ce3e5183bc94ad38",
        "gnosis": "e91d153e0b41518a2ce8dd3d7944fa863463a97d", "hyperevm": "5555555555555555555555555555555555555555"}
SRC = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
contract P { receive() external payable {}
 function b(address t) private view returns (uint256 v) { assembly ("memory-safe") { mstore(0, shl(224, 0x70a08231)) mstore(4, address()) let ok := staticcall(60000, t, 0, 36, 0, 32) if and(ok, gt(returndatasize(), 31)) { v := mload(0) } } }
 constructor(address[] memory a, bytes4[] memory s, address[] memory m, bytes4[] memory g, uint256 w) { unchecked {
 bytes memory o = new bytes(20000); uint256 n; uint256 L = m.length + g.length;
 address[] memory k = new address[](L); uint256[] memory p = new uint256[](L);
 for (uint256 q; q < m.length; q++) { k[q] = m[q]; }
 for (uint256 i; i < a.length; i++) { address t = a[i];
  for (uint256 q; q < g.length; q++) { bytes4 f = g[q]; address z; assembly ("memory-safe") { mstore(0, f) mstore(0x20, 0) let ok := staticcall(40000, t, 0, 4, 0x20, 0x20) if and(ok, eq(returndatasize(), 32)) { z := mload(0x20) } if shr(160, z) { z := 0 } } k[m.length + q] = z.code.length == 0 ? address(0) : z; }
  for (uint256 q; q < L; q++) p[q] = k[q] == address(0) ? 0 : b(k[q]);
  uint256 e = address(this).balance;
  for (uint256 j; j < s.length; j++) { bytes4 f = s[j]; bool ok; uint256 u = gasleft();
   assembly ("memory-safe") { mstore(0, f) mstore(4, w) if iszero(not(w)) { mstore(4, address()) } ok := call(3000000, t, 0, 0, 36, 0, 0) } u -= gasleft();
   if (!ok || u < 9000) continue;
   if (address(this).balance > e) { put(o, n++, i, j, address(0), address(this).balance - e, u); } e = address(this).balance;
   for (uint256 q; q < L; q++) { if (k[q] == address(0)) continue; uint256 v = b(k[q]); if (v > p[q] && n < 220) put(o, n++, i, j, k[q], v - p[q], u); p[q] = v; } } }
 assembly ("memory-safe") { mstore(o, mul(n, 60)) } bytes memory r = abi.encode(o); assembly ("memory-safe") { return(add(r, 32), mload(r)) } } }
 function put(bytes memory o, uint256 n, uint256 i, uint256 j, address t, uint256 v, uint256 u) private pure { assembly ("memory-safe") { let p := add(add(o, 32), mul(n, 60)) mstore(p, shl(240, i)) mstore(add(p, 2), shl(240, j)) mstore(add(p, 4), shl(96, t)) mstore(add(p, 24), v) mstore(add(p, 56), shl(224, u)) } } }"""


def dec(res, part, names):
    b = bytes.fromhex(res[2:])
    n = int.from_bytes(b[32:64], "big")
    b = b[64:64 + n]
    out = collections.defaultdict(list)
    for x in range(0, n, 60):
        r = b[x:x + 60]
        out[part[int.from_bytes(r[:2], "big")]].append({"fn": names[int.from_bytes(r[2:4], "big")], "token": "0x" + r[4:24].hex(), "gain": int.from_bytes(r[24:56], "big"), "gas": int.from_bytes(r[56:60], "big")})
    return out


def scan(chain, addrs, code, size=40, names=None, arg=2**256 - 1):
    """arg が最大値なら 1 つ目の引数に呼んだ人の番地を入れる。"""
    names = names or CALLS
    s, g = [keccak(text=v)[:4] for v in names], [keccak(text=v)[:4] for v in GETTERS]
    main_ = ["0x" + x for x in MAIN.get(chain, "").split()]
    hits, err = {}, None
    jobs = [addrs[i:i + size] for i in range(0, len(addrs), size)]
    for rnd in range(6):
        nxt = []
        for q in range(0, len(jobs), 12):
            grp = jobs[q:q + 12]
            calls = [{"method": "eth_call", "params": [{"data": "0x" + code + encode(["address[]", "bytes4[]", "address[]", "bytes4[]", "uint256"], [p, s, main_, g, arg]).hex()}, "latest"]} for p in grp]
            for p, c in zip(grp, V.quick(chain, calls)):
                r = c.get("result")
                if isinstance(r, str) and len(r) >= 130:
                    hits.update(dec(r, p, names))
                else:
                    err = c.get("error") or r
                    nxt += [p[:len(p) // 2], p[len(p) // 2:]] if len(p) > 1 else ([p] if rnd < 1 else [])
        if rnd == 1 and len(nxt) >= 2 * len(jobs):  # 2 回とも全部だめ＝読めないチェーン
            return hits, sum(map(len, nxt)), err
        jobs = [j for j in nxt if j]
        if not jobs:
            break
    return hits, sum(map(len, jobs)), err


def expand(chain, addrs, vcode, depth=40):
    """addrs の契約が指す先と一覧の中の番地（addrs に無いもの）。一覧は 0 番に答えた契約だけ depth 番まで読む。"""
    known, new = set(addrs), {}

    def take(h):
        for a, r in h.items():
            for v in r.values():
                x = "0x" + format(v, "040x")
                if 2 ** 120 < v < 2 ** 160 and x not in known:
                    new.setdefault(x, a)
    take(V.scan(chain, addrs, vcode, names=LINKS)[0])
    h0 = V.scan(chain, addrs, vcode, names=LISTS)[0]
    take(h0)
    src = [a for a, r in h0.items() if any(2 ** 120 < v < 2 ** 160 for v in r.values())]
    for i in range(1, depth):
        if not src:
            break
        h = V.scan(chain, src, vcode, names=LISTS, arg=i)[0]
        take(h)
        src = [a for a in src if a in h]
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--expand", action="store_true", help="調査の表の番地そのものでなく、それが指す先・一覧の中の番地で試す")
    ap.add_argument("--pid", default="", help="番号の要る入口（PID_CALLS）を試す番号（例 0,1,2）")
    a = ap.parse_args()
    import solcx
    code = next(iter(solcx.compile_source(SRC, output_values=["bin"], solc_version="0.8.24", optimize=True, optimize_runs=200, evm_version="paris", via_ir=True).values()))["bin"]
    book = V.addrs_from_wiki()
    chains = [c for c in (a.chains.split(",") if a.chains else sorted(book, key=lambda c: -len(book[c]))) if c in book]
    res, vcode = {}, V.compile_probe()
    if a.expand:
        with ThreadPoolExecutor(8) as ex:
            for ch, n in zip(chains, ex.map(lambda c: expand(c, list(book[c]), vcode), chains)):
                book[ch] = {x: "→" + str(book[ch].get(src)) for x, src in n.items()}
        print("広げた番地", {c: len(book[c]) for c in chains if book[c]}, flush=True)

    def one(c):
        h, unread, err = scan(c, list(book[c]), code)
        for pid in [int(x) for x in a.pid.split(",") if x]:
            h2 = scan(c, list(book[c]), code, names=PID_CALLS, arg=pid)[0]
            for k, v in h2.items():
                h.setdefault(k, []).extend({**r, "fn": r["fn"] + f"#{pid}"} for r in v)
        return h, unread, err
    with ThreadPoolExecutor(8) as ex:
        for ch, (h, unread, err) in zip(chains, ex.map(one, chains)):
            res[ch] = {"addrs": len(book[ch]), "unread": unread, "err": str(err)[:160] if err else None, "hits": {k: {"slug": book[ch][k], "gains": v} for k, v in h.items()}}
            print(ch, len(book[ch]), "読めず", unread, "当たり", len(h), res[ch]["err"] if unread else "", flush=True)
            for k, v in h.items():
                for r in v[:6]:
                    print("   ", k, book[ch][k], r["fn"], r["token"], r["gain"], "gas", r["gas"], flush=True)
            if a.out:
                json.dump(res, open(a.out, "w", encoding="utf8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
