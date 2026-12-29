"""fb_svr_morpho_base：Base の Chainlink SVR の競り（値段の更新＋清算の権利の競売）で、うちの試算が落札額を超えられたかを記録する paper の単位。

なぜ（12-24 の測定、notes/2026-12-24-1205-why-no-profit-svr.md）：Base の Morpho の清算の利益の 96%（14 日・約 7.0 万ドル）は、この競りの中で取られている。
  本番の bot（liq_morpho_base）は競りの外にいるので、そこには絶対に届かない。参加には元手（保証金）と新しい契約が要るので、先に「勝てたか」を測る。
まねた相手（落札者。受け口は Atlas 0x583dcFef0D240DC80753F0F0B26513feE27D9B77、関数 0x4317ca01）：
  solver 0x11e89279bc…（0x692faf29ca6bcc3cb9cd97903d3f016218e9510132982936ccf6787c4cb878a9、入札 3.84 ETH）、
  solver 0x1a19a7efc4…（0x8bf3eae5475245cdca1e7fb087cc3a39e71f71f002b1eb06a390a030e50458ea、入札 3.27 ETH）。
やること：落札の印（SolverTxResult）を読み、同じ取引の中の Morpho の清算を、1 つ前のブロックの状態 ＋ 更新後の値段で、うちの契約と道で試算する。
  勝ち（positive）＝ うちの利益 − その取引のガス代（落札者が負担する）が、落札額を超えた回。est_net_usd ＝ 超えた分（相手が競り返さないと仮定した上限）。
  これは「後から見て超えていたか」で、実際に入札したわけではない。相手が同じ相手と競り返せば小さくなる。
鍵なし・送信なし・入札なし。live/ は無い（本番に出ない）。割り込みはしない（公式に開かれた競り）。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
NAME = "fb_svr_morpho_base"
RELAY = "http://127.0.0.1:8545/research/base"
ATLAS = "0x583dcfef0d240dc80753f0f0b26513fee27d9b77"
DAPP = "0xa5e1a36938769cbd5a26f5e19d8fcb379f597c83"        # Chainlink の DappControl（Base）。公式の資料と受領書の両方で確認
T_RESULT = "0x94e79da376f3bc5202c947c2466a329832d3e9af2f4e094a18c160868453273c"   # SolverTxResult(solver, from, control, bidToken, bid, executed, success, result)
T_MORPHO = "0xa4946ede45d0c6f06a0f5ce92c9ad3b4751452d2fe0e25010783bcab57a67e41"
T_AAVE = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
SPAN_MAX = 6000             # 1 回に読む幅（Base は 0.2 秒に 1 ブロック＝20 分）。止まっていた間が長ければ飛ばして数える
STEP_SEC = 60               # 1 回に試算へ使う時間
QUEUE_MAX = 40
TRIES = 3                   # 12-27：受領書・値段が一時的に読めない取引は、次の回にやり直す（この回数まで）
DRY = "0x00000000000000000000000000000000000f1a55"
OWNER = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"
NO_PROFIT = 2 ** 255
BATCH = 10
SESSION = requests.Session()


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b if isinstance(b, bytes) else b.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"          # Morpho Blue（Base。bots/fast_morpho_base と同じ）
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
CBBTC = "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf"   # 12-16 23:50：他人の清算は「担保 → cbBTC → USDC」が多い（u_liq_missed の routes）
MIDS = (WETH, USDC, CBBTC)
UNI_V3_FACTORY = "0x33128a8fC17869897dcE68Ed026d694621f6FDfD"
UNI_V3_FEES = (100, 500, 3000, 10000)
CL_FACTORIES = ("0x5e7BB104d84c7CB9B682AaC2F3d509f5F406809A",   # Slipstream 初期
                "0xaDe65c38CD4849aDBA595a4323a8C7DdfE89716a",   # Slipstream Gauge Caps
                "0xf8f2eB4940CFE7d13603DDDD87f123820Fc061Ef",   # Slipstream Gauges V3
                "0x9CB220581b91b0C83223012FE69688b92aD07a76")   # Aero の新しい CL（2026-10）
CL_TICKS = (1, 10, 50, 100, 200, 2000)
AERO_V2_FACTORY = "0x420DD381b31aEf6683db6B902084cB0FFECe40Da"     # getPool(a,b,bool stable)
AERO_NEW_FACTORIES = ("0x8E6a9FCd1d638CC760Ffba397605Fe3355dE76D2", "0x78589E876edcEbdce72ee3436ab3c9AD3a7cEF2D")  # getPool(a,b)
UNI_V2_FACTORY = "0x8909Dc15e40173Ff4699343b6eB8132c65e18eC6"     # getPair(a,b)
MAX_ROUTES_BATCH = 40
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
S_PARAMS = sel("idToMarketParams(bytes32)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_LIQ = sel("liquidate((address,address,address,address,uint256),address,uint256,uint256,(address,uint8,address)[],uint256)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_AEROPOOL = sel("getPool(address,address,bool)")
S_NEWPOOL = sel("getPool(address,address)")
S_PAIR = sel("getPair(address,address)")
ZERO = "0x" + "0" * 40
S_NEP = sel("NotEnoughProfit(uint256,uint256)")
S_POSITION, S_PRICE = sel("position(bytes32,address)"), sel("price()")


class RpcError(RuntimeError):
    pass


def rpc(method, params, timeout=25):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(json.dumps(j["error"])[:300])
    return j["result"]


def call(to, data, tag="latest", override=None):
    p = [{"to": to, "data": "0x" + data.hex()}, tag] + ([override] if override else [])
    return bytes.fromhex(rpc("eth_call", p)[2:])


def multicall(calls):
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]))
    return decode(["(bool,bytes)[]"], ret)[0]


def liq_data(mp, borrower, seized, shares, route, min_profit):
    """route は [(pool, kind, tokenOut), ...]（担保 → 借入の資産）。"""
    return S_LIQ + encode(["(address,address,address,address,uint256)", "address", "uint256", "uint256",
                           "(address,uint8,address)[]", "uint256"],
                          [mp, borrower, seized, shares, [tuple(h) for h in route], min_profit])


def pool_queries(a, b):
    """a→b の直のプールを探す呼び出し（工場, calldata, 種類）の一覧。"""
    out = []
    ab = encode(["address", "address"], [a, b])
    for f in UNI_V3_FEES:
        out.append((UNI_V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in CL_FACTORIES:
        for t in CL_TICKS:
            out.append((fac, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    for st in (False, True):
        out.append((AERO_V2_FACTORY, S_AEROPOOL + ab + encode(["bool"], [st]), 1))
    for fac in AERO_NEW_FACTORIES:
        out.append((fac, S_NEWPOOL + ab, 2))
    out.append((UNI_V2_FACTORY, S_PAIR + ab, 3))
    return out


def direct_pools(a, b):
    """a→b の直のプール [(pool, kind)]（重複なし）。"""
    qs = pool_queries(a, b)
    res = multicall([(f, d) for f, d, _ in qs])
    seen, out = set(), []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = "0x" + ret[12:32].hex()
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    return out


def find_routes(coll, loan):
    """担保 → 借入の資産のルート候補。直のプール全部、そのあと WETH・USDC 経由の 2 段（最大 MAX_ROUTES）。"""
    if coll.lower() == loan.lower():
        return [[]]
    routes = [[(p, k, loan)] for p, k in direct_pools(coll, loan)]
    for mid in MIDS:
        if mid.lower() in (coll.lower(), loan.lower()):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, loan) if first else []
        for p1, k1 in first[:4]:
            for p2, k2 in second[:3]:
                routes.append([(p1, k1, mid), (p2, k2, loan)])
    return routes[:MAX_ROUTES_BATCH]


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def override_at(oracle, price):
    """うちの契約を仮の番地に置き、オラクルを「更新後の値段を返すだけ」の契約に置き換える。"""
    pad = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY: {"code": RUNTIME, "stateDiff": {slot(0): pad(MULTICALL3), slot(1): pad(MORPHO)}},
            oracle: {"code": "0x7f" + price.to_bytes(32, "big").hex() + "5f5260205ff3"}}


def best_profit(mp, user, shares, coll, routes, tag, ov):
    """道 × 額を試し、いちばん大きい利益（借入の資産の最小単位）。"""
    def ask(trials):
        got = {}
        for i in range(0, len(trials), BATCH):
            part = trials[i:i + BATCH]
            calls = [(DRY, liq_data(mp, user, sz, sh, r, NO_PROFIT)) for r, sz, sh in part]
            try:
                ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]), tag, ov)
            except RpcError as e:
                if "gas" not in str(e).lower() or len(part) == 1:
                    raise
                half = len(part) // 2
                for sub in (part[:half], part[half:]):
                    for k, v in ask(sub).items():
                        got[k] = max(got.get(k, 0), v)
                continue
            for (r, _, _), (_, d) in zip(part, decode(["(bool,bytes)[]"], ret)[0]):
                if d[:4] == S_NEP and word(d[4:]) > 0:
                    k = json.dumps(r)
                    got[k] = max(got.get(k, 0), word(d[4:]))
        return got

    first = ask([x for r in routes for x in ((r, 0, shares // 10), (r, 0, shares // 100), (r, coll // 10, 0)) if x[1] or x[2]])
    top = [json.loads(k) for k in sorted(first, key=lambda k: -first[k])[:4]]
    sizes = [(0, shares), (0, shares // 2), (0, shares // 4), (coll, 0), (coll * 9 // 10, 0), (coll // 2, 0)]
    second = ask([(r, sz, sh) for r in top for sz, sh in sizes if sz or sh]) if top else {}
    return max([0, *first.values(), *second.values()])


def prices(tokens, ts):
    """USD の値段（その時刻の）と桁。{番地: (値段, 桁)}"""
    keys = ",".join("base:" + t.lower() for t in sorted(tokens))
    j = SESSION.get(f"https://coins.llama.fi/prices/historical/{ts}/{keys}", timeout=15).json()["coins"]
    return {k.split(":")[1].lower(): (float(v["price"]), int(v["decimals"])) for k, v in j.items() if v.get("decimals") is not None}


def liquidations(rc):
    """受領書の中の Morpho の清算 [(市場, 借り手)]（重複なし）。"""
    out = []
    for lg in rc["logs"]:
        if lg["address"].lower() == MORPHO and lg["topics"] and lg["topics"][0] == T_MORPHO:
            k = (lg["topics"][1], "0x" + lg["topics"][3][-40:])
            if k not in out:
                out.append(k)
    return out


def winning_bid(rc):
    """落札して成功した入札の合計（ETH の最小単位）。ほかの通貨の入札は数えない（None）。"""
    bid = 0
    for lg in rc["logs"]:
        if lg["address"].lower() != ATLAS or not lg["topics"] or lg["topics"][0] != T_RESULT:
            continue
        d = bytes.fromhex(lg["data"][2:])
        if not word(d, 3):
            continue
        if word(d, 0):
            return None
        bid += word(d, 1)
    return bid


def replay(rc, ts, state):
    """→ {"bid_usd", "gas_usd", "ours_usd", "margin_usd", "n"}。値段が取れなければ None。"""
    liqs, bid = liquidations(rc), winning_bid(rc)
    if not liqs or bid is None:
        return None
    b = int(rc["blockNumber"], 16)
    before, at = hex(b - 1), hex(b)
    jobs = []
    for mid, user in liqs:
        mp = decode(["address", "address", "address", "address", "uint256"], call(MORPHO, S_PARAMS + bytes.fromhex(mid[2:]), at)[:160])
        jobs.append((mid, user, mp))
    px = prices({j[2][0] for j in jobs} | {WETH}, ts)
    if WETH.lower() not in px or any(j[2][0].lower() not in px for j in jobs):
        return None
    ours, best = 0.0, {}
    routes = state.setdefault("routes", {})
    for mid, user, mp in jobs:
        if mid not in routes:
            routes[mid] = json.loads(json.dumps(find_routes(mp[1], mp[0])))
        price = word(call(mp[2], S_PRICE, at))
        pos = call(MORPHO, S_POSITION + bytes.fromhex(mid[2:]) + bytes.fromhex(user[2:].rjust(64, "0")), before)
        if word(pos, 1) and routes[mid]:
            got = best_profit(mp, user, word(pos, 1), word(pos, 2), routes[mid], before, override_at(mp[2], price))
            p, dec = px[mp[0].lower()]
            v = got / 10 ** dec * p
            ours += v
            best[mp[1].lower()] = max(best.get(mp[1].lower(), 0.0), v)
    eth = px[WETH.lower()][0]
    gas = int(rc["gasUsed"], 16) * int(rc["effectiveGasPrice"], 16) / 1e18 * eth
    bid_usd = bid / 1e18 * eth
    # 12-27：同じ担保を売る清算は同じプールを使うのに、それぞれ清算前の流動性で試算している。足し算は上限なので、
    #   勝ちの判定は担保ごとに最大の 1 件だけを足した額（下限）で出す。足し算は ours_upper_usd に残す。
    low = sum(best.values())
    r = {"bid_usd": round(bid_usd, 3), "gas_usd": round(gas, 3), "ours_usd": round(low, 3), "margin_usd": round(low - gas - bid_usd, 3), "n": len(liqs)}
    if ours - low > 1e-9:
        r["ours_upper_usd"] = round(ours, 3)
    return r


def _step(state, res):
    head = int(rpc("eth_blockNumber", []), 16) - 25
    cum = state.setdefault("cum", {"auctions": 0, "morpho": 0, "aave": 0, "other": 0, "replayed": 0, "would_win": 0, "bid_usd": 0.0, "ours_usd": 0.0,
                                   "margin_usd": 0.0, "skipped_blocks": 0, "dropped": 0, "since": int(time.time())})
    start = state.get("next") or head - INTERVAL_SEC * 5
    if head - start >= SPAN_MAX:
        cum["skipped_blocks"] += head - SPAN_MAX + 1 - start
        start = head - SPAN_MAX + 1
    queue = state.setdefault("queue", [])
    if head >= start:
        logs = rpc("eth_getLogs", [{"address": ATLAS, "topics": [T_RESULT, None, None, "0x" + DAPP[2:].rjust(64, "0")], "fromBlock": hex(start), "toBlock": hex(head)}])
        state["next"] = head + 1
        for lg in logs:
            if word(bytes.fromhex(lg["data"][2:]), 3) and lg["transactionHash"] not in queue:
                cum["auctions"] += 1
                queue.append(lg["transactionHash"])
        cum["dropped"] += max(0, len(queue) - QUEUE_MAX)
        del queue[:-QUEUE_MAX]
    tries = state.setdefault("tries", {})     # tx → [失敗した回数, 種類を数えたか]
    again = []
    t0 = time.time()
    while queue and time.time() - t0 < STEP_SEC:
        tx = queue.pop(0)
        n, counted = tries.pop(tx, [0, False])
        try:
            rc = rpc("eth_getTransactionReceipt", [tx])
            topics = {lg["topics"][0] for lg in rc["logs"] if lg["topics"]}
            kind = "morpho" if liquidations(rc) else "aave" if T_AAVE in topics else "other"
            if not counted:
                cum[kind] += 1
                counted = True
            if kind != "morpho":
                continue
            ts = int(rpc("eth_getBlockByNumber", [rc["blockNumber"], False])["timestamp"], 16)
            r = replay(rc, ts, state)
        except Exception as e:  # noqa: BLE001  1 件の失敗で残りを止めない
            res["errors"] += 1
            res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
            if n + 1 < TRIES:
                tries[tx] = [n + 1, counted]
                again.append(tx)
            else:
                cum["gave_up"] = cum.get("gave_up", 0) + 1
            continue
        if r is None:
            if winning_bid(rc) is not None and n + 1 < TRIES:     # 値段が読めなかった（ETH 以外の入札はやり直さない）
                tries[tx] = [n + 1, counted]
                again.append(tx)
            else:
                cum["no_price"] = cum.get("no_price", 0) + 1
            continue
        win = r["margin_usd"] > 0
        res["opportunities"] += 1
        res["positive"] += win
        res["est_net_usd"] = round(res["est_net_usd"] + max(0.0, r["margin_usd"]), 4)
        cum["replayed"] += 1
        cum["would_win"] += win
        for k, v in (("bid_usd", r["bid_usd"]), ("ours_usd", r["ours_usd"]), ("margin_usd", max(0.0, r["margin_usd"]))):
            cum[k] = round(cum[k] + v, 3)
        state["recent"] = (state.get("recent") or [])[-14:] + [{"tx": tx, "t": ts, "win": win, **r}]
    queue.extend(again)
    for k in [k for k in tries if k not in queue]:
        del tries[k]


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    res.update(cum=state.get("cum"), recent=state.get("recent"), queue=len(state.get("queue") or []))
    return res


# live/bots/liq_morpho_base/MorphoLiquidator.json の実行後のコード（テストが同じことを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063b8dde51b146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b610077610072366004610eda565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b6366004610f04565b610147565b60405190815260200161009f565b6100776100d7366004611000565b6104f8565b60015461008b906001600160a01b031681565b6100776100fd366004611048565b6106c8565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b031683610748565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610215576101c86020890189611097565b6001600160a01b031684846101de6001826110cd565b8181106101ed576101ed6110e6565b90506060020160400160208101906102059190611097565b6001600160a01b03161415610247565b6102226020890189611097565b6001600160a01b031661023b60408a0160208b01611097565b6001600160a01b031614155b156102655760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61027860208a018a611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e091906110fa565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103086040850160208601611097565b8b8b60405160200161031c93929190611126565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161034b9594939291906111f7565b60408051808303815f875af1158015610366573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038a919061129a565b505f905061039b60208b018b611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156103df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061040391906110fa565b9050818111610412575f61041c565b61041c82826110cd565b92508383101561044e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104795761047961046860208c018c611097565b5f546001600160a01b031683610748565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104b160208d018d611097565b6104c160408e0160208f01611097565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105155750600254600114155b1561053357604051630d84beff60e31b815260040160405180910390fd5b5f806105418385018561132a565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae91906110fa565b9050825f5b8351811015610610576105e08482815181106105d1576105d16110e6565b6020026020010151868561082d565b92508381815181106105f4576105f46110e6565b60209081029190910101516040015194508491506001016105b3565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610655573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067991906110fa565b9050878110156106a65760405163ba0e3cc360e01b81526004810182905260248101899052604401610445565b6001546106be9083906001600160a01b03168a610d10565b5050505050505050565b6003546001600160a01b0316331415806106eb57506003546001600160a01b0316155b806106f95750600254600114155b1561071757604051630d84beff60e31b815260040160405180910390fd5b5f8085136107255783610727565b845b600454909150610741906001600160a01b03163383610748565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107a39190611425565b5f604051808303815f865af19150503d805f81146107dc576040519150601f19603f3d011682016040523d82523d5f602084013e6107e1565b606091505b509150915081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b155b1561074157604051631fa04fcd60e11b815260040160405180910390fd5b5f8115806108505750826001600160a01b031684604001516001600160a01b0316145b1561086e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108da91906110fa565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a16578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb08308387816109615773fffd8963efd1fc6a506488495d951d5263988d25610968565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f3919061129a565b5050600380546001600160a01b0319908116909155600480549091169055610c90565b856020015160ff16600103610a9f5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a74573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9891906110fa565b9250610bf8565b856020015160ff16600203610ae6578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a59565b856020015160ff16600303610bdf575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b5a9190611475565b50915091505f8084610b7f57826001600160701b0316846001600160701b0316610b94565b836001600160701b0316836001600160701b03165b90925090505f610ba6896103e56114c1565b905080610bb5846103e86114c1565b610bbf91906114d8565b610bc983836114c1565b610bd391906114eb565b97505050505050610bf8565b60405163c4c321d160e01b815260040160405180910390fd5b610c0685875f015186610748565b5f8082610c1457845f610c17565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c77575f80fd5b505af1158015610c89573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cd8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfc91906110fa565b610d0691906110cd565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d6991611425565b5f604051808303815f865af19150503d805f8114610da2576040519150601f19603f3d011682016040523d82523d5f602084013e610da7565b606091505b5091509150811580610dd55750805115801590610dd5575080806020019051810190610dd39190611440565b155b15610df357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e01575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e589190611425565b5f604051808303815f865af19150503d805f8114610e91576040519150601f19603f3d011682016040523d82523d5f602084013e610e96565b606091505b50909250905081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b6001600160a01b0381168114610ed7575f80fd5b50565b5f8060408385031215610eeb575f80fd5b8235610ef681610ec3565b946020939093013593505050565b5f805f805f805f878903610140811215610f1c575f80fd5b60a0811215610f29575f80fd5b5087965060a0880135610f3b81610ec3565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115610f66575f80fd5b818a0191508a601f830112610f79575f80fd5b813581811115610f87575f80fd5b8b6020606083028501011115610f9b575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f8083601f840112610fcb575f80fd5b50813567ffffffffffffffff811115610fe2575f80fd5b602083019150836020828501011115610ff9575f80fd5b9250929050565b5f805f60408486031215611012575f80fd5b83359250602084013567ffffffffffffffff81111561102f575f80fd5b61103b86828701610fbb565b9497909650939450505050565b5f805f806060858703121561105b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561107f575f80fd5b61108b87828801610fbb565b95989497509550505050565b5f602082840312156110a7575f80fd5b81356110b281610ec3565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110e0576110e06110b9565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561110a575f80fd5b5051919050565b803560ff81168114611121575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b8981101561119a57813561116181610ec3565b8516835260ff611172838601611111565b16848401528682013561118481610ec3565b851683880152918501919085019060010161114e565b50909a9950505050505050505050565b5f5b838110156111c45781810151838201526020016111ac565b50505f910152565b5f81518084526111e38160208601602086016111aa565b601f01601f19169290920160200192915050565b5f610120873561120681610ec3565b6001600160a01b03908116845260208901359061122282610ec3565b908116602085015260408901359061123982610ec3565b908116604085015260608901359061125082610ec3565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e08401528061010084015261128e818401856111cc565b98975050505050505050565b5f80604083850312156112ab575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156112f3576112f36112bc565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611322576113226112bc565b604052919050565b5f80604080848603121561133c575f80fd5b833561134781610ec3565b925060208481013567ffffffffffffffff80821115611364575f80fd5b818701915087601f830112611377575f80fd5b813581811115611389576113896112bc565b611397848260051b016112f9565b8181528481019250606091820284018501918a8311156113b5575f80fd5b938501935b828510156114145780858c0312156113d0575f80fd5b6113d86112d0565b85356113e381610ec3565b81526113f0868801611111565b878201528786013561140181610ec3565b81890152845293840193928501926113ba565b508096505050505050509250929050565b5f82516114368184602087016111aa565b9190910192915050565b5f60208284031215611450575f80fd5b815180151581146110b2575f80fd5b80516001600160701b0381168114611121575f80fd5b5f805f60608486031215611487575f80fd5b6114908461145f565b925061149e6020850161145f565b9150604084015163ffffffff811681146114b6575f80fd5b809150509250925092565b80820281158282048414176110e0576110e06110b9565b808201808211156110e0576110e06110b9565b5f8261150557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220c3657adaff18f9d345c7ad44ad23e60772dead1f357f025060b5f6b8f1c4725f64736f6c63430008180033"
