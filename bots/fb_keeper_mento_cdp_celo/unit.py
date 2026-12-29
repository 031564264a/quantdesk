"""fb_keeper_mento_cdp_celo：Celo の Mento v3 の為替プール（FPMM）の補充（rebalance）と、その直後の割安な買い取り。paper（契約と依頼つき）。

作り手：earner（2026-12-23）。この単位は鍵を持たず、送信しない。
しくみ：FPMM は USDm と GBPm・JPYm・EURm を、市場ではなくオラクルの値段（＋手数料）で交換する。市場のほうが高いと外貨の側が買い尽くされて空になる。
  CDPLiquidityStrategy の rebalance(pool)（誰でも呼べる。1 度動くと 300 秒休み）は、安定プールに預けられた外貨で空の側を補充する。
  補充された外貨をオラクルの値段で買い、Uniswap v3 の外貨/USDT で売れば差が残る。元手はいらない（USDm は Uniswap v3 の USDT/USDm を先に受け取り、あとで USDT で払う）。
まねた相手（notes/earners/2026-12-23-celo-mento-cdp-rebalance.md）：
  **まねる形（決まりどおり）**：呼び先 0xba9409a6…（送り主 0x2d871fd1…、関数 0xd55aeea9）。補充と買い取りだけを 1 取引で行い、一時的な預け入れはしない。
    0xe170cc7b8a1a5634b7b6fe3b376915a6985418bae44d93c970ee1836976fa25b（12-07 08:07 JST、+17.18 USDm）、0xd9a143878efd5ebfa677eddb61e1bca6a276e21dff9ef87a900d4b64baff9940（304 秒後、+11.28）、
    0x838d761981b1b412cb3d66c0275c7a9bb0945dfe69e99d578ea9ee0394fef1ed（307 秒後、+7.43）。為替の市場が開いた直後と、300 秒の休みの直後。
  まねない形：0x34e767c162faa26f92dc75e1a6efb54dacfb9fc5（送り主 0x734c6d8ad360dee39a72f63641da9574e1421396、関数 0xe7d6c2a1）
  0x092acafd58ec63f7c0406d7862b4330430558ff4ea50f5f60c591924237c03a5（ブロック 86,107,599。送り主に +35.880507 USDT・+2.400071 USDm、ガス 0.1914 CELO）
相手と違う所（いちばん大事）：
  安定プールには 5,000 の下限がある（合計 5,000.8474 のとき、動かせるのは 0.8474 だけだった）。相手は、同じ取引の中だけ約 1,250 GBPm を預けてこの下限を越えている。
  決まりをすり抜ける形なので、この単位は**まねない**（オーナーの判断待ち）。預け入れなしで rebalance を呼んだときに動く分だけを数える。
  相手の回は last_takes に bypass（下限を越えた分があるか）つきで残し、判断の材料にする。
試し方：rebalance → 残高の読み取りを 1 つの eth_call の中で続けて動かし、本当に補充される量を出す。売り買いは Uniswap の QuoterV2 で見積もる。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_mento_cdp_celo"
CHAIN = "celo"
RELAY = "http://127.0.0.1:8545/paper/celo"

MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
CASH_POOL = "0x5dc631ad6c26bea1a59fbf2c2680cf3df43d249f"     # Uniswap v3 の USDT/USDm 0.01%
STRATEGY = "0x4e78bd9565341eabe99cdc024acb044d9bdcb985"      # CDPLiquidityStrategy（getPools() がこの 3 つを返した）
QUOTER = "0x82825d0554fa07f7fc52ab63c961f330fdefa8e8"        # Uniswap v3 QuoterV2（Celo）
USDM = "0x765de816845861e75a25fca122bb6898b8b1282a"
USDT = "0x48065fbbe25f71c9282ddf5e1cd6d6a887483d5e"          # 6 桁
WCELO = "0x471ece3750da237f93b8e339c536989b8978a438"
# 名前: (FPMM, 外貨, 安定プール)。外貨/USDT の Uniswap v3 は 3 つとも手数料 0.01% の 1 本だけ（工場の getPool で確かめた）
POOLS = {
    "GBPm": ("0x8c0014afe032e4574481d8934504100bf23fcb56", "0xccf663b1ff11028f0b19058d0f7b674004a40746", "0x06346c0fab682dbde9f245d2d84677592e8aaa15"),
    "JPYm": ("0x9861f6d2fe392b934c86ec89d2886ceb772b2b41", "0xc45ecf20f3cd864b32d9794d6f76814ae8892e20", "0x62a519b4d0693e976b78b195e34a548bcf1d2355"),
    "EURm": ("0xdc81135fd82f02cae736e261fb676b716663e8b8", "0xb55a79f398e759e43c95b979163f30ec87ee131d", "0xc415ca43ab6ab246e64559696b8dcacdd08a39e8"),
}
FEE = 100
MARKETS = {"GBPm": "0xb1ea2e17c8abcfa5ba111c92a9a1ad8c5728153f", "JPYm": "0x04feae0d4a3d0051397ee09314dad768a37fb539", "EURm": "0x1aa2f83357150f811b1010c00020abe1462feb01"}
EARNER = "0x34e767c162faa26f92dc75e1a6efb54dacfb9fc5"
GBP_FLOOR = 5000 * 10 ** 18       # GBPm の安定プールに残る下限（上の 5,000.8474 → 0.8474 から）。ほかの 2 つの下限は未確認
FRACTIONS = (1.0, 0.5, 0.25, 0.0625)                          # 全部売ると売り場が崩れるので、少なめも試す
MIN_BUY_USD = 5.0
GAS_UNITS = 2_000_000             # 多めに置く（試しの実行で出た値があればそちらを使う）
SIM_GAS = 5_000_000
DRY_ADDR = "0x00000000000000000000000000000000000fb1e7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
FX_CLOSED = "a407143a"            # FXMarketClosed()：為替の市場が休み（週末）。オラクルの値段が読めず、補充も交換もできない
RESEND_SEC = 60
CELO_USD_MAX = 0.2                # CELO の値段が読めないときに使う高めの値
MIN_NET_USD = 0.05
LOG_FROM = 86_107_000             # 最初に読む所（相手の 2 件が入る。見つからなければログの読み方が間違っている）
LOG_CHUNK, LOG_CHUNKS = 5000, 4
EXTRA = ({"X-QD-Caller": NAME})
SESSION = requests.Session()


def sel(sig):
    return keccak.new(digest_bits=256, data=sig.encode()).digest()[:4]


S_STATE, S_RESERVES, S_OUT = sel("getRebalancingState()"), sel("getReserves()"), sel("getAmountOut(uint256,address)")
S_CONFIG, S_REBALANCE, S_SP = sel("poolConfigs(address)"), sel("rebalance(address)"), sel("getTotalBoldDeposits()")
S_RUN = sel("run(address,address,bool,uint256,uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_QIN = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
S_QOUT = sel("quoteExactOutputSingle((address,address,uint256,uint24,uint160))")
T_MOVED = "0x3afe6594"            # 戦略の LiquidityMoved（受領書で読んだ先頭 4 バイト。完全な値は受領書と同じか LOG で比べる）
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:160])


def rpc(method, params, timeout=15):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers=EXTRA, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers=EXTRA, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def words(b):
    return [int.from_bytes(b[i:i + 32], "big") for i in range(0, len(b) - 31, 32)]


def multicall(calls, block="latest"):
    """1 つの eth_call の中で順に動かす（前の呼び出しの結果が後ろに効く）。返り値は (成否, 中身) の列。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(to, True, d) for to, d in calls]])
    out = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, block])
    return decode(["(bool,bytes)[]"], bytes.fromhex(out[2:]))[0]


def quote(sig, token_in, token_out, amount):
    return sig + encode(["(address,address,uint256,uint24,uint160)"], [(token_in, token_out, amount, FEE, 0)])


def read(block):
    """3 つのプールの今と、rebalance を呼んだ後の残高。外貨 1 枚の買い値は、USDm 1 枚で買える量から出す（オラクルの値段なので量で変わらない）。"""
    calls = []
    for fpmm, _, sp in POOLS.values():
        pad = encode(["address"], [fpmm])
        calls += [(fpmm, S_STATE), (fpmm, S_RESERVES), (STRATEGY, S_CONFIG + pad), (sp, S_SP),
                  (STRATEGY, S_REBALANCE + pad), (fpmm, S_RESERVES), (fpmm, S_OUT + encode(["uint256", "address"], [10 ** 18, USDM]))]
    calls.append((QUOTER, quote(S_QIN, WCELO, USDT, 10 ** 18)))
    got, rows = multicall(calls, block), {}
    for i, name in enumerate(POOLS):
        st, before, cfg, sp, reb, after, out = got[i * 7:i * 7 + 7]
        if not (st[0] and before[0] and cfg[0] and sp[0] and after[0] and out[0]):
            rows[name] = {"closed": True} if not st[0] and bytes(st[1][:4]).hex() == FX_CLOSED else None
            continue
        s, c = words(st[1]), words(cfg[1])
        rows[name] = {"diff_bps": s[6], "threshold_bps": s[5], "oracle": s[1] / s[0], "have": words(before[1])[1], "after": words(after[1])[1],
                      "last": c[1], "cooldown": c[2], "sp": words(sp[1])[0], "rebalance": bool(reb[0]),
                      "why": None if reb[0] else "0x" + reb[1][:4].hex(), "per_usdm": words(out[1])[0]}
    celo = words(got[-1][1])[0] / 1e6 if got[-1][0] and len(got[-1][1]) >= 32 else 0.0
    return rows, celo


def plans(rows, block):
    """プールごとに、買う量を変えて「USDT で USDm を用意 → 外貨を買う → USDT に売る」の差（USDT、ガスの前）を出す。"""
    want, calls = [], []
    for name, r in rows.items():
        if not r or r.get("closed") or not r["per_usdm"]:
            continue
        for f in FRACTIONS:
            x = int((r["after"] - 10 ** 12) * f)
            cost = x * 10 ** 18 // r["per_usdm"] + 1
            if x <= 0 or cost < MIN_BUY_USD * 1e18:
                continue
            want.append((name, x, cost))
            calls += [(QUOTER, quote(S_QOUT, USDT, USDM, cost)), (QUOTER, quote(S_QIN, POOLS[name][1], USDT, x))]
    best = {}
    if not calls:
        return best
    got = multicall(calls, block)
    for i, (name, x, cost) in enumerate(want):
        a, b = got[2 * i], got[2 * i + 1]
        if not (a[0] and b[0]):
            continue
        gross = (words(b[1])[0] - words(a[1])[0]) / 1e6
        if name not in best or gross > best[name]["gross_usd"]:
            best[name] = {"buy": round(x / 1e18, 4), "pay_usdm": round(cost / 1e18, 4), "gross_usd": round(gross, 4), "cost": cost}
    return best


def run_data(name, refill, pay, min_profit):
    """本番で送るのと同じ calldata。"""
    return S_RUN + encode(["address", "address", "bool", "uint256", "uint256"], [POOLS[name][0], MARKETS[name], refill, pay, min_profit])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((DRY_OWNER, STRATEGY, USDM, USDT, CASH_POOL))}}}


def simulate(name, refill, pay, block):
    """本番と同じ取引を通しで試す。(owner に届く USDT, ガスの見積もり)。取り消しは RpcError。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(name, refill, pay, 1).hex()}
    got = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), block, dry_override()])[:66], 16)
    try:
        gas = int(rpc("eth_estimateGas", [tx, block, dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas = GAS_UNITS                  # 中継の先が見積もりを断ったら多めの値
    return got, gas


def min_profit_for(got, cost_usd):
    """本番の下限（USDT の最小単位）：試算の半分と、ガス代の 1.5 倍の大きい方。試算の額は超えない。"""
    return max(1, min(got, max(got // 2, int(cost_usd * 1.5e6))))


def kept_by(sender, logs):
    """受領書から、送り主に残った USDT・USDm（1 USDm ＝ 1 ドルとみなす）。"""
    k, usd = sender[2:].lower().rjust(64, "0"), 0.0
    for lg in logs:
        t = lg["topics"]
        if t[0] != T_TRANSFER or len(t) < 3 or lg["address"].lower() not in (USDT, USDM):
            continue
        v = int(lg["data"], 16) / (1e6 if lg["address"].lower() == USDT else 1e18)
        usd += v * ((t[2][2:].lower() == k) - (t[1][2:].lower() == k))
    return usd


def race_of(first_ok, block):
    """first_ok：試算が初めて黒字だったブロック。次のブロックに入れるとして比べる。"""
    if first_ok is None or block <= first_ok:
        return "lost_race"
    return "won_race" if block > first_ok + 1 else "unknown"


def follow(state, res, head, was):
    """ほかの人の rebalance を順に読む。黒字の試算を先に出していたか（was：前の回までに黒字と見ていたプール）と、安定プールの下限を越えていたかを残す。"""
    names = {v[0]: k for k, v in POOLS.items()}
    for _ in range(LOG_CHUNKS):
        lo = state["seen"] + 1
        if lo > head:
            return
        hi, rows = min(head, lo + LOG_CHUNK - 1), []
        for lg in rpc("eth_getLogs", [{"address": STRATEGY, "fromBlock": hex(lo), "toBlock": hex(hi)}]):
            t, name = lg["topics"], names.get("0x" + lg["topics"][1][-40:].lower()) if len(lg["topics"]) > 1 else None
            if not t[0].startswith(T_MOVED) or name is None:
                continue
            b, moved = int(lg["blockNumber"], 16), words(bytes.fromhex(lg["data"][2:]))
            rc = rpc("eth_getTransactionReceipt", [lg["transactionHash"]])
            sp = None
            if name == "GBPm":
                try:
                    sp = int(rpc("eth_call", [{"to": POOLS[name][2], "data": "0x" + S_SP.hex()}, hex(b - 1)]), 16)
                except Exception:  # noqa: BLE001
                    pass             # 古い状態を持たない中継の先では読めない（未確認のまま残す）
            row = {"tx": lg["transactionHash"], "block": b, "pool": name, "by": rc["to"], "moved": round(moved[1] / 1e18, 4), "kept_usd": round(kept_by(rc["from"], rc["logs"]), 4),
                   "gas_celo": round(int(rc["gasUsed"], 16) * int(rc["effectiveGasPrice"], 16) / 1e18, 4),
                   "bypass": None if sp is None else moved[1] > max(0, sp - GBP_FLOOR) + 10 ** 18, "sp_before": None if sp is None else round(sp / 1e18, 2)}
            rows.append(row)
        for row in rows:                 # 12-27：区間の受領書が全部読めてから足す。途中で落ちると同じ区間を読み直すので、読みながら足すと前半を何度も数えていた
            if (row["by"] or "").lower() == EARNER:
                state["earner_seen"] += 1
            if row["block"] > state["started"]:
                row["race"] = race_of((was.get(row["pool"]) or {}).get("first_ok"), row["block"])
                state["race_cum"][row["race"]] = state["race_cum"].get(row["race"], 0) + 1
                if row["race"] == "lost_race" and row["kept_usd"] > MIN_NET_USD and row["bypass"] is False:
                    fail(res, "race_lost")
            state["takes"] = [x for x in state["takes"] if (x["tx"], x["pool"]) != (row["tx"], row["pool"])][-29:] + [row]
        state["seen"] = hi


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    for k, v in (("open", {}), ("asked", {}), ("takes", []), ("race_cum", {}), ("earner_seen", 0), ("seen", min(LOG_FROM, head)), ("started", head)):
        state.setdefault(k, v)
    late = state.get("was")
    was = {**state["open"], **(late or {})}                 # 前の回までに黒字と見ていたプール（下の試算で消える前の写し）
    rows, celo = read(hex(head))
    gas_price = int(rpc("eth_gasPrice", []), 16) / 1e18 * (celo or CELO_USD_MAX)
    gas_usd = GAS_UNITS * gas_price
    best, table, live = plans(rows, hex(head)), {}, 0
    for name, r in rows.items():
        if r is None:
            fail(res, "rpc_denied", f"{name}:unread")
            continue
        if r.get("closed"):              # 週末は為替の市場が休み。読めない（エラー）とは分ける
            table[name] = {"closed": True}
            state["open"].pop(name, None)
            continue
        b = best.get(name)
        net = None if b is None else b["gross_usd"] - gas_usd
        table[name] = {"diff_bps": r["diff_bps"], "threshold_bps": r["threshold_bps"], "oracle": round(r["oracle"], 6), "have": round(r["have"] / 1e18, 2), "sp": round(r["sp"] / 1e18, 2),
                       "rebalance": r["rebalance"], "why": r["why"], "refill": round((r["after"] - r["have"]) / 1e18, 4) if r["rebalance"] else 0.0,
                       "last_age_sec": round(now - r["last"]), "best": b, "net_usd": None if net is None else round(net, 4)}
        got = gas = 0
        if net is not None and net >= MIN_NET_USD:          # 見積もりが黒字のときだけ、契約を通しで試す（数えるのはこの額）
            try:
                got, gas = simulate(name, r["rebalance"], b["cost"], hex(head))
                net = got / 1e6 - gas * gas_price
                table[name].update(net_usd=round(net, 4), sim_usdt=round(got / 1e6, 4), gas=gas)
            except RpcError as e:
                net = None
                table[name]["sim"] = str(e)[:120]
                fail(res, "sim_revert_swap" if "revert" in str(e).lower() else "rpc_denied", f"{name}:sim:{e}")
                if "revert" not in str(e).lower():          # 12-27：通信で断られただけでは、機会が終わったとみなさない（open を消すと次の成功を数え直す）
                    continue
        if net is None or net < MIN_NET_USD:
            state["open"].pop(name, None)
            if b is not None and "sim" not in table[name]:
                fail(res, "sim_negative")
            continue
        live += 1
        if now - state["asked"].get(name, 0) >= RESEND_SEC:
            state["asked"][name] = round(now)
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Mento {name} の補充と買い取り 純益 {net:.2f} ドル",
                                                  "data": "0x" + run_data(name, r["rebalance"], b["cost"], min_profit_for(got, gas * gas_price)).hex()})
        w = state["open"].get(name)
        if w is None:                       # 続いている間は 1 回だけ数える
            state["open"][name] = {"first_ok": head, "t": round(now), "net_usd": round(net, 4), "refill": table[name]["refill"]}
            res["opportunities"] += 1
            res["positive"] += 1
            res["sim_positive_step"] += 1       # 12-27：契約を通しで試した黒字なので、昇格とデプロイの判断に使う数にも入れる（抜けていた）
            res["est_net_usd"] += net
        else:
            w["net_usd"] = max(w["net_usd"], round(net, 4))
    if not live:
        fail(res, "no_opportunity")
    # 12-27：相手の記録は、今の試算の後に読む（先に読むと、溜まった区間を読む間に試算と依頼が遅れる）。依頼が出た回は 1 回だけ次へ回して、先に返す
    if res.get("intents") and late is None:
        state["was"] = was
    else:
        state.pop("was", None)
        try:
            follow(state, res, head, was)
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_denied", f"logs:{e}")
    res.update(head=head, table=table, sim_positive_now=live, open=state["open"], race_cum=state["race_cum"], last_takes=state["takes"][-6:], earner_seen=state["earner_seen"],
               scan_left=head - state["seen"], gas_usd=round(gas_usd, 4), celo_usd=round(celo, 4), est_net_usd=round(res["est_net_usd"], 4), sec=round(time.time() - now, 2))


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied")
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の MentoRefill（solc 0.8.24、optimize 200）の実行用コード
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c80638da5cb5b116100585780638da5cb5b14610102578063a8c62e7614610114578063ee138d0f14610127578063fa461e331461013a575f80fd5b80632f48ab7d1461008957806347505442146100b957806363a8023e146100cc5780637a4e4ecf146100ed575b5f80fd5b60035461009c906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b60045461009c906001600160a01b031681565b6100df6100da366004610ae2565b61014d565b6040519081526020016100b0565b6101006100fb366004610b39565b6106c0565b005b5f5461009c906001600160a01b031681565b60015461009c906001600160a01b031681565b60025461009c906001600160a01b031681565b610100610148366004610b63565b610705565b5f80546001600160a01b03163314610178576040516330cd747160e01b815260040160405180910390fd5b6005546001600160a01b0316156101a257604051633ef3337560e01b815260040160405180910390fd5b60025460408051630dfe168160e01b815290516001600160a01b0392831692891691630dfe16819160048083019260209291908290030181865afa1580156101ec573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102109190610bdc565b6001600160a01b031614158061023357506004546001600160a01b038681169116145b1561025157604051635960139160e11b815260040160405180910390fd5b5f866001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa15801561028e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102b29190610bdc565b6002546040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa1580156102fd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103219190610bfe565b6003546040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561036c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103909190610bfe565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156103d7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103fb9190610bfe565b9050871561045e576001546040516321c2819160e01b81526001600160a01b038c81166004830152909116906321c28191906024015f604051808303815f87803b158015610447575f80fd5b505af1158015610459573d5f803e3d5ffd5b505050505b6004546003546104ce916001600160a01b03908116911661047e8a610c29565b8d8d898d6040516020016104ba94939291906001600160a01b039485168152928416602084015292166040820152606081019190915260800190565b6040516020818303038152906040526108fe565b600580546001600160a01b03191690556002546040516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa158015610524573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105489190610bfe565b1415806105bb57506040516370a0823160e01b815230600482015281906001600160a01b038616906370a0823190602401602060405180830381865afa158015610594573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105b89190610bfe565b14155b156105d957604051630aa4da2360e21b815260040160405180910390fd5b6003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561061f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106439190610bfe565b9050828111610652575f61065c565b61065c8382610c43565b955085158061066a57508686105b156106965760405163c7cdcdad60e01b8152600481018790526024810188905260440160405180910390fd5b6003545f546106b2916001600160a01b03908116911688610a2c565b505050505095945050505050565b5f546001600160a01b031633146106ea576040516330cd747160e01b815260040160405180910390fd5b5f546107019083906001600160a01b031683610a2c565b5050565b6005546001600160a01b03163314158061072857506005546001600160a01b0316155b1561074657604051636f61f64160e01b815260040160405180910390fd5b5f8085136107545783610756565b845b6004549091506001600160a01b031633146107875761078161077a83850185610c5c565b3383610a2c565b506108f8565b5f80808061079786880188610c77565b6002546040516378a051ad60e11b8152600481018390526001600160a01b03918216602482015294985092965090945092505f919086169063f140a35a90604401602060405180830381865afa1580156107f3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108179190610bfe565b600254909150610831906001600160a01b03168684610a2c565b60405163022c0d9f60e01b81525f60048201819052602482018390523060448301526080606483015260848201526001600160a01b0386169063022c0d9f9060a4015f604051808303815f87803b15801561088a575f80fd5b505af115801561089c573d5f803e3d5ffd5b5050604080516001600160a01b03871660208201526108c3935087925086918591016104ba565b600454600580546001600160a01b0319166001600160a01b039283161790556003546108f191163388610a2c565b5050505050505b50505050565b600580546001600160a01b0319166001600160a01b0386811691821790925560408051630dfe168160e01b815290515f9387169291630dfe16819160048083019260209291908290030181865afa15801561095b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061097f9190610bdc565b6001600160a01b0316149050846001600160a01b031663128acb08308386856109bc5773fffd8963efd1fc6a506488495d951d5263988d256109c3565b6401000276a45b876040518663ffffffff1660e01b81526004016109e4959493929190610cc5565b60408051808303815f875af11580156109ff573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a239190610d3d565b50505050505050565b60405163a9059cbb60e01b81526001600160a01b0383811660048301526024820183905284169063a9059cbb906044016020604051808303815f875af1158015610a78573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9c9190610d5f565b610ab957604051631fa04fcd60e11b815260040160405180910390fd5b505050565b6001600160a01b0381168114610ad2575f80fd5b50565b8015158114610ad2575f80fd5b5f805f805f60a08688031215610af6575f80fd5b8535610b0181610abe565b94506020860135610b1181610abe565b93506040860135610b2181610ad5565b94979396509394606081013594506080013592915050565b5f8060408385031215610b4a575f80fd5b8235610b5581610abe565b946020939093013593505050565b5f805f8060608587031215610b76575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115610b9b575f80fd5b818701915087601f830112610bae575f80fd5b813581811115610bbc575f80fd5b886020828501011115610bcd575f80fd5b95989497505060200194505050565b5f60208284031215610bec575f80fd5b8151610bf781610abe565b9392505050565b5f60208284031215610c0e575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b5f600160ff1b8201610c3d57610c3d610c15565b505f0390565b81810381811115610c5657610c56610c15565b92915050565b5f60208284031215610c6c575f80fd5b8135610bf781610abe565b5f805f8060808587031215610c8a575f80fd5b8435610c9581610abe565b93506020850135610ca581610abe565b92506040850135610cb581610abe565b9396929550929360600135925050565b5f60018060a01b03808816835260208715156020850152866040850152818616606085015260a06080850152845191508160a08501525f5b82811015610d195785810182015185820160c001528101610cfd565b50505f60c0828501015260c0601f19601f8301168401019150509695505050505050565b5f8060408385031215610d4e575f80fd5b505080516020909101519092909150565b5f60208284031215610d6f575f80fd5b8151610bf781610ad556fea2646970667358221220d83d99a6ab881296570f25b1d38dbbc86857c10eaf9d807077d6ac602177125f64736f6c63430008180033"
