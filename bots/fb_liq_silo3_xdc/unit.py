"""fb_liq_silo3_xdc：XDC Network の Silo V3 の 3002 番（担保 WXDC・借入 USDC）の清算を、元手なし・1 取引で試算する paper の単位。

作り手：稼ぎ手 earner-pc（2026-12-25）。鍵を持たず送信もしない。XDC の口・売り場・共有の実行契約の使い方は bots/fb_liq_morpho_xdc の写し（import はしない）。
期待：
  期待値：1 回 約 100〜250 ドル × 月に 1 回あるかどうか（XDC の値下がり次第。推定）。相手の 1 件は +216.01 USDC（下のまねた相手）。
    借金は 72,853 USDC（12-25 02 時台の読み）。近い順に 0xe1ea7a2a…（7,675 USDC・健全度 1.09）は XDC が 0.0250 → 約 0.0229 ドル（−8%）で割れる。0xdb9faced…（65,163 USDC・1.59）は 約 −37%。
  うまくいっている印：nearest に 0xe1ea7a2a… が出て price_usd が 1 時間おきに動く。割れたときに candidates の result が sim_ok。
  だめな印：割れたのに sim_revert_protocol が続く（detail が [0, 1]:05357ce0 なら、清算できる人がまた許可制に戻った）。
  待っている出来事：XDC の値下がり。最後に清算が起きたのは 2026-12-20 00:50 JST（ブロック 110,530,752、0.06 USDC の塵）、大きいのは 12-19 00:21 JST（110,494,872）。
まねた相手（12-25 に公開ノードの受領書で確かめた）：
  契約 0x328a23aa662b099dc0dc77391f95d9f72be1dcbf（関数 0xab4b3177、送り主 0xdd7afea2468ef94c803bd6065540731af4519904）：
    0x3af121e3178ab89fd3a0ff9bcdf0738723c37942b849fed6bf79d91053a9c8f1：Morpho から USDC を借りる（手数料なし）→ hook の liquidationCall で 5,647.69 USDC を返済 →
    担保 242,205.63 WXDC を 2 つのプールで売る → 返す → **送り主に +216.01 USDC**（ほかに 242 WXDC が契約に残る）、ガス 0.0116 XDC。この単位の道と同じ。
  契約 0x571d61caa3da06a576e04d07fbd37d8a3780961d：0x7a82b5a541e28dff8bdf8d28b346a472de09ed53a7a4514a610a5a9cc526ba89（0.0608 USDC を返済、+0.0041 USDC）。
速さ：競っていなかった。清算は許可制だったが、12-18 18:33 JST（ブロック 110,487,432）の権限の変更で誰でも呼べるようになり、12-19 00:21 に取られるまで **5 時間 48 分** 残っていた。
  この単位の手順をその間のブロックでそのまま試算すると、+251.40（18:33）・+227.37（20:41）・+233.71 ドル（00:21 の 1 つ前）。変更の 1 つ前のブロックでは取り消し（値段の置き換えなし、12-25 に公開ノードで）。
  たまっていた分が一度に取れた形なので、次も同じだけ残るとは限らない。
しくみ：Morpho の flashLoan（手数料なし）→ 承認 → liquidationCall → 担保の WXDC で、返す分の USDC だけを買う → 返す。残った WXDC（＝ラップした native）が利益。上乗せ 7%、割れる線 60%、1 回に返せるのは借金の比率を 55% に戻す分まで。
Multicall3 は XDC に無いので 1 件ずつ読む。割り込みはしない。値段を自分で動かすことはしない。自己完結。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_silo3_xdc"
CHAIN = "xdc"
RELAY = "http://127.0.0.1:8545/paper/xdc"

ZERO = "0x" + "0" * 40
MORPHO = "0xea49b0fe898af913a3826f9f462ee2cdcb854fd9"
USDC = "0xfa2958cb79b0491cc627c1557f441ef849ca8eb1"        # 6 桁（symbol・decimals を 12-25 に読んだ）
WXDC = "0x951857744785e80e2de051c32ee7b25f9c458c42"        # 18 桁。ラップした native
SILO_C = "0x9ebc79a0d5c6a2cb8c294da02f6675cd3f42d677"      # 3002 番の担保の側（WXDC）
SILO_D = "0xd1ed56ed95c02634d9e2385a04cd5b97078dd932"      # 借入の側（USDC）
PROTECTED = "0xfc4e94421714b0eaa911f44c614c6ef34340954e"   # WXDC の「貸し出さない担保」の持ち分。今の借り手は全員ここに担保を置く
HOOK = "0x9990c60cd7b613123f6b7f8854de57c359706abb"        # 清算の入口（liquidationCall・maxLiquidation）
ORACLE = "0xe6710ff7e8c7d2350b07244878be4981ab9c1c7b"      # quote(量, WXDC)。18 桁のドル
LT, FEE = 0.60, 0.07                                       # 割れる線と清算の上乗せ（getConfig、12-25）
# 工場 → 売り方。ZERO ＝ プールを直に呼ぶ（uniswapV3SwapCallback）。XSwap のプールは呼び返しの名前が違い（番号 0xb9fbcec1）、共有の実行契約が受けられないので、
# XSwap のルーター（factory() が XSwap の工場・WETH9() が WXDC。12-25 に読んだ）を通す
FACTORIES = {"0xcb2436774c3e191c85056d248ef4260ce5f27a9d": ZERO, "0x30f317a9ec0f0d06d5de0f8d248ec3506b7e4a8a": "0xecf4ea7907e779b8a7d0f90cb95fe06f43b610fb"}
FEES = (100, 500, 2500, 3000, 10000)
# 市場の Borrow のログ（95,000,000〜110,704,000 の 22 件）に出た人のうち、借金の残る 4 人と、清算された 1 人。ここから先は scan が足す
SEEDS = (
    "0xdb9faced3efde6f6b17296644adfafb28e4e2d23", "0xe1ea7a2afc5fe74e015b8dc08d4c3ea5f470f188", "0x2c38722ddb0fab52396c6486c85ec1d19b6eeb89",
    "0xc6a76fac1d05f49b12c4b563cccf6812a4bbd3e0", "0xdedcf5806c4968c6397eee97e68047bda339d0c1",
)
SEEDED_TO = 110_704_000

DRY_ADDR = "0x00000000000000000000000000000000000fb2b7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（RUNTIME の owner と同じ）
E18, E36 = 10 ** 18, 10 ** 36
SQRT_MIN = 4295128740
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0             # これより小さい借金は見張らない（塵）
NEAR_HF = 1.02                 # 値段は 1 回に 約 1% 動く。これ未満の人だけ isSolvent を聞き、その間は 1 回の中で読み直す
NEAR_SEC, NEAR_GAP = 24, 1.0   # 1 ブロック 約 2.8 秒（12-18 の 7,440 ブロックで 5 時間 48 分）
HOT_HF, FULL_EVERY_SEC = 1.3, 300
SIM_GAS, GAS_FALLBACK, GAS_MIN = 4_000_000, 900_000, 300_000      # 相手の清算は 844,148
SCALE = (1.0, 0.75, 0.5, 0.25, 0.1, 1.25)       # 計算で出した大きさに掛けて比べる
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 4_000, 100, 3, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
SCAN_MAX_SEC = 120             # 依頼が続いても、ログの読み取りはこの秒数より長く後回しにしない
MAX_CANDIDATES = 3
ASK_GAP, ASK_MAX = 30, 10      # 割れたままで試算がプラスの間だけ、同じ人の依頼を出し直す間隔（秒）と回数

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)[]"      # 共有の実行契約の手順：(呼ぶ先, 呼び返す相手, 残高に置き換える通貨, 位置, 中身)
S_RUN = sel("run(" + STEP + ",address,uint256,address[])")
S_FLASH = sel("flashLoan(address,uint256,bytes)")
S_LIQ = sel("liquidationCall(address,address,address,uint256,bool)")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
S_APPROVE = sel("approve(address,uint256)")
S_OUT = sel("exactOutputSingle((address,address,uint24,address,uint256,uint256,uint256,uint160))")
S_REPAY, S_BAL, S_SOLVENT = sel("maxRepay(address)"), sel("balanceOf(address)"), sel("isSolvent(address)")
S_QUOTE, S_MAXLIQ = sel("quote(uint256,address)"), sel("maxLiquidation(address)")
S_POOL, S_SLOT0, S_L = sel("getPool(address,address,uint24)"), sel("slot0()"), sel("liquidity()")
E_STEP, E_NOPROFIT = sel("StepFailed(uint256,bytes)"), sel("NoProfit(uint256,uint256)")
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,bool)").hex()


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
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "does not exist" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def view(to, data):
    return bytes.fromhex(rpc("eth_call", [{"to": to, "data": "0x" + bytes(data).hex()}, "latest"])[2:])


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def lif():
    """清算の上乗せ。"""
    return 1 + FEE


def min_profit_for(profit, gas_wei):
    """本番の minProfit（WXDC）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, gas_wei * 3 // 2)))


# ---------- 売り場の計算（Uniswap v3。いまの流動性が続くとみなした近似。決めるのは eth_call） ----------

def split(pools, need):
    """USDC を need だけ買うとき、手数料込みの最後の値段がそろう分け方。→ [(pool, 量, ルーター, 手数料)]。値段が悪いプールは 0。"""
    use = list(pools)
    while use:
        t = (sum(p["L"] * p["s"] for p in use) - need) / sum(p["L"] / p["g"] for p in use)
        got = [(p, p["L"] * (p["s"] - t / p["g"])) for p in use]
        if t > 0 and all(a > 0 for _, a in got):
            out = [[p["pool"], int(a), p["via"], p["fee"]] for p, a in got]
            out[0][1] += need - sum(x[1] for x in out)      # 端数は 1 つ目に寄せる（合計は必ず need）
            return [tuple(x) for x in out]
        if t <= 0:
            return []                                        # プールの全部を使っても足りない
        use = [p for p, a in got if a > 0]
    return []


def best_need(pools, price):
    """残る WXDC がいちばん多くなる返済額（USDC）。売った後の値段が、担保の値段 ÷ 上乗せ に並ぶ所。"""
    t = math.sqrt(price / E36 / lif())
    return int(sum(max(0.0, p["L"] * (p["s"] - t / p["g"])) for p in pools))


# ---------- 読む ----------

def load_pools(state, now):
    """2 つの工場の WXDC/USDC のプール（番地は 6 時間おぼえる）と、いまの値段・流動性。"""
    c = state.get("pools")
    if not c or now - c["t"] > POOL_TTL:
        found = []
        for f, via in FACTORIES.items():
            for fee in FEES:
                a = "0x" + view(f, S_POOL + encode(["address", "address", "uint24"], [WXDC, USDC, fee]))[12:32].hex()
                if a != ZERO:
                    found.append([a, fee, via])
        c = state["pools"] = {"t": now, "r": found}
    out = []
    for a, fee, via in c["r"]:
        s, liq = word(view(a, S_SLOT0)) / 2 ** 96, word(view(a, S_L))
        if s > 0 and liq > 0:
            s = s if int(WXDC, 16) < int(USDC, 16) else 1 / s       # WXDC 1 に対する USDC（最小単位）の平方根
            out.append({"pool": a, "fee": fee, "via": via, "s": s, "L": liq, "g": math.sqrt(1 - fee / 1e6)})
    big = max((p["L"] for p in out), default=0)
    return [p for p in out if p["L"] * 100 >= big]           # ほぼ空のプール（12-25：0.05% のプールは 100 万分の 1）は手順を増やすだけなので使わない


def read(state, users):
    """→ (先頭のブロック, 値段, [{user, debt, limit, hf, solvent}])。値段は WXDC 1 枚（最小単位）の USDC（最小単位）× 1e36。"""
    head = int(rpc("eth_blockNumber", []), 16)
    price, rows, hf = word(view(ORACLE, S_QUOTE + encode(["uint256", "address"], [E18, WXDC]))) * 10 ** 6, [], state.setdefault("hf", {})
    for x in users:
        debt = word(view(SILO_D, S_REPAY + pad(x)))
        if not debt:
            hf[x] = 99.0
            continue
        coll = (word(view(PROTECTED, S_BAL + pad(x))) + word(view(SILO_C, S_BAL + pad(x)))) // 1000      # 持ち分は 1000 倍の桁。貸し出す側の利息は見ない（この市場は 0）
        limit = int(coll * price // E36 * LT)
        p = {"user": x, "debt": debt, "coll": coll, "limit": limit, "hf": limit / debt}
        # 線の近くだけ、市場に直接聞く（自分の計算で「割れた」と決めない）
        p["bad"] = p["hf"] < NEAR_HF and word(view(SILO_D, S_SOLVENT + pad(x))) == 0
        hf[x] = round(min(p["hf"], 99.0), 4)
        rows.append(p)
    return head, price, rows


# ---------- 試算 ----------

def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def run_data(me, user, repay, legs, min_profit):
    """本番で送るのと同じ calldata（共有の実行契約の run）。Morpho から USDC を借りる（手数料なし）→ 承認 → liquidationCall → 担保の WXDC で、返す分の USDC を量を指定して買う
    → Morpho が引き落とす → 残った WXDC が利益。余った USDC は sweep で owner に戻す（どちらも送る係の CASH にある）。"""
    zf = int(WXDC, 16) < int(USDC, 16)
    lim = SQRT_MIN if zf else 1461446703485210103287273052203988822378723970341
    inner = [(USDC, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [HOOK, repay])),
             (HOOK, ZERO, ZERO, 0, S_LIQ + encode(["address", "address", "address", "uint256", "bool"], [WXDC, USDC, user, repay, False])),
             (USDC, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [HOOK, 0]))]
    for pool, out, via, fee in legs:
        if via == ZERO:
            inner.append((pool, pool, ZERO, 0, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, zf, -out, lim, b""])))
            continue
        # ルーターには今持つ WXDC の分だけ承認し（量は契約が残高に書き換える。pos 36 ＝ 2 つ目の引数）、使い終わったら 0 に戻す
        inner += [(WXDC, ZERO, WXDC, 36, S_APPROVE + encode(["address", "uint256"], [via, 0])),
                  (via, ZERO, ZERO, 0, S_OUT + encode(["(address,address,uint24,address,uint256,uint256,uint256,uint160)"],
                                                       [(WXDC, USDC, fee, me, 2 ** 256 - 1, out, 2 ** 256 - 1, 0)])),
                  (WXDC, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [via, 0]))]
    step = (MORPHO, MORPHO, ZERO, 0, S_FLASH + encode(["address", "uint256", "bytes"], [USDC, repay, encode(["address", STEP], [USDC, inner])]))
    return S_RUN + encode([STEP, "address", "uint256", "address[]"], [[step], WXDC, max(1, min_profit), [USDC]])


def unwrap(d):
    """StepFailed(番号, 中身) を内側までほどく → (番号の並び, いちばん内側のバイト列)"""
    path = []
    while d[:4] == E_STEP and len(path) < 6:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(i)
    return path, d


def dry_override():
    """共有の実行契約を仮のアドレスに置く state override。"""
    return {DRY_ADDR: {"code": RUNTIME}}


def simulate(p, repay, pools, kinds):
    """→ {profit（WXDC）, legs, repay} か None。最低利益をわざと大きくして呼び、NoProfit に出る額を儲けとして読む。"""
    legs = split(pools, repay + 2)
    if not legs:
        kinds["no_depth"] = kinds.get("no_depth", 0) + 1
        return None
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "gas": hex(SIM_GAS), "data": "0x" + run_data(DRY_ADDR, p["user"], repay, legs, 2 ** 200).hex()}
    try:
        rpc("eth_call", [tx, "latest", dry_override()])
        return None
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        d = bytes.fromhex(e.data[2:])
        if d[:4] == E_NOPROFIT:
            return {"profit": word(d[4:]), "legs": legs, "repay": repay}
        path, inner = unwrap(d)
        k = "sim_revert_swap" if (len(path) > 1 and path[1] > 2) or b"transferFrom" in inner else "sim_revert_protocol"
        kinds[k] = kinds.get(k, 0) + 1
        kinds.setdefault("detail", f"{path}:{inner[:4].hex()}:{bytes(c for c in inner[4:] if 32 <= c < 127)[:50].decode()}")
        return None


def best_size(p, pools, price, kinds):
    cap = word(view(HOOK, S_MAXLIQ + pad(p["user"])), 1)      # いま返せる上限（目標の比率 55% に戻す分まで）
    p["cap"] = cap
    top = min(cap, best_need(pools, price))
    if top <= 0:
        kinds["no_depth"] = 1
        return None, 0
    sizes = []
    for k in SCALE:
        x = min(cap, int(top * k))
        if x > 0 and x not in sizes:
            sizes.append(x)
    got = [g for g in (simulate(p, x, pools, kinds) for x in sizes) if g]
    return (max(got, key=lambda g: g["profit"]) if got else None), len(sizes)


def ask_ok(state, user, now):
    """この借り手の依頼を（もう一度）出すか。割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで。"""
    t, n = state.setdefault("asked", {}).get(user, (0, 0))
    if n >= ASK_MAX or now - t < ASK_GAP:
        return False
    state["asked"][user] = [int(now), n + 1]
    return True


def evaluate(state, res, p, head, price, now):
    row = {"user": p["user"], "hf": round(p["hf"], 6), "debt_usd": round(p["debt"] / 1e6, 2)}
    res["candidates"].append(row)
    res["opportunities"] += 1
    kinds = {}
    best, row["sims"] = best_size(p, load_pools(state, now), price, kinds)
    if not best:
        row["detail"] = kinds.pop("detail", None)
        row["result"] = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
        return fail(res, "no_route" if row["result"] == "no_depth" else row["result"])
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(DRY_ADDR, p["user"], best["repay"], best["legs"], 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas = 0
    if gas < GAS_MIN:                                        # XDC のノードは override を見ずに 75,864 と答えた（12-25。中身の無い番地への送金の値）
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gas_wei = gas * int(rpc("eth_gasPrice", []), 16)
    if gas_wei <= 0:                                         # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
        row["result"] = "price_unreliable"
        return fail(res, "price_unreliable", "ガス単価が 0")
    usd = price / E36 * E18 / 1e6                            # WXDC 1 枚のドル（値段の係）
    net = (best["profit"] - gas_wei) / E18 * usd
    row.update({"result": "sim_ok", "profit_wxdc": round(best["profit"] / E18, 3), "repay_usd": round(best["repay"] / 1e6, 2), "cap_usd": round(p["cap"] / 1e6, 2), "gas": gas, "net_usd": round(net, 4)})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    me = executor()
    if me is None:                                           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
        res["no_executor"] = 1
    elif ask_ok(state, p["user"], now):
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"XDC の Silo の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + run_data(me, p["user"], best["repay"], best["legs"], min_profit_for(best["profit"], gas_wei)).hex()})
    eps = state.setdefault("episodes", {})
    if p["user"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["user"]] = {"block": head, "net_usd": round(net, 4)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


# ---------- 他人の清算と新しい借り手 ----------

def scan(state, head, res):
    """新しい側の Borrow・LiquidationCall を読む。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手)]"""
    users, tip, liqs = state.setdefault("users", list(SEEDS)), head - LOG_LAG, []
    state.setdefault("fwd", SEEDED_TO + 1)
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": [SILO_D, HOOK], "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}]) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
        for lg in logs:
            t = lg["topics"]
            who = "0x" + t[3][-40:].lower()                  # Borrow は 3 つ目が借りた人、LiquidationCall は 3 つ目が清算された人
            if who not in users:
                users.append(who)
            if t[0] == T_LIQ:
                liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[1][-40:].lower(), who))
        state["fwd"] = to + 1
    return liqs


def judge(state, liqs, res):
    """先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、見張りの外 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, by, who in liqs:
        e = eps.get(who)
        if e and e["block"] < b:
            r = "won_race"
        elif who in state.get("watched", []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        if not e or e["block"] < b:                          # 12-27：一部だけ取られた後の残りを、もう試算できている（その記録と依頼の回数は消さない）
            eps.pop(who, None)
            state.get("asked", {}).pop(who, None)
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": who, "race": r, "ours": e}]


def note_price(state, head, price):
    """値段の係が変わったのを見たブロックを残す（割れた瞬間から取られるまでの長さを、後で測るため）。
    [新しい値段を初めて見た高さ, 値段, 前の値段を最後に見た高さ]。12-27：初めて見た高さは更新の高さではない。本当に変わったのは、この 2 つの間。"""
    h = state.setdefault("prices", [])
    if not h or h[-1][1] != str(price):
        state["prices"] = h[-11:] + [[head, str(price), state.get("price_head")]]
    state["price_head"] = head


def _step(state, res):
    now = time.time()
    res.update({"sim_positive_now": 0, "candidates": []})
    users = state.setdefault("users", list(SEEDS))
    full, looks = now - state.get("full_t", 0) >= FULL_EVERY_SEC, 0
    while True:
        hf = state.setdefault("hf", {})
        head, price, rows = read(state, [x for x in users if (full and not looks) or hf.get(x, 0) < HOT_HF])
        looks += 1
        note_price(state, head, price)
        rows = [p for p in rows if min(p["debt"], p["limit"] / LT) >= MIN_DEBT_USD * 1e6]
        if full and looks == 1:
            state["full_t"], state["watched"] = now, [p["user"] for p in rows]
        bad = sorted((p for p in rows if p["bad"]), key=lambda p: -p["debt"])
        if bad or min((p["hf"] for p in rows), default=9.0) >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    state.setdefault("first_block", head)
    # 12-27：試算が落ちた人・黒字にならない人は後ろへ回す（取り消される大口が枠を埋めると、小さい人に順番が来なかった）
    tried = state["tried"] = {u: t for u, t in (state.get("tried") or {}).items() if u in {p["user"] for p in bad}}
    bad.sort(key=lambda p: tried.get(p["user"], 0))
    for p in bad[:MAX_CANDIDATES]:
        n = res["sim_positive_now"]
        try:
            evaluate(state, res, p, head, price, now)
            tried[p["user"]] = now if res["sim_positive_now"] == n else 0
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
    if not bad:
        fail(res, "no_opportunity")
    # 依頼が出た回は、ログより依頼を先に渡す。12-27：試算が落ちた回は読む（前は、清算できないままの人が居る間ずっと新しい借り手と他人の清算を読まなかった）
    late = now - state.setdefault("scan_t", now - SCAN_EVERY_SEC)
    if late >= SCAN_EVERY_SEC and (not res.get("intents") or late >= SCAN_MAX_SEC):
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
    eps, keys = state.setdefault("episodes", {}), {p["user"] for p in bad}
    for k in list(eps):
        if k in keys:
            eps[k].pop("gone_block", None)
        elif "gone_block" not in eps[k]:
            eps[k]["gone_block"] = head                     # 健全に戻った・取られた（取られた分は次のログ読みで数える）
        elif head - eps[k]["gone_block"] > 2000:
            del eps[k]
            state.get("asked", {}).pop(k, None)
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"head": head, "price_usd": round(price / E36 * E18 / 1e6, 6), "watching": len(state.get("watched", [])), "liquidatable": len(bad), "looks": looks,
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]), "n_known": len(users),
                "prices": state["prices"][-6:], "pools": len((state.get("pools") or {}).get("r", [])),
                "nearest": [{"user": p["user"], "hf": round(p["hf"], 5), "debt_usd": round(p["debt"] / 1e6, 2)} for p in close],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:160])[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。テストがソースと一致することを確かめる
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
