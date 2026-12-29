"""fb_liq_fraxlend_frax：Fraxtal（chainId 252）の Fraxlend（借入 frxUSD）の清算を、本番で送るのと同じ形の取引の eth_call で試算する単位。paper だけ（live/ は無い）。

作り手：builder-pc（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし・依頼（intents）も出さない。
まねた相手：送り主 0xbac73f802bf3dcf7f88e7187a849a0e21f667538 → 契約 0x26774a716eb5f0948dbd2f605aa52c3954f0d376
証拠の取引：0xda49377881e9905334ffc988f556574019d53d6ccfab0db8e04d071b19ee59e7（ブロック 45373180、位置 1。受領書で確認）
  Balancer Vault から frxUSD を手数料 0 で借りる → 担保 WFRAX の組 0x8eda613e… で liquidate → WFRAX を Curve 0xa0d39113…（番号 2 → 0）で frxUSD に売る → 返す。
  **この 1 件は塵**（返済 0.0000224 frxUSD、残り 0.00000157 frxUSD、ガス 0.0000045 FRAX）。大きい清算で稼いだ証拠はまだ無い。だから live/ は付けない。
見る市場：工場 0x4c3b0e85cd8c12e049e07d9a4d68c441196e6a12 の 17 組のうち、借入が frxUSD で借金が 1 ドル以上残り、担保を売る道があるもの（MARKETS）。
  外したもの：担保 FPI の 0xb2d53df7…（借金 1,281.9。Curve の FPI/frxUSD は残高 0 で売れない）、借入が USDC の 0x25cb9bf4…（借金 141.5）、残りは借金がほぼ 0。
しくみ：割れたかも、受け取る担保の量も、契約が持つ 2 つの値段（1 frxUSD あたりの担保の量）の低い方で決まる（12-24 に、割合を少しずつ変えた作り物の借り手で確かめた）。
  受け取る担保は、上乗せの後の全体から貸し手側が 2%（FXB は 0.2%）を引いた残り（証拠の取引の受け取りと 1 単位まで一致）。
  手取りの上乗せは WFRAX・sfrxETH・ezETH が 6.8〜7.8%、FXB の 3 組は 0.7〜0.8% だけ。FXB は Curve で契約の値段より 1.8〜8% 安いので、いまは割れても赤字（取り消しになる）。
元手：要らない。ただし Vault の frxUSD は 12-24 に 560.6 しか無く、1 回に返せるのはそこまで（WFRAX はどのみち 700 frxUSD あたりが最良の大きさ）。
やること（1 回 = 30 秒ごと）：①記録（BorrowAsset・Liquidate）から借り手を足す ②全員の割合を計算 ③境目に近い人は liquidate(0) が通るかで割れたかを決める
  ④大きさごとに売り場へ聞き、良い順に本番と同じ形で eth_call ⑤ガスの後プラスなら positive（同じ機会は 1 回だけ）
  ⑥他人の清算は 1 つ前のブロックの状態で再現し、先に見えていたか（won_race / lost_race / unknown）を数える。
割り込みはしない。未確定の取引は見ない。自己完結。他人の利益は est_net_usd に数えない。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_fraxlend_frax"
CHAIN = "frax"
RELAY = "http://127.0.0.1:8545/paper/frax"

VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"         # Balancer Vault（frxUSD の借り先。手数料 0）
FRXUSD = "0xfc00000000000000000000000000000000000001"
WFRAX = "0xfc00000000000000000000000000000000000002"         # ガス代の通貨 FRAX をラップしたもの
FRXETH = "0xfc00000000000000000000000000000000000006"
USDC = "0xdcc0f2d8f90fde85b10ac1c8ab57dc0ae946a543"          # 利益の通貨（6 桁）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
P_TRI = "0xa0d3911349e701a1f49c1ba2dda34b4ce9636569"         # frxUSD(0) / frxETH(1) / WFRAX(2)、番号は uint256
# Hop = (プール, 種類（0 は番号が int128、1 は uint256）, i, j, 受け取る通貨)
ETH_OUT = (P_TRI, 1, 1, 0, FRXUSD)
PAYOUT = ("0xa8eb7b41fe8df7ea3de982397ad183721784d987", 0, 0, 1, USDC)      # 残った frxUSD → USDC（12-24 に 100 → 100.40）
MARKETS = {     # 組 → (名前, 担保 → frxUSD の道)
    "0x8eda613ec96992d3c42bcd9ac2ae58a92929ceb2": ("WFRAX", [(P_TRI, 1, 2, 0, FRXUSD)]),
    "0x4f968317721b9c300afbff3fd37365637318271d": ("sfrxETH", [("0xf2f426fe123de7b769b2d4f8c911512f065225d3", 0, 1, 0, FRXETH), ETH_OUT]),
    "0x19031d9104d6242da19cc2ae0d29e60f2e37e426": ("ezETH", [("0x6e9b6660b94fa74a8087d7ee14dc28698249d242", 0, 0, 1, FRXETH), ETH_OUT]),
    "0x032578d99b1070682a5e171012be1756a50a17d4": ("FXB2026", [("0xbc3705b2bfd42d38e8fa2c8efdc3fdda645c3b2a", 0, 1, 0, FRXUSD)]),
    "0x3e92765ee2b009b104a8a7baf3759b159c19aba1": ("FXB2029", [("0xee454138083b9b9714cac3c7cf12560248d76d6b", 0, 1, 0, FRXUSD)]),
    "0x1b48c9595385f1780d7be1ab57f8eacfea3a5ce5": ("FXB2025", [("0x63d64a76c2d616676cbac3068d3c6548f8485314", 0, 1, 0, FRXUSD)]),
}
SEEDS = {       # 12-24 に記録から見つけた借り手（全員ではない。残りは look_back が集める）
    "0x8eda613ec96992d3c42bcd9ac2ae58a92929ceb2": (        # WFRAX
        "0xffcc796285e3abf8051cb418028117d9fa92f501",
        "0xd37dfc0f67ad030f7cd7474c8a8c6a9cf4351adf",
        "0xcbeca5bde68ab1eab8e3a0892cbbe7968de71bb5",
        "0x4a0904e50d759a9d70db078a2249ce638caeaa2e",
        "0x29ee18471625824a5f83ac199d0a52579929f0ab",
        "0xa7bf8f67045ef716ee87ded1faadff10f226c02d",
        "0xc07fa7d4140422e6be25de28bb4bf909bb3fdd22",
        "0x28a0e6e6c0341ccbd5bea50e1511c003a6a0b015",
        "0xc16637fdf1dd91ddc98b70ab732aca9895d49a5c",
        "0x034f978581617fcabb75bfbe697d2230a3285437",
    ),
    "0x4f968317721b9c300afbff3fd37365637318271d": (        # sfrxETH
        "0xff6a37c2fb94c3fb47cbeab8053722084c546a32",
        "0x31ca06f88438decf247dd25695d53cbe2ac539f4",
        "0xc9cb54f65469aba8ae45c67e1355cf1ff213fe33",
        "0xf0ab950ce2dbc6af4bff3d9bdcb82e634aafd6e0",
        "0x3f3b9b0f14def5817a61437ccb25ccbbd4853ffd",
        "0x8074ed7aea09a7f371af44dabd4de6c42839929b",
        "0x1d8ac69ed56f6dbd336e949fe9a8b6b1f7b6f076",
        "0xa7bf8f67045ef716ee87ded1faadff10f226c02d",
        "0xa06b4f71b94ec6b59e0633c015772d3f1efdf7ca",
    ),
    "0x19031d9104d6242da19cc2ae0d29e60f2e37e426": (        # ezETH
        "0xbfb6260b8f3dd89e419d7312c67164c198957191",
        "0xe4f69f4fdc322b8d55624423f113aa9c07d8e1e4",
    ),
    "0x032578d99b1070682a5e171012be1756a50a17d4": (        # FXB26
        "0x2066a3d7ac72eb573a3565c51feed5eb446ba6d5",
        "0x8db98764ada29b55a23f7a8cb07be6f74f0d0e75",
        "0xbb852c40eeefc464d613456238c9c125a835c754",
        "0xcedc112e98ad03a8684c5a4dccb5b5938e31d30c",
        "0xadece7ed035bd94e7110537048a22ae37a1bcd68",
    ),
    "0x3e92765ee2b009b104a8a7baf3759b159c19aba1": (        # FXB29（12-24 09:05 に直した look_back を research レーンで回して見つけた 8 人。上の sfrxETH の後ろ 3 人・FXB26 の後ろ 4 人も同じ）
        "0xe531b4ae572b4ad14a83d873c7a0f1eb22e2f6c4",
        "0x2e8fba7125cfad75b8bc750832b06acae9729b16",
        "0x29f08b038392be4b491f548e24924e2abccebfac",
        "0x30432a286eeb8500b3c74acb338a61cbfedf6b1b",
        "0xc6ef452b0de9e95ccb153c2a5a7a90154aab3419",
        "0x8b846dbee489686d983d56781a6d06fe319b244b",
        "0x995a4c9db57e69d3b12b1c9e38c610b1345baa0d",
        "0x8301a2c86615edf08d8980eccca8287322423390",
    ),
}
SEED_BLOCK = 45_622_000      # 新しい側の記録はここから。これより前の借り手は種とさかのぼり（look_back）で集める

DRY_ADDR = "0x00000000000000000000000000000000000fb2af"      # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18, ONE = 10 ** 18, 100_000
MIN_NET_USD = 0.05
MIN_DEBT = E18                                               # 1 frxUSD より小さい借金は見ない
GAS_FALLBACK, SIM_GAS = 900_000, 4_000_000                   # 相手の受領書は 82.7 万ガス
L1_FEE_USD = 0.002                                           # OP 型の L1 の手数料の見積もり（未測定）
NEAR = 0.999                                                 # 割合が上限のこの倍率から liquidate(0) で聞く
SIZES = (1, 0.8, 0.65, 0.5, 0.35, 0.22, 0.12, 0.05)          # 返せる最大に対する割合
MAX_OPEN, TRIES = 4, 3
RESEND_BLOCKS = 150                                          # 約 5 分
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 4000, 250, 2, 6
AGAIN_LAG = 900                                              # 空の答えを返す提供元があるので、30 分遅れで同じ区間をもう 1 度読む
BACK_SEC, BACK_CALLS, COVER_OK, SEEK_LOGS = 6, 15, 0.995, 900
MC_CHUNK = 80
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


HOP = "(address,uint8,uint8,uint8,address)"
JOB = f"(address,address,uint128,uint256,{HOP}[],{HOP})"
S_TAKE = sel(f"take({JOB},uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_LIQ = sel("liquidate(uint128,uint256,address)")
S_BAL = sel("balanceOf(address)")
S_SHARES, S_COLL = sel("userBorrowShares(address)"), sel("userCollateralBalance(address)")
S_DY = (sel("get_dy(int128,int128,uint256)"), sel("get_dy(uint256,uint256,uint256)"))
HEAD = [sel(s) for s in ("updateExchangeRate()", "previewAddInterest()", "maxLTV()", "dirtyLiquidationFee()", "cleanLiquidationFee()", "protocolLiquidationFee()")]
T_LIQ = "0x" + kec(b"Liquidate(address,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
T_BORROW = "0x" + kec(b"BorrowAsset(address,address,uint256,uint256)").hex()
T_REPAY = "0x" + kec(b"RepayAsset(address,address,uint256,uint256)").hex()      # 払った人・借り手の順（借り手は 2 番目）


class RpcError(RuntimeError):
    def __init__(self, err):
        super().__init__(json.dumps(err)[:300])
        self.err = err if isinstance(err, dict) else {}

    @property
    def data(self):
        d = self.err.get("data")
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
    if "range" in m or "too many results" in m or "limit exceeded" in m or "too many blocks" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


REVERTS = {sel("SwapShort(uint256,uint256)"): "sim_negative", sel("NotEnoughProfit(uint256,uint256)"): "sim_negative",
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route", sel("BorrowerSolvent()"): "same_state"}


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
    """[(番地, bytes)] → [(成否, 戻り値)]。"""
    out = []
    for k in range(0, len(calls), MC_CHUNK):
        part = calls[k:k + MC_CHUNK]
        data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in part]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
        # まとめ読みの契約ができる前のブロックは空
        out += [(False, b"")] * len(part) if raw == "0x" else [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def owed(mk, shares):
    """持ち分 → 借金（切り上げ。契約と同じ）。"""
    return -(-shares * mk["tb"] // mk["ts"]) if mk["ts"] else 0


def standing(mk, pair, who, shares, coll):
    """→ [組, 借り手, 持ち分, 借金, 担保, 割合（10 万分のいくつ）]"""
    debt = owed(mk, shares)
    return [pair, who, shares, debt, coll, debt * mk["ex"] // E18 * ONE // coll if coll else 0]


# もう 1 つの借り先の深さ（測るだけ。契約はまだ Vault からしか借りない）。12-24：Vault の frxUSD は 560 枚で、FXB2026 の 7.25 万・sfrxETH の 6.1 万の
# 借り手が割れても 1% も取れない。dUSD は手数料 0 のフラッシュ発行ができ（fb_liq_dlend_frax で確認）、dUSD → sfrxUSD（Curve）→ frxUSD（窓口）で
# 1 万枚を往復 約 0.14% の目減りで用意できた。ここではその額と目減りを 10 分に 1 回読んで結果に残す。
DUSD_SFRX = "0x5ecfa6940a33a2dad5c473896452f018c6c04577"        # Curve：dUSD(0・6 桁) / sfrxUSD(1)
FRX_WINDOW = "0xbfc4d34db83553725ec6c768da71d2d9c1456b55"       # frxUSD ⇔ sfrxUSD の窓口（previewRedeem・previewDeposit）
ALT_SIZES, ALT_SEC = (2_000, 10_000, 15_000), 600


def alt_source(state, now):
    """dUSD を n 枚フラッシュ発行したときに手に入る frxUSD と、同じ道を戻したときの dUSD の目減り。[[n, frxUSD, 目減り]]。読めなければ前の値。"""
    old = state.get("alt") or {}
    if now - old.get("t", 0) < ALT_SEC:
        return old.get("rows")
    one = lambda to, data: (lambda r: num(r[1]) if r[0] and len(r[1]) >= 32 else 0)(multi([(to, data)])[0])
    rows = []
    for n in ALT_SIZES:
        sfrx = one(DUSD_SFRX, S_DY[0] + word(0) + word(1) + word(n * 10 ** 6))
        frx = one(FRX_WINDOW, sel("previewRedeem(uint256)") + word(sfrx)) if sfrx else 0
        back = one(FRX_WINDOW, sel("previewDeposit(uint256)") + word(frx)) if frx else 0
        dusd = one(DUSD_SFRX, S_DY[0] + word(1) + word(0) + word(back)) if back else 0
        rows.append([n, round(frx / 1e18, 2), round(n - dusd / 1e6, 2) if dusd else None])      # 読めない・戻せない額は None
    state["alt"] = {"t": now, "rows": rows}
    return rows


def look(who, block="latest"):
    """{組: [借り手]} → ({組: 市場}, 借り手の行, Vault の frxUSD, FRAX の値段（ドル）)。"""
    pairs = list(who)
    r = multi([(p, s) for p in pairs for s in HEAD] + [(FRXUSD, S_BAL + pad(VAULT)), (P_TRI, S_DY[1] + word(2) + word(0) + word(E18))], block)
    mks = {}
    for k, p in enumerate(pairs):
        h = r[len(HEAD) * k:len(HEAD) * (k + 1)]
        if not all(ok for ok, _ in h) or len(h[1][1]) < 12 * 32:
            raise RuntimeError("貸し借りの契約が読めない " + p)
        mks[p] = {"ex": num(h[0][1], 1), "rate": num(h[1][1], 6), "tb": num(h[1][1], 10), "ts": num(h[1][1], 11),
                  "max": num(h[2][1]), "dirty": num(h[3][1]), "clean": num(h[4][1]), "proto": num(h[5][1])}
    if not r[-2][0] or not r[-1][0]:
        raise RuntimeError("借り先か売り場が読めない")
    flat = [(p, a) for p in pairs for a in who[p]]
    b = multi([c for p, a in flat for c in ((p, S_SHARES + pad(a)), (p, S_COLL + pad(a)))], block) if flat else []
    if not all(ok and len(x) >= 32 for ok, x in b):
        raise RuntimeError("借り手が読めない")
    rows = [standing(mks[p], p, a, num(b[2 * k][1]), num(b[2 * k + 1][1])) for k, (p, a) in enumerate(flat)]
    return mks, rows, num(r[-2][1]), num(r[-1][1]) / 1e18


def liquidatable(rows, block="latest"):
    """liquidate(0, 期限, 借り手) が通る人の行。持ち分 0 なので、お金も承認も要らない。"""
    if not rows:
        return []
    r = multi([(x[0], S_LIQ + word(0) + word(2 ** 64) + pad(x[1])) for x in rows], block)
    return [x for x, (ok, b) in zip(rows, r) if ok and len(b) >= 32]


# ---------- 案 ----------

def seized(mk, debt, coll):
    """借金 debt を返して受け取る担保（貸し手側の取り分を引いた後）。"""
    base = debt * mk["ex"] // E18
    want = base * (ONE + mk["clean"]) // ONE
    if want < coll:
        want = base * (ONE + mk["dirty"]) // ONE
    want = min(want, coll)
    return want - want * mk["proto"] // ONE


def plans(mk, row, cash, block="latest"):
    """借り手 1 人 → [(見込みの利益（frxUSD）, 返す持ち分, 返す額)]。返す大きさごとに売り場へ聞き、利益の大きい順。"""
    pair, _, shares, debt, coll, _ = row
    top = min(debt, cash * 998 // 1000)
    if top <= 0 or not coll:
        return []
    parts = list(dict.fromkeys(min(shares, max(1, shares * int(top * f) // debt)) for f in SIZES))
    pays = [owed(mk, s) for s in parts]
    amts = [seized(mk, x * mk["tb"] // mk["ts"], coll) for x in parts]                 # 受け取りの計算だけは切り捨て（契約と同じ）
    for pool, kind, i, j, _ in MARKETS[pair][1]:
        r = multi([(pool, S_DY[kind] + word(i) + word(j) + word(a)) for a in amts], block)
        amts = [num(b) if a and ok and len(b) >= 32 else 0 for a, (ok, b) in zip(amts, r)]
    return sorted(((a - p, s, p) for a, s, p in zip(amts, parts, pays) if a), reverse=True)


def take_data(row, plan, min_profit):
    """本番で送るときと同じ calldata。借りる額は、次のブロックまでの利息のために少しだけ多くする（余りはそのまま返る）。"""
    _, part, pay = plan
    return S_TAKE + encode([JOB, "uint256"], [(row[0], row[1], part, pay * 100_001 // 100_000 + 1000, MARKETS[row[0]][1], PAYOUT), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・vault・payoutToken は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(VAULT), w(2): w(USDC)}}}


def simulate(row, plan, frax_usd, gas_price, block="latest", extra=None):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。extra は試しのときだけの上書き。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(row, plan, 0).hex(), "gas": hex(SIM_GAS)}
    over = {**dry_override(), **(extra or {})}
    profit = int(rpc("eth_call", [tx, tag(block), over], 30), 16)
    out = {"market": MARKETS[row[0]][0], "who": row[1], "repay": round(plan[2] / 1e18, 4), "expect_frxusd": round(plan[0] / 1e18, 4), "profit_raw": profit}
    try:
        gas = int(rpc("eth_estimateGas", [tx, tag(block), over], 30), 16)
    except Exception:  # noqa: BLE001
        gas, out["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / 1e18 * frax_usd + L1_FEE_USD
    out.update({"gas": gas, "cost_raw": int(cost * 1e6), "gas_usd": round(cost, 6), "net_usd": round(profit / 1e6 - cost, 6)})
    return out


def best_of(mk, row, cash, frax_usd, gas_price, block="latest", extra=None):
    """見込みの良い案から順に試し、最初に通ったもの → (行, 案)。全部だめなら (None, 理由)。"""
    ps = plans(mk, row, cash, block)
    if not ps:
        return None, "no_route"
    why = "sim_negative"
    for p in [x for x in ps if x[0] > 0][:TRIES]:
        try:
            return simulate(row, p, frax_usd, gas_price, block, extra), p
        except RpcError as e:
            why = classify(e)
            if why == "same_state" or why.startswith("rpc_"):
                break
    return None, why


def min_profit_for(row):
    """契約に渡す最低利益（USDC）：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    return min(max(row["profit_raw"] // 2, row["cost_raw"] * 3 // 2), row["profit_raw"])


# ---------- 記録から借り手と、取られた清算を読む ----------

def read_logs(state, frm, to, pairs=None):
    """借りた人を一覧に足し、清算の記録を返す。断られたら例外。"""
    logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": pairs or list(MARKETS), "topics": [[T_BORROW, T_LIQ, T_REPAY]]}], 30) or []
    liqs = []
    for lg in logs:
        # 借りた・清算されたは 1 番目が借り手、返したは 2 番目。返した記録も読む：一部だけ返した人は、借りた記録まで下らなくても見つかる
        # （12-24：FXB2026 の変わり目 4 つのうち 3 つは返済だけだった）。
        k = 2 if lg["topics"][0] == T_REPAY and len(lg["topics"]) > 2 else 1
        p, a = lg["address"].lower(), "0x" + lg["topics"][k][-40:].lower()
        if p in MARKETS and a not in state["who"][p]:
            state["who"][p].append(a)
        if p in MARKETS and lg["topics"][0] == T_LIQ:
            liqs.append(lg)
    return liqs


def scan(state, res, head):
    """新しい側の記録。断られた区間は飛ばさず、幅を半分にして次の回に読み直す。"""
    takes, last = [], head - LOG_LAG
    for key, end in (("fwd", last), ("again", last - AGAIN_LAG)):
        state.setdefault(key, SEED_BLOCK)
        for _ in range(FWD_CHUNKS):
            frm, width = state[key], state.get("chunk", LOG_CHUNK)
            to = min(frm + width - 1, end)
            if to < frm or (key == "again" and to - frm + 1 < min(width, AGAIN_LAG)):      # 読み直しは、たまってから 1 回で読む
                break
            try:
                takes += read_logs(state, frm, to)
            except Exception as e:  # noqa: BLE001
                fail(res, rpc_kind(e), "logs:" + str(e)[:120])
                state["chunk"] = max(MIN_CHUNK, width // 2)
                break
            state[key] = to + 1
            state["chunk"] = min(LOG_CHUNK, width + MIN_CHUNK)
    return takes


class Unread(RuntimeError):
    """1 つの市場だけが読めなかった。"""


def sums(pair, block):
    """そのブロックの借金の持ち分の合計。だれかが借りる・返すと変わる。契約ができる前は 0。
    読めなかったときは Unread（12-27：これも 0 と答えていて、その市場は二度と探さなかった）。"""
    ok, b = multi([(pair, sel("totalBorrow()"))], block)[0]
    if not ok and rpc("eth_getCode", [pair, tag(block)]) != "0x":
        raise Unread("借金の合計が読めない " + pair)
    return num(b, 1) if ok and len(b) >= 64 else 0


def look_back(state, res):
    """古い借り手を、新しい方からさかのぼって集める。合計が変わった所だけを二分して探し、その狭い範囲の記録だけを読む。
    見えている持ち分が合計の 99.5% に届いた市場は止める。seek[組] = {hi, sig, lo, step}：hi より上は調べ終わり。"""
    t0, n = time.time(), 0
    # 見えていない借金（frxUSD）の多い組から。12-24：並び順だと WFRAX（残り 2.8%）が枠を使い切り、FXB2026（8.27 万・見えている分 0）など
    # 5 組が 145 回のあいだ 1 歩も進まなかった（借金 17.8 万のうち 11.5 万が見えないまま）。
    hidden = state.get("hidden", {})
    for pair in sorted(MARKETS, key=lambda p: -hidden.get(p, 0)):
        if state.get("cover", {}).get(pair, 0) >= COVER_OK:
            continue
        sk = state.setdefault("seek", {}).setdefault(pair, {"hi": SEED_BLOCK, "sig": None, "lo": None, "step": 50_000})
        if sk["sig"] == 0 and not sk.get("zero"):               # 12-27：前の版が読めずに 0 と書いた市場かもしれないので、1 回だけ確かめ直す
            sk["sig"] = None
        while n < BACK_CALLS and time.time() - t0 < BACK_SEC and sk["hi"] > 0 and sk["sig"] != 0:
            n += 1
            try:
                if sk["sig"] is None:
                    sk["sig"] = sums(pair, sk["hi"])
                    sk["zero"] = sk["sig"] == 0
                elif sk["lo"] is None:                          # 変わっていない間は、幅を倍にして下る
                    b = max(0, sk["hi"] - sk["step"])
                    if sums(pair, b) == sk["sig"]:
                        sk.update({"hi": b, "step": min(sk["step"] * 2, 4_000_000)})
                    else:
                        sk["lo"] = b
                elif sk["hi"] - sk["lo"] > SEEK_LOGS:           # 新しい方の変わり目へ寄せる
                    b = (sk["hi"] + sk["lo"]) // 2
                    sk["hi" if sums(pair, b) == sk["sig"] else "lo"] = b
                else:
                    read_logs(state, sk["lo"] + 1, sk["hi"], [pair])
                    state["found"] = state.get("found", 0) + 1
                    sk.update({"hi": sk["lo"], "sig": None, "lo": None, "step": 4 * SEEK_LOGS})
            except Unread as e:                                 # この市場は次の回に読み直す。ほかの市場は続ける
                fail(res, "rpc_denied", "seek:" + str(e)[:120])
                break
            except Exception as e:  # noqa: BLE001
                fail(res, rpc_kind(e), "seek:" + str(e)[:120])
                return


def study(state, res, logs, head):
    """取られた清算を 1 つ前のブロックの状態で再現して、先に見えていたかを残す。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep, done = state.setdefault("replay_cum", {}), state.setdefault("done", [])
    for lg in logs:
        key = f"{lg['transactionHash']}:{int(lg.get('logIndex', '0x0'), 16)}"
        if key in done:                        # 読み直しで 2 度目に見えたもの
            continue
        done.append(key)
        pair, who, blk, d = lg["address"].lower(), "0x" + lg["topics"][1][-40:].lower(), int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
        row = {"market": MARKETS[pair][0], "block": blk, "tx": lg["transactionHash"], "who": who, "repay": round(num(d, 2) / 1e18, 6),
               "index": int(lg.get("transactionIndex", "0x0"), 16)}
        if num(d, 2) < MIN_DEBT:
            row["result"] = "dust"             # 塵は競争に数えない
        else:
            seen = [e for e in state.get("episodes", []) if e["who"] == who and e["pair"] == pair and e["block"] < blk <= e.get("gone_block", blk) + 1]
            row["race"] = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
            cum[row["race"]] += 1
            if row["race"] == "lost_race":
                fail(res, "race_lost")
            try:
                mks, rows, cash, usd = look({pair: [who]}, blk - 1)
                if not liquidatable(rows, blk - 1):
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ清算できなかった
                else:
                    base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                    r, why = best_of(mks[pair], rows[0], cash, usd, base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row["net_usd"] = r["net_usd"]
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]
    state["done"] = done[-300:]


# ---------- 1 回 ----------

def once(state, res, head):
    t0 = time.time()
    mks, rows, cash, usd = look(state["who"])
    live = [r for r in rows if r[3] >= MIN_DEBT]
    state["cover"], book = {}, {}
    for p, mk in mks.items():
        mine = [r for r in rows if r[0] == p]
        state["cover"][p] = round(sum(r[2] for r in mine) / mk["ts"], 5) if mk["ts"] else 1.0
        state.setdefault("hidden", {})[p] = round(mk["tb"] / 1e18 * max(0.0, 1 - state["cover"][p]), 1)      # look_back の順番に使う
        state["who"][p] = [r[1] for r in mine if r[3] >= MIN_DEBT] + [r[1] for r in mine if r[3] < MIN_DEBT][:300]     # 借金の無い人も覚えておく（また借りれば戻る）
        near = sorted((r for r in mine if r[3] >= MIN_DEBT and r[4]), key=lambda r: -r[5])
        # near：[借り手, 借金, 割れるまでの担保の値下がり（%）]
        book[MARKETS[p][0]] = {"debt": round(mk["tb"] / 1e18, 1), "cover": state["cover"][p], "debtors": sum(r[3] >= MIN_DEBT for r in mine),
                               "near": [[r[1], round(r[3] / 1e18, 2), round(100 * (1 - r[5] / mk["max"]), 2)] for r in near[:3]]}
    opens = liquidatable([r for r in live if r[4] and r[5] >= mks[r[0]]["max"] * NEAR])
    eps = state.setdefault("episodes", [])
    for e in eps:
        if "gone_block" not in e and not any(r[1] == e["who"] and r[0] == e["pair"] for r in opens):
            e["gone_block"] = head
    res.update({"head": head, "debtors": len(live), "open_now": len(opens), "vault_frxusd": round(cash / 1e18, 2), "frax_usd": round(usd, 4), "book": book,
                "hidden_debt": round(sum(state["hidden"].get(p, 0) for p in mks), 1)})      # 借り手が見つかっていない借金の合計（frxUSD）
    positive = 0
    gas_price = int(rpc("eth_gasPrice", []), 16) if opens else 0
    for r in sorted(opens, key=lambda r: -r[3])[:MAX_OPEN]:
        res["opportunities"] += 1
        row, p = best_of(mks[r[0]], r, cash, usd, gas_price)
        if row is None:
            fail(res, p)
            continue
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = {**row, "min_profit": min_profit_for(row)}
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        # 続いている同じ機会は 1 回だけ数える。一部だけ返されて閉じても、RESEND_BLOCKS の間は同じ機会とみなす
        ep = next((e for e in eps if e["who"] == r[1] and e["pair"] == r[0] and ("gone_block" not in e or head - e["gone_block"] < RESEND_BLOCKS)), None)
        if ep:
            ep.pop("gone_block", None)
            continue
        eps.append({"pair": r[0], "who": r[1], "block": head, "net_usd": row["net_usd"]})
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not opens:
        fail(res, "no_opportunity")
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 5000][-60:]
    res.update({"sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    who = state.setdefault("who", {})
    for p in MARKETS:
        who[p] = list(dict.fromkeys(who.get(p, []) + list(SEEDS.get(p, ()))))
    once(state, res, head)
    study(state, res, scan(state, res, head), head)
    look_back(state, res)
    res.update({"known": sum(map(len, who.values())), "fwd": state.get("fwd"), "found": state.get("found", 0), "seek": {MARKETS[p][0]: s["hi"] for p, s in state.get("seek", {}).items()},
                "race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-3:],
                "last_episodes": state.get("episodes", [])[-3:]})
    try:
        res["alt_source"] = alt_source(state, t0)      # [dUSD の発行額, 手に入る frxUSD, 往復の目減り（dUSD）]
    except Exception as e:  # noqa: BLE001
        res["alt_source"] = (state.get("alt") or {}).get("rows")
        res.setdefault("error_detail", []).append("alt:" + str(e)[:80])
    res["sec"] = round(time.time() - t0, 2)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# FraxlendLiquidator の実行後バイトコード（contracts/src/FraxlendLiquidator.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80634efa82b6146100645780637a4e4ecf146100945780638da5cb5b146100a9578063c0a93508146100bb578063f04f2707146100dc578063fbfa77cf146100ef575b5f80fd5b600254610077906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100a76100a2366004610d47565b610102565b005b5f54610077906001600160a01b031681565b6100ce6100c9366004610d71565b61018d565b60405190815260200161008b565b6100a76100ea366004610df2565b610681565b600154610077906001600160a01b031681565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546040516001600160a01b0390911660248201526044810182905261018990839063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506109df565b5050565b5f80546001600160a01b031633146101b8576040516330cd747160e01b815260040160405180910390fd5b600354156101d957604051633ef3337560e01b815260040160405180910390fd5b60016003556002546001600160a01b03165f6101f86020860186610ed7565b6001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa158015610233573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102579190610ef9565b90505f6102676020870187610ed7565b6001600160a01b031663c6e1c7c96040518163ffffffff1660e01b8152600401602060405180830381865afa1580156102a2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102c69190610ef9565b9050826001600160a01b0316826001600160a01b031614806102f95750826001600160a01b0316816001600160a01b0316145b806103155750816001600160a01b0316816001600160a01b0316145b8061034357506001600160a01b03831661033761014088016101208901610ed7565b6001600160a01b031614155b156103615760405163c4c321d160e01b815260040160405180910390fd5b5f61036b84610a89565b90505f61037784610a89565b90505f61038384610a89565b6040805160018082528183019092529192505f91906020808301908036833750506040805160018082528183019092529293505f92915060208083019080368337019050509050868b60600135835f815181106103e2576103e2610f28565b60200260200101835f815181106103fb576103fb610f28565b6020026020010182815250826001600160a01b03166001600160a01b0316815250505060015f9054906101000a90046001600160a01b03166001600160a01b0316635c38449e3084848f6040516020016104559190611015565b6040516020818303038152906040526040518563ffffffff1660e01b8152600401610483949392919061112e565b5f604051808303815f87803b15801561049a575f80fd5b505af11580156104ac573d5f803e3d5ffd5b505050505f6104ba88610a89565b90508481116104eb5760405163ba0e3cc360e01b815260048101829052602481018690526044015b60405180910390fd5b610510610500368e90038e0160a08f01611290565b8961050b88856112be565b610af7565b505f61051b8a610a89565b905086811161052a575f610534565b61053487826112be565b9a508b8b108061054257508a155b1561056a5760405163c7cdcdad60e01b8152600481018c9052602481018d90526044016104e2565b856105748a610a89565b11156105b95788866105858b610a89565b61058f91906112be565b604051634f6f40a360e01b81526001600160a01b03909216600483015260248201526044016104e2565b846105c389610a89565b11156105d45787856105858a610a89565b5f6003819055546040516001600160a01b039091166024820152604481018c9052610609908b9063a9059cbb90606401610158565b61061960408e0160208f01610ed7565b6001600160a01b031661062f60208f018f610ed7565b6001600160a01b03167f36636ee55a9e76f93536d68c7939ad1dc5a84829326cb0218d13631041f511a88d60405161066991815260200190565b60405180910390a35050505050505050505092915050565b6001546001600160a01b03163314158061069e5750600354600114155b806106aa575060018714155b156106c857604051630d84beff60e31b815260040160405180910390fd5b60026003555f6106da82840184611375565b90505f89895f8181106106ef576106ef610f28565b90506020020160208101906107049190610ed7565b90505f825f01516001600160a01b031663c6e1c7c96040518163ffffffff1660e01b8152600401602060405180830381865afa158015610746573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061076a9190610ef9565b90505f89895f81811061077f5761077f610f28565b9050602002013561078f84610a89565b61079991906112be565b90505f6107a583610a89565b90506107cd84865f01518d8d5f8181106107c1576107c1610f28565b90506020020135610cfe565b84516040808701516020880151915163721b0a4760e01b81526001600160801b0390911660048201524260248201526001600160a01b03918216604482015291169063721b0a47906064016020604051808303815f875af1158015610834573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108589190611431565b5061086784865f01515f610cfe565b5f8161087285610a89565b61087c91906112be565b9050835f5b8760800151518110156108e7576108b6886080015182815181106108a7576108a7610f28565b60200260200101518385610af7565b9250876080015181815181106108ce576108ce610f28565b6020908102919091010151608001519150600101610881565b50856001600160a01b0316816001600160a01b03161461091a5760405163c4c321d160e01b815260040160405180910390fd5b5f8b8b5f81811061092d5761092d610f28565b905060200201358e8e5f81811061094657610946610f28565b905060200201356109579190611448565b90505f8561096489610a89565b61096e91906112be565b90508181101561099b5760405163ba0e3cc360e01b815260048101829052602481018390526044016104e2565b6001546040516001600160a01b039091166024820152604481018390526109cc90899063a9059cbb90606401610158565b5050505050505050505050505050505050565b5f80836001600160a01b0316836040516109f9919061145b565b5f604051808303815f865af19150503d805f8114610a32576040519150601f19603f3d011682016040523d82523d5f602084013e610a37565b606091505b5091509150811580610a655750805115801590610a65575080806020019051810190610a639190611476565b155b15610a8357604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610acd573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610af19190611431565b92915050565b5f811580610b1a5750826001600160a01b031684608001516001600160a01b0316145b80610b2c57506001846020015160ff16115b15610b4a5760405163c4c321d160e01b815260040160405180910390fd5b5f610b5484610a89565b90505f610b648660800151610a89565b9050610b7485875f015186610cfe565b856020015160ff165f03610c1d57855160408088015160608901519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018690525f60648201526001600160a01b0390911690633df02124906084016020604051808303815f875af1158015610bf3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c179190611431565b50610cab565b855160408088015160608901519151630b68372160e31b815260ff918216600482015291166024820152604481018690525f60648201526001600160a01b0390911690635b41b908906084016020604051808303815f875af1158015610c85573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ca99190611431565b505b610cb985875f01515f610cfe565b83610cc386610a89565b610ccd90846112be565b14610cdc578461058f86610a89565b80610cea8760800151610a89565b610cf491906112be565b9695505050505050565b6040516001600160a01b038316602482015260448101829052610d2b90849063095ea7b390606401610158565b505050565b6001600160a01b0381168114610d44575f80fd5b50565b5f8060408385031215610d58575f80fd5b8235610d6381610d30565b946020939093013593505050565b5f8060408385031215610d82575f80fd5b823567ffffffffffffffff811115610d98575f80fd5b83016101408186031215610d63575f80fd5b5f8083601f840112610dba575f80fd5b50813567ffffffffffffffff811115610dd1575f80fd5b6020830191508360208260051b8501011115610deb575f80fd5b9250929050565b5f805f805f805f806080898b031215610e09575f80fd5b883567ffffffffffffffff80821115610e20575f80fd5b610e2c8c838d01610daa565b909a50985060208b0135915080821115610e44575f80fd5b610e508c838d01610daa565b909850965060408b0135915080821115610e68575f80fd5b610e748c838d01610daa565b909650945060608b0135915080821115610e8c575f80fd5b818b0191508b601f830112610e9f575f80fd5b813581811115610ead575f80fd5b8c6020828501011115610ebe575f80fd5b6020830194508093505050509295985092959890939650565b5f60208284031215610ee7575f80fd5b8135610ef281610d30565b9392505050565b5f60208284031215610f09575f80fd5b8151610ef281610d30565b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b80356001600160801b0381168114610f52575f80fd5b919050565b803560ff81168114610f52575f80fd5b8035610f7281610d30565b6001600160a01b03818116845260ff610f8d60208501610f57565b16602085015260ff610fa160408501610f57565b16604085015260ff610fb560608501610f57565b16606085015260808301359150610fcb82610d30565b808216608085015250505050565b8183526020830192505f815f5b8481101561100b57610ff88683610f67565b60a0958601959190910190600101610fe6565b5093949350505050565b602081525f823561102581610d30565b6001600160a01b039081166020848101919091528401359061104682610d30565b808216604085015250506001600160801b0361106460408501610f3c565b166060830152606083013560808301526080830135601e1984360301811261108a575f80fd5b830160208101903567ffffffffffffffff8111156110a6575f80fd5b60a0810236038213156110b7575f80fd5b61014060a08501526110ce61016085018284610fd9565b915050610ef260c0840160a08601610f67565b5f5b838110156110fb5781810151838201526020016110e3565b50505f910152565b5f815180845261111a8160208601602086016110e1565b601f01601f19169290920160200192915050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b8181101561117b57855185168352948301949183019160010161115d565b505085810360408701528751808252908201935091508087015f5b838110156111b257815185529382019390820190600101611196565b5050505082810360608401526111c88185611103565b979650505050505050565b60405160c0810167ffffffffffffffff811182821017156111f6576111f6610f14565b60405290565b5f60a0828403121561120c575f80fd5b60405160a0810181811067ffffffffffffffff8211171561122f5761122f610f14565b604052905080823561124081610d30565b815261124e60208401610f57565b602082015261125f60408401610f57565b604082015261127060608401610f57565b6060820152608083013561128381610d30565b6080919091015292915050565b5f60a082840312156112a0575f80fd5b610ef283836111fc565b634e487b7160e01b5f52601160045260245ffd5b81810381811115610af157610af16112aa565b5f82601f8301126112e0575f80fd5b8135602067ffffffffffffffff808311156112fd576112fd610f14565b604051601f19603f8560051b01168101818110838211171561132157611321610f14565b604052838152602060a09485028701810194908201925087851115611344575f80fd5b602087015b858110156113685761135b89826111fc565b8452928401928101611349565b5090979650505050505050565b5f60208284031215611385575f80fd5b813567ffffffffffffffff8082111561139c575f80fd5b9083019061014082860312156113b0575f80fd5b6113b86111d3565b82356113c381610d30565b815260208301356113d381610d30565b60208201526113e460408401610f3c565b604082015260608301356060820152608083013582811115611404575f80fd5b611410878286016112d1565b6080830152506114238660a085016111fc565b60a082015295945050505050565b5f60208284031215611441575f80fd5b5051919050565b80820180821115610af157610af16112aa565b5f825161146c8184602087016110e1565b9190910192915050565b5f60208284031215611486575f80fd5b81518015158114610ef2575f80fdfea2646970667358221220f629c550536f1451fa502d974720756333ce972e1e0464c5feb2e45bed83f78864736f6c63430008180033"
