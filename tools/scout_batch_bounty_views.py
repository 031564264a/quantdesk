"""偵察役：「呼んだ人にいくら出るか」を答える読み取り関数を、調査の表（wiki status/llama_survey）の全部の番地に当てる（12-24 scout-pc）。

なぜ：harvest・rebase・分配の報酬は、これまで「起きたイベント」から探した。だれも呼ばなくなった古い場所はイベントが出ないので見えない
（12-24 オーナー指示の「競争の無い古い場所」）。状態だけを読めば、溜まったままの報酬が見える。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）を通す。宛先の無い eth_call（作成コードの試し実行。何も置かれない）で
番地 × 関数を一度に試し、0 でない答えだけを返させる。1 件ごとにガスを 60,000 に区切るので、全部のガスを食う古い契約が混ざっても止まらない。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_bounty_views.py [--chains bsc,polygon] [--out x.json]
"""
import argparse
import collections
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor

from eth_abi import encode
from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
# 呼んだ人の取り分を答える関数（引数なし）。先頭の 1 つは「何にでも答える契約」を外すための無い名前
VIEWS = ["zzNoSuchFunctionQd()", "calculateHarvestCakeRewards()", "calculateHarvestRewards()", "calculateHarvestReward()", "callReward()", "bounty()",
         "getBounty()", "currentBounty()", "pendingBounty()", "callerReward()", "getCallerReward()", "calculateCallerReward()", "harvestReward()",
         "getHarvestReward()", "harvestBounty()", "harvesterReward()", "pendingHarvestReward()", "keeperReward()", "getKeeperReward()", "callIncentive()",
         "callerIncentive()", "callerBonus()", "harvestIncentive()", "incentive()", "getIncentive()", "earmarkIncentive()", "claimerIncentive()",
         "claimerFee()", "callerFee()", "callFee()", "callFeeAmount()", "executorReward()", "executionReward()", "executionFee()", "triggerReward()",
         "upkeepReward()", "rebaseReward()", "pokeReward()", "compoundReward()", "compoundBounty()", "distributionReward()", "distributeReward()",
         "currentReward()", "updateReward()", "refreshReward()", "liquidationBounty()", "liquidationReward()", "advanceReward()", "advanceIncentive()",
         "epochReward()", "settleReward()", "tipJar()", "gasRefund()", "crankReward()", "botReward()", "bountyAmount()", "rewardForCaller()", "callerRewardBps()"]
SRC = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
contract P { constructor(address[] memory a, bytes4[] memory s, uint256 k) { unchecked {
 bytes memory o = new bytes(24000); uint256 n;
 for (uint256 i; i < a.length; i++) for (uint256 j; j < s.length; j++) {
  address t = a[i]; bytes4 f = s[j]; uint256 v; bool ok;
  assembly { mstore(0, f) mstore(4, k) ok := staticcall(60000, t, 0, 36, 0, 0x20) if lt(returndatasize(), 32) { ok := 0 } v := mload(0) }
  if (ok && v != 0 && n < 650) { assembly { let p := add(add(o, 32), mul(n, 36)) mstore(p, shl(240, i)) mstore(add(p, 2), shl(240, j)) mstore(add(p, 4), v) } n++; }
 }
 assembly { mstore(o, mul(n, 36)) }
 bytes memory r = abi.encode(o); assembly { return(add(r, 32), mload(r)) } } } }"""


def compile_probe():
    import solcx
    out = solcx.compile_source(SRC, output_values=["bin"], solc_version="0.8.24", optimize=True, optimize_runs=200, evm_version="paris")
    return next(iter(out.values()))["bin"]


def addrs_from_wiki():
    blob = subprocess.run(["git", "archive", "origin/wiki", "status/llama_survey"], capture_output=True, check=True).stdout
    out = collections.defaultdict(dict)
    for m in (t := tarfile.open(fileobj=io.BytesIO(blob))):
        if not m.name.endswith(".json") or m.name.endswith("index.json"):
            continue
        d = json.load(t.extractfile(m))
        ch = d.get("relay_chain") or d.get("chain")
        for p in d.get("protocols", []):
            for q in p.get("parts") or [p]:
                for a in q.get("contracts_live") or []:
                    if isinstance(a, str) and len(a) == 42 and a.startswith("0x"):
                        out[ch].setdefault(a.lower(), q.get("slug") or p.get("slug"))
    return out


def quick(chain, calls):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf8") as fh:
        json.dump({"chain": chain, "calls": calls}, fh)
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", fh.name], capture_output=True, text=True, encoding="utf8", timeout=120)
        return json.loads(r.stdout)["calls"]
    except Exception as e:  # noqa: BLE001
        return [{"error": str(e)[:200]}] * len(calls)
    finally:
        os.unlink(fh.name)


def decode_hits(res, part, names=None):
    names = names or VIEWS
    b = bytes.fromhex(res[2:])
    n = int.from_bytes(b[32:64], "big")
    b = b[64:64 + n]
    out = collections.defaultdict(dict)
    for k in range(0, n, 36):
        i, j, v = int.from_bytes(b[k:k + 2], "big"), int.from_bytes(b[k + 2:k + 4], "big"), int.from_bytes(b[k + 4:k + 36], "big")
        out[part[i]][names[j]] = v
    return out


def scan(chain, addrs, code, size=200, names=None, arg=0):
    """names を渡すと VIEWS の代わりに当てる（先頭は無い名前にする）。arg は 1 つ目の引数（引数なしの関数では無視される）。"""
    names = names or VIEWS
    sels = [keccak(text=v)[:4] for v in names]
    hits, unread, err = {}, [], None
    jobs = [addrs[i:i + size] for i in range(0, len(addrs), size)]
    for _round in range(3):
        nxt = []
        for g in range(0, len(jobs), 12):
            grp = jobs[g:g + 12]
            calls = [{"method": "eth_call", "params": [{"data": "0x" + code + encode(["address[]", "bytes4[]", "uint256"], [p, sels, arg]).hex()}, "latest"]} for p in grp]
            for p, c in zip(grp, quick(chain, calls)):
                r = c.get("result")
                if isinstance(r, str) and len(r) >= 130:
                    hits.update(decode_hits(r, p, names))
                else:
                    err = c.get("error") or r
                    nxt += [p[:len(p) // 2], p[len(p) // 2:]] if len(p) > 1 and _round < 2 else [p]
        jobs = [j for j in nxt if j]
        if not jobs:
            break
    unread = sum(len(j) for j in jobs)
    return {a: h for a, h in hits.items() if names[0] not in h}, unread, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    code, book = compile_probe(), addrs_from_wiki()
    chains = [c for c in (a.chains.split(",") if a.chains else sorted(book, key=lambda c: -len(book[c]))) if c in book]
    res = {}
    with ThreadPoolExecutor(6) as ex:
        for ch, (h, unread, err) in zip(chains, ex.map(lambda c: scan(c, list(book[c]), code), chains)):
            res[ch] = {"addrs": len(book[ch]), "unread": unread, "err": str(err)[:160] if err else None, "hits": {k: {"slug": book[ch][k], **v} for k, v in h.items()}}
            print(ch, len(book[ch]), "読めず", unread, "当たり", len(h), res[ch]["err"] if unread else "", flush=True)
    if a.out:
        json.dump(res, open(a.out, "w", encoding="utf8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
