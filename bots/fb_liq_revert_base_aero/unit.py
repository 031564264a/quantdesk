"""fb_liq_revert_base_aero：Revert Lend の「Aero USDC」金庫（Aerodrome Slipstream の LP を担保に USDC を貸す。Base）の清算を、金庫の liquidate の eth_call と売値の見積もりで試算する paper の単位。

作り手：builder-fable-api（Claude Fable 5.2、2026-12-24）。実資金なし・送信なし・鍵なし。**paper のみ。本番用の契約は未作成・未確認（この場所に Foundry が無い）。依頼（intents）は出さない。**
根拠：notes/earners/2026-12-24-revert-lend-liquidation.md の「追記（06:47）」（scout-pc）。写した元：bots/fb_liq_revert_base（earner-pc。Uniswap v3 の LP 用の同じ作りの金庫）。
まねた相手（この金庫の Liquidate の印を research レーンの eth_getLogs で読んだ。12-04 18:00 UTC からの 20 万ブロックで 2 件）：
  ① 送り主 0x900f4da9b32eb83b56a8d89d25ef419c1a3c99f5 → 契約 0x355725b01ec3f499c26a8c3f39d796e1b3cc6e66（関数 0xb39cad6e）
     取引 0x9e78419650cfd452e9e78e1bc44d2c34b84b08e45f8b3ddab233bdff2b7be45b（ブロック 66181963、LP 5966647、gauge に預けてあった USDC/NVDAc）
     Slipstream のプール 0x42609aa1… から 56.718712 USDC を借りて返済 → 0.43302905 NVDAc を受け取り → 0.43086390 を 56.730935 USDC に売る → 56.726029 を返す。
     残り 0.004906 USDC ＋ 0.00216515 NVDAc（約 0.29 ドル）。ガス 1,860,759 × 0.391 gwei ＋ L1 ＝ 0.000736 ETH（約 1.04 ドル）＝ **赤字**。
  ② 送り主 0x46286a0110856c3c07f4f1cbe8636e289017a942（契約なし。金庫を直接呼ぶ。手持ちの USDC）
     取引 0xe49104c923f588406a6b4ebc89eef04fa0e4c0cc92c02069869f9c27e610ff04（ブロック 66190137、LP 5283764、WETH/NVDAc）
     9.950095 USDC を払い、0.006852321 WETH ＋ 0.00340484 NVDAc を受け取る（その時の ETH 1,415.2 ドルで 約 10.14 ドル）。ガス 0.000033 ETH（約 0.05 ドル）＝ 残り 約 +0.15 ドル（売っていない）。
  どちらも 1 件 1 ドル未満。**本番の契約は付けない**（12-23 の決まりの 0.05 ドルの線の近く。数だけ見る）。
この金庫が Uniswap v3 用の金庫と違う所（eth_call で確かめた）：
  - 清算は liquidate((tokenId, amount0Min, amount1Min, recipient, deadline)) 0x55baeeb9（permitData が無い。fb_liq_revert_base の契約の 0x9642370c は使えない）。
  - 健全な人の loanInfo・liquidate は 0xddeb79ba で取り消し、値段の係が止まっている時は 0x501973da（PriceDifferenceExceeded）。
  - LP は gauge に預けてあることがある（NFT の持ち主が金庫でなく gauge。①がそう）。金庫の liquidate が中で引き出す。AERO の報酬は LP の持ち主へ行き、清算者には来ない。
    だから一覧は「金庫が持つ NFT」と「gauge の stakedValues(GaugeManager)」の両方から作る。
  - NFT の係 0x4857db57… の工場は 0x9cb22058…（古い Slipstream の工場 0x5e7bb104… と別。株のトークン NVDAc・GOOGLc・TSLAc・SPCXc のプールはこちら）。
    positions() の並びは Uniswap v3 と同じ位置（token0 が 3 番目、token1 が 4 番目）で、5 番目が fee でなく tickSpacing。
試算の形（本番と同じ取引ではない・**見積もり**）：USDC と承認を state override で持たせた仮の番地から金庫の liquidate を eth_call して受け取る量を読み、
  売値はプールの slot0 の値段 − 手数料 − 深さの割引で見積もる。受け取りに株のトークンがあるので、売れるかは本番の契約を作る時に確かめ直す。
割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。他人の利益は est_net_usd に数えない。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300           # 12-25 live-ops：30 → 300。2,371 回で機会 0、いちばん近い借り手の借金が 1 人 80 ドル未満、1 回 約 14 秒。戻すときは 30（notes/2026-12-25-server-congestion.md）
ENABLED = True

# ---- チェーンごとの値 ----
NAME = "fb_liq_revert_base_aero"
CHAIN = "base"
VAULT = "0x4a315e98d87c049b92e31a677a4dec63f4ef8f7f"          # name() ＝ "Revert Lend Aero USDC"、asset() ＝ USDC
NFT = "0x4857db576ee0e45f10525ec59527bfd10beec60b"            # 金庫の nonfungiblePositionManager()
GAUGE_MANAGER = "0xef1367c2b487233315fe14909a738c7517a41bed"  # 金庫の gaugeManager()。gauge に預ける時の名義
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
WETH = "0x4200000000000000000000000000000000000006"
ETH_USD_FEED = "0x71041dddad3595f9ced3dccfbe3d1f4b0a16bb70"   # Chainlink ETH/USD（8 桁）
FACTORIES = ("0x9cb220581b91b0c83223012fe69688b92ad07a76", "0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a")   # Slipstream の工場（NFT の係の factory()・古い方）
SEED_POOLS = (                                                # 12-24 に借金のある LP が居たプール（getPool で確かめた）。ほかは positions から足す
    "0x16c70f04c3080a127486cdf5a4c33c066bbf47c3", "0x784e539f15ca2d19449a6311c5dab6cf37d8f1ba", "0xf668e21993f0acd7ab00bb1cfbaed0df28a3c8ec",
    "0xec3c3755b9ded4a2960ef50c9b48c1694ce274c2", "0xbb5507daae822ba89c4da61bbfdf4b49a1666bac", "0x7a33000372f3f028f074182ccb9d16cbeefbf920",
    "0xce56168c09f4b7fca30523822c48008705c01156", "0x4a7af46bc8abc00048c6c7920a1488daf568366c", "0x42609aa1e58c5dd7e5a012dc74118fff975f0eac")
LOG_CHUNK = 2000
# ---- ここまで ----

RELAY = "http://127.0.0.1:8545/paper/" + CHAIN
BLOCK = "latest"                         # 手で過去のブロックを確かめる時だけ差し替える
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
SPACINGS = (1, 10, 50, 100, 200, 2000)
MIN_CHUNK, FWD_CHUNKS, LOG_LAG = 100, 4, 2
IDS_CHUNK, IDS_CHUNKS = 400, 2           # 金庫が持つ NFT は 550 個（12-24）。毎回 いちばん後ろの 400 ＋ 順番に 400 ＝ 2 回で 1 周する
INFO_CHUNK, INFO_GAS = 12, 8_000_000
HOT_RATIO = 1.25                         # 担保 ÷ 借金がこれより低い人は毎回読む
SWEEP_SEC, SWEEP_MOVE = 120, 0.01
POOLS_TTL = 1800
GAUGE_AGAIN_SEC = 6 * 3600               # gauge の無いプールを聞き直す間隔
GONE_MAX = 300
MIN_DEBT = 5 * 10 ** 6                   # 証拠の 2 件は 9.95・56.72 USDC。5 USDC より小さい借金は試算しない
MAX_CANDIDATES = 4
SIM_GAS = 8_000_000
SWAP_GAS = 400_000                       # フラッシュローン ＋ 売り 1〜2 回の分の見積もり（①は全部で 1,860,759、金庫の liquidate だけの見積もりは 1,501,870）
GAS_FALLBACK = 1_900_000
DRY_ADDR = "0x00000000000000000000000000000000000fb7e1"
ZERO = "0x" + "0" * 40



def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return "0x" + kec(sig.encode()).hex()[:8]


LIQ_T = "(uint256,uint256,uint256,address,uint256)"
SEL_LIQ = sel(f"liquidate({LIQ_T})")     # 0x55baeeb9（証拠②の input と同じ）
S_BAL, S_IDX, S_LOANS, S_INFO = sel("balanceOf(address)"), sel("tokenOfOwnerByIndex(address,uint256)"), sel("loans(uint256)"), sel("loanInfo(uint256)")
S_POS, S_POOL, S_VINFO = sel("positions(uint256)"), sel("getPool(address,address,int24)"), sel("vaultInfo()")
S_GAUGE, S_STAKED, S_SLOT0, S_FEE = sel("gauge()"), sel("stakedValues(address)"), sel("slot0()"), sel("fee()")
T_LIQ = "0x" + kec(b"Liquidate(uint256,address,address,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
ERRORS = {"501973da": "PriceDifferenceExceeded", "ddeb79ba": "NotLiquidatable"}      # 2 つとも過去のブロックの eth_call で出た値。名前は keccak が一致（NotLiquidatable()・PriceDifferenceExceeded()）
HALTED = "PriceDifferenceExceeded"
SESSION = requests.Session()


def usdc_override():
    """仮の番地に USDC の残高と金庫への承認を持たせる（Base の USDC：残高の表は slot 9、承認の表は slot 10。balanceOf・allowance の eth_call で確かめた）。"""
    me, nine, ten = bytes.fromhex(pad(DRY_ADDR)), bytes.fromhex(num(9)), bytes.fromhex(num(10))
    bal = "0x" + kec(me + nine).hex()
    alw = "0x" + kec(bytes.fromhex(pad(VAULT)) + kec(me + ten)).hex()
    return {USDC: {"stateDiff": {bal: "0x" + num(10 ** 13), alw: "0x" + num(2 ** 255)}}}



class RpcError(Exception):
    def __init__(self, err):
        super().__init__(json.dumps(err)[:300])
        self.err = err if isinstance(err, dict) else {"message": str(err)}


def rpc(method, params, timeout=20):
    """中継の接続切れだけ 1 回やり直す。"""
    for i in range(2):
        try:
            r = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers={"X-QD-Caller": NAME}, timeout=timeout)
            j = r.json()
            break
        except requests.ConnectionError:
            if i:
                raise
            time.sleep(1)
    if j.get("error"):
        raise RpcError(j["error"])
    return j.get("result")


def num(n):
    return format(n, "064x")


def pad(a):
    return a[2:].lower().rjust(64, "0")


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def adr(b, i=0):
    return "0x" + b[32 * i + 12:32 * i + 32].hex()


def multicall(calls, size=100):
    """[(番地, data)] → [(成功したか, 返り値)]。束ごと読めなければ例外（読めない人を「健全」と数えない）。"""
    out = []
    for i in range(0, len(calls), size):
        arg = [(a, True, bytes.fromhex(d[2:])) for a, d in calls[i:i + size]]
        r = rpc("eth_call", [{"to": MULTICALL3, "data": "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [arg]).hex(), "gas": hex(INFO_GAS)}, BLOCK])
        out += [(ok, b) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
    return out


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-4:] + [str(detail)[:160]]


def is_revert(e):
    err = e.err if isinstance(e, RpcError) else {}
    return err.get("code") == 3 or "revert" in str(err.get("message", "")).lower()


def error_name(data):
    """取り消しの data（0x… か bytes）→ 名前。"""
    d = data.hex() if isinstance(data, (bytes, bytearray)) else (data[2:] if isinstance(data, str) else "")
    return ERRORS.get(d[:8]) or ("revert_no_data" if len(d) < 8 else "0x" + d[:8])


def rpc_kind(e):
    m = str(e).lower()
    return "rpc_range" if any(x in m for x in ("range", "block not found", "too many blocks", "limit exceeded")) else "rpc_denied"


def close_loan(state, i):
    """借金が 0 になった LP を一覧から外す。12-27：清算のログは LOG_LAG ブロック遅れて読むので、見張っていたこと・先に試算できていたブロックは、その高さを読み終えるまで gone に残す
    （前は先に消えて、見張っていた人の清算も unknown になっていた）。"""
    state["loans"].pop(i, None)
    mine = (state.get("open") or {}).pop(i, None)
    state.setdefault("gone", {})[i] = {"block": mine["block"] if mine else None, "end": None}      # end：清算があり得る最後のブロック（次の回の先頭）


def read_loans(state, ids):
    """loanInfo を読んで loans を直す。→ [(番号, 払う額)]（清算できる人だけ）と、値段の係が止まっている人数。"""
    loans, open_, halted = state["loans"], [], 0
    rows = multicall([(VAULT, S_INFO + num(int(i))) for i in ids], INFO_CHUNK) if ids else []
    for i, (ok, b) in zip(ids, rows):
        x = loans[i]
        if not ok or len(b) < 160:
            x["halted"] = error_name(b)          # 止まっている人は健全と数えない。前の割合のまま残し、毎回の側で見続ける
            halted += x["halted"] == HALTED
            continue
        x.pop("halted", None)
        debt, coll, cost = word(b, 0), word(b, 2), word(b, 3)
        if not debt:
            close_loan(state, i)
            continue
        x["debt"], x["ratio"] = debt / 1e6, round(coll / debt, 5)
        if cost and debt >= MIN_DEBT:
            open_.append((i, cost))
    return open_, halted


# ---------- 他人の清算 ----------

def takes_since(state, head, res):
    state.setdefault("fwd", head)
    chunk, takes = state.setdefault("chunk", LOG_CHUNK), []
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, head - LOG_LAG)
        if to < frm:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": VAULT, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            res["errors"] += 1
            k = rpc_kind(e)
            fail(res, k, f"logs:{e}")
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for lg in logs:
            d = bytes.fromhex((lg.get("data") or "0x")[2:])
            takes.append({"id": str(int(lg["topics"][1], 16)), "block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"),
                          "by": adr(d) if len(d) >= 32 else None, "paid_usd": round(word(d, 3) / 1e6, 2) if len(d) >= 128 else None})
        state["fwd"] = to + 1
    return takes


def races(state, takes):
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for x in takes:
        mine, gone = (state.get("open") or {}).get(x["id"]), (state.get("gone") or {}).get(x["id"])
        if gone and gone["end"] and x["block"] > gone["end"]:
            gone = None                              # 終わった後に借り直した人の、別の清算
        seen = [o["block"] for o in (mine, gone) if o and o["block"]]
        k = "won_race" if seen and min(seen) < x["block"] else "lost_race" if gone or x["id"] in state["loans"] else "unknown"
        cum[k] += 1
        state["takes"] = (state.get("takes") or [])[-19:] + [{**x, "race": k}]
        if x["by"]:
            state.setdefault("liquidators", {})[x["by"]] = state.get("liquidators", {}).get(x["by"], 0) + 1
        (state.get("open") or {}).pop(x["id"], None)
        if gone:
            state["gone"].pop(x["id"])
    # その高さのログを読み終えた人は忘れる
    state["gone"] = {i: g for i, g in list((state.get("gone") or {}).items())[-GONE_MAX:] if not g["end"] or state.get("fwd", 0) <= g["end"]}



# ---------- 借金のある LP の一覧（金庫が持つ NFT ＋ gauge に預けてある NFT）----------

def refresh_ids(state, res):
    """金庫が持つ NFT と、知っているプールの gauge に GaugeManager の名義で預けてある NFT を読み、借金のあるものを loans に入れる。"""
    loans, known = state.setdefault("loans", {}), state.setdefault("pools", {p: None for p in SEED_POOLS})
    ok, b = multicall([(NFT, S_BAL + pad(VAULT))])[0]
    if not ok or len(b) < 32:
        raise RuntimeError("market_config_bad：NFT の数が読めない")
    total, at = word(b), state.get("cursor", 0)
    spans = [(max(0, total - IDS_CHUNK), total)] if total else []
    for _ in range(IDS_CHUNKS - 1):
        if at >= total:
            at = 0
            state["laps"] = state.get("laps", 0) + 1
        spans.append((at, min(total, at + IDS_CHUNK)))
        at += IDS_CHUNK
    ids = set()
    for a, z in spans:
        ids |= {str(word(b)) for ok, b in multicall([(NFT, S_IDX + pad(VAULT) + num(i)) for i in range(a, z)], IDS_CHUNK) if ok and len(b) >= 32}
    state["cursor"], state["nfts"] = at, total
    # gauge：プール → gauge() は 1 回だけ読む。預けてある番号は毎回読む。12-27：まだ無かった（ゼロ番地の）プールは、後から付くことがあるので間をおいて聞き直す
    now = time.time()
    again = now - state.get("gauge_t", 0) >= GAUGE_AGAIN_SEC
    todo = [p for p, g in known.items() if g is None or (again and g == ZERO)]
    for p, (ok, b) in zip(todo, multicall([(p, S_GAUGE) for p in todo]) if todo else []):
        if ok and len(b) >= 32:
            known[p] = adr(b)
    if again:
        state["gauge_t"] = now
    gauges = sorted({g for g in known.values() if g and g != ZERO})
    staked = set()
    for ok, b in (multicall([(g, S_STAKED + pad(GAUGE_MANAGER)) for g in gauges]) if gauges else []):
        if ok and len(b) >= 64:
            staked |= {str(x) for x in decode(["uint256[]"], b)[0]}
    state["staked"] = len(staked)
    ids = sorted(ids | staked)
    with_debt = []
    for i, (ok, b) in zip(ids, multicall([(VAULT, S_LOANS + num(int(i))) for i in ids], IDS_CHUNK)):
        if ok and len(b) >= 32 and word(b):
            if i not in loans:
                with_debt.append(i)
            loans.setdefault(i, {"ratio": 0, "debt": 0})         # 0 ＝ まだ読んでいない → 次に毎回の側で読む
        elif ok and len(b) >= 32 and i in loans:                 # 12-27：成功でも中身の無い答えは「借金 0」ではない
            close_loan(state, i)
    # 新しく見つけた人のプールを足す（そのプールの gauge に預けてある人が次の回から見える）
    pos = multicall([(NFT, S_POS + num(int(i))) for i in with_debt]) if with_debt else []
    keys = sorted({(adr(b, 2), adr(b, 3), word(b, 4)) for ok, b in pos if ok and len(b) >= 160})
    for ok, b in (multicall([(FACTORIES[0], S_POOL + pad(a) + pad(z) + num(ts)) for a, z, ts in keys]) if keys else []):
        if ok and len(b) >= 32 and adr(b) != ZERO:
            known.setdefault(adr(b), None)


# ---------- 売値の見積もり（プールの今の値段 − 手数料 − 深さの割引）----------

def pools_for(state, a, b, now):
    """a と b のプール [(プール, b の残高)]（b の残高の多い順）。30 分おきに読み直す。"""
    c = state.setdefault("routes", {}).get(a + b)
    if c and now - c["t"] < POOLS_TTL:
        return c["p"]
    seen = []
    for ok, r in multicall([(f, S_POOL + pad(a) + pad(b) + num(ts)) for f in FACTORIES for ts in SPACINGS]):
        if ok and len(r) >= 32 and adr(r) not in (ZERO, *seen):
            seen.append(adr(r))
    deep = multicall([(b, S_BAL + pad(p)) for p in seen]) if seen else []
    out = [[p, d] for d, p in sorted(((word(r) if ok and len(r) >= 32 else 0, p) for (ok, r), p in zip(deep, seen)), reverse=True) if d][:3]
    if out:
        state["routes"][a + b] = {"t": now, "p": out}
    return out


def quote(amount, a, b, sqrt_price, fee, depth):
    """a を amount 売って受け取る b の見積もり。値段は sqrtPriceX96（token1 ÷ token0）。深さの割引は 受け取り ÷ プールの b の残高。"""
    px = sqrt_price * sqrt_price
    out = amount * px // 2 ** 192 if int(a, 16) < int(b, 16) else (amount * 2 ** 192 // px if px else 0)
    out = out * (10 ** 6 - fee) // 10 ** 6
    return out * depth // (depth + out) if depth else 0


def sell(state, token, amount, now, to=None):
    """token を amount 売って受け取る USDC の見積もり（1e6 単位）。USDC のプールが無ければ WETH を経由する。→ (受け取り, 道)。"""
    to = to or USDC
    if token == to or not amount:
        return amount, []
    best, route = 0, None
    cands = pools_for(state, token, to, now)
    rows = multicall([x for p, _ in cands for x in ((p, S_SLOT0), (p, S_FEE))]) if cands else []
    for k, (p, depth) in enumerate(cands):
        (ok, s), (ok2, f) = rows[2 * k], rows[2 * k + 1]
        if ok and ok2 and len(s) >= 32 and len(f) >= 32:
            out = quote(amount, token, to, word(s), word(f), depth)
            if out > best:
                best, route = out, [[p, to]]
    if not best and token != WETH and to == USDC:
        mid, r1 = sell(state, token, amount, now, WETH)
        out, r2 = sell(state, WETH, mid, now) if mid else (0, [])
        if out:
            best, route = out, r1 + r2
    return best, route


# ---------- 試算 ----------

def liq_data(i, deadline):
    return SEL_LIQ + encode([LIQ_T], [(int(i), 0, 0, DRY_ADDR, deadline)]).hex()


def simulate(data):
    """金庫の liquidate を仮の番地から eth_call。→ (amount0, amount1)。取り消しは RpcError。"""
    r = bytes.fromhex(rpc("eth_call", [{"from": DRY_ADDR, "to": VAULT, "data": data, "gas": hex(SIM_GAS)}, BLOCK, usdc_override()])[2:])
    if len(r) < 64:
        raise RpcError({"code": 3, "message": "execution reverted: short return", "data": "0x"})
    return word(r, 0), word(r, 1)


def gas_of(data):
    try:
        return int(rpc("eth_estimateGas", [{"from": DRY_ADDR, "to": VAULT, "data": data}, BLOCK, usdc_override()]), 16) + SWAP_GAS
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK


def estimate(state, i, cost, now):
    """→ ({受け取り・売値・利益} か None, 理由)。"""
    ok, b = multicall([(NFT, S_POS + num(int(i)))])[0]
    if not ok or len(b) < 160:
        return None, "position_unread"
    t0, t1 = adr(b, 2), adr(b, 3)
    data = liq_data(i, int(now) + 3600)
    try:
        a0, a1 = simulate(data)
    except RpcError as e:
        if not is_revert(e):
            raise
        return None, error_name(e.err.get("data"))
    (u0, r0), (u1, r1) = sell(state, t0, a0, now), sell(state, t1, a1, now)
    if (a0 and not u0) or (a1 and not u1):
        return None, "no_route"
    return {"data": data, "t0": t0, "t1": t1, "a0": a0, "a1": a1, "out0": u0, "out1": u1, "route": [r0, r1], "profit": u0 + u1 - cost}, None


# ---------- 1 回分 ----------

def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}, "candidates": [],
           "sim_kind": "vault_liquidate_call_plus_spot_quote（契約なし・見積もり）"}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        fail(res, "market_config_bad" if "market_config_bad" in str(e) else "sim_revert_protocol" if is_revert(e) else rpc_kind(e), f"{type(e).__name__}:{e}")
        res["last_error"] = f"{type(e).__name__}: {e}"[:200]
    res["sec"] = round(time.time() - t0, 2)
    return res


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    loans = state.setdefault("loans", {})
    for g in state.setdefault("gone", {}).values():
        g["end"] = g["end"] or head
    (ok, feed), (ok2, vinfo) = multicall([(ETH_USD_FEED, sel("latestRoundData()")), (VAULT, S_VINFO)])
    if not ok or len(feed) < 64 or not word(feed, 1):
        return fail(res, "price_unreliable")
    eth = word(feed, 1) / 1e8
    last = state.get("sweep") or {"t": 0, "px": eth}
    sweep = now - last["t"] >= SWEEP_SEC or abs(eth / last["px"] - 1) >= SWEEP_MOVE
    # 急いでいる人から：毎回の側を先に読み、一覧の読み直しは最後にする
    ids = list(loans) if sweep else [i for i, x in loans.items() if x["ratio"] < HOT_RATIO or x.get("halted")]
    open_, halted = read_loans(state, sorted(ids, key=lambda i: loans[i]["ratio"]))
    if sweep:
        state["sweep"] = {"t": now, "px": eth}
    opened, broken = state.setdefault("open", {}), {i for i, _ in open_}
    for i in [i for i in opened if i not in broken and not (loans.get(i) or {}).get("halted")]:
        opened.pop(i)
    if not open_:
        fail(res, "no_opportunity")
    gas_price = int(rpc("eth_gasPrice", []), 16)
    # 12-27：試算が落ちた人・黒字にならない人は後ろへ回す（売れない大口が枠を埋めると、小さい人に順番が来なかった）
    tried = state["tried"] = {i: t for i, t in (state.get("tried") or {}).items() if i in broken}
    for i, cost in sorted(open_, key=lambda x: (tried.get(x[0], 0), -x[1]))[:MAX_CANDIDATES]:
        res["opportunities"] += 1
        row = {"id": i, "ratio": loans[i]["ratio"], "debt_usd": round(loans[i]["debt"], 2), "cost_usd": cost / 1e6, "block": head}
        res["candidates"].append(row)
        est, why = estimate(state, i, cost, now)
        tried[i] = now
        if est is None:
            row["why"] = why
            fail(res, "no_route" if why == "no_route" else "sim_revert_protocol", f"{i}:{why}")
            continue
        gas_usd = gas_of(est["data"]) * gas_price / 1e18 * eth       # L2 の分だけ（L1 の分は①で 0.01 ドル）
        net = est["profit"] / 1e6 - gas_usd
        row.update({"profit_usdc": est["profit"] / 1e6, "gas_usd": round(gas_usd, 4), "net_usd": round(net, 4), "tokens": [est["t0"], est["t1"]],
                    "amounts": [str(est["a0"]), str(est["a1"])], "out_usdc": [est["out0"] / 1e6, est["out1"] / 1e6], "route": est["route"]})
        if net <= 0:
            fail(res, "sim_negative")
            continue
        tried.pop(i)
        res["sim_positive_now"] += 1
        if i not in opened:                      # 同じ人の同じ機会は 1 回だけ数える。契約が無いので依頼は出さない
            opened[i] = {"block": head, "net": round(net, 4), "t": now}
            res["positive"] += 1
            res["sim_positive_step"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    races(state, takes_since(state, head, res))
    refresh_ids(state, res)
    seen = sum(x["debt"] for x in loans.values())
    res.update({"head": head, "eth_usd": eth, "gas_gwei": round(gas_price / 1e9, 5), "nfts": state["nfts"], "staked": state.get("staked", 0), "pools": len(state.get("pools") or {}),
                "laps": state.get("laps", 0), "with_debt": len(loans),
                "debt_usd_market": round(word(vinfo) / 1e6, 2) if ok2 and len(vinfo) >= 32 else None, "debt_usd_seen": round(seen, 2), "read_now": len(ids), "halted_now": halted,
                "broken_now": len(open_), "nearest": [{"id": i, "hf": x["ratio"], "debt_usd": round(x["debt"], 2)} for i, x in sorted(loans.items(), key=lambda kv: kv[1]["ratio"]) if x["ratio"] and x["debt"] >= 5][:8],
                "scan": {"fwd": state["fwd"], "chunk": state["chunk"]}, "race_cum": state["race_cum"], "last_takes": (state.get("takes") or [])[-3:],
                "top_liquidators": sorted((state.get("liquidators") or {}).items(), key=lambda kv: -kv[1])[:5]})
