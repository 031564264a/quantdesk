"""fb_liq_morpho_stable_pharos：Morpho Blue の清算を、単位の無かったチェーンで 1 本にまとめて見る単位（stable・pharos。XDC は fb_liq_morpho_xdc）。paper。

作り手：earner（Claude Opus 5.6、2026-12-24〜25、型 × チェーンの表の「Morpho の清算」の「単位 無し」の行）。鍵なし・送信なし。
送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol の手順を作る）。いまは live/ を付けていない（下の「足りないもの」）。
まねた相手（元のチェーンの勝者。同じ手口を、単位の無いチェーンへ広げる。オーナー指示「まねた全 bot はすべて全チェーンに適用して」）：
  Polygon の 0xf1be16254ee4ca9466e5a757690e9a49eb6d696e9fb8b1825b8ed1c0c3bf4fc0 の型（bots/fb_liq_morpho_polygon。Morpho の呼び返しの中で担保を売り、売上で返済する。貸し手も元手もいらない）。
期待値：平時は 0。12-25 03 時の読み（公開ノード）：
  Pharos：売り場があるのは WPROS → USDC（98.4 万ドル、1 人、健全度 2.60。プールの USDC は 約 41 万ドル）、stPROS → WPROS（8.5 万 WPROS。いちばん近い人は 19,754 WPROS で 1.0061、次は 64,008 で 1.0224）、
    stPROS → USDC（8 万ドル、1.93）。割引は stPROS → WPROS の市場で 約 1.7%（LLTV 94.5%）＝割れれば 1 件 約 300 WPROS 弱（計算。売りの値崩れの前。未実現）。
    売り場が見つからないもの：syzUSD → USDC（70 万ドル 1.0056・70 万ドル 1.0084）、wsrUSD → USDC（28.8 万ドル 1.0068・1,782 万ドル 1.0263）、strUSD・APC3M・APT。割れても no_route と数えるだけ。
  Stable：weETH → PYUSD 1.39 億ドル（いちばん近い人で健全度 1.59）、sthUSD → USDT0 1,496 万ドル（1.0389・15.4 万ドル、1.206・1,320 万ドル）。
うまくいっている印：nearest の先頭が 1 を割った回に opportunities が増え、sim_positive_step が出る。
だめな印：last_takes に他人の清算が出たのに opportunities が 0。chains のどれかに err が続く。
待っている出来事：Pharos の stPROS の値が WPROS に対して 0.6% 下がるか、利息（年 2.0%）が stPROS の増え方を追い越す。syzUSD・wsrUSD の売り場ができる。これまでの Pharos の清算で見えたのは 1 件だけ
  （ブロック 14,874,873、返済 1.2 ドル）。Stable は 12-05 の値下がりの中心の 1.6 時間で 0 件（fb/2026-12-24-0850-crash1205-monad-pharos-citrea）。
一度きり：いいえ（借り手が居る限り続く。ただし人数は少ない）。
足りないもの：送る係（live/ai_live.py の CASH・NATIVE_CG）に stable・pharos が無く、閉じ込めを確かめられない。足したら live/live.yaml（shared: executor）を付け、CHAINS の send を True にする。
  PYUSD は換金できるお金の表に無い。現金に戻す売り場（PYUSD/USDT0 のプール）は 約 500 ドル分しか無いので、PYUSD は「数えるだけ」の通貨として入れてある（送る前に、表に足すか USDT0 に替える道が要る）。
しくみ：借り手の持分・担保・市場・値段・利率を読み、利息を今の時刻まで足して健全度を計算する → 割れていたら、大きさと売り場を変えて本番と同じ手順を eth_call で動かし、
  ガスの後の純益がいちばん大きい形を選ぶ。知らない市場でも、借りた印（Borrow）が出れば自動で見張りに入る。最低利益に届かなければ取引の全部が取り消し。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_morpho_stable_pharos"
BASE_URL = "http://127.0.0.1:8545/paper/"
PRICE_URL = "https://coins.llama.fi/prices/current/"
ZERO = "0x" + "0" * 40
CANON = "0xca11bde05977b3631167028862be2a173976ca11"
V3 = ("uint24", (100, 500, 3000, 10000))
# チェーン → 設定。番地は 12-24 に公開ノードで確かめた（Morpho はどこも同じ 15,583 バイトのコード、プールは工場の getPool の答え）
#   mc＝Multicall3、venues＝[(種類, 番地, 通貨 0, 通貨 1)]（dodo＝先に渡してから sellBase / sellQuote を呼ぶ池。通貨 0 が base）、cash＝{利益を残す通貨: (桁, 値段の種類)}、send＝送る係の CASH の表にあるチェーンだけ True
CHAINS = {
    "stable": {"morpho": "0xa40103088a899514e3fe474cd3cc5bf811b1102e", "mc": CANON, "native": "usd", "send": False,
               "cash": {"0x779ded0c9e1022225f8e0630b35a9b54be713736": (6, "usd"), "0x28f1f38a9f7db1f769a71af0a13e8bace2ab0e9f": (6, "usd")},
               "mids": ("0x779ded0c9e1022225f8e0630b35a9b54be713736",), "facs": {"0x88f0a512ef09175d456bc9547f914f48c013e4aa": V3}, "venues": []},
    "pharos": {"morpho": "0x18573fa18fd17ddfd790b4a5b5b2977aad3b4efb", "mc": CANON, "native": "pharos-network", "send": False,
               "cash": {"0xc879c018db60520f4355c26ed1a6d572cdac1815": (6, "usd"), "0x52c48d4213107b20bc583832b0d951fb9ca8f0b0": (18, "pharos-network")},
               "mids": ("0x52c48d4213107b20bc583832b0d951fb9ca8f0b0", "0xc879c018db60520f4355c26ed1a6d572cdac1815"), "facs": {"0x2c90ccb0b989afa2433f499698451a25744a552b": V3},
               "venues": [("dodo", "0x56e242193a9c464b3367db4f3946d52e1c223ebb", "0x6b0a44c64190279f7034b77c13a566e914fe5ec4", "0x52c48d4213107b20bc583832b0d951fb9ca8f0b0")]},
}
# 借り手の種 {チェーン: {市場: [口座]}}。12-24 に Morpho の API（stable）と、最初からのログ（pharos。依頼 earner-tbc7-20261224-2010-morpho-all-pharos）で拾った。後はログで足す
SEEDS = {
    "stable": {
        "0x37ffcad57010980d3f5a3af6013b0aca69d6803564817807294c733ae27d91ff": (
            "0x7ee29373f075ee1d83b1b93b4fe94ae242df5178", "0x144adb2e7db81349a20a9a3241aa07161da6bd0a", "0xa122687285dc5012141055a801045f069112e7c6",
            "0xa56da9bb528fedf8379b02e95fbbdad34d45846f", "0x4cd8558edd19a79b432ef88b351d9aef0a2c0e04",
        ),
        "0x912a0cfb43d0807d423192f7bd8127b9c90294161a05f733f5c39307a99828fd": (
            "0xd439a54fb1f33a49acef83067ca6cb468116fee0", "0x45ad6e5186f46f17b8d3d73fbdd15355a7a8e9ac", "0xc8e2553a799c79beb9893ff0e55e75b2bd97ffe6",
            "0xb47f11484e19f1914d32fd393b17671221c10f1f",
        ),
    },
    "pharos": {
        "0xbea21c372be9729760844cb2d60879f5ced6a8a5bba9a538dea8801e8ac49e73": (
            "0x086eb9c2b14dd657ae77d07df9115a2f946ce327", "0x19fd3aa84df97b0c1a3a3d5b0fb577689491914b", "0x3917a2b1f67ec6d2de519f24662aadb4e1e63075",
            "0x7552bcd1d045eabcb304d34f0574a9e3c7c8f9f1", "0x902cc900bfc73b3b75bfce557e45d75e243efb09", "0xc6dd9976066f3364b4d6a72cd4f1fa0468327aa7",
            "0xe6a4771284342462f4d2bfbfb86db12c8f19fe7c", "0xe8ba2cca3126385d7309c69fdd21e20694edc701", "0xea2368f8afbbaac5b6e635dbe8687df1c9a80be5",
        ),
        "0x6657f8b7ec9d900f8e975e3f7eb74b80e2783cbbacd1d3f90d144a3e34ad2faa": (
            "0x1f735797c030e7780f803706c5ed8e2b269a528c", "0x44e96401ba547b25719d233daee87cb90ca649dc",
        ),
        "0xc79579a002dbc8c535d3a87198fcbbece1a664ad82a356b0447c5bff9e16fd86": (
            "0x0a2c601b9e2c95a0b0e02ceca607ee2350d0ec06", "0x71ed9944a10aba1489bf2fb9c3ad2beb00bebb4e", "0x743d7b30661d65b41960bf6b5d1bb93cf7972a73",
            "0x96b7d14d867cfe460eedd903394f748e78c537b6", "0xa4a57dcf7b15456b7053f10a377bdb437c073dcc", "0xe6a4771284342462f4d2bfbfb86db12c8f19fe7c",
            "0xe8ba2cca3126385d7309c69fdd21e20694edc701", "0xea2368f8afbbaac5b6e635dbe8687df1c9a80be5", "0xf8b4036d88dd71a7783aa97e9a4e14fbaa78b127",
        ),
        "0xb3b8a31c8a1652cf31eb872c7778716edc39471ed82bcad99b3f5c83a449e1ba": (
            "0x46441dc99f8000959e9c48cf2a01a018d131d3bb", "0xd27cb53f5920d484261cc14d32094d3f043265c9",
        ),
        "0x95bc6fe971db18703f2747ea9c8000e1525ea1c49b8c12f75c889e916a6b442c": (
            "0x58c73b722e35b44279b06d96211fe58a7406b8b6", "0xe8ba2cca3126385d7309c69fdd21e20694edc701",
        ),
        "0xba0d2638a277fd7696cdefdb96b5bd7405d0f174ba7526ce2c789f41149d91bc": (
            "0x04ea18c29137545d43915db87490f83ff5e5f50a", "0x11620134688e5b79ecd819c3a8aff6cb01c46208", "0x59622cd7b1ded163948c53298a5ac110d0c7528e",
            "0x67765ea217d0021e35ca973dbae3b54823081a2b", "0x71ad34efe4c068474e12046bfb35fa59d86243eb", "0x80bed0d108dd4d8f6597dcb13408dd2d175e21f1",
        ),
        "0xab78d4ff6d4f39a7d05a822d787e33d61c68e398fd7aec5a8bca4ab296985c69": (
            "0x1f735797c030e7780f803706c5ed8e2b269a528c", "0x44e96401ba547b25719d233daee87cb90ca649dc",
        ),
        "0xd834016ed49b76ffcbeb8402733e2d69b1f77d30b28d6f21c826931214ae5aea": (
            "0x32d839c194428732b41f92c6e10f361ed8157707", "0x589a1a81a087a78ca93b876691d9123ce23e6c01", "0x67765ea217d0021e35ca973dbae3b54823081a2b",
            "0x6f523bce85c979bfa5da44dbcd426c3b88657b40", "0x75e54acb9107cc35969b44eb6342f50686b3a12d", "0x966b9dce3d091c0214ada42cedf51400df4fb257",
            "0xe9e64d42ee717fc15bd49341b7502f54ae8b2af0",
        ),
        "0x4cbedaf680d648926bafbce7d874ce717a1b3232ea7084c7c3593aa42bb429cd": (
            "0x28e58aa1a033180b02303634009d1f8268d7d22d", "0x2e3dc205e5687e02eb4bea4f657c9572a83490e5", "0x47e1babd60dbec3fa5dfb5c3ba70e988436a5d67",
            "0x56336db42f99f34f5228c60bf0ad0948034d72c0", "0x577557e04ce02cf279b265c7a7b77540acba4a81", "0x5e204cf45560a495988b5bccfd7347682c473131",
            "0x72c3943dcbadf4725fe1e079f4b4ec17163c22af", "0x9a450e8787dd4c0d77f630d79469bbea64eb5506", "0xa631a3ad3e715bd15191fb135cdd0b9e1263dc35",
            "0xa8a697f7fec0e99c1e6d82add6c80aafb07da60e", "0xe1768b6a02ad9d7abaed8f3b809da6cfdfca756f",
        ),
        "0xce1289aec8983c9361ce7b6c139682f78ef84d37afd0b9d44eca161092dbf347": (
            "0xe5b9d8e0a46f6915ac885c860860b815a6627ffb",
        ),
        "0xc87c10a1d45bbbd8cf9e2cea9812c468371a28d91083d68a4860d1f59e7e7e56": (
            "0x289450b989788b4cfdec68e8716f3f9fc236990b",
        ),
        "0x58d2e79e87c64472e8b20f90d3294c3d4db5eacfc484db44bb90ed62a06328ce": (
            "0x4a059da0da794437bda5848bfe6dad782d9df38e", "0x75e54acb9107cc35969b44eb6342f50686b3a12d", "0xe8ba2cca3126385d7309c69fdd21e20694edc701",
        ),
        "0xecc122ccccc039158373c2ad97366524c4dde05e4547de34b00f322983010d34": (
            "0xa176ee689b6ac8670986d104dc513307ce68e2ec", "0xe8ba2cca3126385d7309c69fdd21e20694edc701",
        ),
        "0x87345f14f6635386d2cd80b1c9929b8a2e603d752184d6e75bd3fe83db01c7c0": (
            "0x4b9be44d4ddf719c6207a0a94c3900d4f6344c21", "0x79f8c13b0c240c955bf537f7fb09056a7b3196b5", "0xe4dc888edba816a2bb1bb96bc99b309dbcc44c22",
            "0xedb8dd7b74d2fa502a4e00bdd131e01447c6afab",
        ),
    },
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD, MIN_DEBT_USD = 0.05, 20.0
HOT = 1.03                                # これ未満の人が居る市場は毎回、ほかは FULL_EVERY_SEC ごとに読む
FULL_EVERY_SEC, INFO_TTL, PRICE_TTL, LOG_EVERY_SEC = 300, 6 * 3600, 300, 120
BACKOFF_SEC, DEAD_HF = 1800, 0.6          # 利益の出ない人は間をあける。DEAD_HF 未満は担保が借金に足りない（焦げ付き）ので見ない
RETRY_SEC = 120                           # 12-27：中継の失敗・値段の欠測の後の間（前は不採算と同じ 30 分休んでいた）
MAX_CAND, MAX_POOLS, MAX_ROUTES = 3, 3, 4
SIZES = (1, 4, 16, 64, 256)               # 返す量＝借金の 1/これ。いちばん良い大きさのまわりを FINE でもう一度
FINE = ((2, 1), (3, 2), (3, 4), (1, 2))
SIM_GAS, GAS_FALLBACK, L1_USD = 6_000_000, 900_000, 0.0
LOG_CHUNK, MIN_CHUNK, LOG_LOOPS, LOG_LAG = 5000, 100, 4, 5
MC_CHUNK = 120
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
MP = "(address,address,address,address,uint256)"
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE = sel("price()"), sel(f"borrowRateView({MP},{MK})")
S_LIQ = sel(f"liquidate({MP},address,uint256,uint256,bytes)")
S_BAL = sel("balanceOf(address)")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")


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


def rpc(chain, method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    for i in range(2):
        try:
            r = SESSION.post(BASE_URL + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
            break
        except requests.exceptions.ConnectionError:
            if i:
                raise
            time.sleep(0.2)      # 中継の接続切れは 1 回だけやり直す
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "beyond" in m or "head block" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m or "invalid_params" in m:
        return "rpc_range"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multi(chain, calls):
    """[(番地, bytes)] → [戻り値。取り消し・空は b""]。Multicall3 が無いチェーン（mc が None）は 1 つずつ聞く。"""
    mc, out = CHAINS[chain]["mc"], []
    if not mc:
        for a, d in calls:
            try:
                out.append(bytes.fromhex(rpc(chain, "eth_call", [{"to": a, "data": "0x" + bytes(d).hex()}, "latest"])[2:]))
            except RpcError as e:
                if not e.data and "revert" not in str(e).lower():
                    raise
                out.append(b"")
        return out
    for k in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[k:k + MC_CHUNK]]])
        raw = rpc(chain, "eth_call", [{"to": mc, "data": "0x" + data.hex()}, "latest"], 30)
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def num(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def adr(b):
    return "0x" + b[12:32].hex() if len(b) >= 32 else ZERO


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def call(sig, types=(), vals=()):
    return sel(sig) + encode(list(types), list(vals))


def prices(now, state):
    """{CoinGecko の名前: ドル}。5 分おき。読めなければ前の値。"""
    c = state.get("px") or {}
    if c.get("v") and now - c["t"] < PRICE_TTL:
        return c["v"]
    ids = sorted({k for x in CHAINS.values() for k in [x["native"], *(v[1] for v in x["cash"].values())]} - {"usd"})
    try:
        j = SESSION.get(PRICE_URL + ",".join("coingecko:" + i for i in ids), timeout=10).json()["coins"]
        v = {i: float(j["coingecko:" + i]["price"]) for i in ids if "coingecko:" + i in j}
        if v:
            state["px"] = {"v": {**c.get("v", {}), **v}, "t": now}
    except Exception:  # noqa: BLE001
        pass
    return (state.get("px") or {}).get("v", {})


def usd(chain, token, raw, px):
    dec, kind = CHAINS[chain]["cash"][token]
    return raw / 10 ** dec * (1.0 if kind == "usd" else px.get(kind, 0.0))


# ---------- Morpho の計算 ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest・wTaylorCompounded と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * E18)
    return total + total * (a + b + b * a // (3 * E18)) // E18


def debt_of(shares, total, total_shares):
    """Morpho の toAssetsUp。"""
    return (shares * (total + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def limit_of(coll, price, lltv):
    """借りてよい上限（借入の通貨）。借金がこれを超えると清算できる。"""
    return coll * price // E36 * lltv // E18


# 担保が利回りの付いた通貨の市場（値段の係が毎日上がる）。syzUSD／USDC は 12-25 に price() を 14 日分読んだ：+0.341% ＝ 年 約 8.9%。wsrUSD／USDC は +0.240% ＝ 年 約 6.3%
GROW_MARKETS = ("0xc79579a002dbc8c535d3a87198fcbbece1a664ad82a356b0447c5bff9e16fd86", "0xbea21c372be9729760844cb2d60879f5ced6a8a5bba9a538dea8801e8ac49e73")
GROW_MIN_SEC, GROW_MAX_SEC = 6 * 3600, 7 * 86400


def price_growth(state, m, ts, price):
    """担保（金庫の株）の値段の伸び（1 秒あたりの割合）。6 時間ぶんの記録がたまるまでは None。
    12-25：値段は動かないと置いた見込みは「syzUSD の 69.98 万ドルが約 28 日で割れる」だったが、担保の値段の係は 14 日で 0.341% 上がっていて、その分だけ遅れるか、割れない。bots/fb_liq_morpho_xlayer と同じ式の写し（import はしない）。"""
    a = state.setdefault("px_anchor", {}).setdefault(m, {"t0": ts, "p0": price})
    if ts - a["t0"] >= GROW_MAX_SEC // 2 and "t1" not in a:
        a["t1"], a["p1"] = ts, price                         # 古い方を捨てるときの次の起点
    if ts - a["t0"] >= GROW_MAX_SEC and "t1" in a:
        a["t0"], a["p0"] = a.pop("t1"), a.pop("p1")
    if ts - a["t0"] < GROW_MIN_SEC or not a["p0"]:
        return None
    return max(0.0, (price / a["p0"] - 1) / (ts - a["t0"]))  # 株の値段が下がって見えたときは、伸び 0（値段固定と同じ）に置く


def cross_in(p, ts, horizon=90 * 86400):
    """あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。
    担保の値段の伸び p["grow"]（1 秒あたり。金庫の株の市場だけ）があれば上限も同じ速さで伸ばす。無ければ値段は動かないと置く（割れる時刻は早めに出る）。"""
    g = p.get("grow") or 0.0

    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"] * math.exp(g * t)   # 借金は複利で増えるので、担保も複利で伸ばす
    if over(0):
        return 0
    if not over(horizon):
        return None
    lo, hi = 0, horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if over(mid) else (mid, hi)
    return hi


def lif_of(lltv):
    """清算の割引（返した額の何倍の担保を受け取るか）。上限 1.15。"""
    return min(1.15, 1 / (1 - 0.3 * (1 - lltv / E18)))


# ---------- 読む ----------

def params(chain, st):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps, need = st.setdefault("params", {}), [m for m in st["mk"] if m not in st.get("params", {})]
    for m, b in zip(need, multi(chain, [(CHAINS[chain]["morpho"], S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if len(b) >= 160 and num(b):
            ps[m] = [adr(b), adr(b[32:]), adr(b[64:]), adr(b[96:]), num(b, 4)]
    return ps


def read(chain, st, ts, px, ids):
    """市場 ids の借り手を読む → [{user, market, mp, shares, coll, debt, limit, hf, usd, …}]。"""
    ps, mo = st["params"], CHAINS[chain]["morpho"]
    ids = [m for m in ids if m in ps and ps[m][1] != ZERO and ps[m][2] != ZERO]
    if not ids:
        return []
    r = multi(chain, [x for m in ids for x in ((mo, S_MKT + bytes.fromhex(m[2:])), (ps[m][2], S_PRICE))])
    mk = {m: decode(["uint256"] * 6, r[2 * i][:192]) for i, m in enumerate(ids) if len(r[2 * i]) >= 192}
    ora = {m: num(r[2 * i + 1]) for i, m in enumerate(ids) if len(r[2 * i + 1]) >= 32}
    ids = [m for m in ids if m in mk and mk[m][2] and ora.get(m)]
    irm = [m for m in ids if ps[m][3] != ZERO]
    rate = {m: num(b) for m, b in zip(irm, multi(chain, [(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in irm]) if irm else []) if len(b) >= 32}
    kept = st.setdefault("rate", {})                   # 12-27：金利が読めない回は 0 でなく前に読めた値を使う（0 だと、利息で割れた人を見落とす）
    kept.update(rate)
    grow = {m: price_growth(st, m, ts, ora[m]) for m in ids if m in GROW_MARKETS}
    pairs = [(m, u) for m in ids for u in st["mk"][m]]
    out = []
    for (m, u), b in zip(pairs, multi(chain, [(mo, S_POS + bytes.fromhex(m[2:]) + pad(u)) for m, u in pairs]) if pairs else []):
        if len(b) < 96 or not num(b, 1):
            continue
        p = {"user": u, "market": m, "mp": ps[m], "shares": num(b, 1), "coll": num(b, 2), "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4], "rate": kept.get(m, 0), "grow": grow.get(m)}
        p["limit"] = limit_of(p["coll"], ora[m], ps[m][4])
        p["debt"] = debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        kind = CHAINS[chain]["cash"].get(ps[m][0], (0, None))[1]
        p["usd"] = usd(chain, ps[m][0], p["debt"], px) if kind == "usd" or px.get(kind) else None      # 12-27：値段が無い回を 0 ドル（塵）とみなして外さない
        if p["usd"] is None or p["usd"] >= MIN_DEBT_USD:
            out.append(p)
    return out


# ---------- 売り場 ----------

def pool_calls(chain, a, b):
    out = []
    for f, spec in CHAINS[chain]["facs"].items():
        if spec is None:
            out.append((f, call("poolByPair(address,address)", ["address", "address"], [a, b])))
        else:
            out += [(f, call(f"getPool(address,address,{spec[0]})", ["address", "address", spec[0]], [a, b, x])) for x in spec[1]]
    return out


def legs(chain, st, a, b, now):
    """a → b を 1 回で替える所。[[種類, 番地, a, b, 0→1 か]]。決めた売り場が先、あとは b の残高が多いプールの順。"""
    memo = st.setdefault("legs", {})
    c = memo.get(a + b)
    if c and now - c[0] < INFO_TTL:
        return c[1]
    out = []
    for kind, p, t0, t1 in CHAINS[chain]["venues"]:
        if {t0, t1} == {a, b}:
            out.append([kind, p, a, b, a == t0])
    raw = multi(chain, pool_calls(chain, a, b))
    ps = list(dict.fromkeys(adr(x) for x in raw))
    ps = [p for p in ps if p != ZERO]
    bal = multi(chain, [(b, S_BAL + pad(p)) for p in ps]) if ps else []
    ranked = sorted(((num(x) if len(x) >= 32 else 0, p) for x, p in zip(bal, ps)), reverse=True)
    out += [["v3", p, a, b, int(a, 16) < int(b, 16)] for v, p in ranked if v][:MAX_POOLS]
    short = any(len(x) < 32 for x in (*raw, *bal))      # 12-27：読めなかったプールがある回は、前の答えがあればそれを使い、6 時間でなく 1 分だけ覚える
    if short and c and c[1]:
        out = c[1]
    memo[a + b] = [now - INFO_TTL + 60 if short else now, out]
    if short:
        st["leg_miss"] = now                              # この回の「売り場なし」は、聞けなかっただけ（best_form）
    return out


def routes(chain, st, a, b, now):
    """a → b の道（1 段か 2 段）。同じ通貨なら空の道 1 つ。"""
    if a == b:
        return [[]]
    out = [[x] for x in legs(chain, st, a, b, now)]
    for m in CHAINS[chain]["mids"]:
        if m not in (a, b):
            f = legs(chain, st, a, m, now)
            s = legs(chain, st, m, b, now) if f else []
            out += [[f[0], s[0]]] if f and s else []
    return out


# ---------- 手順（共有の実行契約に渡す形） ----------

def sell(leg, me):
    """leg[2] の残高の全部を leg[3] に替える手順。"""
    kind, p, a, b, z = leg
    if kind == "v3":
        return [(p, p, a, 68, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, z, 1, SQRT_MIN if z else SQRT_MAX, b""]))]
    return [(a, ZERO, a, 36, call("transfer(address,uint256)", ["address", "uint256"], [p, 0])),
            (p, ZERO, ZERO, 0, call("sellBase(address)" if z else "sellQuote(address)", ["address"], [me]))]


def run_data(chain, p, seized, shares, form, min_profit, me=DRY_ADDR, count=None):
    """本番で送るのと同じ calldata（共有の実行契約の run）。担保を先に受け取り、呼び返しの中で売って返す。form＝(担保 → 借入の道, 借入 → 現金の道)。"""
    route, out = form
    mo, loan, coll = CHAINS[chain]["morpho"], p["mp"][0], p["mp"][1]
    inner = encode(["address", STEP + "[]"], [loan, [s for x in route for s in sell(x, me)]])
    steps = [(mo, mo, ZERO, 0, S_LIQ + encode([MP, "address", "uint256", "uint256", "bytes"], [tuple(p["mp"]), p["user"], seized, shares, inner]))]
    steps += [s for x in out for s in sell(x, me)]
    cash = out[-1][3] if out else loan
    sweep = [t for t in dict.fromkeys([coll, loan, *(x[3] for x in route)]) if t != cash]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [steps, count or cash, min_profit, sweep])     # count＝売れ残りを数える時だけ、その通貨


def to_cash(chain, st, token, now):
    """残った通貨を換金できるお金に替える道（もうお金なら空の道）。無ければ None。"""
    if token in CHAINS[chain]["cash"]:
        return []
    for m in (*CHAINS[chain]["mids"], *CHAINS[chain]["cash"]):
        if m in CHAINS[chain]["cash"]:
            r = legs(chain, st, token, m, now)
            if r:
                return [r[0]]
    return None


def forms(chain, st, p, now):
    """(担保 → 借入の道, 残り → 現金の道) の一覧。"""
    out = to_cash(chain, st, p["mp"][0], now)
    return [] if out is None else [(r, out) for r in routes(chain, st, p["mp"][1], p["mp"][0], now)[:MAX_ROUTES]]


def size_of(p, a, b):
    """借金の a/b を返す形 (担保の量, 持分)。Morpho はどちらかで数える。担保が割引に足りない人は担保の側で数える。"""
    lltv = p["mp"][4]
    short = p["limit"] * E18 / lltv < p["debt"] * lif_of(lltv)
    return (p["coll"] * a // b, 0) if short else (0, p["shares"] * a // b)


# ---------- 試算 ----------

def executor(chain):
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(chain)
    return a.lower() if a else None


def why_of(e):
    """試算の取り消し → (理由コード, 儲け。NoProfit なら額)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:])
    return ("sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)), None


def simulate(chain, p, size, form, count=None):
    """最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む → (儲け, 理由)。count＝その通貨がいくら残るかを読む。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, p, *size, form, 2 ** 200, count=count).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc(chain, "eth_call", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30)
        return None, "sim_revert_protocol"
    except RpcError as e:
        kind, got = why_of(e)
        return (got, None) if kind == "profit" else (None, kind)


def best_form(chain, st, p, now):
    """道と大きさを選ぶ → (道ごとにいちばん儲かる (儲け, 道, a, b) の一覧。儲けの大きい順に 2 つまで, 理由の数)。
    12-27：前は粗利 1 位の 1 つだけを返し、ガスが重い道だと 2 位の道が黒字でも赤字と数えた。ガスを引いて選ぶのは evaluate。"""
    tops, kinds = {}, {}
    fs = forms(chain, st, p, now)
    if not fs:
        return [], {"rpc_denied" if st.get("leg_miss") == now else "no_route": 1}

    def look(i, a, b):
        f, best = fs[i], tops.get(i)
        s = size_of(p, a, b)
        if not any(s) or a > b:
            return
        got, why = simulate(chain, p, s, f)
        if got and (best is None or got > best[0]):
            left = [simulate(chain, p, s, f, t) for t in dict.fromkeys([p["mp"][1], p["mp"][0], *(x[3] for x in f[0])]) if t not in CHAINS[chain]["cash"]]
            if any(x != 0 for x, _ in left):          # 売り場が尽きて、換金できない通貨が残る（閉じ込め）。この大きさは使わない
                k = next((w for _, w in left if str(w).startswith("rpc_")), "unsold")      # 12-27：残りを聞けなかっただけの時は、中継の失敗に数える
                kinds[k] = kinds.get(k, 0) + 1
                return
            tops[i] = (got, f, a, b)
        elif not got:
            kinds[why or "sim_negative"] = kinds.get(why or "sim_negative", 0) + 1

    for i in range(len(fs)):
        for n in SIZES:
            look(i, 1, n)
    if tops:
        i = max(tops, key=lambda k: tops[k][0])
        _, _, a, b = tops[i]
        for x, y in FINE:
            look(i, a * x, b * y)
    return sorted(tops.values(), key=lambda t: -t[0])[:2], kinds


def min_profit_for(profit, cost_usd, unit_usd):
    """本番の最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方。見込みは超えない。unit_usd＝最小単位 1 つのドル。"""
    return max(1, min(profit, max(profit // 2, int(cost_usd * 1.5 / unit_usd) + 1 if unit_usd else profit)))


def evaluate(chain, st, res, p, now, px):
    """→ 次に試すまでの秒数（0＝毎回試す）。不採算・売り場なしは BACKOFF_SEC、中継の失敗・値段の欠測は RETRY_SEC。"""
    row = {"chain": chain, "user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": p["usd"] and round(p["usd"], 2)}
    res["candidates"].append(row)
    res["opportunities"] += 1
    tops, kinds = best_form(chain, st, p, now)
    rest = RETRY_SEC if st.get("leg_miss") == now or any(k.startswith("rpc_") for k in kinds) else BACKOFF_SEC      # 聞けなかった形・売り場がある回は、不採算とは言い切れない
    if not tops:
        row["result"] = max(kinds, key=kinds.get)
        fail(res, row["result"])
        return rest
    nat = CHAINS[chain]["native"]
    nat = 1.0 if nat == "usd" else px.get(nat)
    if not nat:
        row["result"] = "price_unreliable"
        fail(res, "price_unreliable")
        return RETRY_SEC
    gas_price, me, done = int(rpc(chain, "eth_gasPrice", []), 16), executor(chain), []
    for got, f, a, b in tops:
        size, cash = size_of(p, a, b), f[1][-1][3] if f[1] else p["mp"][0]
        val, guess = usd(chain, cash, got, px), {}
        if done and val <= done[0][0]:                  # 2 位の粗利が 1 位の純益に届かない：ガスを聞くまでもない
            break
        try:
            tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, p, *size, f, 1).hex()}
            gas = int(rpc(chain, "eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30), 16)
        except Exception:  # noqa: BLE001
            gas, guess = GAS_FALLBACK, {"gas_guess": 1}
        cost = gas * gas_price / E18 * nat + L1_USD
        done.append((val - cost, cost, gas, guess, got, f, a, b, size, cash))
    net, cost, gas, guess, got, f, a, b, size, cash = max(done, key=lambda d: d[0])
    row.update(guess)
    row.update({"result": "sim_ok", "via": [x[1][:10] for x in f[0]], "part": round(a / b, 5), "profit": got, "cash": cash[:10], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 4)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return rest
    if p["market"] not in SEEDS[chain]:               # ログで初めて見た市場は中身を確かめていない（だれでも作れる）。数えるだけで、依頼は出さない
        row["unchecked_market"] = 1
    elif me and CHAINS[chain]["send"]:
        res.setdefault("intents", []).append({"chain": chain, "why": f"{chain} の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + run_data(chain, p, *size, f, min_profit_for(got, cost, usd(chain, cash, 1, px)), me).hex()})
    eps, key = st.setdefault("episodes", {}), p["user"] + p["market"]
    if key not in eps:                                # 同じ機会は 1 回だけ数える
        eps[key] = {"t": int(now), "block": res["heads"].get(chain), "net_usd": round(net, 4)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    return 0


# ---------- ログ：借り手を足す・他人の清算と見比べる ----------

def scan(chain, st, res, head):
    tip = head - LOG_LAG
    st.setdefault("fwd", max(0, tip - 2000))
    if tip - st["fwd"] > 500_000:                     # 長く止まっていた時は、飛ばした数を残して先へ
        st["skipped"] = st.get("skipped", 0) + tip - 500_000 - st["fwd"]
        st["fwd"] = tip - 500_000
    for _ in range(LOG_LOOPS):
        ch = st.get("chunk", LOG_CHUNK)
        frm, to = st["fwd"], min(tip, st["fwd"] + ch - 1)
        if frm > to:
            return
        try:
            logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": CHAINS[chain]["morpho"], "topics": [[T_BORROW, T_LIQ]]}], 20) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, f"{chain}:logs:" + str(e)[:110])
            if k != "rpc_lag":
                st["chunk"] = max(MIN_CHUNK, ch // 2)
            return
        for lg in logs:
            t = lg["topics"]
            if t[0] == T_BORROW:                      # Borrow(id, caller, onBehalf, receiver …)：id・onBehalf・receiver が indexed
                m, a = t[1].lower(), "0x" + t[2][-40:].lower()
                us = st["mk"].setdefault(m, [])
                if a not in us:
                    us.append(a)
                    st["full_t"] = 0                  # 新しい人は、この回に読む
            elif t[0] == T_LIQ:
                judge(st, res, lg, "0x" + t[2][-40:].lower(), "0x" + t[3][-40:].lower(), t[1].lower())
        st["fwd"], st["chunk"] = to + 1, min(LOG_CHUNK, ch * 2 if to - frm + 1 == ch else ch)


def judge(st, res, lg, by, user, m):
    """先に依頼を出せる試算をしていた → won_race、見張っていたのに出せていなかった → lost_race、見張りの外 → unknown。"""
    b, e = int(lg["blockNumber"], 16), st.get("episodes", {}).get(user + m)
    r = "won_race" if e and (e.get("block") or 2 ** 63) < b else "lost_race" if user in st["mk"].get(m, []) else "unknown"
    cum = st.setdefault("race", {"won_race": 0, "lost_race": 0, "unknown": 0})
    cum[r] += 1
    if r == "lost_race":
        fail(res, "race_lost")
    st["takes"] = (st.get("takes") or [])[-7:] + [{"block": b, "tx": lg["transactionHash"], "by": by, "user": user, "market": m[:10], "race": r}]
    st.get("episodes", {}).pop(user + m, None)


def one_chain(chain, st, now, px):
    """1 つのチェーンの 1 回分。ほかのチェーンの失敗に巻き込まれないように、結果は別に持つ。"""
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "candidates": [], "heads": {}}
    try:
        if "mk" not in st:
            st["mk"] = {m: list(us) for m, us in SEEDS[chain].items()}
        b = rpc(chain, "eth_getBlockByNumber", ["latest", False])
        head = res["heads"][chain] = int(b["number"], 16)
        if now - st.get("log_t", 0) >= LOG_EVERY_SEC:
            st["log_t"] = now
            scan(chain, st, res, head)
        params(chain, st)
        every = now - st.get("full_t", 0) >= FULL_EVERY_SEC
        rows = [p for p in read(chain, st, int(b["timestamp"], 16), px, list(st["mk"]) if every else st.get("hot", [])) if p["hf"] >= DEAD_HF]
        if every:
            st["full_t"], st["n"] = now, len(rows)
            st["hot"] = sorted({p["market"] for p in rows if p["hf"] < HOT})
            st["near"] = [{"chain": chain, "user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": p["usd"] and round(p["usd"], 1),
                           "next_cross_sec": cross_in(p, int(b["timestamp"], 16)),
                           "coll_growth_apr": None if p.get("grow") is None else round(p["grow"] * 365 * 86400, 5)} for p in sorted((p for p in rows if p["hf"] >= 1), key=lambda p: p["hf"])[:3]]
        bad, wait = [p for p in rows if p["debt"] > p["limit"]], st.setdefault("wait", {})
        for k in [k for k in wait if every and k not in {p["user"] + p["market"] for p in bad}]:
            del wait[k]
        for k in [k for k, e in st.get("episodes", {}).items() if now - e["t"] > 6 * 3600]:
            del st["episodes"][k]
        todo = [p for p in bad if now >= wait.get(p["user"] + p["market"], 0)]
        for p in sorted(todo, key=lambda p: -(p["usd"] or 0))[:MAX_CAND]:
            try:
                rest = evaluate(chain, st, res, p, now, px)
            except Exception as e:  # noqa: BLE001
                rest = RETRY_SEC
                fail(res, rpc_kind(e), f"{chain}:eval:" + str(e)[:110])
            if rest:
                wait[p["user"] + p["market"]] = now + rest
        st["bad"], st["err"] = len(bad), None
    except Exception as e:  # noqa: BLE001
        st["err"] = str(e)[:120]
        fail(res, rpc_kind(e), f"{chain}:" + str(e)[:120])
    return res


def step(state: dict) -> dict:
    now = time.time()
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "candidates": [], "heads": {}}
    px = prices(now, state)
    sts = state.setdefault("chains", {})
    for c in CHAINS:
        sts.setdefault(c, {})
    with ThreadPoolExecutor(len(CHAINS)) as ex:       # 遅い 1 つのチェーンが、ほかを待たせない
        got = list(ex.map(lambda c: one_chain(c, sts[c], now, px), CHAINS))
    for r in got:
        for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step"):
            out[k] = round(out[k] + r[k], 4)
        for k, v in r["fail_kind"].items():
            out["fail_kind"][k] = out["fail_kind"].get(k, 0) + v
        out["candidates"] += r["candidates"]
        out["heads"].update(r["heads"])
        out["intents"] = out.get("intents", []) + r.get("intents", [])
        out["error_detail"] = (out.get("error_detail", []) + r.get("error_detail", []))[-10:]
    if not out["candidates"]:
        fail(out, "no_opportunity")
    out["chains"] = {c: {"n": s.get("n"), "bad": s.get("bad"), "err": s.get("err"), "fwd": s.get("fwd"), "chunk": s.get("chunk"), "race": s.get("race")} for c, s in sts.items()}
    out["nearest"] = sorted((x for s in sts.values() for x in s.get("near", [])), key=lambda x: x["hf"])[:8]
    out["last_takes"] = [{"chain": c, **t} for c, s in sts.items() for t in (s.get("takes") or [])[-2:]]
    out["sec"] = round(time.time() - now, 2)
    return out


# live/shared/Executor.sol を solc 0.8.24 --optimize --optimize-runs 200 でコンパイルした実行後のコード（owner の所だけ DRY_OWNER）
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
