"""fb_govexec_comet_multi：Compound v3（Comet）の市場の畳み（清算の基準の引き下げ）を自分で実行し、同じ取引で割れた口座を引き取らせ、割引の担保を買って売る。先に実行されたら、残りの引き取りと買い取りを続ける。元手なし。paper。

作り手：earner-pc（Claude Opus 5.6、2026-12-26）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
まねた相手（notes/earners/2026-12-25-comet-winddown-execute-and-absorb.md）：
  scroll 0x680abd8f3b7437d8da047e78ca392ded3ca61308：0x30386114a358e31e34b5660ecd50b133d70b3f7008ae4243625acd904c2b2036（ブロック 35,890,578。executeProposal(16) ＋ absorb 10 人 ＋ buyCollateral ＋ 売却。USDC +1,041.47、ガス 約 17 ドル）
  scroll 0x287a382d8cb23eb33f9dbcd86182a0252423b08c：0x7379a31bcc7c6874b8d12605409fe9c2b361eb17890af253f92be5dab64c3027（実行の 15 秒後に買い取りだけ。USDC +497.96、優先の手数料ほぼ 0）
  mantle 0x75e9af24e74c8852e6df38d5f71448a230e4508a：0x0527cc4ddc68b1951f6d0b91f6369fc25fe9b75a2f78a46e543be9ae396a428e（約 +566 ドル）
期待値：畳み 1 回で、相手の手残りは 約 566〜1,024 ドル（先頭）・約 498 ドル（15 秒後の 2 番手）。直近 60 日で 2 回。いまの予約は 0 件なので、今日の見込みは 0。うちが取れる額は未確認。
  過去のブロックの再現（Scroll、本番と同じ手順の eth_call。ガス代の前）：実行の 13 ブロック後（35,890,591）で +498.16 USDC、実行の 1 つ前（35,890,577。変更後の版のコードを置いた形）で +519.29 USDC。
  この数字は取れた額ではない：借り手 10 人は後から分かった人を渡した。取り合いは入っていない。先頭の額が勝者の約半分なのは、v2 型と、ほかの v3 型の工場の池を使わないため。
  次に畳まれるのは借金の小さい市場から（推測）。12-25 の借金：base USDbC 1.6 万・linea USDC 1.0 万・base USDS 4.2 万・unichain USDC 4.7 万・arbitrum USDC.e 13.3 万ドル。
うまくいっている印：基準の下がる予約が出ると pending に 1 件増え、borrowers が増え、開く前の rehearsal が sim_ok・usd がプラス。
だめな印：基準が下がるのに absorbable が 0（借り手を知らない）。rehearsal が rpc_denied・no_profit のまま。
待っている出来事：L2 の受け取り口（BaseBridgeReceiver）か Ethereum の Governor に、清算の基準を下げる予約が入ること。L2 は 24 時間後・Ethereum は 2 日後に、だれでも実行できる。最後は Mantle のブロック 103,809,577（2026-11-27 03:17 UTC）。次の時刻は、予約が出るまで分からない。
一度きり：いいえ（ただし市場ごとに 1 回。1〜2 か月に 1 回ほど）。
正直な限界：
  - 開く前には送らない（送る係の許可の表 PRE_OPEN に無い）。開いた時刻のブロックで実行まで取る先頭の人には、たぶん負ける。狙いは 2 番手以降の残り。
  - 借り手は、基準の下がる予約を見つけてから Withdraw のログをさかのぼって集める。24 時間で読み切れない古い借り手は知らない。知らない口座は引き取れない（他人が引き取った分の買い取りはできる）。
  - Ethereum はガスが高い時、送る係の 1 回の上限（x_per_tx_usd）で断られることがある。
  - 売り場は Uniswap v3 型の池と、Scroll・Linea の SyncSwap（Classic）だけ。v2 型・v4・Curve は使わない。

やること（1 回）：
  1. 1 時間に 1 回だけ、受け取り口の新しい予約を読む。予約があれば「実行した後の設定」を同じ 1 回の読みの中で作り、清算の基準か値段の係が変わる市場だけを覚える。
  2. 覚えた予約がある間だけ、その市場の借り手を集める。
  3. 開く前は、開く時刻に進めた読みで本番と同じ取引を予行する（成績に数えない）。
  4. 開いた後は、だれかが実行した後も 6 時間、残りを試し続ける。ガス後プラスなら依頼を出す。
割り込みではない（未確定の取引は見ない。だれでも呼べる関数を、開いた後に自分で呼ぶ）。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_govexec_comet_multi"
RELAY = "http://127.0.0.1:8545/paper/"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
ZERO = "0x" + "0" * 40
UNI, PANCAKE = "0x1f98431c8ad98523631ae4a59f267346ea31f984", "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
OP_WETH = "0x4200000000000000000000000000000000000006"
# receiver：Comet.governor() → timelock.admin() で 12-26 に読んだ、だれでも executeProposal を呼べる口。
# lenders：("morpho" か "aave", 番地)。上から順に、base の通貨の残高が足りるものを使う。cash：送る係が換金できるお金と認める base（それ以外の base は最後に usdc へ替える）。
# native：ガスの通貨のドルを読む (Comet, 資産)。
CHAINS = {
    "base": {"receiver": "0x18281dfc4d00905da1aaa6731414eaba843c468a", "weth": OP_WETH, "usdc": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
             "comets": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x46e6b214b524310239732d51387075e0e70970bf",
                        "0x2c776041ccfe903071af44aa147368a9c8eea518"),
             "lenders": (("morpho", MORPHO), ("aave", "0xa238dd80c259a72e81d7e4664a9801593f98d1c5")),
             "v3": ("0x33128a8fc17869897dce68ed026d694621f6fdfd", PANCAKE), "cl": ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", "0x9cb220581b91b0c83223012fe69688b92ad07a76"), "alg": (),
             "native": ("0xb125e6687d4313864e53df431d5425969c15eb2f", OP_WETH), "block_sec": 0.2, "log_chunk": 2_000},
    "arbitrum": {"receiver": "0x42480c37b249e33aabaf4c22b20235656bd38068", "weth": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "usdc": "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
                 "comets": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0xa5edbdd9646f8dff606d7448e414884c7d905dca", "0x6f7d514bbd4aff3bcd1140b7344b32f063dee486",
                            "0xd98be00b5d27fc98112bde293e487f8d4ca57d07"),
                 "lenders": (("aave", "0x794a61358d6845594f94dc1db02a252b5b4814ad"),),
                 "v3": (UNI, PANCAKE), "cl": (), "alg": ("0x1a3c9b1d2f0529d97f2afc5136cc23e58f1fd35b",),
                 "native": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"), "block_sec": 0.25, "log_chunk": 10_000},
    "optimism": {"receiver": "0xc3a73a70d1577cd5b02da0ba91c0afc8fa434daf", "weth": OP_WETH, "usdc": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
                 "comets": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x995e394b8b2437ac8ce61ee0bc610d617962b214", "0xe36a30d249f7761327fd973001a32010b521b6fd"),
                 "lenders": (("aave", "0x794a61358d6845594f94dc1db02a252b5b4814ad"),),
                 "v3": (UNI,), "cl": ("0xcc0bddb707055e04e497ab22a59c2af4391cd12f",), "alg": (),
                 "native": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", OP_WETH), "block_sec": 2, "log_chunk": 10_000},
    "polygon": {"receiver": "0x18281dfc4d00905da1aaa6731414eaba843c468a", "weth": "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619", "usdc": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
                "comets": ("0xf25212e676d1f7f89cd72ffee66158f541246445", "0xaeb318360f27748acb200ce616e389a6c9409a07"),
                "lenders": (("aave", "0x794a61358d6845594f94dc1db02a252b5b4814ad"),),
                "v3": (UNI,), "cl": (), "alg": ("0x411b0facc3489691f28ad58c47006af5e3ab3a28",),
                "native": ("0xaeb318360f27748acb200ce616e389a6c9409a07", "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"), "block_sec": 1, "log_chunk": 10_000},
    "linea": {"receiver": "0x1f71901daf98d70b4baf40de080321e5c2676856", "weth": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f", "usdc": "0x176211869ca2b568f2a7d4ee941e073a821ee1ff",
              "comets": ("0x8d38a3d6b3c3b7d96d6536da7eef94a9d7dbc991", "0x60f2058379716a64a7a5d29219397e79bc552194"),
              "lenders": (("aave", "0xc47b8c00b0f69a36fa203ffeac0334874574a8ac"),),
              "v3": ("0x31fafd4889fa1269f7a13a66ee0fb458f27d72a9", PANCAKE), "cl": (), "alg": (), "sync": ("0x37bac764494c8db4e54bde72f6965bea9fa0ac2d",),
              "native": ("0x8d38a3d6b3c3b7d96d6536da7eef94a9d7dbc991", "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"), "block_sec": 2, "log_chunk": 10_000},
    "unichain": {"receiver": "0x4b5dee60531a72c1264319ec6a22678a4d0c8118", "weth": OP_WETH, "usdc": "0x078d782b760474a361dda0af3839290b0ef57ad6",
                 "comets": ("0x2c7118c4c88b9841fcf839074c26ae8f035f2921", "0x6c987dde50db1dcdd32cd4175778c2a291978e2a"),
                 "lenders": (("morpho", "0x8f5ae9cddb9f68de460c77730b018ae7e04a140a"),),
                 "v3": ("0x1f98400000000000000000000000000000000003",), "cl": (), "alg": (),
                 "native": ("0x2c7118c4c88b9841fcf839074c26ae8f035f2921", OP_WETH), "block_sec": 1, "log_chunk": 10_000},
    # Ethereum は受け取り口でなく Compound の Governor（execute(uint256)。12-26 に 629 番の 1 つ前のブロックで、無関係の番地から通ることを確かめた。実行は開いて 約 3 分後だった）。
    # base が WBTC・wstETH の市場は、値段の建て方を確かめていないので入れない
    "ethereum": {"receiver": "0x309a862bbc1a00e45506cb8a802d1ff10004c8c0", "governor": True, "weth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "usdc": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
                 "comets": ("0xc3d688b66703497daa19211eedff47f25384cdc3", "0xa17581a9e3356d9a858b789d68b4d866e593ae94", "0x3afdc9bca9213a35503b077a6072f3d0d5ab0840",
                            "0x5d409e56d886231adaf00c8775665ad0f9897b56"),
                 "lenders": (("morpho", MORPHO), ("aave", "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2")),
                 "v3": (UNI, PANCAKE), "cl": (), "alg": (),
                 "native": ("0xc3d688b66703497daa19211eedff47f25384cdc3", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"), "block_sec": 12, "log_chunk": 10_000},
    # 市場はもう畳まれた（借金 3.5 ドル）。過去のブロックでの再現（勝者の回）と、次の変更のために残す
    "scroll": {"receiver": "0xc6bf5a64896d679cf89843dbec6c0f5d3c9b610d", "weth": "0x5300000000000000000000000000000000000004", "usdc": "0x06efdbff2a14a7c8e15944d1f4a48f9f95f663a4",
               "comets": ("0xb2f97c1bd3bf02f5e74d13f02e3e26f93d77ce44",),
               "lenders": (("aave", "0x11fcfe756c05ad438e312a7fd934381537d3cffe"),),
               "v3": ("0x70c62c8b8e801124a4aa81ce07b637a3e83cb919",), "cl": (), "alg": (), "sync": ("0x37bac764494c8db4e54bde72f6965bea9fa0ac2d",),
               "native": ("0xb2f97c1bd3bf02f5e74d13f02e3e26f93d77ce44", "0x5300000000000000000000000000000000000004"), "block_sec": 1, "log_chunk": 10_000},
}
# 送る係（live/ai_live.py の CASH）が換金できるお金と認める base の通貨。ここに無い base（USDS・USD₮0・AERO など）は、同じ取引の終わりに usdc へ替える
CASH_BASES = ("0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", OP_WETH, "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
              "0xaf88d065e77c8cc2239327c5edb3a432268e5831", "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9",
              "0x0b2c639c533813f4aa9d7837caf62653d097ff85", "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58", "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
              "0xc2132d05d31c914a87c6611c10748aeb04b58e8f", "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f", "0x176211869ca2b568f2a7d4ee941e073a821ee1ff",
              "0x078d782b760474a361dda0af3839290b0ef57ad6", "0x06efdbff2a14a7c8e15944d1f4a48f9f95f663a4",
              "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "0xdac17f958d2ee523a2206206994597c13d831ec7")
V3_FEES, CL_TICKS = (100, 500, 2500, 3000, 10000), (1, 10, 50, 100, 200)

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"   # 仮の置き場所（試算はいつもここ。本番の番地は依頼を作る時だけ使う）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"  # 仮の owner（eth_call の from に使うだけ）

E18 = 10 ** 18
LOOK_SEC = 3600               # 予約を見る間隔。予約から開くまで 24 時間あるので、これで見落とさない
LAST_IDS = 4                  # 毎回読み直す、新しい方の予約の数
STEP_SEC = 24                 # 1 回に使ってよい時間
HOT_BEFORE, HOT_AFTER = 40, 900   # 開く時刻の前後で、1 回の中で続けて見る秒数
KEEP_SEC = 6 * 3600           # だれかが実行してから、残りを見続ける秒数
FAR_SEC, NEAR_SEC = 1800, 300 # 予行の間隔：開くまで 1 時間より長い時・短い時
COOL_SEC = 60                 # 開いて HOT_AFTER を過ぎた後に試す間隔
BACK_SEC = 500 * 86400        # 借り手を集めるためにさかのぼる長さ
LOG_CHUNKS, LOG_BUDGET_SEC, LOG_MIN, LOG_TIMEOUT = 12, 10, 500, 10
MAX_BORROWERS, READ_CHUNK = 20_000, 100
WATCH_MAX = 300               # 開いた後に毎回読む人数（借金の大きい順）
MAX_ABSORB = 12               # 1 取引で引き取らせる人数
MAX_LOTS, MAX_ROUTES = 3, 4
FRACS = ((1, 1), (1, 2), (1, 3), (1, 5), (1, 10), (1, 30))
MAX_JOB_LOTS = 5              # 1 取引に入れる買い取りの数（担保 × 売り場）
SIM_GAS = 14_000_000
GAS_EXEC, GAS_ABSORB, GAS_LOT = 1_500_000, 250_000, 600_000   # 見積もりが使えない時のガス
L1_FEE_USD = 0.02
MIN_LOT_USD, MIN_DEBT_USD, MIN_NET_USD = 5.0, 1.0, 0.05
INTENT_AGAIN_SEC = 10
MIN_SQRT, MAX_SQRT = 4295128740, 1461446703485210103287273052203988822378723970341
SESSION = requests.Session()
_SEL = {}


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    if sig not in _SEL:
        _SEL[sig] = kec(sig.encode())[:4]
    return _SEL[sig]


def cd(sig, *a):
    t = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(t.split(","), list(a)) if t else b"")


STEP_T = "(address,address,address,uint256,bytes)[]"
RUN_TYPES = [STEP_T, "address", "uint256", "address[]"]
S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
T_WITHDRAW = "0x" + kec(b"Withdraw(address,address,uint256)").hex()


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
    try:
        r = SESSION.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def eth_call(chain, tx, at=None, override=None):
    """at を渡すと時刻だけ進めて読む（予行）。"""
    extra = [override or {}, {"time": hex(at)}] if at else ([override] if override else [])
    return bytes.fromhex(rpc(chain, "eth_call", [tx, "latest"] + extra, 30)[2:])


def read_many(chain, calls, at=None, n=READ_CHUNK):
    """まとめて読む。→ [bytes か None]"""
    out = []
    for i in range(0, len(calls), n):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + n]]])
        raw = eth_call(chain, {"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, at)
        out += [bytes(r) if ok else None for ok, r in decode(["(bool,bytes)[]"], raw)[0]]
    return out


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big") if b and len(b) >= 32 * i + 32 else 0


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    m = str(e).lower()
    if "range" in m or "too large" in m or "too many" in m or "response size" in m or "too complex" in m or "limit exceeded" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] == "0x" + E_STEP.hex():
        try:
            i, ret = decode(["uint256", "bytes"], bytes.fromhex(d[10:]))
            if ret[:4] == E_STEP:                 # 借りている間の手順の失敗。中の番号も出す
                return "sim_revert_protocol", f"step{i}.{decode(['uint256', 'bytes'], ret[4:])[0]}"
            return "sim_revert_protocol", f"step{i}"
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "StepFailed:?"
    if "out of gas" in str(e).lower():
        return "sim_too_heavy", "out_of_gas"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def exec_call(chain, pid):
    """決定の実行（だれでも呼べる）。L2 は受け取り口、Ethereum は Governor。"""
    c = CHAINS[chain]
    return c["receiver"], cd("execute(uint256)" if c.get("governor") else "executeProposal(uint256)", pid)


def states(chain):
    """state(id) の番号（待ち、実行済み）。"""
    return (5, 7) if CHAINS[chain].get("governor") else (0, 2)


def swaps(me, path):
    """path＝[(池, 渡す通貨, 受け取る通貨, 金庫), ...]。どれも、その時に持っている渡す通貨を全部替える。
    金庫が空なら Uniswap v3 型。金庫があれば SyncSwap の Classic（金庫に送る → 預ける → 替える。呼び返しは無い。2＝ラップした形で受け取る）。"""
    out = []
    for pool, a, b, vault in path:
        if vault:
            out += [(a, ZERO, a, 36, cd("transfer(address,uint256)", vault, 0)), (vault, ZERO, ZERO, 0, cd("deposit(address,address)", a, pool)),
                    (pool, ZERO, ZERO, 0, cd("swap(bytes,address,address,bytes)", encode(["address", "address", "uint8"], [a, me, 2]), me, ZERO, b""))]
            continue
        zero = int(a, 16) < int(b, 16)
        out.append((pool, pool, a, 68, cd("swap(address,bool,int256,uint160,bytes)", me, zero, 0, MIN_SQRT if zero else MAX_SQRT, b"")))
    return out


def run_data(chain, job, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。
    job＝{pid, comet, base, users, lender, lots: [{asset, amount, path}], out, out_path}。
    実行と引き取りは Multicall3 を通して「失敗しても続ける」形で呼ぶ＝先に実行した人・先に引き取った人がいても、残りに進める。
    買い取り以降は断られたら全部取り消し。"""
    c, comet, base = CHAINS[chain], job["comet"], job["base"]
    tries = [exec_call(chain, job["pid"])] + [(comet, cd("absorb(address,address[])", me, [u])) for u in job["users"]]
    total = sum(x["amount"] for x in job["lots"])
    inner = [(base, ZERO, ZERO, 0, cd("approve(address,uint256)", comet, total))]
    for x in job["lots"]:
        inner.append((comet, ZERO, ZERO, 0, cd("buyCollateral(address,uint256,uint256,address)", x["asset"], 0, x["amount"], me)))
        inner += swaps(me, x["path"])
    kind, lender = job["lender"]
    loan = (cd("flashLoan(address,uint256,bytes)", base, total, encode(["address", STEP_T], [base, inner])) if kind == "morpho"
            else cd("flashLoanSimple(address,address,uint256,bytes,uint16)", me, base, total, encode([STEP_T], [inner]), 0))
    steps = [(MULTICALL3, ZERO, ZERO, 0, S_TRY + encode(["bool", "(address,bytes)[]"], [False, tries])), (lender, lender, ZERO, 0, loan)]
    steps += swaps(me, job["out_path"])
    left = sorted(({x["asset"] for x in job["lots"]} | {t for x in job["lots"] for h in x["path"] for t in h[1:3]} | {t for h in job["out_path"] for t in h[1:3]} | {base}) - {job["out"]})
    return S_RUN + encode(RUN_TYPES, [steps, job["out"], min_profit, left])


def dry_override():
    return {DRY_ADDR: {"code": RUNTIME}}


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。届かなければ None（依頼を出さない）。"""
    low = cost * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def executor(chain):
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(chain)
    return a.lower() if a else None


def proposal(raw):
    """proposals(id) の答え → (開く時刻, 実行済みか)。語は id,（空）, eta, executed か id, eta, executed。"""
    n = len(raw) // 32
    return (word_int(raw, n - 2), bool(word_int(raw, n - 1))) if n >= 3 else (0, False)


def cuts(before, after):
    """清算の基準が下がるか、値段の係が替わる市場 → {comet: [[資産, 前の基準, 後の基準], ...]}"""
    out = {}
    for (comet, asset), (feed, lcf) in before.items():
        f2, l2 = after.get((comet, asset), (feed, lcf))
        if l2 < lcf or f2 != feed:
            out.setdefault(comet, []).append([asset, lcf / E18, l2 / E18])
    return out


# ---------- 読む ----------

def after_exec(chain, pid, calls, at=None, extra=(), n=READ_CHUNK):
    """同じ 1 回の読みの中で、先に決定を実行（extra があれば引き取りも）してから calls を読む。もう実行済みなら、いまの値になる。"""
    pre = [exec_call(chain, pid)] + list(extra)
    out = []
    for i in range(0, len(calls), n):
        out += read_many(chain, pre + calls[i:i + n], at, n + len(pre))[len(pre):]
    return out


def infos(chain, st, pid=None, at=None):
    """{(comet, 資産): (値段の係, 清算の基準)}"""
    keys = [(m, i) for m, v in st["markets"].items() for i in range(v["n"])]
    calls = [(m, cd("getAssetInfo(uint8)", i)) for m, i in keys]
    r = after_exec(chain, pid, calls, at) if pid else read_many(chain, calls)
    out = {}
    for (m, _), x in zip(keys, r):
        if x and len(x) >= 256:
            out[m, word_addr(x[32:64])] = (word_addr(x[64:96]), word_int(x, 5))
    return out


def native_usd(chain, st):
    """ガスの通貨のドル（Comet の値段の係）。読めなければ 0。"""
    comet, tok = CHAINS[chain]["native"]
    feed = infos(chain, st).get((comet, tok), (None,))[0]
    return word_int(read_many(chain, [(comet, cd("getPrice(address)", feed))])[0]) / 1e8 if feed else 0


def load_markets(chain, st, now):
    if st.get("markets") and now - st.get("markets_t", 0) < 86400:
        return
    out = {}
    cs = CHAINS[chain]["comets"]
    sigs = ("baseToken()", "baseScale()", "numAssets()", "baseTokenPriceFeed()")
    r = read_many(chain, [(m, cd(s)) for m in cs for s in sigs])
    for k, m in enumerate(cs):
        x = r[4 * k:4 * k + 4]
        if any(not y for y in x):
            raise ValueError("market_config_bad")
        out[m] = {"base": word_addr(x[0]), "scale": word_int(x[1]), "n": min(word_int(x[2]), 30), "feed": word_addr(x[3])}
    st["markets"] = out
    eth = native_usd(chain, st) if any(v["base"] == CHAINS[chain]["weth"] for v in out.values()) else 0
    for m, x in zip(out, read_many(chain, [(m, cd("getPrice(address)", v["feed"])) for m, v in out.items()])):
        # WETH 建ての市場の値段は ETH 建て（base ＝ 1）で返る。ドルにするには ETH の値段を掛ける（12-26 に 3 チェーンで 1.0 と返った）
        out[m]["mul"] = eth if out[m]["base"] == CHAINS[chain]["weth"] else 1.0
        out[m]["usd"] = word_int(x) / 1e8 * out[m]["mul"]      # 塵を外すためだけの値段（1 日に 1 回）
        if not out[m]["usd"] > 0:
            st.pop("markets")
            raise ValueError("market_config_bad")
    st["markets_t"] = now


def look(chain, st, ts, now, res):
    """1 時間に 1 回：新しい予約のうち、清算の基準か値段の係が変わるものを覚える。"""
    if now - st.get("look_t", 0) < LOOK_SEC:
        return
    load_markets(chain, st, now)
    rc = CHAINS[chain]["receiver"]
    n = read_many(chain, [(rc, cd("proposalCount()"))])[0]
    if not n:
        raise ValueError("market_config_bad")
    n = word_int(n)
    ids = list(range(max(1, n - LAST_IDS + 1), n + 1))
    gov, wait = CHAINS[chain].get("governor"), states(chain)[0]
    r = read_many(chain, [(rc, cd("proposalEta(uint256)" if gov else "proposals(uint256)", i)) for i in ids] + [(rc, cd("state(uint256)", i)) for i in ids])
    before = None
    for k, i in enumerate(ids):
        if not r[k] or r[len(ids) + k] is None:
            raise RpcError({"message": "予約が読めない"})
        eta = word_int(r[k]) if gov else proposal(r[k])[0]
        if word_int(r[len(ids) + k]) != wait or not eta or str(i) in st.setdefault("pending", {}):
            continue
        before = before or infos(chain, st)
        cut = cuts(before, infos(chain, st, i, max(ts, eta) + 1))
        st["seen"] = (st.get("seen") or [])[-5:] + [{"id": i, "eta": eta, "cut": len(cut)}]
        if cut:
            st["pending"][str(i)] = {"id": i, "opens": eta, "cut": cut}
    st.update({"look_t": now, "count": n})


def scan_borrowers(chain, st, head, comets, res):
    """基準の下がる市場の Withdraw（借りた時に必ず出る）を、いまから昔へ読む。新しい分も足す。"""
    c, known = CHAINS[chain], st.setdefault("borrowers", {})
    st.setdefault("fwd", head + 1)
    st.setdefault("back", head + 1)
    floor, t0 = max(1, head - int(BACK_SEC / c["block_sec"])), time.time()
    for i in range(LOG_CHUNKS + 1):
        w = st.get("chunk", c["log_chunk"])
        frm, to = (st["fwd"], min(head, st["fwd"] + w - 1)) if i == 0 else (max(floor, st["back"] - w), st["back"] - 1)
        if i and (time.time() - t0 > LOG_BUDGET_SEC or to < floor or len(known) >= MAX_BORROWERS):
            break
        if frm > to:
            continue
        try:
            got = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": sorted(comets), "topics": [T_WITHDRAW]}], LOG_TIMEOUT) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "withdraw:" + str(e)[:110])
            if k == "rpc_range" or "timed out" in str(e).lower():
                st["chunk"] = max(LOG_MIN, w // 2)
            break
        st["chunk"] = min(c["log_chunk"], w * 5 // 4)
        for lg in got:
            known.setdefault(lg["address"].lower() + "|0x" + lg["topics"][1][-40:].lower(), 0)
        if i == 0:
            st["fwd"] = to + 1
        else:
            st["back"] = frm
    st["back_left"] = max(0, st["back"] - floor)


def absorbable(chain, st, p, comet, at, hot):
    """実行の後に割れている借り手を、借金の大きい順に。→ [(借金, 借り手)]。hot：開く直前と後は、前に見つけた人だけを読む。"""
    known = [k.split("|")[1] for k in st.get("borrowers", {}) if k.startswith(comet)]
    watch = (p.get("watch") or {}).get(comet)
    users = watch if hot and watch else known
    if not users:
        return []
    r = after_exec(chain, p["id"], [(comet, cd("isLiquidatable(address)", u)) for u in users], at)
    bad = [u for u, x in zip(users, r) if word_int(x)]
    debt = [word_int(x) for x in read_many(chain, [(comet, cd("borrowBalanceOf(address)", u)) for u in bad])] if bad else []
    out = sorted(zip(debt, bad), reverse=True)
    if not (hot and watch):
        p.setdefault("watch", {})[comet] = [u for _, u in out[:WATCH_MAX]]
    return out


def pools(chain, a, b):
    """a と b の池 [(池, 金庫)] を、b の深さの順に。"""
    c = CHAINS[chain]
    q = [(f, cd("getPool(address,address,uint24)", a, b, x)) for f in c["v3"] for x in V3_FEES]
    q += [(f, cd("getPool(address,address,int24)", a, b, x)) for f in c["cl"] for x in CL_TICKS]
    q += [(f, cd("poolByPair(address,address)", a, b)) for f in c["alg"]]
    ps = sorted({word_addr(x) for x in read_many(chain, q) if x and len(x) >= 32} - {ZERO})
    bal = [word_int(x) for x in read_many(chain, [(b, cd("balanceOf(address)", p)) for p in ps])] if ps else []
    out = [(n, p, "") for n, p in zip(bal, ps) if n]
    for f in c.get("sync", ()):                               # 通貨は共通の金庫にあるので、池の残高でなく getReserves で深さを見る
        x = read_many(chain, [(f, cd("getPool(address,address)", a, b))])[0]
        p = word_addr(x) if x and len(x) >= 32 else ZERO
        if p != ZERO:
            v, g = read_many(chain, [(p, cd("vault()")), (p, cd("getReserves()"))])
            if v and g and len(g) >= 64:
                out.append((word_int(g, 0 if int(b, 16) < int(a, 16) else 1), p, word_addr(v)))
    return [(p, v) for n, p, v in sorted(out, reverse=True) if n]


def routes(chain, a, b):
    """a → b の道。直の池を深い順に 2 つと、WETH・USDC を挟む道を 1 つずつ。"""
    if a == b:
        return [[]]
    out = [[(p, a, b, v)] for p, v in pools(chain, a, b)[:2]]
    for mid in (CHAINS[chain]["weth"], CHAINS[chain]["usdc"]):
        if mid not in (a, b):
            x = pools(chain, a, mid)
            y = pools(chain, mid, b) if x else []
            if x and y:
                out.append([(x[0][0], a, mid, x[0][1]), (y[0][0], mid, b, y[0][1])])
    return out[:MAX_ROUTES]


def cached_routes(chain, st, a, b, now):
    c, k = st.setdefault("routes", {}), a + "|" + b
    if k not in c or now - c[k]["t"] > 6 * 3600:
        c[k] = {"t": now, "r": routes(chain, a, b)}
    return [[tuple(h) for h in r] for r in c[k]["r"]]


def lender_for(chain, base, need):
    """base を貸せる所。Morpho は自分の残高、Aave は aToken の残高を見る。→ (種類, 番地, 貸せる額) か None"""
    for kind, a in CHAINS[chain]["lenders"]:
        holder = a
        if kind == "aave":
            r = read_many(chain, [(a, cd("getReserveData(address)", base))])[0]
            holder = word_addr(r[256:288]) if r and len(r) >= 288 else ZERO
        have = word_int(read_many(chain, [(base, cd("balanceOf(address)", holder))])[0]) if holder != ZERO else 0
        if have > need // 20:
            return kind, a, have * 99 // 100
    return None


def simulate(chain, job, at=None):
    """本番と同じ手順を仮の番地で動かす。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, job, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        eth_call(chain, tx, at, dry_override())
    except RpcError as e:
        if e.data[:10] == "0x" + E_NOPROFIT.hex():
            return int(e.data[10:74], 16)
        raise
    raise RpcError({"message": "execution reverted", "data": "0x"})      # 通るはずが無い（最低利益が大きすぎる）


def lots_of(chain, st, p, comet, users, at):
    """実行と引き取りの後に売り物になる担保 → [{asset, need, usd}]（ドルの大きい順）と base のドル。準備金が目標を超えていて売られない時は空。"""
    m = st["markets"][comet]
    assets = [a for (c, a) in infos(chain, st) if c == comet]
    pre = [(comet, cd("absorb(address,address[])", ZERO, [u])) for u in users]
    unit = m["scale"]
    calls = [(comet, cd("getReserves()")), (comet, cd("targetReserves()")), (comet, cd("getPrice(address)", m["feed"]))]
    calls += [(comet, cd("getCollateralReserves(address)", a)) for a in assets] + [(comet, cd("quoteCollateral(address,uint256)", a, unit)) for a in assets]
    r = after_exec(chain, p["id"], calls, at, pre, len(calls))
    if any(not x for x in r[:3]):
        raise RpcError({"message": "引き取りの後の在庫が読めない"})
    px = word_int(r[2]) / 1e8 * m["mul"]
    if int.from_bytes(r[0][:32], "big", signed=True) >= word_int(r[1]):
        return [], px, "not_for_sale"
    out = []
    for i, a in enumerate(assets):
        have, q = word_int(r[3 + i]), word_int(r[3 + len(assets) + i])
        if have and q:
            need = unit * have // q * 9999 // 10000
            out.append({"asset": a, "need": need, "usd": need / unit * px})
    return sorted((x for x in out if x["usd"] >= MIN_LOT_USD), key=lambda x: -x["usd"])[:MAX_LOTS], px, "ok"


def plan(chain, st, p, row, deadline, at=None, hot=False):
    """市場ごとに、割れた人を引き取らせて担保を買って売る形を試し、いちばん残るものを選ぶ。→ (最小単位の儲け, ドル, job) か None。"""
    now, best, why = time.time(), None, {}
    for comet in p["cut"]:
        m = st["markets"][comet]
        bad = absorbable(chain, st, p, comet, at, hot)
        users = [u for d, u in bad if d / m["scale"] * m["usd"] >= MIN_DEBT_USD][:MAX_ABSORB]
        row.setdefault("absorbable", {})[comet] = [len(bad), round(sum(d for d, _ in bad) / m["scale"], 4)]
        lots, px, state = lots_of(chain, st, p, comet, users, at)
        row.setdefault("lots", {})[comet] = [state] + [[x["asset"], round(x["usd"], 2)] for x in lots]
        if not lots:
            continue
        lender = lender_for(chain, m["base"], sum(x["need"] for x in lots))
        if not lender:
            why["no_lender"] = why.get("no_lender", 0) + 1
            continue
        out = m["base"] if m["base"] in CASH_BASES else CHAINS[chain]["usdc"]
        outs = cached_routes(chain, st, m["base"], out, now)
        if not outs:
            why["no_route"] = why.get("no_route", 0) + 1
            continue
        usd = lambda got: got / m["scale"] * px if out == m["base"] else got / 1e6  # noqa: E731,B023
        head = {"pid": p["id"], "comet": comet, "base": m["base"], "users": users, "lender": lender[:2], "out": out, "out_path": outs[0]}
        good = []                                            # (儲け, 買い取り 1 件)。担保 × 売り場ごとに、いちばん残る額
        for x in lots:
            for path in cached_routes(chain, st, x["asset"], m["base"], now):
                top = None
                for a, b in FRACS:
                    amt = min(x["need"] * a // b, lender[2])
                    if time.time() > deadline:
                        break
                    one = {"asset": x["asset"], "amount": amt, "path": path}
                    try:
                        got = simulate(chain, {**head, "lots": [one]}, at)
                    except Exception as e:  # noqa: BLE001
                        n = classify_revert(e)[1]
                        why[n] = why.get(n, 0) + 1
                        continue
                    if top and got <= top[0]:
                        break                                # 小さくしても増えないなら、その売り場はここまで
                    if got > 0:
                        top = (got, one)
                if top:
                    good.append(top)
        if not good:
            continue
        good.sort(key=lambda g: -g[0])
        cur, picked, need = good[0][0], [good[0][1]], {x["asset"]: x["need"] for x in lots}
        for _, one in good[1:]:                               # 残りを 1 つずつ足して、増える時だけ残す（同じ担保を別の売り場にも分ける）
            if len(picked) >= MAX_JOB_LOTS or time.time() > deadline:
                break
            used = sum(q["amount"] for q in picked if q["asset"] == one["asset"])
            amt = min(one["amount"], need[one["asset"]] - used, lender[2] - sum(q["amount"] for q in picked))
            if amt <= 0:
                continue
            more = picked + [{**one, "amount": amt}]
            try:
                got = simulate(chain, {**head, "lots": more}, at)
            except Exception as e:  # noqa: BLE001
                row["combine"] = classify_revert(e)[1]
                continue
            if got > cur:
                cur, picked = got, more
        if best is None or usd(cur) > best[1]:
            best = (cur, usd(cur), {**head, "lots": picked})
    if why:
        row["reverts"] = why
    if not best:
        row["result"] = "no_profit" if any(len(x) > 1 for x in row.get("lots", {}).values()) else "no_stock"
        return None
    row.update({"result": "sim_ok", "usd": round(best[1], 4), "users": len(best[2]["users"]), "bought": [[x["asset"], x["amount"]] for x in best[2]["lots"]]})
    return best


def cost_of(chain, st, job, at=None):
    """(ガス, ドル, 見積もりの出所)。値段は Comet の値段の係。取れなければドルは None。"""
    gas, src = GAS_EXEC + GAS_ABSORB * len(job["users"]) + GAS_LOT * len(job["lots"]), "fallback"
    if not at:
        try:
            tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, job, 1).hex(), "gas": hex(SIM_GAS)}
            gas, src = int(rpc(chain, "eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
        except Exception:  # noqa: BLE001
            pass
    px = native_usd(chain, st)
    if not px > 0:
        return gas, None, src
    return gas, gas * int(rpc(chain, "eth_gasPrice", []), 16) / 1e18 * px + L1_FEE_USD, src


def executed(chain, p, block, now):
    """他人が実行したかを見る。→ 実行済みなら True。見つけた時刻とブロックを残す。"""
    if p.get("exec_t"):
        return True
    r = read_many(chain, [(CHAINS[chain]["receiver"], cd("state(uint256)", p["id"]))])[0]
    if not r or word_int(r) != states(chain)[1]:
        return False
    p.update({"exec_t": now, "exec_seen_block": block})
    return True


def finish(st, p, why):
    cum = st.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    ready = (p.get("rehearsal") or {}).get("result") == "sim_ok"
    kind = "won_race" if p.get("positive_block") and p["positive_block"] < p.get("exec_seen_block", 0) else "lost_race" if ready and p.get("exec_t") else "unknown"
    cum[kind] += 1
    st["done"] = (st.get("done") or [])[-9:] + [{k: p.get(k) for k in ("id", "opens", "exec_seen_block", "positive_block", "rehearsal", "live")} | {"race": kind, "why": why}]


def intent(chain, p, best, cost):
    me = executor(chain)
    unit = best[0] / best[1]                                  # 1 ドルあたりの最小単位
    mp = min_profit_for(best[0], int(cost * unit) + 1)
    if not me or not mp:
        return None
    return {"chain": chain, "why": f"Compound v3 の畳みの実行・引き取り {len(best[2]['users'])} 人・買い取り 純益 {best[1] - cost:.2f} ドル",
            "data": "0x" + run_data(chain, best[2], mp, me).hex()}


def work(chain, st, p, ts, block, deadline, res):
    """予約 1 件。続けて見るなら True、終わりなら False。"""
    now, left = time.time(), p["opens"] - ts
    if left > 0:                                              # 開く前：予行だけ。成績に数えない
        gap = FAR_SEC if left > 3600 else NEAR_SEC
        if left <= HOT_BEFORE or now - p.get("t", 0) < gap:
            return True
        p["t"], row = now, {"t": int(now)}
        try:
            plan(chain, st, p, row, deadline, p["opens"] + 1)
        except Exception as e:  # noqa: BLE001
            row["kind"], row["result"] = classify_revert(e)
        p["rehearsal"] = row
        return True
    if executed(chain, p, block, now) and now - p["exec_t"] > KEEP_SEC:
        finish(st, p, "watched")
        return False
    if not p.get("exec_t") and left < -15 * 86400:            # 開いてから 15 日たっても実行されない（期限切れ）
        finish(st, p, "expired")
        return False
    if -left > HOT_AFTER and now - p.get("t", 0) < COOL_SEC:
        return True
    p["t"], row = now, {"t": int(now)}
    best = plan(chain, st, p, row, deadline, None, True)
    p["live"] = row
    if not best:
        fail(res, "no_opportunity")
        return True
    if not p.get("counted"):
        p["counted"] = True
        res["opportunities"] += 1
    gas, cost, src = cost_of(chain, st, best[2])
    if cost is None:
        fail(res, "price_unreliable")
        return True
    net = best[1] - cost
    row.update({"gas": gas, "gas_src": src, "gas_usd": round(cost, 4), "net_usd": round(net, 4)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return True
    res["sim_positive_now"] += 1
    if now - p.get("intent_t", 0) >= INTENT_AGAIN_SEC:
        it = intent(chain, p, best, cost)
        if it:
            p["intent_t"] = now
            res.setdefault("intents", []).append(it)
    if not p.get("positive_block"):                           # 同じ機会は 1 回だけ数える
        p["positive_block"] = block
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    return True


def step_chain(chain, st, res, end):
    now = time.time()
    quiet = not st.get("pending")
    if quiet and now - st.get("look_t", 0) < LOOK_SEC:
        return
    b = rpc(chain, "eth_getBlockByNumber", ["latest", False])
    block, ts = int(b["number"], 16), int(b["timestamp"], 16)
    look(chain, st, ts, now, res)
    pend = st.setdefault("pending", {})
    if not pend:
        st.update({"head": block, "borrowers": {}})           # 覚えた予約が無くなったら、借り手の名簿も捨てる
        for k in ("fwd", "back", "back_left"):
            st.pop(k, None)
        return
    lefts = [p["opens"] - ts for p in pend.values()]
    if not any(-HOT_AFTER <= x <= NEAR_SEC for x in lefts):   # 開く直前と直後は、借り手集めに時間を使わない
        scan_borrowers(chain, st, block, {c for p in pend.values() for c in p["cut"]}, res)
    while True:
        for k, p in list(pend.items()):
            if not work(chain, st, p, ts, block, end, res):
                pend.pop(k)
        # 開く時刻の前後だけは、1 回の中で続けて見る（残りは 15〜33 秒の間にも取られていた）。依頼が出たら、すぐ返して送らせる
        if res.get("intents") or time.time() > end - 4 or not any(-HOT_AFTER <= p["opens"] - ts <= HOT_BEFORE for p in pend.values()):
            break
        time.sleep(1)
        b = rpc(chain, "eth_getBlockByNumber", ["latest", False])
        block, ts = int(b["number"], 16), int(b["timestamp"], 16)
    st["head"] = block


def summary(chain, st):
    keep = ("id", "opens", "cut", "rehearsal", "live", "exec_seen_block", "positive_block")
    return {"head": st.get("head"), "count": st.get("count"), "seen": (st.get("seen") or [])[-3:], "borrowers": len(st.get("borrowers", {})), "back_left": st.get("back_left"),
            "pending": [{k: p[k] for k in keep if k in p} for p in (st.get("pending") or {}).values()], "done": (st.get("done") or [])[-2:],
            "race_cum": st.get("race_cum"), "executor": executor(chain)}


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "sim_positive_now": 0, "chains": {}}
    end = time.time() + STEP_SEC
    # 予約のあるチェーンを先に。1 回に見切れなかったチェーンは次の回
    for chain in sorted(CHAINS, key=lambda c: (not state.get(c, {}).get("pending"), state.get(c, {}).get("look_t", 0))):
        st = state.setdefault(chain, {})
        if time.time() < end - 4:
            try:
                step_chain(chain, st, res, end)
            except Exception as e:  # noqa: BLE001
                fail(res, "market_config_bad" if str(e) == "market_config_bad" else rpc_kind(e), chain + ":" + str(e)[:120])
                if not st.get("pending"):                     # 読めないチェーンは 5 分後に見直す（毎回たたかない）
                    st["look_t"] = time.time() - LOOK_SEC + 300
        res["chains"][chain] = summary(chain, st)
    if not any(st.get("pending") for st in state.values() if isinstance(st, dict)):
        fail(res, "no_opportunity")
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
