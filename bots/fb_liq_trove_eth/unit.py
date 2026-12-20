"""fb_liq_trove_eth：Ethereum の Liquity v2（WETH の TroveManager 0x7bcb64b2…cf5a）の Trove 清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、定期の bot 作り）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ。依頼も出さない）。
まねた相手（notes/earners/2026-12-17-ethereum-liquity2-trove-liquidators.md、notes/2026-12-17-1720-aikawa-research.md の「次に作る」2 番。
数字は Opus が Etherscan の一覧と docs.liquity.org から読んだもので、受領書は読み直されていない。私もこの作業場からチェーンを読めていない）：
  送信者 0x000000000004fbf65b56ae13b507556c2c06bff5（WETH 6 回・wstETH 1 回、2026-06-03〜06）。TroveManager の batchLiquidateTroves を呼ぶ。
  証拠の取引 0x0ab8b84c27b20e7fe06d76c7f4d571ec5f074c004cf2174dfa37795dcfc00c8b（ブロック 25256010）。
  もう 1 人：0x3b802e5f90e55fe4751cca24697df6228627be19（WETH 6 回、2025-11〜2026-02）。
  証拠の取引 0xd7462e338cbc5ec2c2ca22c24f7a73422cdb3206b59ce6d164f9eb16cddfb8de（ブロック 24391513）。
  手口：清算できる Trove（担保の割合が下限を割ったもの）を batchLiquidateTroves に渡す。借入は Stability Pool が吸収するので、呼ぶ人は元手を出さない。
  呼んだ人は Trove ごとに 0.0375 WETH ＋ 担保の 0.5%（上限 2 WETH）を受け取る（docs.liquity.org の決まり。受領書では未確認）。フラッシュ無し・スワップ無し。
重複なし：redeem_paper_liquity2 は償還（BOLD を担保に替える）で、清算のガス補償は見ていない。Liquity の清算を試算する単位は無い。
  wstETH（0xa2895d6a…）・rETH（0xb2b2abeb…）の TroveManager は別の市場なので、この単位は WETH だけ（1 市場 1 単位）。
やること（1 回 = 60 秒ごと）：
  1. TroveManager.getTroveIdsCount()・getTroveFromTroveIdsArray(i) で Trove の id を全部読む（30 分ごと、または TroveManager にログが出たとき読み直す）。
  2. id を 150 個ずつに分け、batchLiquidateTroves(その 150 個) を Multicall3 から呼ぶ形で eth_call し、前後の WETH の残高の差を同じ eth_call の中で測る。
     清算できる Trove が無ければプロトコルがリバートする（NothingToLiquidate）。＝ 価格・下限・利息はプロトコル自身に計算させ、こちらでは推定しない。
  3. 通った組は半分ずつに割って、清算できる Trove の id を特定する。
  4. 新しく見つかった id だけで batchLiquidateTroves を、仮の送り主から直接 eth_call する（本番で送るのと同じ宛先・同じ関数・同じ引数）。
     通ったら、受け取る WETH（3 と同じ測り方）を ETH のドル価格（Aave v3 のオラクル）でドルにし、ガス代（eth_estimateGas × gasPrice）を引く ＝ 純益。
  5. ガス後プラスなら sim_positive_step に数える（同じ Trove は 1 回だけ）。
  6. 速さ：プラスを見た Trove が後で清算された（getTroveStatus ＝ closedByLiquidation）→ won_race。知っていた Trove がこちらの試算より先に
     清算されていた → lost_race。状態が読めない → unknown。相手の送信者は、TroveManager のログのある取引の from から拾う（earner_seen）。
正直な限界：関数の名前（getTroveIdsCount・getTroveFromTroveIdsArray・getTroveStatus・batchLiquidateTroves(uint256[])）は Liquity v2 の公開コードの記憶から
  書いたもので、このアドレスで動くかは未確認。違っていれば最初の回で market_config_bad か、probe_reverts に NothingToLiquidate 以外が出る。
  清算は急落の日に集中し（13 か月で 19 取引）、同じブロックで競り合いがある。60 秒おきでは lost_race が多い見込みで、それを数字で確かめるための単位。
  Ethereum の本番は limits.yaml の max_gas_gwei が 0（オーナーの判断）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の Trove に対して試算するだけ。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_trove_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
TROVE_MANAGER = "0x7bcb64b2c9206a5b699ed43363f6f98d4776cf5a"     # Liquity v2 の TroveManager（WETH）。notes/earners の値
EARNER = "0x000000000004fbf65b56ae13b507556c2c06bff5"
EARNERS = (EARNER, "0x3b802e5f90e55fe4751cca24697df6228627be19")
EVIDENCE_TX = "0x0ab8b84c27b20e7fe06d76c7f4d571ec5f074c004cf2174dfa37795dcfc00c8b"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
AAVE_POOL = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"         # Aave v3（Ethereum）。ETH のドル価格を読むためだけに使う
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"         # 仮の送り主（eth_call の from に使うだけ）

RULE_ETH_COMP = 375 * 10 ** 14     # 決まりの上での 1 Trove の最低の受け取り（0.0375 WETH）。測った値と見比べるためだけに出す
STATUS_LIQUIDATED = 3              # Status：0 nonExistent・1 active・2 closedByOwner・3 closedByLiquidation・4 zombie
TROVES_TTL = 1800
PRICE_TTL = 120
MAX_TROVES = 6000
PROBE = 150               # 1 回の batchLiquidateTroves に渡す id の数
MAX_SPLITS = 40           # 清算できる id を特定するための追加の eth_call の上限（1 回あたり）
MAX_BATCH = 10            # 本番の 1 取引に入れる Trove の上限
MC_CHUNK = 150
LOG_LAG = 1
LOG_START = 50            # 最初の回に読むログの幅（ブロック）
LOG_CHUNK = 2000
MAX_TX_LOOKUPS = 6
STEP_BUDGET_SEC = 40
SKIP_FAIL_SEC = 600
GAS_FALLBACK = 900_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


S_BATCH = sel("batchLiquidateTroves(uint256[])")       # 相手が呼んだ関数
S_COUNT = sel("getTroveIdsCount()")
S_ID_AT = sel("getTroveFromTroveIdsArray(uint256)")
S_STATUS = sel("getTroveStatus(uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_BALANCE = sel("balanceOf(address)")
S_PROVIDER = sel("ADDRESSES_PROVIDER()")
S_ORACLE = sel("getPriceOracle()")
S_PRICE = sel("getAssetPrice(address)")
E_NOTHING = "0x" + sel("NothingToLiquidate()").hex()   # 清算できる Trove が無いときのリバート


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
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"])[2:])


def try_aggregate(calls):
    part = [(c[0], bytes(c[1])) for c in calls]
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
    return decode(["(bool,bytes)[]"], ret)[0]


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += try_aggregate(calls[i:i + MC_CHUNK])
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def is_revert(e):
    return isinstance(e, RpcError) and bool(e.data or "revert" in str(e).lower())


# ---------- 計算 ----------

def net_usd(weth_wei, gas, gas_price_wei, eth_usd):
    """(受け取りのドル, ガス代のドル, 純益)。受け取りは WETH、ガスは ETH。"""
    got = weth_wei / 1e18 * eth_usd
    cost = gas * gas_price_wei / 1e18 * eth_usd
    return got, cost, got - cost


def chunks(ids, n):
    return [ids[i:i + n] for i in range(0, len(ids), n)]


# ---------- 試算する取引 ----------

def batch_data(ids):
    """本番で送るのと同じ calldata（TroveManager.batchLiquidateTroves(uint256[])）。"""
    return S_BATCH + encode(["uint256[]"], [list(ids)])


def measure(ids):
    """batchLiquidateTroves(ids) を Multicall3 から呼び、Multicall3 が受け取った WETH を同じ eth_call の中で測る。
    → (通ったか, 受け取った WETH, リバートの先頭 4 バイトの名前)"""
    bal = (WETH, S_BALANCE + addr_word(MULTICALL3))
    res = try_aggregate([bal, (TROVE_MANAGER, batch_data(ids)), bal])
    ok, ret = res[1]
    if not ok:
        d = "0x" + bytes(ret)[:4].hex()
        return False, 0, ("NothingToLiquidate" if d == E_NOTHING else (d if len(d) == 10 else "revert_no_data"))
    if not (res[0][0] and res[2][0] and len(res[0][1]) >= 32 and len(res[2][1]) >= 32):
        return False, 0, "weth_balance_unreadable"
    return True, word_int(res[2][1]) - word_int(res[0][1]), ""


def find_liquidatable(ids, budget, reverts):
    """通った組を半分ずつに割って、清算できる id を特定する。→ [(id, 受け取る WETH)]。budget は [残りの eth_call の数]。"""
    if len(ids) == 1:
        ok, got, why = measure(ids)
        if not ok:
            reverts[why] = reverts.get(why, 0) + 1
        return [(ids[0], got)] if ok else []
    out = []
    mid = len(ids) // 2
    for half in (ids[:mid], ids[mid:]):
        if budget[0] <= 0:
            break
        budget[0] -= 1
        ok, _got, why = measure(half)
        if not ok:
            reverts[why] = reverts.get(why, 0) + 1
            continue
        if len(half) == 1:
            out.append((half[0], _got))
        else:
            out += find_liquidatable(half, budget, reverts)
    return out


def simulate(ids):
    """本番と同じ取引（仮の送り主 → TroveManager.batchLiquidateTroves）。リバートなら RpcError。→ calldata"""
    data = batch_data(ids)
    call(TROVE_MANAGER, data, frm=DRY_OWNER)
    return data


def gas_of(data):
    try:
        return int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": TROVE_MANAGER, "data": "0x" + data.hex()}]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


# ---------- 市場 ----------

def load_troves(state, now, force=False):
    """Trove の id を全部読む。読めなければ ValueError("market_config_bad")。→ 読み直したか"""
    if state.get("troves") and not force and now - state.get("troves_t", 0) < TROVES_TTL:
        return False
    try:
        raw = call(TROVE_MANAGER, S_COUNT)
    except Exception as e:  # noqa: BLE001
        if not is_revert(e):
            raise
        raise ValueError("market_config_bad") from None
    n = word_int(raw) if len(raw) >= 32 else 0
    if not (0 < n < 10 ** 6):
        raise ValueError("market_config_bad")
    res = multicall([(TROVE_MANAGER, S_ID_AT + encode(["uint256"], [i])) for i in range(min(n, MAX_TROVES))])
    ids = [str(word_int(r)) for ok, r in res if ok and len(r) >= 32 and word_int(r) > 0]
    if not ids:
        raise ValueError("market_config_bad")
    state["prev_troves"] = state.get("troves", [])
    state["troves"] = ids
    state["trove_count"] = n
    state["troves_t"] = now
    return True


def eth_price(state, now):
    """ETH のドル価格（Aave v3 のオラクル、8 桁）。取れなければ 0。"""
    c = state.get("eth_usd")
    if c and now - c["t"] < PRICE_TTL:
        return c["p"]
    p = 0.0
    try:
        oracle = state.get("oracle")
        if not oracle:
            prov = word_addr(call(AAVE_POOL, S_PROVIDER)[:32])
            oracle = word_addr(call(prov, S_ORACLE)[:32])
            state["oracle"] = oracle
        p = word_int(call(oracle, S_PRICE + addr_word(WETH))) / 1e8
    except Exception as e:  # noqa: BLE001
        if not is_revert(e):
            raise
    p = p if 100 < p < 100000 else 0.0
    if p:
        state["eth_usd"] = {"t": now, "p": p}
    return p


def recent_txs(state, head, res):
    """TroveManager のログが出た取引（新しい側だけ）。→ [tx hash]（ログが読めなければ None）"""
    tip = max(0, head - LOG_LAG)
    frm = state.get("fwd", max(0, tip - LOG_START))
    frm = max(frm, tip - LOG_CHUNK + 1)
    if frm > tip:
        return []
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(tip), "address": TROVE_MANAGER}], 30) or []
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "logs:" + str(e)[:120])
        return None
    state["fwd"] = tip + 1
    seen, out = set(), []
    for lg in logs:
        h = lg.get("transactionHash")
        if h and h not in seen:
            seen.add(h)
            out.append(h)
    return out


def senders_of(txs, trove_ids):
    """取引の from を読む。入力に Trove の id（32 バイト）が入っているものだけ。→ {trove id: (from, tx hash, block)}"""
    out = {}
    for h in txs[:MAX_TX_LOOKUPS]:
        try:
            tx = rpc("eth_getTransactionByHash", [h]) or {}
        except Exception:  # noqa: BLE001
            continue
        inp = (tx.get("input") or "").lower()
        for t in trove_ids:
            if "%064x" % int(t) in inp:
                out[t] = ((tx.get("from") or "").lower(), h, int(tx.get("blockNumber") or "0x0", 16))
    return out


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, gone, txs, res):
    """一覧から消えた Trove の状態を読み、清算されていたら勝ち負けを付ける。
    プラスの試算を先に見ていた → won_race、知っていたが見ていなかった → lost_race、状態が読めない → unknown。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    if gone:
        st = multicall([(TROVE_MANAGER, S_STATUS + encode(["uint256"], [int(t)])) for t in gone])
        liq = []
        for t, (ok, ret) in zip(gone, st):
            if not ok or len(ret) < 32:
                race["unknown"] += 1
                eps.pop(t, None)
            elif word_int(ret) == STATUS_LIQUIDATED:
                liq.append(t)
            else:
                eps.pop(t, None)          # 自分で閉じた・償還された → 機会ではなくなっただけ
        who = senders_of(txs or [], liq) if liq else {}
        for t in liq:
            frm, h, blk = who.get(t, ("", None, 0))
            if frm:
                by[frm] = by.get(frm, 0) + 1
            ep = eps.pop(t, None)
            if ep:
                race["won_race"] += 1
                state.setdefault("won", []).append({"trove": t, "our_block": ep["block"], "their_block": blk, "their_tx": h,
                                                   "liquidator": frm, "our_net_usd": ep["net_usd"]})
                state["won"] = state["won"][-10:]
            else:
                race["lost_race"] += 1
                fail(res, "race_lost")
                state.setdefault("lost", []).append({"trove": t, "their_block": blk, "their_tx": h, "liquidator": frm})
                state["lost"] = state["lost"][-10:]
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    txs = recent_txs(state, head, res)
    try:
        reread = load_troves(state, t0, force=bool(txs))      # TroveManager にログが出た → 一覧が変わったかもしれない
    except ValueError:
        fail(res, "market_config_bad", "TroveManager の Trove の一覧が読めない")
        res["errors"] += 1
        return
    ids = state["troves"]
    eps = state.setdefault("episodes", {})
    gone = []
    if reread and state.get("prev_troves"):
        now_set = set(ids)
        gone = [t for t in state["prev_troves"] if t not in now_set][:MC_CHUNK]
    race = judge_races(state, gone, txs, res)

    # 2. 全部の Trove を 150 個ずつ試す（清算できるものが無ければプロトコルがリバートする）
    parts = chunks(ids, PROBE)
    start = state.get("cursor", 0) % max(1, len(parts))
    probe_reverts, hits, probed = {}, [], 0
    for k in range(len(parts)):
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        part = parts[(start + k) % len(parts)]
        ok, got, why = measure([int(t) for t in part])
        probed += 1
        if ok:
            hits.append((part, got))
        else:
            probe_reverts[why] = probe_reverts.get(why, 0) + 1
    state["cursor"] = (start + probed) % max(1, len(parts))
    unexpected = {k: v for k, v in probe_reverts.items() if k != "NothingToLiquidate"}
    if unexpected:
        fail(res, "sim_revert_protocol", "試しの呼び出しが NothingToLiquidate 以外でリバート " + json.dumps(unexpected)[:80])

    # 3. 通った組から、清算できる id を特定する
    budget, found = [MAX_SPLITS], []
    for part, _got in hits:
        found += find_liquidatable([int(t) for t in part], budget, probe_reverts)
    found = [(str(t), g) for t, g in found]
    live_now, id_set = {t for t, _ in found}, set(ids)
    if probed == len(parts) and budget[0] > 0:
        for t in [t for t in eps if t not in live_now and t in id_set]:
            eps.pop(t)          # まだ一覧にあるが清算できなくなった（価格が戻った・返済された）→ 次は新しい機会として数える

    # 4. 新しく見つかった id だけで、本番と同じ取引を試算する
    skip = {t: u for t, u in state.get("skip", {}).items() if u > t0}
    state["skip"] = skip
    fresh = [(t, g) for t, g in found if t not in eps and t not in skip][:MAX_BATCH]
    cands, positive_now = [], len([t for t in live_now if t in eps])
    eth_usd, gas_price = 0.0, 0
    if fresh:
        res["opportunities"] += len(fresh)
        eth_usd = eth_price(state, t0)
        gas_price = int(rpc("eth_gasPrice", []), 16)
        batch = [int(t) for t, _ in fresh]
        c = {"troves": [t for t, _ in fresh], "block": head, "each_weth": [round(g / 1e18, 6) for _, g in fresh]}
        try:
            ok, got, why = measure(batch)
            data = simulate(batch) if ok else None
        except Exception as e:  # noqa: BLE001
            if not is_revert(e):
                raise
            ok, got, why, data = False, 0, "direct:" + (e.data[:10] or "revert"), None
        if not ok or data is None:
            fail(res, "sim_revert_protocol")
            probe_reverts[why] = probe_reverts.get(why, 0) + 1
            c["result"] = "sim_revert_protocol"
            for t, _ in fresh:
                skip[t] = t0 + SKIP_FAIL_SEC
        elif eth_usd <= 0:
            fail(res, "price_unreliable", "ETH の価格が取れない")
            c["result"] = "price_unreliable"
        else:
            gas, gas_src = gas_of(data)
            got_usd, cost, net = net_usd(got, gas, gas_price, eth_usd)
            c.update({"result": "sim_ok", "received_weth": round(got / 1e18, 6), "rule_min_weth": round(len(batch) * RULE_ETH_COMP / 1e18, 6),
                      "received_usd": round(got_usd, 4), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 4), "net_usd": round(net, 4),
                      "calldata": {"to": TROVE_MANAGER, "selector": "0x" + data[:4].hex(), "bytes": len(data)}})
            if net <= 0:
                fail(res, "sim_negative")
                for t, _ in fresh:
                    skip[t] = t0 + SKIP_FAIL_SEC
            else:
                for t, _ in fresh:      # 同じ Trove の同じ機会は 1 回だけ数える
                    eps[t] = {"block": head, "t": int(t0), "net_usd": round(net / len(fresh), 4)}
                positive_now += len(fresh)
                res["sim_positive_step"] += 1
                res["positive"] += 1
                res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        cands.append(c)
    elif not found:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "troves": len(ids), "trove_count_onchain": state.get("trove_count"), "probed_chunks": probed, "chunks": len(parts),
        "liquidatable_now": len(found), "probe_reverts": probe_reverts, "tm_txs_seen": len(txs) if txs is not None else None,
        "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:], "lost_examples": state.get("lost", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "candidates": cands,
        "eth_usd": round(eth_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
