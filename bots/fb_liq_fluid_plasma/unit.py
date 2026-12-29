"""fb_liq_fluid_plasma：Plasma（chainId 9745）の Fluid（Instadapp。金庫の工場 0x324c5dc1…、totalVaults() = 42）の金庫（T1 型 27 個）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：builder-pc（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ。形は fb_liq_fluid_poly を写し、配合の金庫（T3 型）を外し、借りる先を Aave v3 に替えた。
earner.md の 0e（まねた型は、同じ仕組みがある全部のチェーンに当てる）で、型 × チェーンの表の「Fluid Lending｜Plasma｜単位 無し」を埋めた。
期待値：値下がりの日に 1 件 真ん中 約 0.07 ドル・平均 約 2.0 ドル × 約 100 件（2026-12-04 14:48〜12-06 05:41 UTC の約 39 時間に 115 件・6 者の手残りの合計 約 232 ドル。上位 5 件で 約 185 ドル）。ふだんの日は 0 件の見込み（12-21〜12-24 の約 3 日は、読めた範囲で 0 件）。いまの値動きのある組の借金は合計 約 13 万ドルしかなく、次も小さい見込み。
うまくいっている印：vaults が 27・errors が 0。清算が起きた日に replay_cum の positive が増え、race_cum.won_race と依頼が出る。
だめな印：清算が起きた（last_takes が増えた）のに依頼が 0 で race_cum が lost_race だけ、または replay_cum が no_route・same_block ばかり。
待っている出来事：XPL・WETH・weETH・XAUt0 の値下がり。最後に見えたのは 2026-12-06 04:34 UTC（ブロック 39556017。12-06 05:41〜12-21 は見ていない＝未確認）。次は値下がりの日で、時刻は決まっていない。
まねた相手（12-24 に公開 RPC の LogLiquidate 115 件と、その受領書 115 件で確かめた。残り＝担保を売った額 − 返した額 − 借り賃。ガスは XPL）：
  契約 0x7002fdf794c1657e70d7a0b7455c80b4882b6f1c：0xe9225bcf49f036b54da7bb8d0de0039c62b6350a3cbbe627ab7d51b53ea854b7（ブロック 39448892、XPL/USDe の金庫 0x3996464c…、394.01 USDe を返し +86.80 USDe・+194.49 XPL、ガス 153.97 XPL）、
    0x98f7bc3d70c59328f1d2ff90ac383afa2504fc4a136f5f0ff62d540d9f671b09（39448802、同じ金庫、426.97 USDe を返し +59.60 USDe、ガス 77.97 XPL）
  契約 0x8ef082b199c5036fab39106adbe78c55fc7afecc（115 件中 75 件）：0xf14c9217af74a59167641ea21a7a6ba176fccf33b0e5de015f2c971919d19eb8（39450123、119.40 USDe を返し +2.89 USDe、ガス 0.0006 XPL）
  契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（27 件）：0x305602bdb6bd6cb1725dcf349a3c966877b44286b5e8c949410617986e7b1040（39449996、WETH/USDT0、59.34 USDT0 を返し +1.21 USDT0、ガス 10.71 XPL）
  型の元の勝者：Base の 0x5b9a87b84825f656a7b10249e0d8bcbf30dff686（bots/fb_liq_fluid_base）。
相手の道（受領書どおりに写した）：Aave v3 の flashLoanSimple（手数料 0.05%）→ 清算 → XPL・WETH は Uniswap v3 で USDT0 に、weETH は Fluid DEX で WETH にしてから → USDT0 と USDe は Curve（0x2d84d79c…）で替える。
相手との違い：相手は USDe を借りて利益も USDe。うちは USDT0（か WXPL・WETH）を借り、USDe を Curve で買って返す。利益が換金できるお金（USDT0・WXPL・WETH）で残るようにするため。
しくみ：vault.liquidate(debt, colPerDebt, to, absorb) は誰でも呼べる。to に 0x…dEaD を渡すと「取れる担保・返す額」を書いた取り消しになるので、
  全部の金庫を 1 回の eth_call で見られる。absorb = true は、金庫がすでに肩代わりした借金の分も含む。
速さ：12-05 の 15 ドル以上の清算を 12 件見ると、取れる状態だったのは 9 件が 1 ブロック前（約 1.2 秒）だけ、1 件が 2 ブロック前から、2 件は 1 ブロック前でもまだ。速さの勝負で、勝てる見込みは小さい（race_cum で測る。est_net_usd に勝率は入っていない）。
再現（1 つ前のブロック・この単位の計算・ガス 1 gwei）：39448892 で +94.74 USDT0、39448802 で +59.59、39449132 で +16.13、39449996 で +1.2132（相手 +1.2132）、39449992 の weETH で +0.39。
落とし穴：試算で額が出ても、金庫の借金の合計（slot 0 の 146〜209 ビット）が返す額より小さいと、桁あふれで断られる（blocked に残す）。自分で借りて合計を増やすことはしない。
見ていないもの：担保が配合の金庫（TYPE() = 20000、14 個。借金は最大でも 約 992 USDT0・2.5 WETH）と 40000 の 1 個。借金の大きい sUSDai の 2 個（990 万 USDT0・413 万 GHO）は値動きの小さい組。
やること：新しいブロックごとに全部の金庫を見る → 取れる額があれば大きさと売り道を選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスを引いてプラスなら数える。
  取られた清算は、1 つ前のブロックの状態で再現し（replay）、先に見えていたか（race）を記録する。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_fluid_plasma"
CHAIN = "plasma"
RELAY = "http://127.0.0.1:8545/paper/plasma"

FACTORY = "0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d"
POOL_AAVE = "0x925a2a7214ed92428b5b1b090f80b25700095e12"   # Aave v3 の Pool。相手もここから借りる。12-24 の残高：USDT0 2,657 万・WXPL 91 万・WETH 789（どれも flash が有効）
FLASH_BPS = 5                                              # FLASHLOAN_PREMIUM_TOTAL()（起動のたびではなく 12-24 に読んだ値。試算には本物の手数料が入る）
QUOTER = "0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455"      # Uniswap v3 の QuoterV2（factory() が下の工場と同じことを確かめた）
V3_FACTORY = "0xcb2436774c3e191c85056d248ef4260ce5f27a9d"
PRICE_POOL = "0x2a4a9a6c89f2de942c8e2938c1d8495495720a17"  # Uniswap v3 WXPL/USDT0 0.05%（ドルへの換算だけ。token0 = WXPL）
ETH_POOL = "0xce4ac514ca6a9db357cccc105b7848d7fd37445d"    # Uniswap v3 WETH/USDT0 0.3%（同上。token0 = WETH）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DEAD = "0x000000000000000000000000000000000000dead"
NATIVE = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
WETH = "0x6100e367285b01f48d07953803a2d8dca5d19873"        # ラップした native（Plasma では WXPL。名前は写し元のまま）
USDT = "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"        # USDT0
ETH = "0x9895d81bb462a195b4922ed7de0e3acd007c32cb"         # 本物の WETH
USDE = "0x5d3a1ff2b6bab83b63cd9ad0787074081a52ef34"
GHO = "0xb77e872a68c62cfc0dfb02c067ecc3da23b4bbf3"
CASH = {USDT: 6, WETH: 18, ETH: 18}                        # 借りる通貨＝利益の通貨
MIDS = (USDT, WETH, ETH)                                   # 2 段の道の中継
FEES = (100, 500, 3000)                                    # Uniswap v3 の手数料（契約の kind 0 で売れる）
DEX_FACTORY = "0x91716c4eda1fb55e84bf8b4c7085f84285c19085" # Fluid DEX の工場（kind 2）
CURVES = (("0x2d84d79c852f6842abe0304b70bbaa1506add457", USDT, USDE),   # Curve（kind 1）。(プール, coins(0), coins(1))。残高 49 万 USDT0・23 万 USDe
          ("0x1e8d78e9b3f0152d54d32904b7933f1cfe439df1", USDT, "0x211cc4dd073734da055fbf44a2b4667d5e5fe5d2"))   # USDT0・sUSDe
COIN0 = {p: a for p, a, _ in CURVES}
ETH_USD = {"v": 0.0}                                       # eth_price() が XPL の値段と一緒に読む
EVIDENCE = ("0xe9225bcf49f036b54da7bb8d0de0039c62b6350a3cbbe627ab7d51b53ea854b7", 39448892)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c9"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_POOL_USD = 1000.0                                     # これより中身の少ないプールは売り場にしない
MIN_DEBT_USD = 0.5                                         # これより小さい残りは試算しない（12-05 は 3.86 ドルを返して 0.93 ドル残った件がある。ガスはほぼ 0）
SHARES = (1.0, 0.5, 0.25, 0.1, 0.03, 0.01)                 # 取れる額のうち返す割合。売り場が浅いと小さい方が儲かる
GAS_FALLBACK, SIM_GAS = 900_000, 12_000_000
LIST_FORM = 1                                              # 一覧の形の版。変わったら 6 時間を待たずに読み直す
LIST_EVERY_SEC = 6 * 3600                                  # 金庫の一覧の読み直し
RELIST_SEC = 600                                           # 12-27：残高が読めないプールがあったときは、この秒数で読み直す
RESEND_BLOCKS = 25                                         # 約 30 秒（Plasma は 1 ブロック 約 1.2 秒）
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数
LOG_CHUNK, MIN_CHUNK = 1000, 100                          # 30 秒で約 25 ブロック進む
TIP_WEI = 10 ** 9                                          # 再現のガス価格に足すチップ（12-05 に競らずに取れた相手は 約 1 gwei）
LOG_REST_SEC = 150                                         # ログの読みを断られたら休む（相手の記録より、金庫の見張りに枠を回す。取りこぼしはせず、後で続きから読む）
LOG_LAG, LOG_TIMEOUT = 5, 12                                # ログは最新の 5 ブロック手前まで（遅れているノードが断る）。12-24 13:03：30 秒待ちで 1 回が 48 秒になっていた
LOG_ADDRS = 50                                              # rpc.plasma.to は 42 番地・5,000 ブロックを 1 回で答えた（12-24）
LOG_MAX_LAG, LOG_RESUME = 2000, 100                         # 12-24 17:00 paper-judge：読みがこれ以上遅れたら、最新の近くへ跳ぶ（跳んだ数は log.skipped に残す）。公開の口は古い範囲を断るので、一度遅れると戻れない
POLL_SEC = 1.0                                             # 次のブロックを見に行く間隔
SESSION = requests.Session()
POOL = ThreadPoolExecutor(max_workers=8)                    # 互いに待たなくてよい読み取りを同時に聞く（この中から POOL には出さない）
GAS_POOL = ThreadPoolExecutor(max_workers=3)
ROUTE_POOL = ThreadPoolExecutor(max_workers=4)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


HOP = "(address,uint8,uint8,uint8,address)"
JOB = f"(address,address,address,address,uint256,uint256,bool,{HOP}[],{HOP}[])"
S_TAKE = sel(f"take({JOB},uint256)")
S_LIQ = sel("liquidate(uint256,uint256,address,bool)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_DEXIN = sel("swapIn(bool,uint256,uint256,address)")
S_DY = sel("get_dy(int128,int128,uint256)")
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
RESULT = sel("FluidLiquidateResult(uint256,uint256)")
DEX_RESULT = sel("FluidDexSwapResult(uint256)")            # 0x…dEaD あての swapIn の取り消し＝見積もり
PANIC = bytes.fromhex("4e487b71")
T_LIQ = "0x" + kec(b"LogLiquidate(address,uint256,uint256,address)").hex()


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
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route", PANIC: "sim_revert_protocol"}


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

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def tag(b):
    return b if isinstance(b, str) else hex(b)


def multi(calls, block="latest"):
    """[(番地, bytes)] → [(通ったか, 戻り値)]。取り消しの中身も読める。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def multi_split(calls, block="latest"):
    """multi と同じ。中継の先のガスの上限を超えたら、半分ずつに分けて聞き直す。"""
    try:
        return multi(calls, block)
    except RpcError as e:
        if "out of gas" not in str(e).lower() or len(calls) == 1:
            if len(calls) == 1 and "out of gas" in str(e).lower():
                return [(False, b"")]
            raise
        k = len(calls) // 2
        return multi_split(calls[:k], block) + multi_split(calls[k:], block)


def list_vaults():
    """金庫の一覧 [番地, 担保, 返す通貨, 担保の桁, 返す通貨の桁]。配合の型（TYPE() を持つもの）は外す。"""
    n = int(rpc("eth_call", [{"to": FACTORY, "data": "0x" + sel("totalVaults()").hex()}, "latest"]), 16)
    r = multi([(FACTORY, sel("getVaultAddress(uint256)") + i.to_bytes(32, "big")) for i in range(1, n + 1)])
    al = ["0x" + b[-20:].hex() for ok, b in r if ok]
    types = multi([(a, sel("TYPE()")) for a in al])
    t1 = [a for a, (ok, b) in zip(al, types) if not (ok and len(b) >= 32)]
    out = []
    for a, (ok, b) in zip(t1, multi([(a, sel("constantsView()")) for a in t1])):
        if ok and len(b) >= 8 * 32:
            out.append([a, "0x" + b[4 * 32 + 12:5 * 32].hex(), "0x" + b[5 * 32 + 12:6 * 32].hex(), b[7 * 32 - 1], b[8 * 32 - 1]])
    return out, n


def ask(v, debt, absorb=True):
    return S_LIQ + encode(["uint256", "uint256", "address", "bool"], [debt, 0, DEAD, absorb])


def answer(b):
    """0x…dEaD あての試算の取り消し → (担保, 返す額)。取れるものが無いときは None。"""
    return decode(["uint256", "uint256"], b[4:68]) if b[:4] == RESULT and len(b) >= 68 else None


def look(vaults, block="latest", unread=None):
    """全部の金庫で、いま取れる (金庫の行, 担保, 返す額)。読めなかった金庫の番地は unread に足す（取れるものが無いときも理由が返るので、答えが空なら読めていない）。"""
    out = []
    for v, (_, b) in zip(vaults, multi([(v[0], ask(v, 10 ** 30)) for v in vaults], block)):
        if not b and unread is not None:
            unread.add(v[0])
        got = answer(b)
        if got and got[1]:
            out.append((v, got[0], got[1]))
    return out


def total_borrow(vault, block="latest"):
    """金庫の借金の合計（利息の倍率を掛ける前の数。返す額と比べるときは少し小さめに出る）。"""
    x = int(rpc("eth_getStorageAt", [vault, "0x0", tag(block)]), 16) >> 146 & (1 << 64) - 1
    return (x >> 8) << (x & 255)


def eth_price(block="latest"):
    """XPL のドル（名前は写し元のまま）。ETH のドルも一緒に読んで ETH_USD に置く。"""
    (ok, a), (ok2, b) = multi([(PRICE_POOL, sel("slot0()")), (ETH_POOL, sel("slot0()"))], block)
    if not (ok and ok2):
        raise RpcError({"message": "値段のプールが読めない"})
    ETH_USD["v"] = (int.from_bytes(b[:32], "big") / 2 ** 96) ** 2 * 1e12
    return (int.from_bytes(a[:32], "big") / 2 ** 96) ** 2 * 1e12


# ---------- 大きさと売り道 ----------

def erc(t):
    return WETH if t == NATIVE else t


def thick(pools, eth_usd, unread=None):
    """中身の薄いプールを外す（残高が読めなかったプールは残し、unread に足す）。薄いプールに大きい額の見積もりを聞くと、まとめ読みの全部が out of gas で落ちて、分けて聞き直すうちに数秒かかる（12-24）。"""
    ks = [k for k in pools if k.startswith("uni-")]
    asks = [(t, pools[k]) for k in ks for t in k.split("-")[2:]]
    bal = {}
    for i in range(0, len(asks), 200):
        part = asks[i:i + 200]
        for a, (ok, b) in zip(part, multi([(t, sel("balanceOf(address)") + pad(p)) for t, p in part])):
            bal[a] = int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else None
    lost = {p for (_, p), x in bal.items() if x is None}   # 12-27：読めなかっただけのプールを残高 0 と見て、6 時間外していた
    if unread is not None:
        unread += sorted(lost)
    unit = {USDT: 1e-6, USDE: 1 / E18, GHO: 1 / E18, WETH: eth_usd / E18, ETH: ETH_USD["v"] / E18}
    # 値段の分かる側の合計が MIN_POOL_USD 以上（Plasma の本物の売り場は片側に寄っていることがある：WETH/USDT0 は 0.68 WETH と 5,686 USDT0）
    return {k: p for k, p in pools.items() if k not in ks or p in lost or sum(bal[(t, p)] * unit[t] for t in k.split("-")[2:] if t in unit) >= MIN_POOL_USD}


def load_pools(vaults, eth_usd, unread=None):
    """使いそうな組のプールを 1 回で全部聞く → {"売り場-手数料-小さい番地-大きい番地": プール}。"""
    toks = sorted({erc(t) for v in vaults for t in v[1:3]} | set(MIDS))
    keys = [("uni", f, a, b) for i, a in enumerate(toks) for b in toks[i + 1:] if {a, b} & set(MIDS) for f in FEES]
    out = {}
    for k in range(0, len(keys), 200):
        part = keys[k:k + 200]
        r = multi([(V3_FACTORY, sel("getPool(address,address,uint24)") + pad(a) + pad(b) + f.to_bytes(32, "big")) for n, f, a, b in part])
        for (n, f, a, b), (ok, d) in zip(part, r):
            if ok and int.from_bytes(d[-20:], "big"):
                out[f"{n}-{f}-{a}-{b}"] = "0x" + d[-20:].hex()
    out = thick(out, eth_usd, unread)
    out.update(load_dexes(set(toks)))
    out.update({f"curve-0-{min(a, b)}-{max(a, b)}": p for p, a, b in CURVES if a in toks and b in toks})
    return out


def load_dexes(toks):
    """Fluid DEX の交換所のうち、両方の通貨を使うもの（native そのものを扱うものは外す）。"""
    n = int(rpc("eth_call", [{"to": DEX_FACTORY, "data": "0x" + sel("totalDexes()").hex()}, "latest"]), 16)
    ds = ["0x" + b[-20:].hex() for ok, b in multi([(DEX_FACTORY, sel("getDexAddress(uint256)") + i.to_bytes(32, "big")) for i in range(1, n + 1)]) if ok]
    out = {}
    for d, (ok, b) in zip(ds, multi([(d, sel("constantsView()")) for d in ds])):
        if ok and len(b) >= 11 * 32:
            t0, t1 = "0x" + b[9 * 32 + 12:10 * 32].hex(), "0x" + b[10 * 32 + 12:11 * 32].hex()
            if t0 in toks and t1 in toks and t0 < t1:
                out[f"fdex-0-{t0}-{t1}"] = d
    return out


def pool_of(pools, n, f, a, b):
    return pools.get(f"{n}-{f}-{min(a, b)}-{max(a, b)}")


def paths(a, b, pools):
    """a → b の候補（プールがあるものだけ、2 段まで）。[(売り場, 手数料, 次の通貨), …] の並び。段ごとに売り場が違ってよい。"""
    if a == b:
        return [()]
    one = lambda x, y: [(n, f, y) for n, f in [("fdex", 0), ("curve", 0)] + [("uni", f) for f in FEES] if pool_of(pools, n, f, x, y)]  # noqa: E731
    return [(h,) for h in one(a, b)] + [(h, g) for m in MIDS if m not in (a, b) for h in one(a, m) for g in one(m, b)]


def quote_call(pools, a, hop, x):
    """1 段の見積もりの呼び出し。"""
    n, f, t = hop
    p = pool_of(pools, n, f, a, t)
    if n == "fdex":
        return p, S_DEXIN + encode(["bool", "uint256", "uint256", "address"], [a < t, x, 0, DEAD])
    if n == "curve":
        i = 0 if COIN0[p] == a else 1
        return p, S_DY + encode(["int128", "int128", "uint256"], [i, 1 - i, x])
    return QUOTER, S_QUOTE + encode(["bytes", "uint256"], [bytes.fromhex(a[2:]) + f.to_bytes(3, "big") + bytes.fromhex(t[2:]), x])


def quote_read(hop, ok, d):
    """見積もりの答え → 受け取る量（読めなければ 0）。Fluid DEX は取り消しの中身で答える。"""
    if hop[0] == "fdex":
        return int.from_bytes(d[4:36], "big") if d[:4] == DEX_RESULT and len(d) >= 36 else 0
    return int.from_bytes(d[:32], "big") if ok and len(d) >= 32 else 0


def quote_best(pools, a, b, amounts, block="latest"):
    """額ごとに、いちばん多く受け取れる道 → [(受け取り, 道) か None]。段ごとに 1 回ずつまとめて聞く。"""
    if a == b:
        return [(x, ()) for x in amounts]
    live = {(x, p): (a, x) for x in dict.fromkeys(amounts) for p in paths(a, b, pools) if x}   # 今いる通貨と量
    best = {}
    for k in range(2):
        asks = list(dict.fromkeys((cur, p[k], amt) for (_, p), (cur, amt) in live.items()))
        if not asks:
            break
        r = multi_split([quote_call(pools, cur, h, amt) for cur, h, amt in asks], block)
        got = {q: quote_read(q[1], ok, d) for q, (ok, d) in zip(asks, r)}
        nxt = {}
        for (x, p), (cur, amt) in live.items():
            y = got[(cur, p[k], amt)]
            if y and len(p) == k + 1:
                best[x] = max(best.get(x, (0, ())), (y, p))
            elif y:
                nxt[(x, p)] = (p[k][2], y)
        live = nxt
    return [best.get(x) for x in amounts]


def quote_buy(pools, fl, debt, wants, block="latest"):
    """返す通貨を wants ずつ買う案 → [(渡す額, 届く額, 道) か None]。渡す額は逆向きの見積もりで決め、道と届く額は買う向きの見積もりで出す
    （12-27：逆向きだけで選ぶと、買いたい通貨がほとんど無いプールに当たり、上位 3 案が全部取り消しになりうる。fb_liq_fluid_base と同じ直し）。"""
    back = quote_best(pools, debt, fl, wants, block)
    costs = [q[0] if q else 0 for q in back]
    if not any(costs):
        return [None] * len(wants)
    out = []
    for x, c, q in zip(wants, costs, quote_best(pools, fl, debt, [c or 1 for c in costs], block)):
        if not c or not q or not q[0]:
            out.append(None)
            continue
        part = min(1.0, x / q[0]) * 0.999      # 要る額より少しだけ少なく買う。余らせない
        out.append((int(c * part), int(q[0] * part), q[1]))
    return out


def hops(a, path, pools):
    """売り道を契約の形に。"""
    out = []
    for n, f, t in path:
        p = pool_of(pools, n, f, a, t)
        if n == "fdex":
            out.append((p, 2, int(a < t), 0, t))
        elif n == "curve":
            i = 0 if COIN0[p] == a else 1
            out.append((p, 1, i, 1 - i, t))
        else:
            out.append((p, 0, 0, 0, t))
        a = t
    return out


def usd(tok, amt, eth_usd):
    return amt / 10 ** CASH[tok] * {WETH: eth_usd, ETH: ETH_USD["v"]}.get(tok, 1.0)


def debt_usd(v, amt, eth_usd):
    """返す額のだいたいのドル。小さい残りを外す目安だけ。"""
    return amt / 10 ** v[4] * {WETH: eth_usd, ETH: ETH_USD["v"]}.get(erc(v[2]), 1.0)


def plan(state, v, avail, eth_usd, block="latest"):
    """大きさごとの案 → [(見込みの利益ドル, 借りる通貨, 借りる額, 入りの段, 出の段)]。良い順。"""
    debt, col, pools = erc(v[2]), erc(v[1]), state["pools"]
    sizes = [int(avail * s) for s in SHARES]
    r = multi([(v[0], ask(v, x)) for x in sizes], block)
    got = [answer(b) for _, b in r]
    rows = [(x, g[0]) for x, g in zip(sizes, got) if g and g[1] and g[0]]
    if not rows:
        return []
    out = []
    for fl in ([debt] if debt in CASH else list(CASH)):
        sell = ROUTE_POOL.submit(quote_best, pools, col, fl, [c for _, c in rows], block)
        buy = None if fl == debt else ROUTE_POOL.submit(quote_buy, pools, fl, debt, [x for x, _ in rows], block)
        out.append((fl, sell, buy))
    plans = []
    for fl, sell, buy in out:
        for k, ((x, _), b) in enumerate(zip(rows, sell.result())):
            if not b:
                continue
            cost, share, rin = x, 1.0, []      # cost ＝ 借りる額
            if buy:
                if not buy.result()[k]:
                    continue
                cost, bought, path = buy.result()[k]
                share, rin = min(1.0, bought / x), hops(fl, path, pools)      # 買えた分だけ返せて、担保もその割合で届く
            if cost > 0:
                plans.append((usd(fl, int(b[0] * share) - cost * (10000 + FLASH_BPS) // 10000, eth_usd), fl, cost, rin, hops(col, b[1], pools)))
    return sorted(plans, key=lambda o: -o[0])


def take_data(v, p, min_profit):
    """本番で送るのと同じ calldata。p は plan() の案。"""
    _, fl, amt, rin, rout = p
    return S_TAKE + encode([JOB, "uint256"], [(v[0], v[2], v[1], fl, amt, 0, True, rin, rout), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・pool・weth は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(POOL_AAVE), w(2): w(WETH)}}}


def simulate(v, p, eth_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    fl, amt = p[1:3]
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(v, p, 0).hex()}
    est = GAS_POOL.submit(rpc, "eth_estimateGas", [tx, tag(block), dry_override()], 30)
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    row = {"vault": v[0], "flash": fl, "amount": amt, "profit_raw": profit, "profit_usd": round(usd(fl, profit, eth_usd), 4)}
    try:
        gas = int(est.result(), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / E18 * eth_usd
    row.update({"gas": gas, "gas_usd": round(cost, 4), "net_usd": round(row["profit_usd"] - cost, 4)})
    return row


def best_of(state, res, v, avail, eth_usd, gas_price, block="latest"):
    """案を良い順に 3 つまで動かし、純益がいちばん大きいもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    why, best = "no_route", None
    runs = [(p, POOL.submit(simulate, v, p, eth_usd, gas_price, block)) for p in plan(state, v, avail, eth_usd, block)[:3]]
    for p, f in runs:
        try:
            row = f.result()
        except RpcError as e:
            why = classify(e)
            continue
        if best is None or row["net_usd"] > best[0]["net_usd"]:
            best = (row, p)
    return best or (None, why)


# ---------- 相手と見比べる ----------

def study(state, res, head, eth_usd):
    """取られた清算を読む。1 つ前のブロックの状態で再現し、先に見えていたかを残す。"""
    tip = head - LOG_LAG
    state.setdefault("fwd", max(0, tip - LOG_RESUME))
    if tip - state["fwd"] > LOG_MAX_LAG:       # 古い範囲は断られ続け、1 つ前のブロックの再現もできない。飛ばした分は「見ていない」と数える
        state["log_skipped"] = state.get("log_skipped", 0) + tip - LOG_RESUME - state["fwd"]
        state["fwd"] = tip - LOG_RESUME
        state.pop("log_part", None)
    res["log"] = {"lag": tip - state["fwd"], "skipped": state.get("log_skipped", 0)}
    part = state.get("log_part")               # 前の回に読めた番地の分。続きから読む
    frm, to = state["fwd"], part["to"] if part else min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to or time.time() < state.get("log_rest", 0):
        return
    try:
        addrs = [v[0] for v in state["vaults"]]
        if not part or part["addrs"] != addrs:
            part = {"to": to, "i": 0, "logs": [], "addrs": addrs}
        for i in range(part["i"], len(addrs), LOG_ADDRS):      # 途中で断られたら、この範囲の残りの番地だけを次の回に読む（取りこぼさない）
            part["logs"] += rpc("eth_getLogs", [{"address": addrs[i:i + LOG_ADDRS], "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], LOG_TIMEOUT) or []
            part["i"] = i + LOG_ADDRS
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        fail(res, k, "logs:" + str(e)[:120])
        state["log_rest"] = time.time() + LOG_REST_SEC
        state["log_part"] = part
        if k == "rpc_range":
            state.pop("log_part", None)
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
    state.pop("log_part", None)
    logs = sorted(part["logs"], key=lambda x: int(x["blockNumber"], 16))
    state["fwd"] = to + 1
    known = {v[0]: v for v in state["vaults"]}
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for lg in logs:
        a, blk = lg["address"].lower(), int(lg["blockNumber"], 16)
        d = lg["data"][2:]
        row = {"block": blk, "tx": lg["transactionHash"], "vault": a[:10], "by": "0x" + d[24:32], "debt_raw": int(d[128:192], 16)}
        if a not in known:
            row["result"] = "other_type"       # 配合の持ち分を扱う型。この契約では取れない
        else:
            seen = [e for e in state.get("episodes", []) if e["vault"] == a and e["block"] < blk <= e.get("gone_block", blk) + 1]
            k = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
            cum[k] += 1
            row["race"] = k
            if k == "lost_race":
                fail(res, "race_lost")
            try:
                op = [o for o in look([known[a]], blk - 1)]
                if not op:
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ取れなかった
                else:
                    base = TIP_WEI + int(rpc("eth_getBlockByNumber", [hex(blk), False]).get("baseFeePerGas") or "0x0", 16)
                    r, why = best_of(state, res, known[a], op[0][2], eth_usd, base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row.update({"net_usd": r["net_usd"], "gas": r["gas"]})
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。"""
    t0 = time.time()
    unread = set()
    opens = look(state["vaults"], unread=unread)
    eps = state.setdefault("episodes", [])
    now = {v[0] for v, _, _ in opens} | unread             # 12-27：読めなかっただけの金庫は「終わった」にしない（次に読めたとき、同じ機会の依頼とプラスがもう 1 回出ていた）
    for e in eps:
        if "gone_block" not in e and e["vault"] not in now:
            e["gone_block"] = head
    eth_usd = res.get("eth_usd") or eth_price()
    res["eth_usd"] = eth_usd                   # 12-27：丸めるのは最後の表示だけ（0.014 ドルの XPL を 2 桁に丸めた値を、次のブロックと再現のガス代に使っていた）
    big = [(v, c, d) for v, c, d in opens if debt_usd(v, d, eth_usd) >= MIN_DEBT_USD]
    res.update({"head": head, "open_now": len(opens), "big_now": len(big)})
    blocked, positive = [], 0
    gas_price = None
    for v, _, d in big:
        ask_gas = None if gas_price else POOL.submit(rpc, "eth_gasPrice", [])
        tot = total_borrow(v[0])
        room = min(d, tot * 98 // 100)         # 合計を超えて返そうとすると金庫が断る
        if debt_usd(v, room, eth_usd) < MIN_DEBT_USD:
            blocked.append({"vault": v[0], "debt_raw": str(d), "total_borrow_raw": str(tot)})
            continue
        gas_price = gas_price or int(ask_gas.result(), 16)
        res["opportunities"] += 1
        row, p = best_of(state, res, v, room, eth_usd, gas_price)
        if row is None:
            fail(res, p)
            continue
        res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        floor = max(row["profit_raw"] // 2, int(1.5 * row["gas_usd"] / max(row["profit_usd"], 1e-9) * row["profit_raw"]))
        ep = next((e for e in eps if e["vault"] == v[0] and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Fluid の清算 {v[0][:10]} 純益 {row['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(v, p, min(floor, row["profit_raw"])).hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"vault": v[0], "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_block": head})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not big:
        fail(res, "no_opportunity")
    elif len(blocked) == len(big):
        fail(res, "same_state")
    state["episodes"] = eps[-40:]
    res.update({"blocked": blocked[:5], "sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if state.get("list_form") != LIST_FORM or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        state["vaults"], state["n_all"] = list_vaults()
        res["eth_usd"] = eth_price()
        unread = []
        state["pools"] = load_pools(state["vaults"], res["eth_usd"], unread)
        state["list_t"], state["list_form"] = t0 - (LIST_EVERY_SEC - RELIST_SEC if unread else 0), LIST_FORM
    res.update({"vaults": len(state["vaults"]), "vaults_all": state["n_all"], "pools": len(state["pools"]), "looks": 0})
    while True:
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents"):
            break                              # 依頼が出たら、すぐ送る係に渡す
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(POLL_SEC)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        study(state, res, head, res["eth_usd"])
    res.update({"eth_usd": round(res["eth_usd"], 6), "race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# FluidLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_fluid_plasma.pyが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610071575f3560e01c80636ef270ae1161004c5780636ef270ae146101065780637a4e4ecf146101335780638da5cb5b14610154578063fa461e3314610172575f80fd5b806316f0115b1461007c5780631b11d0ff146100b85780633fc8cef3146100e7575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5060015461009b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100c3575f80fd5b506100d76100d2366004611106565b610191565b60405190151581526020016100af565b3480156100f2575f80fd5b5060025461009b906001600160a01b031681565b348015610111575f80fd5b50610125610120366004611179565b6102d4565b6040519081526020016100af565b34801561013e575f80fd5b5061015261014d3660046111c0565b610664565b005b34801561015f575f80fd5b505f5461009b906001600160a01b031681565b34801561017d575f80fd5b5061015261018c3660046111da565b6106a9565b6001545f906001600160a01b0316331415806101b05750600354600114155b806101c457506001600160a01b0384163014155b156101e257604051630d84beff60e31b815260040160405180910390fd5b5f6101ef838501856113c6565b905080606001516001600160a01b0316886001600160a01b031614158061021a575080608001518714155b1561023857604051630d84beff60e31b815260040160405180910390fd5b5f6102438289610722565b905061026182610100015161025b8460400151610985565b836109c3565b505f61026d888a6114d3565b90505f6102798b610a29565b9050818110156102ab5760405163ba0e3cc360e01b815260048101829052602481018390526044015b60405180910390fd5b6001546102c3908c906001600160a01b031684610a91565b5060019a9950505050505050505050565b5f80546001600160a01b031633146102ff576040516330cd747160e01b815260040160405180910390fd5b6003541561032057604051633ef3337560e01b815260040160405180910390fd5b5f61033961033460408601602087016114e6565b610985565b90505f61034f61033460608701604088016114e6565b9050806001600160a01b0316826001600160a01b0316036103835760405163c4c321d160e01b815260040160405180910390fd5b6103a961039360e0870187611506565b6103a36080890160608a016114e6565b85610c6b565b6103d06103ba610100870187611506565b836103cb60808a0160608b016114e6565b610c6b565b60016003555f6103ee6103e960808801606089016114e6565b610a29565b90505f6103fa84610a29565b90505f61040684610a29565b6001549091506001600160a01b03166342b0b77c3061042b60808c0160608d016114e6565b8b608001358c604051602001610441919061162c565b6040516020818303038152906040525f6040518663ffffffff1660e01b8152600401610471959493929190611747565b5f604051808303815f87803b158015610488575f80fd5b505af115801561049a573d5f803e3d5ffd5b505050505f6104b58960600160208101906103e991906114e6565b90508381116104c4575f6104ce565b6104ce84826117a6565b9650878710806104dc575086155b156105045760405163c7cdcdad60e01b815260048101889052602481018990526044016102a2565b61051460808a0160608b016114e6565b6001600160a01b0316866001600160a01b03161415801561053c57508261053a87610a29565b115b1561058057858361054c88610a29565b61055691906117a6565b604051634f6f40a360e01b81526001600160a01b03909216600483015260248201526044016102a2565b61059060808a0160608b016114e6565b6001600160a01b0316856001600160a01b0316141580156105b85750816105b686610a29565b115b156105c857848261054c87610a29565b5f6003556105f06105df60808b0160608c016114e6565b5f546001600160a01b031683610cfe565b6105fd60208a018a6114e6565b6001600160a01b03167f36636ee55a9e76f93536d68c7939ad1dc5a84829326cb0218d13631041f511a861063760808c0160608d016114e6565b604080516001600160a01b039092168252602082018b90520160405180910390a250505050505092915050565b5f546001600160a01b0316331461068e576040516330cd747160e01b815260040160405180910390fd5b5f546106a59083906001600160a01b031683610cfe565b5050565b6004546001600160a01b0316331415806106cc57506004546001600160a01b0316155b806106da5750600354600114155b156106f857604051630d84beff60e31b815260040160405180910390fd5b60055461071c906001600160a01b0316335f87136107165785610cfe565b86610cfe565b50505050565b5f806107378460e001518560600151856109c3565b90505f73eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031685602001516001600160a01b0316036107cc57600254604051632e1a7d4d60e01b8152600481018490526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b1580156107ae575f80fd5b505af11580156107c0573d5f803e3d5ffd5b505050508190506107de565b6107de8560200151865f015184610a91565b845160a086015160c0870151604051634219f51160e11b8152600481018690526024810192909252306044830152151560648201526001600160a01b0390911690638433ea22908390608401604080518083038185885af1158015610845573d5f803e3d5ffd5b50505050506040513d601f19601f8201168201806040525081019061086a91906117b9565b60208701519094506001600160a01b031673eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee149050610912576108a98560200151865f01515f610a91565b5f6108b78660200151610a29565b905085606001516001600160a01b031686602001516001600160a01b0316141580156108e257505f81115b80156108fa57506108f6620f4240846117db565b8111155b1561091057610910866020015161dead83610cfe565b505b471561097d5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610965575f80fd5b505af1158015610977573d5f803e3d5ffd5b50505050505b505092915050565b5f6001600160a01b03821673eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee146109b057816109bd565b6002546001600160a01b03165b92915050565b5f805b8451811015610a20576109f38582815181106109e4576109e46117fa565b60200260200101518585610dc3565b9250848181518110610a0757610a076117fa565b60209081029190910101516080015193506001016109c6565b50909392505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a6d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109bd919061180e565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610aea91611825565b5f604051808303815f865af19150503d805f8114610b23576040519150601f19603f3d011682016040523d82523d5f602084013e610b28565b606091505b5091509150811580610b565750805115801590610b56575080806020019051810190610b549190611840565b155b15610b7457604051631fa04fcd60e11b815260040160405180910390fd5b825f03610b82575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610bd99190611825565b5f604051808303815f865af19150503d805f8114610c12576040519150601f19603f3d011682016040523d82523d5f602084013e610c17565b606091505b509092509050811580610c465750805115801590610c46575080806020019051810190610c449190611840565b155b15610c6457604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6003831180610ce057508215610cc9576001600160a01b0381168484610c926001826117a6565b818110610ca157610ca16117fa565b905060a002016080016020810190610cb991906114e6565b6001600160a01b03161415610ce0565b806001600160a01b0316826001600160a01b031614155b1561071c5760405163c4c321d160e01b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610d599190611825565b5f604051808303815f865af19150503d805f8114610d92576040519150601f19603f3d011682016040523d82523d5f602084013e610d97565b606091505b5091509150811580610c465750805115801590610c46575080806020019051810190610c449190611840565b5f811580610de65750826001600160a01b031684608001516001600160a01b0316145b15610e045760405163c4c321d160e01b815260040160405180910390fd5b5f610e128560800151610a29565b9050846020015160ff165f03610f3a5760808501518551600480546001600160a01b03199081166001600160a01b039384169081179092556005805489851692168217905591909216119063128acb0830838781610e845773fffd8963efd1fc6a506488495d951d5263988d25610e8b565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610ef2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f1691906117b9565b5050600480546001600160a01b031990811690915560058054909116905550611085565b846020015160ff1660010361100157610f5784865f015185610a91565b845160408087015160608801519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018590525f60648201526001600160a01b0390911690633df02124906084015b6020604051808303815f875af1158015610fc9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fed919061180e565b50610ffc84865f01515f610a91565b611085565b846020015160ff1660020361106c5761101e84865f015185610a91565b845160408087015190516313346fd560e11b815260ff9091166001146004820152602481018590525f60448201523060648201526001600160a01b0390911690632668dfaa90608401610fad565b60405163c4c321d160e01b815260040160405180910390fd5b806110938660800151610a29565b61109d91906117a6565b95945050505050565b80356001600160a01b03811681146110bc575f80fd5b919050565b5f8083601f8401126110d1575f80fd5b50813567ffffffffffffffff8111156110e8575f80fd5b6020830191508360208285010111156110ff575f80fd5b9250929050565b5f805f805f8060a0878903121561111b575f80fd5b611124876110a6565b95506020870135945060408701359350611140606088016110a6565b9250608087013567ffffffffffffffff81111561115b575f80fd5b61116789828a016110c1565b979a9699509497509295939492505050565b5f806040838503121561118a575f80fd5b823567ffffffffffffffff8111156111a0575f80fd5b830161012081860312156111b2575f80fd5b946020939093013593505050565b5f80604083850312156111d1575f80fd5b6111b2836110a6565b5f805f80606085870312156111ed575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611211575f80fd5b61121d878288016110c1565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a0810167ffffffffffffffff8111828210171561126057611260611229565b60405290565b604051610120810167ffffffffffffffff8111828210171561126057611260611229565b604051601f8201601f1916810167ffffffffffffffff811182821017156112b3576112b3611229565b604052919050565b80151581146112c8575f80fd5b50565b80356110bc816112bb565b803560ff811681146110bc575f80fd5b5f82601f8301126112f5575f80fd5b8135602067ffffffffffffffff82111561131157611311611229565b61131f818360051b0161128a565b82815260a0928302850182019282820191908785111561133d575f80fd5b8387015b858110156113b95781818a031215611357575f80fd5b61135f61123d565b611368826110a6565b81526113758683016112d6565b8682015260406113868184016112d6565b9082015260606113978382016112d6565b9082015260806113a88382016110a6565b908201528452928401928101611341565b5090979650505050505050565b5f602082840312156113d6575f80fd5b813567ffffffffffffffff808211156113ed575f80fd5b908301906101208286031215611401575f80fd5b611409611266565b611412836110a6565b8152611420602084016110a6565b6020820152611431604084016110a6565b6040820152611442606084016110a6565b60608201526080830135608082015260a083013560a082015261146760c084016112cb565b60c082015260e08301358281111561147d575f80fd5b611489878286016112e6565b60e08301525061010080840135838111156114a2575f80fd5b6114ae888287016112e6565b918301919091525095945050505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156109bd576109bd6114bf565b5f602082840312156114f6575f80fd5b6114ff826110a6565b9392505050565b5f808335601e1984360301811261151b575f80fd5b83018035915067ffffffffffffffff821115611535575f80fd5b602001915060a0810236038213156110ff575f80fd5b5f808335601e19843603018112611560575f80fd5b830160208101925035905067ffffffffffffffff81111561157f575f80fd5b60a0810236038213156110ff575f80fd5b8183525f60208085019450825f5b85811015611621576001600160a01b03806115b8846110a6565b1688526115c68484016112d6565b60ff90811689860152604090806115de8684016112d6565b16828b015260609150806115f38387016112d6565b16828b015250506080816116088286016110a6565b16908901525060a096870196919091019060010161159e565b509495945050505050565b6020815261164d60208201611640846110a6565b6001600160a01b03169052565b5f61165a602084016110a6565b6001600160a01b038116604084015250611676604084016110a6565b6001600160a01b038116606084015250611692606084016110a6565b6001600160a01b038116608084015250608083013560a083015260a083013560c08301526116c260c084016112cb565b80151560e0840152506116d860e084018461154b565b61012061010081818701526116f261014087018486611590565b93506117008188018861154b565b878603601f1901848901529350905061171a848483611590565b979650505050505050565b5f5b8381101561173f578181015183820152602001611727565b50505f910152565b5f60018060a01b03808816835280871660208401525084604083015260a0606083015283518060a08401526117838160c0850160208801611725565b61ffff93909316608083015250601f91909101601f19160160c001949350505050565b818103818111156109bd576109bd6114bf565b5f80604083850312156117ca575f80fd5b505080516020909101519092909150565b5f826117f557634e487b7160e01b5f52601260045260245ffd5b500490565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561181e575f80fd5b5051919050565b5f8251611836818460208701611725565b9190910192915050565b5f60208284031215611850575f80fd5b81516114ff816112bb56fea264697066735822122049f5214442839e6ac38c373959f940ccacaa9087820a6270b80e50cb1a30231664736f6c63430008180033"
