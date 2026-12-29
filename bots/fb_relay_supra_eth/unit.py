"""fb_relay_supra_eth：Supra の橋（Hypernova）の「届け役」の手数料を数える（Ethereum）。数えるだけで、依頼も positive も出さない。

作り手：earner-fable-api（2026-12-24）。この単位は送らない。契約も live/ も無い。
まねる相手（notes/earners/2026-12-24-ethereum-supra-hypernova-relay.md）：
  0x2606094dafd0ff89135a387ac726fdec482329de・0x34d18abeaa2222617d03a49c63f0b8cd02534f07・0xc6ce8a74f9072b9fe20f255f585ddd54849448d3 が
  契約 0x4ef3de5d92c9d5d49205c3ee16f84a1f538e70f5 の関数 0x486359f2（value 1 wei）で Supra 側のメッセージと証明を届け、決まった額の手数料を msg.sender として受け取る。
  証拠の取引：0x2f1b7fd9447342217b77afb1c168cf994bd459a413aecc04073db9332f6efd47（+0.00045833 WETH・ガス 0.00012853 ETH）、
  0xafb5a9ef838ad67eddc3897f6820dfb04222fc52e26a7cf0f664318ba5969949（届けられる状態から 504 ブロック残っていた）。
なぜ数えるだけか：届ける中身（Supra 側の印と委員の署名）は Ethereum の上に無く、Supra 側（EVM でない・中継に無い）を読む道具が要る。
  mempool の相手の取引を写すのは割り込みなのでしない。純益は未確認（自分では中身を組み立てられない）。
測るもの（道具を作る価値があるかを数字で決めるため）：
  1. 届けの印（topic0 0xb7e47434…）ごとに、送り主が受け取った手数料（受領書の Transfer。WETH・USDC・USDT だけをお金に数える）− ガス代。
  2. 相手の取引の中身を無関係の番地から前のブロックで流し、何ブロック前まで通ったか（＝届けられる状態で残っていた長さの下限）。
  3. その間のいちばん安い base fee で届けた場合の残り（上限。優先手数料 0 の仮定）。
  3b. 手数料が SUPRA（橋の先のトークン）の届けは、今のプールで売った額（QuoterV2 の見積もり）を別に数える（observed_supra_*。お金には数えない）。
  4. 状態の更新（0x96abcaba の印 0x3a1be277…）の回数と最後の更新からの時間（届けの前ぶれ。12-24 07:55 JST：直近 40 時間 0 件）、
     契約の入れ替え（Upgraded）と、最後の届けからの時間（12-24 07:40 JST：26657539 の後 約 5 日 届けの印が無く、26691394 に入れ替えがあった）。
他人の利益は est_net_usd・positive・opportunities に数えない（observed_* にだけ書く）。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
NAME = "fb_relay_supra_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

BRIDGE = "0x4ef3de5d92c9d5d49205c3ee16f84a1f538e70f5"
T_DELIVERED = "0xb7e47434a13b6639ce9073a445abb716b5b129d01039593c99a4b7091dc835d7"
LIGHT = "0x96abcaba0236ecc166c8adf2b5797ad3d32f5367"          # Supra 側の状態を受ける口。ここの更新（送り主 0x9846485d…、報酬なし）の後に届けが通る
T_UPDATED = "0x3a1be277be1c2decc2514d64ff3edd11ce82905c890fb94a8b9a336080fa9623"   # 更新の印（topics[1] が送り主）。26642066 の更新 → 26642261 の届け
T_UPGRADED = "0xbc7cd75a20ee27fd9adebab32041f755214dbc6bffa90cc0225b39da2e5c2d3b"
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ETH_USD = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"         # Chainlink ETH/USD（ドル換算だけ）
CASH = {"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": ("WETH", 18), "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": ("USDC", 6),
        "0xdac17f958d2ee523a2206206994597c13d831ec7": ("USDT", 6)}
SUPRA = "0xdc7404100a092c898e93708ef73f3322a7acc213"           # 橋の先のトークン（symbol SUPRA・18 桁）。手数料がこれで払われる届けがある（25 日 216 件中 91 件）
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"         # Uniswap v3 の QuoterV2。SUPRA/WETH 0.3% のプール 0x424d61a7…（12-24 08:10 JST：5,462 SUPRA → 0.00028986 WETH）
SUPRA_FEE = 3000
PROBE_FROM = "0x000000000000000000000000000000000000dead"   # 無関係の番地（eth_call の from に使うだけ）
SIM_GAS = 1_500_000
DEPTHS = (1, 5, 25, 100, 300, 600, 1200)                    # 何ブロック前の状態で流すか
BLOCK_SEC = 12
FIRST_BACK = 60_000                                         # 最初にさかのぼる長さ（約 8 日）
CHUNK, CHUNK_MIN = 2000, 250                                # 中継は 5,000 ブロックのログを断る（12-24 07:44 JST）
CHUNKS_PER_STEP = 3
STUDY_PER_STEP = 3
KEEP = 60
TRIES = 3

SESSION = requests.Session()


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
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


def is_revert(e):
    return isinstance(e, RpcError) and bool(e.data or "revert" in str(e).lower())


def eth_usd():
    p = int(rpc("eth_call", [{"to": ETH_USD, "data": "0x50d25bcd"}, "latest"]), 16) / 1e8
    return p if 100 < p < 100_000 else 0.0


def supra_quote_weth(amount):
    """SUPRA を今のプールで売った額（WETH の最小単位）。届けた時の値段ではなく、今の値段。"""
    data = "0xc6a5026a" + SUPRA[2:].rjust(64, "0") + WETH[2:].rjust(64, "0") + hex(amount)[2:].rjust(64, "0") + hex(SUPRA_FEE)[2:].rjust(64, "0") + "0" * 64
    return int(rpc("eth_call", [{"to": QUOTER, "data": data, "gas": hex(SIM_GAS)}, "latest"])[2:66], 16)


def fee_of(receipt):
    """送り主が受け取ったトークン → (トークン, 最小単位の額)。いちばん額の大きい 1 種類（届け 1 件に手数料は 1 つ）。"""
    me = receipt["from"].lower()[2:]
    got = {}
    for lg in receipt.get("logs") or []:
        t = lg.get("topics") or []
        if len(t) == 3 and t[0] == T_TRANSFER and t[2][-40:].lower() == me:
            got[lg["address"].lower()] = got.get(lg["address"].lower(), 0) + int(lg["data"][:66], 16)
    if not got:
        return "", 0
    cash = [k for k in got if k in CASH]
    k = cash[0] if cash else max(got, key=got.get)
    return k, got[k]


def window(tx, block, res):
    """相手の取引を無関係の番地から前のブロックで流す。→ (通ったいちばん深い深さ, 断られた深さの理由)。深さ 0 は「1 つ前でも通らない」。"""
    call = {"from": PROBE_FROM, "to": tx["to"], "data": tx["input"], "value": tx.get("value") or "0x0", "gas": hex(SIM_GAS)}
    ok, stop, unread = 0, "", False
    for d in DEPTHS:
        try:
            rpc("eth_call", [call, hex(block - d)])
            ok = d
        except Exception as e:  # noqa: BLE001
            if is_revert(e):
                stop = (e.data[:10] or "revert_no_data") + "@" + str(d)
                break
            fail(res, "rpc_denied", "window@%d:%s" % (d, str(e)[:60]))   # 古い状態を持たないノード。次の深さへ
            unread = True
    if ok == 0 and unread:
        return None, "unread"          # 12-27：読めなかった深さがあって 1 度も通っていない届けは、0 秒と数えない（未確認）
    return ok, stop


def min_base_gwei(block, depth):
    """block の depth ブロック前から block までの、いちばん安い base fee（gwei）。"""
    n = max(1, min(depth, 1024))
    h = rpc("eth_feeHistory", [hex(n), hex(block), []])
    fees = [int(x, 16) for x in (h.get("baseFeePerGas") or [])[:n]]
    return min(fees) / 1e9 if fees else 0.0


def study(lg, px, res):
    """届け 1 件 → 行。"""
    block = int(lg["blockNumber"], 16)
    rc = rpc("eth_getTransactionReceipt", [lg["transactionHash"]])
    tx = rpc("eth_getTransactionByHash", [lg["transactionHash"]])
    if not rc or not tx:
        raise RpcError({"message": "null receipt or tx"})       # 古い取引を持たないノード。次の回にもう一度
    gas, price = int(rc["gasUsed"], 16), int(rc["effectiveGasPrice"], 16)
    token, amt = fee_of(rc)
    sym, dec = CASH.get(token, ("", 18))
    fee_usd = (amt / 10 ** dec) * (px if sym == "WETH" else 1.0) if sym else 0.0
    gas_usd = gas * price / 1e18 * px
    quote_usd = None
    if token == SUPRA and amt:
        try:
            quote_usd = supra_quote_weth(amt) / 1e18 * px
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_denied", "quote:" + str(e)[:60])
    row = {"block": block, "tx": lg["transactionHash"], "by": rc["from"].lower(), "token": sym or token, "fee": round(amt / 10 ** dec, 8), "cash": bool(sym),
           "gas": gas, "gwei": round(price / 1e9, 4), "fee_usd": round(fee_usd, 4), "gas_usd": round(gas_usd, 4), "net_usd": round(fee_usd - gas_usd, 4) if sym else None}
    if quote_usd is not None:
        row.update(sell_quote_usd=round(quote_usd, 4), net_if_sold_usd=round(quote_usd - gas_usd, 4))   # 同じ取引で売る形にした場合（売りのガスは入れていない）
    if tx.get("to", "").lower() == BRIDGE and int(rc.get("status", "0x1"), 16) == 1:
        ok, stop = window(tx, block, res)
        row.update(open_blocks=ok, open_sec=None if ok is None else ok * BLOCK_SEC, stop=stop)
        if (ok or 0) >= 5 and sym:
            try:
                mb = min_base_gwei(block, ok)
                row.update(min_base_gwei=round(mb, 4), net_at_min_base_usd=round(fee_usd - gas * mb / 1e9 * px, 4))
            except Exception as e:  # noqa: BLE001
                fail(res, "rpc_denied", "feeHistory:" + str(e)[:60])
    else:
        row.update(open_blocks=None, stop="via_other_contract")     # 別の契約ごしの届けは、同じ中身を流しても比べられない
    return row


def scan(state, res, head):
    """ログを前へ（新しい方）と後ろへ（最初の 1 回だけ古い方）読み、届けと入れ替えを state に積む。"""
    sc = state.setdefault("scan", {})
    if "fwd" not in sc:
        sc.update(fwd=head, back=head + 1, floor=max(0, head - FIRST_BACK), chunk=CHUNK)   # 12-27：back は head+1（後ろ向きの読みに起動時の head を入れる。前は抜けていた）
    spans = []
    if sc["fwd"] < head:
        spans.append(("fwd", sc["fwd"] + 1, min(head, sc["fwd"] + sc["chunk"])))
    lo = sc["back"]
    while lo > sc["floor"] and len(spans) < CHUNKS_PER_STEP:
        a = max(sc["floor"], lo - sc["chunk"])
        spans.append(("back", a, lo - 1))
        lo = a
    ok_spans = 0
    for side, a, b in spans:
        try:
            logs = rpc("eth_getLogs", [{"address": [BRIDGE, LIGHT], "fromBlock": hex(a), "toBlock": hex(b)}], 12) or []
        except Exception as e:  # noqa: BLE001
            m = str(e).lower()
            if "range" in m or "chunks" in m or "too many" in m or "size" in m or "limit" in m or "timed out" in m:   # 時間切れも幅を狭める（サーバーの 2 回目：2,000 ブロックの読みが 20 秒で切れた）
                fail(res, "rpc_range", "%s %d-%d %s" % (side, a, b, str(e)[:60]))
                sc["chunk"] = max(CHUNK_MIN, sc["chunk"] // 2)      # 幅で断られたら半分にして次の回に同じ所から
            else:
                fail(res, "rpc_denied", "%s %d-%d %s" % (side, a, b, str(e)[:60]))   # 古い所を持たないノードなど。幅は変えず次の回に同じ所から
            break
        ok_spans += 1
        for lg in logs:
            t0, src = lg["topics"][0], lg.get("address", "").lower()
            if t0 == T_UPDATED and src == LIGHT:
                up = state.setdefault("updates", {"n": 0, "last": 0, "by": {}})
                by = "0x" + lg["topics"][1][-40:] if len(lg["topics"]) > 1 else ""
                up["n"] += 1
                up["last"] = max(up["last"], int(lg["blockNumber"], 16))
                up["by"][by] = up["by"].get(by, 0) + 1
            elif src != BRIDGE:
                continue
            elif t0 == T_DELIVERED:
                state.setdefault("pending", []).append({"blockNumber": lg["blockNumber"], "transactionHash": lg["transactionHash"]})
            elif t0 == T_UPGRADED:
                up = {"block": int(lg["blockNumber"], 16), "impl": "0x" + lg["topics"][1][-40:], "tx": lg["transactionHash"]}
                if up not in state.setdefault("upgrades", []):
                    state["upgrades"] = (state["upgrades"] + [up])[-10:]
        if side == "fwd":
            sc["fwd"] = b
        else:
            sc["back"] = a
    if spans and ok_spans == len(spans) and sc["chunk"] < CHUNK:
        sc["chunk"] = min(CHUNK, sc["chunk"] * 2)               # 全部読めた回は幅を戻す
    return sc


def summarize(state, res, head):
    rows = state.get("rows") or []
    cum = state.setdefault("cum", {"n": 0, "cash_n": 0, "net_usd": 0.0, "slow_n": 0, "slow_net_usd": 0.0, "by": {}})
    known = [r for r in rows if r.get("open_blocks") is not None]
    opens = sorted(r["open_sec"] for r in known)
    last = max((r["block"] for r in rows), default=state.get("last_block", 0))
    upd = state.get("updates") or {"n": 0, "last": 0, "by": {}}
    res.update({
        "head": head, "scan": state.get("scan"), "pending": len(state.get("pending") or []),
        "observed_deliveries": cum["n"], "observed_cash_deliveries": cum["cash_n"], "observed_net_usd": round(cum["net_usd"], 4),
        "observed_unread": cum.get("unread", 0),
        "observed_supra_n": cum.get("supra_n", 0), "observed_supra_net_if_sold_usd": round(cum.get("supra_net_if_sold_usd", 0.0), 4), "observed_slow_n": cum["slow_n"], "observed_slow_net_usd": round(cum["slow_net_usd"], 4),      # 5 ブロック以上残っていた届けだけ
        "open_sec_median": opens[len(opens) // 2] if opens else None, "open_sec_min": opens[0] if opens else None,
        "senders": sorted(cum["by"].items(), key=lambda kv: -kv[1])[:6],
        "last_delivery_block": last or None, "idle_hours": round((head - last) * BLOCK_SEC / 3600, 1) if last else None,
        "updates_seen": upd["n"], "last_update_block": upd["last"] or None, "update_idle_hours": round((head - upd["last"]) * BLOCK_SEC / 3600, 1) if upd["last"] else None,
        "updaters": sorted(upd["by"].items(), key=lambda kv: -kv[1])[:3],
        "upgrades": (state.get("upgrades") or [])[-3:], "last_takes": rows[-8:],
        "sim_kind": "replay_of_others_tx（数えるだけ。自分の取引の試算ではない）",
    })


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    scan(state, res, head)
    pend = sorted(state.get("pending") or [], key=lambda x: int(x["blockNumber"], 16))
    seen = set(state.get("seen") or [])
    pend = list({p["transactionHash"]: p for p in pend if p["transactionHash"] not in seen}.values())   # 12-27：1 取引に印が複数あっても 1 回だけ
    px = eth_usd() if pend else 0.0
    if pend and not px:
        fail(res, "price_unreliable")     # 12-27：ETH の値段が読めない回は数えず、次の回に残す
    elif pend:
        cum = state.setdefault("cum", {"n": 0, "cash_n": 0, "net_usd": 0.0, "slow_n": 0, "slow_net_usd": 0.0, "by": {}})
        for lg in pend[:STUDY_PER_STEP]:
            try:
                row = study(lg, px, res)
            except Exception as e:  # noqa: BLE001
                fail(res, "rpc_denied", "study:" + str(e)[:80])
                tries = state.setdefault("tries", {})
                tries[lg["transactionHash"]] = tries.get(lg["transactionHash"], 0) + 1
                if tries[lg["transactionHash"]] >= TRIES:        # 読めない 1 件で残りを止めない
                    pend = [p for p in pend if p["transactionHash"] != lg["transactionHash"]]
                    seen.add(lg["transactionHash"])
                    tries.pop(lg["transactionHash"], None)
                    cum["unread"] = cum.get("unread", 0) + 1
                continue
            pend = [p for p in pend if p["transactionHash"] != lg["transactionHash"]]
            seen.add(lg["transactionHash"])
            state["rows"] = sorted((state.get("rows") or []) + [row], key=lambda r: r["block"])[-KEEP:]
            state["last_block"] = max(state.get("last_block", 0), row["block"])
            cum["n"] += 1
            cum["by"][row["by"]] = cum["by"].get(row["by"], 0) + 1
            if row.get("sell_quote_usd") is not None:
                cum["supra_n"] = cum.get("supra_n", 0) + 1
                cum["supra_net_if_sold_usd"] = cum.get("supra_net_if_sold_usd", 0.0) + row["net_if_sold_usd"]
            if row["cash"]:
                cum["cash_n"] += 1
                cum["net_usd"] += row["net_usd"]
                if (row.get("open_blocks") or 0) >= 5:
                    cum["slow_n"] += 1
                    cum["slow_net_usd"] += row["net_usd"]
    else:
        fail(res, "no_opportunity")
    state["pending"] = pend[:500]
    state["seen"] = sorted(seen)[-2000:]
    summarize(state, res, head)
    res["sec"] = round(time.time() - t0, 2)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied")
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
