"""fb_liq_qidao_op：QiDao（MAI の借金）の清算を、元手なしの 1 取引で取る単位（Optimism）。paper。

作り手：builder（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
根拠：notes/earners/2026-12-23-optimism-qidao-liquidation.md。
まねた相手：0x0808f11ef556e619624d958c9edfe1452655ced0（契約 0x04c9024b33b9e327bd0b7b3c4b1a31afc1b0a0c8）。12-05 の 22 分で 10 件、+0.304 ETH。
  0xddacfc026995ab09ef0cf7fc73f64cd065f4e9572dfa9a0692af7f3726f31776（ブロック 160413425、担保 WETH、+0.0206 ETH。この契約の再現は 1 つ前のブロックで +0.02087 WETH）
  0xe3b088cf39040173520addcf833b40d044d9ac063b480aa1ea0666dd31d06066（160412851、yvETH、+0.0103。再現 +0.01073）
  0x787ba6d51737d818240bd0dbb95593079c8bc16284733b91a12457b34b3dbcc7（160413449、Beefy の Curve の持ち分、+0.248。再現 +0.24829、15 ブロック前でも +0.24814）
しくみ：担保率が下限を割れた金庫は、だれでも借金の半分の MAI を払って、その 110% ぶんの担保を受け取れる。MAI は帳簿で 1 ドル、Optimism の売り場では約 1 セント。
  金庫の checkCost(id) は、健全なら 0、清算できるなら要る MAI を返す（12-23 に eth_call で確かめた）。関数は金庫の版で違う（liquidateVault の引数が 1 つか 2 つ）。
やること：借金のある番号だけを毎回 checkCost で見る → 割れていたら MAI の安い売り場を選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスを引いてプラスなら依頼を出す。
  取られた清算は、1 つ前のブロックの状態で再現し（replay）、先に見えていたか（race）を記録する。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_qidao_op"
CHAIN = "optimism"
RELAY = "http://127.0.0.1:8545/paper/optimism"

MORPHO = "0xce95afbb8ea029495c66020883f87aae8864af92"
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x0b2c639c533813f4aa9d7837caf62653d097ff85"
MAI = "0xdfa46478f9e5ea86d57387849598dbfb2e964b02"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
L1_ORACLE = "0x420000000000000000000000000000000000000f"     # OP Stack の L1 手数料
MID_POOL = "0x1fb3cf6e48f1e7b10213e7b6d87d4c073c7fdb7b"      # Uniswap v3 の USDC/WETH 0.05%（token0 = USDC）
VELO_FACTORY = "0xf1046053aa5682b4f9a81b5481394da16be5ff5a"  # Velodrome v2。手数料は getFee(pool, stable)
MAI_POOLS = (("0x57aa579d518fea862c7efdd3e63737892630e4a3", USDC), ("0x6efb9e4951adeb112abcf9900bc8a43a170a1ddd", WETH))  # (プール, 相手の通貨)。どちらも MAI が token1
CASH = {WETH: 18}                                            # 利益の通貨
# 金庫：[番地, liquidateVault の引数が 2 つか, 担保を WETH に戻す段 (kind, 相手, 出てくる通貨)]。kind 0 = v3 型のプール、1 = leave、2 = withdraw、3 = Curve から ETH
VAULTS = (
    ("0x062016cd29fabb26c52bab646878987fc9b0bc55", False, ()),                                              # WETH
    ("0x7198ff382b5798dab7dc72a23c1fec9dc091893b", True, (                                                  # yvETH
        (1, "0x22f39d6535df5767f8f57fee3b2f941410773ec4", "0x5b977577eb8a480f63e11fc615d6753adb8652ae"),
        (2, "0x5b977577eb8a480f63e11fc615d6753adb8652ae", WETH))),
    ("0xa478e708a27853848c6bc979668fe6225fee46fa", True, (                                                  # Beefy の Curve ETH/wstETH の持ち分
        (1, "0x480798fac621add14113ecc82638305c260ceaf1", "0x0892a178c363b4739e5ac89e9155b9c30214c0c0"),
        (2, "0x0892a178c363b4739e5ac89e9155b9c30214c0c0", "0xefde221f306152971d8e9f181bfe998447975810"),
        (3, "0xb90b9b1f91a01ea22a182cd84c1e22222e39b415", WETH))),
    ("0xf9ce2522027bd40d3b1aee4abe969831fe3beaf5", True, (                                                  # Beefy の Aave の WETH の持ち分
        (2, "0x7ee71053102d54fc843baebaf07277c2b6db64f1", WETH),)),
    ("0xb9c8f0d3254007ee4b98970b94544e473cd610ec", False, (                                                  # WBTC（v3 の WBTC/WETH 0.05%）
        (0, "0x85c31ffa3706d1cce9d525a00f1c7d4a2911754c", WETH),)),
)
EVIDENCE = ("0xddacfc026995ab09ef0cf7fc73f64cd065f4e9572dfa9a0692af7f3726f31776", 160413425)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c7"      # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_DEBT = 10 ** 17                                          # 借金が 0.1 MAI より小さい番号は見ない
MIN_COST = 10 ** 17                                          # 払う MAI がこれより小さい（担保が約 0.1 ドル）ものは試算しない
GAS_FALLBACK, L1_FALLBACK, SIM_GAS = 1_100_000, 2 * 10 ** 13, 12_000_000
LIST_EVERY_SEC = 6 * 3600                                    # 借金のある番号の読み直し
NEAR_EVERY_SEC = 300                                         # 担保率の読み直し（近い順の表示と、見る頻度を決めるため）
NEAR = 1.05                                                  # 担保率 ÷ 下限 がこれより小さい金庫があれば、1 回の中で新しいブロックを見続ける
WATCH_SEC = 18
# 1 回の multicall に入れる番号の数。12-23 11:00 paper-judge：1,000 → 200。1,000 個は要求が約 51 万文字になり、提供元が payload_too_large で断って 49 回中 49 回失敗した
CHUNK = 200
LIST_SEC = 15                                                # 番号の一覧を読むのに 1 回で使う秒数。残りは次の回に続きから読む
RESEND_BLOCKS = 15                                           # 約 30 秒（1 ブロック 2 秒）
MAX_TRY = 6                                                  # 1 ブロックで試算する金庫の数（払う MAI の多い順）
LOG_CHUNK, MIN_CHUNK = 1000, 100
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


JOB = "(address,uint256,bool,address,uint256,address,uint256,(uint8,address,address)[])"
S_TAKE = sel(f"take({JOB},uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_COST, S_PCT, S_DEBT = sel("checkCost(uint256)"), sel("checkCollateralPercentage(uint256)"), sel("vaultDebt(uint256)")
T_LIQ = "0x" + kec(b"LiquidateVault(uint256,address,address,uint256,uint256,uint256)").hex()
ZERO = "0x" + "00" * 20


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


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


REVERTS = {sel("SwapShort(uint256,uint256)"): "sim_revert_swap", sel("NotEnoughProfit(uint256,uint256)"): "sim_negative",
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route", sel("NotLiquidatable()"): "same_state"}


def classify(e):
    """試算の取り消し → 理由コード。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] in REVERTS:
        return REVERTS[d[:4]]
    return "sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def tag(b):
    return b if isinstance(b, str) else hex(b)


def word(i):
    return i.to_bytes(32, "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def multi(calls, block="latest"):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
    return [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def in_parts(calls, block="latest"):
    out = []
    for k in range(0, len(calls), CHUNK):
        out += multi(calls[k:k + CHUNK], block)
    return out


def load(state):
    """借金のある番号 [[金庫の番号, id], …]・担保率の下限・プールの手数料。LIST_SEC で切り、続きは次の回。読み終えたら True。"""
    t0, scan = time.time(), state.get("scan")
    if not scan:
        r = multi([(v[0], sel("vaultCount()")) for v in VAULTS] + [(v[0], sel("_minimumCollateralPercentage()")) for v in VAULTS]
                  + [(VELO_FACTORY, sel("getFee(address,bool)") + pad(p) + word(0)) for p, _ in MAI_POOLS])
        n = len(VAULTS)
        if any(len(x) < 32 for x in r):
            raise RuntimeError("金庫か手数料が読めない")
        scan = state["scan"] = {"counts": [num(x) + 1 for x in r[:n]], "min_pct": [num(x) for x in r[n:2 * n]], "fees": [num(x) for x in r[2 * n:]],
                                "pos": 0, "ids": [], "debt": 0}
    keys = [(k, i) for k, c in enumerate(scan["counts"]) for i in range(c)]
    while scan["pos"] < len(keys):
        if time.time() - t0 > LIST_SEC:
            return False
        part = keys[scan["pos"]:scan["pos"] + CHUNK]
        for (k, i), b in zip(part, multi([(VAULTS[k][0], S_DEBT + word(i)) for k, i in part])):      # 存在しない番号は空（取り消し）か 0
            if len(b) >= 32:
                scan["debt"] += num(b)
                if num(b) >= MIN_DEBT:
                    scan["ids"].append([k, i])
        scan["pos"] += len(part)
    state.update({"ids": scan["ids"], "min_pct": scan["min_pct"], "fees": scan["fees"], "debt_mai": round(scan["debt"] / E18, 1), "ids_all": len(keys),
                  "list_t": time.time()})
    del state["scan"]
    return True


def nearest(state):
    """下限にいちばん近い金庫（担保率 ÷ 下限）。"""
    ids = state["ids"]
    r = in_parts([(VAULTS[k][0], S_PCT + word(i)) for k, i in ids])
    rows = sorted([round(num(b) / state["min_pct"][k], 3), VAULTS[k][0][:10], i] for (k, i), b in zip(ids, r) if len(b) >= 32 and num(b))
    state.update({"near": rows[:5], "near_t": time.time()})


def look(ids, block="latest", unread=None):
    """いま清算できる [(金庫の番号, id, 要る MAI)]。多い順。unread（集合）を渡すと、答えが無かった金庫を入れる。"""
    r = in_parts([(VAULTS[k][0], S_COST + word(i)) for k, i in ids], block)
    if unread is not None:
        unread.update((VAULTS[k][0], i) for (k, i), b in zip(ids, r) if len(b) < 32)
    return sorted([(k, i, num(b)) for (k, i), b in zip(ids, r) if len(b) >= 32 and num(b)], key=lambda x: -x[2])


def market(block="latest"):
    """(ETH のドル, [MAI のプールの (相手の通貨の残り, MAI の残り)])。"""
    r = multi([(MID_POOL, sel("slot0()"))] + [(p, sel("getReserves()")) for p, _ in MAI_POOLS], block)
    if any(len(x) < 64 for x in r):
        raise RuntimeError("プールが読めない")
    return 1e12 / (num(r[0]) / 2 ** 96) ** 2, [(num(x), num(x, 1)) for x in r[1:]]


# ---------- 案 ----------

def pay_for(out, r_in, r_out, fee):
    """MAI を out 買うのに払う量（契約の _buyMai と同じ式）。足りなければ None。"""
    if out >= r_out:
        return None
    return (out * r_in // (r_out - out) + 1) * 10000 // (10000 - fee) + 2


def plans(cost, eth_usd, reserves, fees):
    """MAI の買い方の案 → [(払う WETH の見込み, プール, 手数料, 途中のプール)]。安い順。"""
    out = []
    for (p, t), (a, b), fee in zip(MAI_POOLS, reserves, fees):
        x = pay_for(cost + 1000, a, b, fee)
        if x is not None:
            out.append((x if t == WETH else int(x / 1e6 / eth_usd * 1.001 * E18), p, fee, ZERO if t == WETH else MID_POOL))
    return sorted(out)


def take_data(k, i, plan, min_profit):
    """本番で送るのと同じ calldata。借りる WETH は、払う見込みの 1.3 倍（余りはそのまま返す）。"""
    pay, pool, fee, mid = plan
    v, two, route = VAULTS[k]
    return S_TAKE + encode([JOB, "uint256"], [(v, i, two, pool, fee, mid, pay * 13 // 10 + 10 ** 12, list(route)), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・morpho・weth は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(MORPHO), w(2): w(WETH)}}}


def l1_fee(data, block="latest"):
    """L1 の手数料。12-27：過去の再現では、そのブロックの値で聞く（前はいつも今の値だった）。"""
    try:
        return int(rpc("eth_call", [{"to": L1_ORACLE, "data": "0x" + (sel("getL1Fee(bytes)") + encode(["bytes"], [data])).hex()}, tag(block)]), 16)
    except Exception:  # noqa: BLE001
        return L1_FALLBACK


def simulate(k, i, plan, eth_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    data = take_data(k, i, plan, 0)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    row = {"vault": VAULTS[k][0], "id": i, "profit_raw": profit, "profit_usd": round(profit / E18 * eth_usd, 4)}
    try:
        gas = int(rpc("eth_estimateGas", [tx, tag(block), dry_override()], 30), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price + l1_fee(data, block)
    row.update({"gas": gas, "cost_raw": cost, "gas_usd": round(cost / E18 * eth_usd, 5), "net_usd": round((profit - cost) / E18 * eth_usd, 4)})
    return row


def best_of(state, k, i, cost, eth_usd, reserves, gas_price, block="latest"):
    """MAI の安い売り場から順に試し、純益のいちばん大きいもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    why, best = "no_route", None
    for p in plans(cost, eth_usd, reserves, state["fees"]):
        if best and p[0] - best[1][0] >= best[0]["cost_raw"]:
            break                              # 12-27：MAI の差がもう出た案のガス代より大きければ、ガスが 0 でも勝てない（前は最初に通った案で決め、ガスの差を見ていなかった）
        try:
            row = simulate(k, i, p, eth_usd, gas_price, block)
        except RpcError as e:
            why = classify(e)
            continue
        if best is None or row["net_usd"] > best[0]["net_usd"]:
            best = (row, p)
    return best or (None, why)


def min_profit_for(row):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    return min(max(row["profit_raw"] // 2, row["cost_raw"] * 3 // 2), row["profit_raw"])


# ---------- 相手と見比べる ----------

def study(state, res, head):
    """取られた清算を読む。1 つ前のブロックの状態で再現し、先に見えていたかを残す。"""
    tip = head - 1
    state.setdefault("fwd", max(0, tip - 900))
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": [v[0] for v in VAULTS], "topics": [T_LIQ]}], 30) or []
    except Exception as e:  # noqa: BLE001
        kind = rpc_kind(e)
        fail(res, kind, "logs:" + str(e)[:120])
        if kind == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
    state["fwd"] = to + 1
    index = {v[0]: k for k, v in enumerate(VAULTS)}
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for lg in logs:
        k, blk, d = index.get(lg["address"].lower()), int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
        if k is None:
            continue
        i = num(d)
        row = {"block": blk, "tx": lg["transactionHash"], "vault": VAULTS[k][0][:10], "id": i, "by": "0x" + d[76:96].hex(), "mai": round(num(d, 3) / E18, 4)}
        seen = [e for e in state.get("episodes", []) if e["vault"] == VAULTS[k][0] and e["id"] == i and e["block"] < blk <= e.get("gone_block", blk) + 1]
        race = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
        if num(d, 3) < MIN_COST:
            row["result"] = "dust"             # 塵は競争に数えない
        else:
            cum[race] += 1
            row["race"] = race
            if race == "lost_race":
                fail(res, "race_lost")
            try:
                op = look([[k, i]], blk - 1)
                if not op:
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ清算できなかった
                else:
                    eth_usd, reserves = market(blk - 1)
                    base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                    r, why = best_of(state, k, i, op[0][2], eth_usd, reserves, base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row["net_usd"] = r["net_usd"]
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。"""
    t0 = time.time()
    unread = set()
    opens = look(state["ids"], unread=unread)
    eps = state.setdefault("episodes", [])
    now = {(VAULTS[k][0], i) for k, i, _ in opens} | unread      # 12-27：読めなかった金庫は終わりにしない（次に読めたとき、同じ機会を新しく数えて依頼も出し直していた）
    for e in eps:
        if "gone_block" not in e and (e["vault"], e["id"]) not in now:
            e["gone_block"] = head
    big = [o for o in opens if o[2] >= MIN_COST]
    res.update({"head": head, "open_now": len(opens), "big_now": len(big)})
    positive = 0
    if big:
        eth_usd, reserves = market()
        gas_price = int(rpc("eth_gasPrice", []), 16)
        res["eth_usd"] = round(eth_usd, 2)
    for k, i, cost in big[:MAX_TRY]:
        res["opportunities"] += 1
        row, p = best_of(state, k, i, cost, eth_usd, reserves, gas_price)
        if row is None:
            fail(res, p)
            continue
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        ep = next((e for e in eps if e["vault"] == VAULTS[k][0] and e["id"] == i and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"QiDao の清算 {VAULTS[k][0][:10]} の {i} 番 純益 {row['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(k, i, p, min_profit_for(row)).hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"vault": VAULTS[k][0], "id": i, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_block": head})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not big:
        fail(res, "no_opportunity")
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 5000][-60:]
    res.update({"sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if "ids" not in state or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        done = load(state)
        res["ids_read"] = state["ids_all"] if done else state["scan"]["pos"]
        if "ids" not in state:                 # 初めての一覧がまだ途中。読み直しの途中なら、前の一覧で見続ける
            res.update({"head": head, "listing": 1, "sec": round(time.time() - t0, 2)})
            return
    if t0 - state.get("near_t", 0) > NEAR_EVERY_SEC:
        nearest(state)
    res.update({"debtors": len(state["ids"]), "debt_mai": state["debt_mai"], "near": state["near"], "looks": 0})
    while True:
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents") or not (res["big_now"] or (state["near"] and state["near"][0][0] < NEAR)):
            break                              # 依頼が出たらすぐ渡す。割れそうな金庫が無い静かな時は 1 回だけ見る
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(0.5)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        study(state, res, head)
    res.update({"race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# QiDaoLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610071575f3560e01c8063822f249c1161004c578063822f249c146100f85780638da5cb5b14610125578063d8fbc83314610143578063fa461e3314610162575f80fd5b806331f570721461007c5780633fc8cef31461009d5780637a4e4ecf146100d9575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5061009b6100963660046112e4565b610181565b005b3480156100a8575f80fd5b506002546100bc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100e4575f80fd5b5061009b6100f3366004611353565b610332565b348015610103575f80fd5b5061011761011236600461137d565b610377565b6040519081526020016100d0565b348015610130575f80fd5b505f546100bc906001600160a01b031681565b34801561014e575f80fd5b506001546100bc906001600160a01b031681565b34801561016d575f80fd5b5061009b61017c3660046113b6565b6106ba565b6001546001600160a01b03163314158061019e5750600354600114155b156101bc57604051630d84beff60e31b815260040160405180910390fd5b5f6101c982840184611581565b90505f815f01516001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa15801561020b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061022f919061164c565b90505f61023c8383610733565b90505f5b8360e00151518110156102a6576102758460e0015182815181106102665761026661166e565b602002602001015184846109ff565b91508360e00151818151811061028d5761028d61166e565b6020908102919091010151604001519250600101610240565b506002546001600160a01b038381169116146102d55760405163c4c321d160e01b815260040160405180910390fd5b5f6102df83610c53565b9050868110156103115760405163ba0e3cc360e01b815260048101829052602481018890526044015b60405180910390fd5b6001546103299084906001600160a01b031689610cbb565b50505050505050565b5f546001600160a01b0316331461035c576040516330cd747160e01b815260040160405180910390fd5b5f546103739083906001600160a01b031683610db0565b5050565b5f80546001600160a01b031633146103a2576040516330cd747160e01b815260040160405180910390fd5b600354156103c357604051633ef3337560e01b815260040160405180910390fd5b60016003556002546001600160a01b03165f6103e26020860186611682565b6001600160a01b031663570b2b846040518163ffffffff1660e01b8152600401602060405180830381865afa15801561041d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610441919061164c565b90505f6104516020870187611682565b6001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa15801561048c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b0919061164c565b90505f6104bc84610c53565b90505f6104c884610c53565b90505f6104d484610c53565b6001546040519192506001600160a01b03169063e0232b4290889060c08d013590610503908e90602001611755565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161053093929190611824565b5f604051808303815f87803b158015610547575f80fd5b505af1158015610559573d5f803e3d5ffd5b505050505f61056787610c53565b9050838111610576575f610580565b6105808482611880565b97508888108061058e575087155b156105b65760405163c7cdcdad60e01b815260048101899052602481018a9052604401610308565b826105c087610c53565b11156106055785836105d188610c53565b6105db9190611880565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610308565b866001600160a01b0316856001600160a01b03161415801561062e57508161062c86610c53565b115b1561063e5784826105d187610c53565b5f60038190555461065a9088906001600160a01b031683610db0565b60208a0180359061066b908c611682565b6001600160a01b03167ff25ffbdbb245ede7458d6aacfc7c294f48f80d42bbceb2bb32cee106bcccda468a6040516106a591815260200190565b60405180910390a35050505050505092915050565b6004546001600160a01b0316331415806106dd57506004546001600160a01b0316155b806106eb5750600354600114155b1561070957604051630d84beff60e31b815260040160405180910390fd5b60055461072d906001600160a01b0316335f87136107275785610db0565b86610db0565b50505050565b5f80835f015190505f816001600160a01b031663570b2b846040518163ffffffff1660e01b8152600401602060405180830381865afa158015610778573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061079c919061164c565b90505f6107a882610c53565b90505f836001600160a01b03166311b4a83288602001516040518263ffffffff1660e01b81526004016107dd91815260200190565b602060405180830381865afa1580156107f8573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061081c9190611893565b9050805f0361083e57604051636ef5bcdd60e11b815260040160405180910390fd5b610854878461084f6103e8856118aa565b610ddf565b5f61085e87610c53565b885190915061087a9085906108756103e8866118aa565b610cbb565b8760400151156108ea576020880151604051634a96643560e11b815260048101919091525f60248201526001600160a01b0386169063952cc86a906044015f604051808303815f87803b1580156108cf575f80fd5b505af11580156108e1573d5f803e3d5ffd5b50505050610946565b602088015160405163486785dd60e11b815260048101919091526001600160a01b038616906390cf0bba906024015f604051808303815f87803b15801561092f575f80fd5b505af1158015610941573d5f803e3d5ffd5b505050505b61095484895f01515f610cbb565b846001600160a01b031663cf41d6f86040518163ffffffff1660e01b81526004015f604051808303815f87803b15801561098c575f80fd5b505af115801561099e573d5f803e3d5ffd5b505050505f836109ad86610c53565b6109b79190611880565b90505f811180156109ca57506103e88111155b156109dc576109dc8561dead83610db0565b816109e689610c53565b6109f09190611880565b96505050505050505b92915050565b5f811580610a225750826001600160a01b031684604001516001600160a01b0316145b15610a405760405163c4c321d160e01b815260040160405180910390fd5b5f610a4e8560400151610c53565b855190915060ff165f03610a7557610a7085602001518587604001518661118e565b610bc7565b845160ff16600103610ae25760208501516040516367dfd4c960e01b8152600481018590526001600160a01b03909116906367dfd4c9906024015b5f604051808303815f87803b158015610ac7575f80fd5b505af1158015610ad9573d5f803e3d5ffd5b50505050610bc7565b845160ff16600203610b21576020850151604051632e1a7d4d60e01b8152600481018590526001600160a01b0390911690632e1a7d4d90602401610ab0565b845160ff16600303610bae576020850151604051630d2680e960e11b8152600481018590525f6024820181905260448201526001600160a01b0390911690631a4d01d2906064016020604051808303815f875af1158015610b84573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ba89190611893565b50610bc7565b60405163c4c321d160e01b815260040160405180910390fd5b4715610c325760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610c1a575f80fd5b505af1158015610c2c573d5f803e3d5ffd5b50505050505b80610c408660400151610c53565b610c4a9190611880565b95945050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610c97573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f99190611893565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610d1f91906118bd565b5f604051808303815f865af19150503d805f8114610d58576040519150601f19603f3d011682016040523d82523d5f602084013e610d5d565b606091505b5091509150811580610d8b5750805115801590610d8b575080806020019051810190610d8991906118d8565b155b15610da957604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610ce6565b5f836060015190505f836001600160a01b0316826001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e2e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e52919061164c565b6001600160a01b03161490505f81610ec957826001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610ea0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ec4919061164c565b610f29565b826001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f05573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f29919061164c565b90505f80846001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610f69573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f8d91906118f3565b50915091505f8085610fa0578383610fa3565b82845b915091508088101580610fbc57506127108a6080015110155b15610fda5760405163c4c321d160e01b815260040160405180910390fd5b5f610fe58983611880565b610fef848b61191e565b610ff99190611935565b6110049060016118aa565b90505f8b608001516127106110199190611880565b6110258361271061191e565b61102f9190611935565b61103a9060026118aa565b6002549091506001600160a01b03908116908816036110635761105e878a83610db0565b6110f3565b5f61106d88610c53565b60a08e0151600254919250611094916001600160a01b03168a61108f86611954565b61118e565b818161109f8a610c53565b6110a99190611880565b146110e657806110b889610c53565b6110c29190611880565b60405163ba0e3cc360e01b8152600481019190915260248101839052604401610308565b6110f1888b84610db0565b505b886001600160a01b031663022c0d9f8961110d575f61110f565b8b5b8a61111a578c61111c565b5f5b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b15801561116a575f80fd5b505af115801561117c573d5f803e3d5ffd5b50505050505050505050505050505050565b600480546001600160a01b03199081166001600160a01b0387811691821790935560058054878516931683179055918416119063128acb08308385816111e85773fffd8963efd1fc6a506488495d951d5263988d256111ef565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611256573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061127a919061196e565b5050600480546001600160a01b03199081169091556005805490911690555050505050565b5f8083601f8401126112af575f80fd5b50813567ffffffffffffffff8111156112c6575f80fd5b6020830191508360208285010111156112dd575f80fd5b9250929050565b5f805f604084860312156112f6575f80fd5b83359250602084013567ffffffffffffffff811115611313575f80fd5b61131f8682870161129f565b9497909650939450505050565b6001600160a01b0381168114611340575f80fd5b50565b803561134e8161132c565b919050565b5f8060408385031215611364575f80fd5b823561136f8161132c565b946020939093013593505050565b5f806040838503121561138e575f80fd5b823567ffffffffffffffff8111156113a4575f80fd5b8301610100818603121561136f575f80fd5b5f805f80606085870312156113c9575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156113ed575f80fd5b6113f98782880161129f565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561143c5761143c611405565b60405290565b604051610100810167ffffffffffffffff8111828210171561143c5761143c611405565b604051601f8201601f1916810167ffffffffffffffff8111828210171561148f5761148f611405565b604052919050565b8015158114611340575f80fd5b803561134e81611497565b803560ff8116811461134e575f80fd5b5f82601f8301126114ce575f80fd5b8135602067ffffffffffffffff8211156114ea576114ea611405565b6114f8818360051b01611466565b82815260609283028501820192828201919087851115611516575f80fd5b8387015b858110156115745781818a031215611530575f80fd5b611538611419565b611541826114af565b8152858201356115508161132c565b818701526040828101356115638161132c565b90820152845292840192810161151a565b5090979650505050505050565b5f60208284031215611591575f80fd5b813567ffffffffffffffff808211156115a8575f80fd5b9083019061010082860312156115bc575f80fd5b6115c4611442565b6115cd83611343565b8152602083013560208201526115e5604084016114a4565b60408201526115f660608401611343565b60608201526080830135608082015261161160a08401611343565b60a082015260c083013560c082015260e083013582811115611631575f80fd5b61163d878286016114bf565b60e08301525095945050505050565b5f6020828403121561165c575f80fd5b81516116678161132c565b9392505050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611692575f80fd5b81356116678161132c565b5f808335601e198436030181126116b2575f80fd5b830160208101925035905067ffffffffffffffff8111156116d1575f80fd5b6060810236038213156112dd575f80fd5b8183525f60208085019450825f5b8581101561174a5760ff611703836114af565b168752828201356117138161132c565b6001600160a01b0390811688850152604090838201356117328161132c565b169088015260609687019691909101906001016116f0565b509495945050505050565b602081525f82356117658161132c565b60018060a01b0381166020840152506020830135604083015261178a604084016114a4565b80151560608401525061179f60608401611343565b6001600160a01b038116608084015250608083013560a08301526117c560a08401611343565b6001600160a01b03811660c08401525060c083013560e08301526117ec60e084018461169d565b61010084810152610c4a610120850182846116e2565b5f5b8381101561181c578181015183820152602001611804565b50505f910152565b60018060a01b0384168152826020820152606060408201525f8251806060840152611856816080850160208701611802565b601f01601f191691909101608001949350505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156109f9576109f961186c565b5f602082840312156118a3575f80fd5b5051919050565b808201808211156109f9576109f961186c565b5f82516118ce818460208701611802565b9190910192915050565b5f602082840312156118e8575f80fd5b815161166781611497565b5f805f60608486031215611905575f80fd5b8351925060208401519150604084015190509250925092565b80820281158282048414176109f9576109f961186c565b5f8261194f57634e487b7160e01b5f52601260045260245ffd5b500490565b5f600160ff1b82016119685761196861186c565b505f0390565b5f806040838503121561197f575f80fd5b50508051602090910151909290915056fea2646970667358221220c54ad4de91bbfa347d1f0de9e5467ce081660cd9a8594512f6c400e60c8f7d3d64736f6c63430008180033"
