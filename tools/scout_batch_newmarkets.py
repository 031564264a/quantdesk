"""偵察役：貸し借りの市場が「作られた」時の印を、番地を絞らずに全チェーンで探す（12-23 scout-pc）。

なぜ：清算の印から探すと、まだ清算が 1 件も無い市場・できたばかりの市場は見えない。できたばかりの市場は取り手が少ない。
やること：
  --make  チェーンごとに直近 N 日を区切り、市場の作成の印だけを読む依頼を requests/rpc に書く
          （ブロックの速さは tools/rpc_quick.py で 1 チェーン 2 呼び出し。読むだけ）
  --read  答え（wiki の status/rpc_answers）から、番地が notes・bots・requests に一度も出ない契約だけを並べる。
          読めなかった区間の数も出す（読めないものを 0 件と数えない）
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_newmarkets.py --make --days 14 --prefix scout-20261223-2225-newmkt [--only base,arc]
  PYTHONUTF8=1 python tools/scout_batch_newmarkets.py --read --prefix scout-20261223-2225-newmkt
"""
import argparse
import collections
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from Crypto.Hash import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SIGS = {  # 名前 → 印の元
    "compound_v2": "MarketListed(address)",
    "aave": "ReserveInitialized(address,address,address,address,address)",
    "aave_registry2": "AddressesProviderRegistered(address)",
    "aave_registry3": "AddressesProviderRegistered(address,uint256)",
    "euler_evk": "ProxyCreated(address,bool,address,bytes)",
    "silo_v1": "NewSilo(address,address,uint128)",
    "silo_v2": "NewSilo(address,address,address,address,address,address)",
    "liquity": "TroveManagerAddressChanged(address)",
    "morpho": "CreateMarket(bytes32,(address,address,address,address,uint256))",
    "comet": "CometDeployed(address,address)",
    "dolomite": "LogAddMarket(uint256,address)",
    "cauldron": "LogDeploy(address,bytes,address)",
}
# --sigs accrue：放置された Compound v2 型の分家を探す（12-26 scout-pc）。利息の印は、だれかが預け・引き出し・返済・清算をすると必ず出るので、
# 清算が 1 件も無く、調査の表にも番地が無い市場（EasyFi の Polygon など）が見つかる。
ACCRUE = {"accrue4": "AccrueInterest(uint256,uint256,uint256,uint256)", "accrue3": "AccrueInterest(uint256,uint256,uint256)"}
SKIP = {"filecoin", "hedera-mainnet", "data"}


def topic(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return "0x" + h.hexdigest()


TOPICS = {topic(v): k for k, v in SIGS.items()}


def git_json(path):
    p = subprocess.run(["git", "show", "origin/wiki:" + path], capture_output=True)
    return json.loads(p.stdout.decode("utf8")) if p.returncode == 0 else None


def quick(chain, calls):
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                       input=json.dumps({"calls": calls}).encode(), capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    try:
        return json.loads(p.stdout.decode("utf8"))["calls"]
    except Exception:  # noqa: BLE001
        return []


def speed(chain):
    """（先頭のブロック、1 ブロックの秒数）。読めなければ None。"""
    a = quick(chain, [{"method": "eth_getBlockByNumber", "params": ["latest", False]}])
    try:
        n, t = int(a[0]["result"]["number"], 16), int(a[0]["result"]["timestamp"], 16)
        back = min(20000, n - 1)
        b = quick(chain, [{"method": "eth_getBlockByNumber", "params": [hex(n - back), False]}])
        return n, max(0.05, (t - int(b[0]["result"]["timestamp"], 16)) / back)
    except Exception:  # noqa: BLE001
        return None


def ranges(head, sec, days, parts):
    """直近 days 日を parts 個に割った（始まり, 終わり）。重なりも隙間も無い。"""
    total = min(head, int(days * 86400 / sec))
    step = max(1, total // parts)
    hi, out = head - 20, []
    for _ in range(parts):
        lo = max(0, hi - step + 1)
        out.append((lo, hi))
        hi = lo - 1
        if hi <= 0:
            break
    return out


def make(a):
    names = [c["name"] for c in git_json("status/public_rpcs.json")]
    names = [n for n in names if n not in SKIP and (not a.only or n in a.only.split(","))][:a.chains]
    names += [n for n in (a.only or "").split(",") if n and n not in names]   # 公開ノードの一覧に無いチェーン（hyperevm など）は --only で足す
    with ThreadPoolExecutor(6) as ex:
        sp = dict(zip(names, ex.map(speed, names)))
    for n in names:
        if not sp[n]:
            print("読めない", n)
            continue
        rs = ranges(*sp[n], a.days, a.parts)
        rid = f"{a.prefix}-{n}"
        d = {"id": rid, "by": "scout-pc", "why": f"貸し借りの市場の印（{a.sigs}）を直近 {a.days} 日", "chain": n, "txs": [],
             "calls": [{"method": "eth_getLogs", "params": [{"topics": [list(TOPICS)], "fromBlock": hex(lo), "toBlock": hex(hi)}]} for lo, hi in rs]}
        with open(f"requests/rpc/{rid}.json", "w", encoding="utf8") as f:
            json.dump(d, f, ensure_ascii=False)
        print(n, "先頭", sp[n][0], f"{sp[n][1]:.2f} 秒", "1 区間", rs[0][1] - rs[0][0] + 1)


def read(a):
    import scout_batch_unseen as U
    seen = U.seen_prefixes()
    p = subprocess.run(["git", "ls-tree", "-r", "--name-only", "origin/wiki", "status/rpc_answers"], capture_output=True)
    for path in p.stdout.decode("utf8").split():
        if a.prefix not in path:
            continue
        d = git_json(path) or {}
        ok = bad = 0
        rows = collections.defaultdict(list)
        for c in d.get("calls") or []:
            r = c.get("result")
            if not isinstance(r, list):
                bad += 1
                continue
            ok += 1
            for x in r:
                kind = TOPICS.get(x["topics"][0], "?")
                adr = {x["address"].lower()} | {"0x" + t[-40:] for t in x["topics"][1:]}
                body = x["data"][2:]
                adr |= {"0x" + body[i + 24:i + 64] for i in range(0, min(len(body), 384), 64) if body[i:i + 24] == "0" * 24 and int(body[i + 24:i + 64] or "0", 16) > 1 << 100}
                rows[(kind, x["address"].lower())].append((int(x["blockNumber"], 16), x["transactionHash"], sorted(z for z in adr if z[:10] not in seen)))
        print(f"## {d.get('chain')}：読めた区間 {ok}、読めない {bad}")
        for (kind, ad), v in sorted(rows.items(), key=lambda z: -len(z[1])):
            print(f"  {kind} {ad} {len(v)} 件 工場は{'既出' if ad[:10] in seen else '**未見**'} 最後 {max(v)[0]} {max(v)[1]} 未見の番地 {sum(1 for q in v if q[2])}")


if __name__ == "__main__":
    q = argparse.ArgumentParser()
    q.add_argument("--make", action="store_true")
    q.add_argument("--read", action="store_true")
    q.add_argument("--prefix", required=True)
    q.add_argument("--days", type=float, default=14)
    q.add_argument("--parts", type=int, default=30)
    q.add_argument("--chains", type=int, default=60)
    q.add_argument("--only")
    q.add_argument("--sigs", choices=["markets", "accrue"], default="markets")
    b = q.parse_args()
    if b.sigs == "accrue":
        TOPICS = {topic(v): k for k, v in ACCRUE.items()}
    make(b) if b.make else read(b)
