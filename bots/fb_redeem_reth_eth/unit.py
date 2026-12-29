"""fb_redeem_reth_eth：Rocket Pool の「だれでも分配できる窓」で rETH を割安に買い、定価で ETH に戻す。元手なし・1 取引。清算以外。paper。

作り手：earner-pc（2026-12-25）。実資金なし・送信なし・鍵なし。
期待値：取れた時の利益は 約 0.9 ETH（12-25 の割安の幅。2 月の幅は未確認）だが、9 割を作り手に払うので、手元に残るのは 約 0.09 ETH。
  同じ burn を取り合う相手は利益の 99.2〜100% を払っていて（12-25 に 6 者・7 件）、その相手が窓を狙っていれば負ける＝0。勝てる割合は未確認。
うまくいっている印：rehearsal（次の窓を、時刻だけ進めて本番と同じ取引で試した額）がプラス。窓の間に sim_positive_now と依頼が出る。
だめな印：rehearsal がマイナス（割安が消えた）、pools_ready が減る（運営が先に分配した）、窓が開いたのに依頼が 0。
待っている出来事：2027-02-24 04:10 JST（1 個）、**2027-02-25 13:41 JST（69 個・預け主の分 1,656 ETH）**、2027-03-20 07:09 JST〜（9 個）。どれも 2 日間だけ。
  最後に起きた burn（この相手の形）：下の証拠の取引（12-25 までの 7 日で 100 回）。だれでも分配できる窓の実例はまだ見ていない。
一度きり：はい（窓ごとに 1 回）。

まねた相手（notes/earners/2026-12-25-ethereum-reth-burn-arb.md）：0x26316184…（送り主 0x287a041489a735e51224229a9f997620c4f48c6b）。
  分配で rETH の契約に ETH が入った直後に、借りた WETH で rETH を買って burn。直近 7 日で 100 回・+45.407 ETH。
  例 0x90f5f95e824577a41608cbc83ccf48b7fd4eddd703401385f9021c5e31a0ba0f：60.122 ETH → 60.475 ETH、+0.3525 ETH。
確かめたこと（12-25 10:45 ごろ、公開 RPC。live/Contract.sol をそのまま state override で、時刻だけ窓の 60 秒後にして動かした。ガスの前・未実現）：
  1 個 +0.0871 ETH、4 個 +0.3349、8 個 +0.5824、12 個 +0.7769、16 個 +0.9238（それ以上は売り場が定価に届いて増えない）。
  eth_simulateV1 でガス 499,363（1 個）・1,747,229（12 個）・2,536,210（16 個）、rETH と ETH の残り 0、WETH だけ owner へ。
正直な限界：
  - ふだん（窓の外）の機会は 0 に近い。直近 約 3.3 日で 2 ETH 以上の入金があった 87 ブロックを全部読み、ブロックの終わりに 1 ETH 以上残っていたのは 0 件。
  - 運営は窓の前にいつでも自分で分配できる。そうなると、その分は消える。時計を始めた人（0x46fcb6e27d3d8fd63560ea656e4b4e9da46b9a1b）と競争になる。
  - 送るのは「開いた後のブロックを見てから」なので、開いた最初のブロックには入れない。最初に入るには、時刻に合わせて送る許可が別に要る。
やること：
  1. 毎回、rETH の契約が払える ETH・率・売り場の値段を 1 回の束ねた読み取りで見る。払える ETH が残っていれば（だれかの分配の取り残し）、その分を試算する。
  2. 窓の間は、分配できる minipool を選び、個数を変えて本番と同じ取引を試算し、黒字なら依頼を出す。次のブロックでも残っていたかで勝ち負けを数える（12-27：同じ minipool・同じ取り残しの勝ちは 1 回だけ）。
  3. 6 時間に 1 回、81 個の残高を読み直し、次の窓の予行（rehearsal）をする。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_redeem_reth_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
RETH = "0xae78736cd615f374d3085123a210448e74fc6393"
UW5 = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"             # ETH の値段（Uniswap v3 USDC/WETH 0.05%）
# rETH / WETH の Uniswap v3（工場 0x1f98431c… の getPool で確かめた。rETH が 0 番）。(プール, 手数料 1/100 万)
VENUES = [("0x553e9c493678d8606d6a5ba284643db2110df823", 100), ("0xa4e0faa58465a2d369aa21b3e42d43374c6f9613", 500), ("0xf0e02cf61b31260fd5ae527d58be16312bda59b1", 3000)]
# だれでも分配できる窓：（開く時刻, [minipool]）。開く時刻 ＝ beginUserDistribute の時刻 ＋ 90 日。12-25 に 42,315 個を全部読んだ結果（tools/scout_batch_rpool.py）
WINDOWS = [
    (1803409859, [
        "0x91bcba68d1ed0fd1c96b9d98571c78f7979a7220",
    ]),
    (1803460763, [
        "0x5d3c93d312e747c90691fafba32daff9185ebc05",
    ]),
    (1803462623, [
        "0xe57853873403246383d6ec1d24b5c9eba70957ca",
    ]),
    (1803530495, [
        "0x033a2cb62b45e1479bac3fe2089fc91cec9f2bf1", "0x07b5f7512a0a662a6804ee124065af1162ae38d8", "0x0be58125e27d6bb437b9e2d73de5ae230cfab0a9",
        "0x0ea16fcd7701907f7ef1cb19204617f991d60a2c", "0x12f9312add63ad69a3ce0ebe5d7fcc3a4f243df9", "0x14339595a2c1cfeff6bba7f4e4095eef93495234",
        "0x1b7203e483f6f9f8d2bcdeb4737eef8b05a78d3d", "0x1b7d81756458bb1fdae25742f2b09e366d911e0c", "0x1e8cba0940f86e12ffbf558e6d44b68ea2592d70",
        "0x22a26c2f627ddaddc96385586c3ca89faf1c4ca4", "0x26111ddcf8a8a7e7891b2ab8651735889fc6df98", "0x29400758facfc883bb1a33f44e2fa41dfbc97eed",
        "0x32092f5da90bdd9dd1d61d7d1275160033bc635e", "0x35504bfd5730ff168af517df3867b5311761473c", "0x377328bd9d9338a620de407c423b09c2f404e0a9",
        "0x39c3d6c483ba8b46e325d043ec64f412206c0420", "0x3a1e462ccf380684b080c5f3fd8453f53055ee30", "0x3bd6faa3028ea4d17a8b2122b91be5aab6d91190",
        "0x3e297e5ee7f8fc86fb2a278cfbac8d87bbba6d6c", "0x41507ebdceb2d133b9d08317e648d4396504330c", "0x4217fedba89f203340a1cfbdc11493386dd4f9e9",
        "0x426c26adc9bafdfb559e8b7227c7c34094ba178a", "0x55e1ff2d75d4052b4b8dc2357b0c508b297ba19d", "0x567a7cccd4a696b5308a58c4c60f698f44cd1301",
        "0x5874f41c0fa82af329535814eb0f3235ec18e81c", "0x5ebb1378480acd716195c5e135d19e7ce28a40a1", "0x6824d99093ab2937ca6953941bffaaa68270901d",
        "0x69a4cfa4be6defc8271ce03adfa370714171b356", "0x6d35ddb98e3adf98c07f4ef625b28a1122fef9cf", "0x73ed20342dcbbb46dd352fe4a92c56426bc3a19f",
        "0x7575b7f55a27b56af7e1c1e5517f0b34a27e39a1", "0x7cbd7c3744e8e9b6645a301f3cc7ccce1330e3a6", "0x80f211645aeac83d907d33f689e8ad549ed105f2",
        "0x8248cb4cc7e87c9848e7bd04172f9a6df5f469b5", "0x84ded12b28ef6ccbb80247723e01c29bd7f41c15", "0x87336bcbfbb87d834888f54ddc966d72e600d9d0",
        "0x8ca8fa545343a4dd61923487e5832638acb3abba", "0x98af30899d36da83c82594b60be96ccbcd8c22cf", "0x992a9e7f09e63ba466046340c0bc47e175b78e7c",
        "0x9b0959ba25762ce021d717fad9afeee0e5e099c6", "0x9c12fd95f85301dc7db69f9543e231f80bded116", "0x9f345b7dd4be6e6678e57c7ab507e8cfd44e0191",
        "0xa0aaa0e9a2da9486f480ccafc02b09f458d74217", "0xa25fa58b50be8ee78e214d80bb53af152fd285fa", "0xa7b6152cecc62bc568ab098f87c2bbab793c5217",
        "0xb0105b217bb58da88a503cdafaef0c4f35042688", "0xb1d54c3abedc6ea6e641f23c7b912fce0d710755", "0xb37c5f4a24dfbbf748a35b432686bd76e1e5a9d6",
        "0xb3af7473a20f6a24c37f5d57786588099243ce58", "0xb8db6192ed3e4cc894dc85ba65b90a25c01a226a", "0xbee1ebb8120300f56d94f653be5d0b2e39fd01af",
        "0xc0d345f7b3c9fd92218b4675b574d55aff303663", "0xc54126ddcf11390274602e43c1421f5b2c6882fa", "0xc9226595b3bcdad5bd13c072c947d9f9b56aebbc",
        "0xc99aee8f8c50d635c04ec4513b3824f5600df24a", "0xcf84b29de51a4f419a6a9032f2a0ccc1b99f193c", "0xd475f460bf51c48c522a7879c4fdf24bab0c5e36",
        "0xd67dccafe16ae9e8ce689a22f9ca5976ef3c3819", "0xd69089d6787543b8bbb73be23e7ea0fa09040cdc", "0xd6f6708ade29a40faab125a502d71566ae4e3d96",
        "0xd9b4ed018230ed62f5c942e358e2f76a36ba96c1", "0xe40c0a15f0ff15f713e7b9baf003b6e62a619fc1", "0xe54a62991141c3916465c0f83d8d5ad4099b9d6c",
        "0xecf09f84fc8a0945cd4008a256e3958e94f2dd5c", "0xedcbfd8cfd48916dbd2d867ddedc94a9433d0b9f", "0xf135650af6a5538add7098e15da89f43b0ac4e48",
        "0xf71142b31e8eb124ad90ea54e3d05c5b21f59417", "0xf9c87dc39de8a3d837dc3975c01d6ef68d80aa55", "0xfa8be29ca2f3dcb270be7feb43d372c5bfd4ee73",
    ]),
    (1805494163, [
        "0xf8402f781df5bb3e15c158ffc3993bf61abc3204",
    ]),
    (1805508599, [
        "0x56312230cb899baaac99d7befcbe0c1b2fa7cbde", "0xadaa756f6f7b85868bf43701e66f405960f9a8b8",
    ]),
    (1805533859, [
        "0x403c1198e5ed4d3a3302b2db9d665822b495a2f2", "0x886249ba0b41f92a553e3a9479df85e5b624832c",
    ]),
    (1805537471, [
        "0x52b7c41060a974f20f9087489191e34627296b42",
    ]),
    (1805555579, [
        "0xdf502b55de3734e76ce433d9976eebda7ff30560",
    ]),
    (1805562791, [
        "0x495719b9cd704f4e0365de49f6403c7bf24b211a",
    ]),
    (1805577227, [
        "0xe827a0f37f274aa8039082a7db0f9063e1a40b63",
    ]),
]
WINDOW_SEC = 172_800

E18 = 10 ** 18
COUNTS = [1, 2, 4, 8, 12, 16, 20]                              # 1 取引で分配する個数の候補（20 個で 約 310 万ガス）
MIN_POOL_ETH = 8                                               # だれでも分配できるのは残高 8 ETH 以上だけ
MIN_COLLATERAL = E18 // 2                                      # 窓の外で試算する、払える ETH の下限
EDGE_KEEP = 0.99985                                            # 買う値段の上限：定価 ×（1 − 手数料）から 1.5bp 下
# 利益のうち minProfit を越えた分を作り手に払う割合（1 万分率）。12-25 に、同じ burn の相手の払いを測った：0x72dee5a5… は 6 件とも 87〜88%、
# ブロックの 1〜2 番目で取り合う 6 者は 7 件とも 99.2〜100%。9 割なら前者に勝ち、1 割が残る。後者が窓を狙っていれば負ける
BID_BPS = 9_000
DRY_ADDR = "0x00000000000000000000000000000000000fb1e9"        # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e2"
MIN_NET_USD = 0.5
SIM_GAS = 8_000_000
GAS_BASE, GAS_POOL = 380_000, 140_000                          # 12-25 の eth_simulateV1（1 個 499,363・12 個 1,747,229・16 個 2,536,210）
STEP_SEC = 20
WAIT_SEC = 25                                                  # 窓が開くまでこの秒数以内なら、その回の中で待つ
RESEND_SEC = 60
SURVEY_SEC = 21_600
KEEP = 20

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


TAKE_TYPES = ["(address,uint160)[]", "address[]", "uint256", "uint256", "uint256"]
S_TAKE = sel("take((address,uint160)[],address[],uint256,uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_negative", "SwapShort"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("NoCollateral()").hex(): ("no_opportunity", "NoCollateral"),
    "0x" + sel("NotAllSold(uint256)").hex(): ("sim_revert_route", "NotAllSold"),
}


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
    if j.get("result") is None:
        raise RpcError({"message": f"{method} の答えが空"})
    return j["result"]


def classify(e):
    """失敗 → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if not isinstance(e, (RpcError, requests.RequestException)):
        return "bug", (type(e).__name__ + ": " + str(e))[:80]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    if "beyond" in m or "not found" in m or "missing trie" in m:
        return "rpc_lag", m[:80]
    return "rpc_denied", m[:80]


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_") or kind == "bug":
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 状態 ----------

def multi(calls, block):
    """束ねた読み取り。読めなかったものは None（0 と混ぜない）。"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])
    out = decode(["(bool,bytes)[]"], bytes.fromhex(rpc("eth_call", [{"to": MULTICALL, "data": "0x" + data.hex()}, hex(block)], 25)[2:]))[0]
    if len(out) != len(calls):
        raise RpcError({"message": "Multicall の答えの数が合わない"})
    return [int.from_bytes(v[:32], "big") if ok and len(v) >= 32 else None for ok, v in out]


def head_block(tag="latest"):
    b = rpc("eth_getBlockByNumber", [tag, False])
    return {"n": int(b["number"], 16), "t": int(b["timestamp"], 16), "fee": int(b["baseFeePerGas"], 16)}


def snapshot(block):
    v = multi([(RETH, sel("getTotalCollateral()")), (RETH, sel("getExchangeRate()")), (UW5, sel("slot0()"))] + [(p, sel("slot0()")) for p, _ in VENUES], block)
    if v[0] is None or not v[1] or not v[2]:
        raise RpcError({"message": f"ブロック {block} の状態が読めない"})
    return {"coll": v[0], "rate": v[1], "usd": 1e12 / (v[2] / 2 ** 96) ** 2, "sq": v[3:]}


def balances(pools, block):
    return multi([(MULTICALL, sel("getEthBalance(address)") + encode(["address"], [p])) for p in pools], block)


def legs_for(s):
    """定価より安い売り場だけを、安い順に。→ [(プール, 買う値段の上限の sqrtPriceLimitX96)]"""
    out = []
    for (pool, fee), sq in zip(VENUES, s["sq"]):
        lim = int(math.sqrt(s["rate"] / E18 * (1 - fee / 1e6) * EDGE_KEEP) * 2 ** 96)
        if sq and sq < lim:
            out.append(((sq / 2 ** 96) ** 2 / (1 - fee / 1e6), pool, lim))
    return [(p, lim) for _, p, lim in sorted(out)]


def edge_pct(s):
    """いちばん安い売り場（手数料込み）が定価より何 % 安いか。"""
    px = [(sq / 2 ** 96) ** 2 / (1 - fee / 1e6) for (_, fee), sq in zip(VENUES, s["sq"]) if sq]
    return round((s["rate"] / E18 / min(px) - 1) * 100, 4) if px else None


# ---------- 本番と同じ取引の試算 ----------

def take_data(legs, pools, borrow, min_profit, bid=0):
    """本番で送るのと同じ calldata（探すときは min_profit 0・払い 0＝払う前の利益が返る）。"""
    return S_TAKE + encode(TAKE_TYPES, [legs, pools, borrow, min_profit, bid])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((DRY_OWNER, MORPHO, WETH, RETH))}}}


def simulate(legs, pools, borrow, block, at=None, min_profit=0, bid=0):
    """本番と同じ取引を試す。at があれば、時刻だけをそこへ進める（予行）。→ owner に残る利益（wei。bid が 0 なら払う前の利益）"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(legs, pools, borrow, min_profit, bid).hex(), "gas": hex(SIM_GAS)}
    r = rpc("eth_call", [tx, hex(block), dry_override()] + ([{"time": hex(at)}] if at else []), 30)
    if len(r) != 66:
        raise RpcError({"message": "override is not applied"})      # state override を知らない提供元は空を返す
    return int(r, 16)


def min_profit_for(got, cost):
    """本番の下限（wei、作り手に払った後に owner に残る額）：ガス代の 1.5 倍。届かないときは None（依頼を出さない）。"""
    return None if got < cost * 3 // 2 + 1 else cost * 3 // 2 + 1


def kept_after_bid(got, mp):
    return got - (got - mp) * BID_BPS // 10_000 if mp and got >= mp else got


def evaluate(s, block, base_fee, pools, res, at=None):
    """pools（残高の多い順の [(番地, wei)]）を何個分配するかを試し、いちばん残る計画を返す。無ければ None。"""
    legs = legs_for(s)
    if not legs:
        fail(res, "no_opportunity", None)
        return None
    price = int(base_fee * 1.05) + 10 ** 7                      # 次のブロックの上がりと、いちばん小さいチップ
    best, tried = None, set()
    for n in (COUNTS if pools else [0]):
        n = min(n, len(pools))
        if n in tried:
            continue
        tried.add(n)
        use = pools[:n]
        borrow = s["coll"] + sum(b for _, b in use) + E18           # 払える ETH より多くは要らない（安く買うので余りはそのまま返す）
        try:
            got = simulate(legs, [p for p, _ in use], borrow, block, at)
        except Exception as e:  # noqa: BLE001
            fail(res, *classify(e))
            continue
        cost = (GAS_BASE + GAS_POOL * n) * price
        mp = min_profit_for(got, cost)
        net = kept_after_bid(got, mp) - cost
        if best is None or got - cost > best["got"] - best["cost"]:      # 払いの前で比べる（下限 mp はガス代で決まるので、払いの後で比べるとガスの多い方が良く見える）
            best = {"got": got, "n": n, "legs": legs, "pools": [p for p, _ in use], "borrow": borrow, "cost": cost, "mp": mp, "net": net,
                    "net_usd": round(net / E18 * s["usd"], 3), "gross_usd": round((got - cost) / E18 * s["usd"], 3), "gwei": round(price / 1e9, 4)}
        elif got <= best["got"]:                                    # 売り場が定価に届いた。個数を増やしても増えない
            break
    return best


def good(b):
    return bool(b and b["mp"] and b["net_usd"] >= MIN_NET_USD)


# ---------- 窓 ----------

def window_at(t):
    """時刻 t に開いている窓の minipool。"""
    return [p for s, ps in WINDOWS if s < t < s + WINDOW_SEC for p in ps]


def next_window(t):
    return next(((s, ps) for s, ps in WINDOWS if s >= t), None)


def ready(pools, block):
    """分配できる残高のあるもの（多い順）。読めないものがあれば止める（0 個と混ぜない）。"""
    if not pools:
        return []
    v = balances(pools, block)
    if any(x is None for x in v):
        raise RpcError({"message": "minipool の残高が読めない"})
    return sorted(((p, b) for p, b in zip(pools, v) if b >= MIN_POOL_ETH * E18), key=lambda x: -x[1])


def fresh(state, pools):
    """まだ勝ちに数えていない分の割合（12-27）。こちらは実際には取らないので、同じ minipool・同じ残りが次のブロックにもあるだけで、毎回勝ちと利益を足していた。
    pools が空なら、窓の外の取り残し（"left"）。"""
    won, src = state.get("won_src") or [], pools or ["left"]
    return sum(x not in won for x in src) / len(src)


def settle(state, res):
    """前の回に見えた黒字が、次のブロックの終わりにも残っていたか。残っていれば won_race、消えていれば lost_race、読めなければ unknown。"""
    old = state.pop("seen", None)
    if not old:
        return
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    quiet = {"fail_kind": {}, "errors": 0}
    try:
        n = old["block"] + 1
        h = head_block(hex(n))
        s = snapshot(n)
        b = evaluate(s, n, h["fee"], ready(old["pools"], n), quiet) if old["pools"] or s["coll"] >= MIN_COLLATERAL else None
        race = "won_race" if good(b) else "unknown" if quiet["errors"] else "lost_race"
    except (RpcError, requests.RequestException):
        b, race = None, "unknown"
    cum[race] += 1
    if race == "won_race":
        usd = min(old["usd"], round(b["net_usd"] * old.get("part", 1), 3))
        res["positive"], res["est_net_usd"] = 1, usd
        state["won_src"] = list(dict.fromkeys((state.get("won_src") or []) + (old["pools"] or ["left"])))
    elif race == "lost_race":
        fail(res, "race_lost")
    state["episodes"] = (state.get("episodes") or [])[-(KEEP - 1):] + [{"block": old["block"], "usd": old["usd"], "pools": len(old["pools"]), "race": race}]


def survey(state, h, s, t0):
    """残っている minipool を数え、次の窓を時刻だけ進めて予行する（自分の成績には入れない）。"""
    left, out = [], {"t": int(t0), "block": h["n"], "edge_pct": edge_pct(s)}
    for start, ps in WINDOWS:
        if start + WINDOW_SEC > h["t"]:
            r = ready(ps, h["n"])
            left.append({"opens": start, "pools": len(ps), "ready": len(r), "eth": round(sum(b for _, b in r) / E18, 1)})
    out["windows"], out["pools_ready"] = left, sum(x["ready"] for x in left)
    live = [x for x in left if x["ready"] and x["opens"] >= h["t"]]
    if live:
        big = max(live, key=lambda x: x["ready"])
        quiet = {"fail_kind": {}, "errors": 0}
        b = evaluate(s, h["n"], h["fee"], ready(dict(WINDOWS)[big["opens"]], h["n"]), quiet, at=big["opens"] + 60)
        out["rehearsal"] = {"opens": big["opens"], "n": b["n"], "gross_eth": round(b["got"] / E18, 5), "after_gas_usd": b["gross_usd"], "kept_after_bid_usd": b["net_usd"]} if b else {"opens": big["opens"], "why": quiet}
    state["survey"] = out


def _step(state, res, t0):
    settle(state, res)
    h = head_block()
    nxt = next_window(h["t"])
    while nxt and 0 <= nxt[0] - h["t"] and nxt[0] - time.time() < WAIT_SEC and time.time() - t0 < STEP_SEC:      # もうすぐ開く。開いた後のブロックまで待つ
        time.sleep(2)
        h = head_block()
    s = snapshot(h["n"])
    res["latest"] = {"block": h["n"], "eth_usd": round(s["usd"], 2), "gwei": round(h["fee"] / 1e9, 4), "collateral_eth": round(s["coll"] / E18, 4), "edge_pct": edge_pct(s)}
    pools = window_at(h["t"])
    use = ready(pools, h["n"])
    res["open_pools"] = len(use)
    state["won_src"] = [x for x in state.get("won_src") or [] if x in pools or x == "left" and s["coll"] >= MIN_COLLATERAL]      # 閉じた窓・無くなった取り残しは忘れる
    if not use and s["coll"] < MIN_COLLATERAL:
        fail(res, "no_opportunity")
    else:
        b = evaluate(s, h["n"], h["fee"], use, res)
        if b:
            res["latest"].update(n=b["n"], sim_eth=round(b["got"] / E18, 6), kept_usd=b["net_usd"])
        old, ok = state.get("asked"), good(b)
        ask = ok and not (old and t0 - old["t"] < RESEND_SEC and b["got"] < old["got"] * 1.2)
        if ask:
            try:                                                    # 12-27：依頼と同じ条件（最低利益・作り手への払いつき）でもう 1 回。通らなければ依頼を出さず、黒字にも数えない
                simulate(b["legs"], b["pools"], b["borrow"], h["n"], None, b["mp"], BID_BPS)
            except Exception as e:  # noqa: BLE001
                fail(res, *classify(e))
                b = ok = None
        if ok:
            res["opportunities"] = 1
            res["sim_positive_step"] = 1
            part = fresh(state, b["pools"])
            if part:
                state["seen"] = {"block": h["n"], "pools": b["pools"], "usd": round(b["net_usd"] * part, 3), "part": part}
            if ask:
                state["asked"] = {"t": t0, "got": b["got"]}
                res["sim_positive_now"] = 1
                res["intents"] = [{"chain": CHAIN, "why": f"rETH の定価での払い戻し minipool {b['n']} 個 純益 {b['net_usd']:.2f} ドル（作り手への払いの後）",
                                   "data": "0x" + take_data(b["legs"], b["pools"], b["borrow"], b["mp"], BID_BPS).hex()}]
        elif b:
            fail(res, "sim_negative" if not b["mp"] or b["net_usd"] <= 0 else "dust_skipped")
    if "intents" not in res and time.time() - t0 < STEP_SEC / 2 and t0 - (state.get("survey") or {}).get("t", 0) > SURVEY_SEC and t0 - state.get("survey_try", 0) > 600:
        state["survey_try"] = t0
        try:
            survey(state, h, s, t0)
        except (RpcError, requests.RequestException) as e:
            res["survey_error"] = str(e)[:160]


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}
    try:
        _step(state, res, t0)
    except Exception as e:  # noqa: BLE001
        fail(res, *classify(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    res["race_cum"] = dict(state.get("race_cum") or {})
    res["episodes"] = (state.get("episodes") or [])[-5:]
    res["survey"] = state.get("survey")
    nxt = next_window(t0)
    res["next_open"] = time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(nxt[0] + 32_400)) if nxt else None
    res["sec"] = round(time.time() - t0, 2)
    return res


# RethBurn の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x60806040526004361061007c575f3560e01c80638fd842921161004c5780638fd8429214610121578063d8fbc8331461014e578063f5a991d71461016d578063fa461e331461018c575f80fd5b806331f57072146100875780633fc8cef3146100a8578063839006f2146100e45780638da5cb5b14610103575f80fd5b3661008357005b5f80fd5b348015610092575f80fd5b506100a66100a1366004610f0e565b6101ab565b005b3480156100b3575f80fd5b506002546100c7906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100ef575f80fd5b506100a66100fe366004610f6a565b6103b5565b34801561010e575f80fd5b505f546100c7906001600160a01b031681565b34801561012c575f80fd5b5061014061013b366004610fcd565b61047b565b6040519081526020016100db565b348015610159575f80fd5b506001546100c7906001600160a01b031681565b348015610178575f80fd5b506003546100c7906001600160a01b031681565b348015610197575f80fd5b506100a66101a6366004611078565b610733565b6001546001600160a01b0316331415806101c85750600454600114155b156101e657604051630d84beff60e31b815260040160405180910390fd5b5f8080806101f6858701876111cd565b6002546040516370a0823160e01b8152306004820152949850929650909450925047915f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610249573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061026d91906112c5565b905061027986866107e8565b5f61028483476112f0565b6002546040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa1580156102cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f391906112c5565b6102fd90846112f0565b90508082101561032f5760405163ba0e3cc360e01b815260048101839052602481018290526044015b60405180910390fd5b6103448261033d83826112f0565b8888610b39565b6002546001546040516001600160a01b039182166024820152604481018e90526103a892919091169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610c5a565b5050505050505050505050565b5f546001600160a01b031633146103df576040516330cd747160e01b815260040160405180910390fd5b5f546040516370a0823160e01b815230600482015261047891839163a9059cbb916001600160a01b0390811691908416906370a0823190602401602060405180830381865afa158015610434573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061045891906112c5565b6040516001600160a01b0390921660248301526044820152606401610377565b50565b5f80546001600160a01b031633146104a6576040516330cd747160e01b815260040160405180910390fd5b600454156104c757604051633ef3337560e01b815260040160405180910390fd5b8615806104d45750600487115b806104df5750602885115b806104e8575083155b156105065760405163c4c321d160e01b815260040160405180910390fd5b61270682111561052957604051632121f3dd60e01b815260040160405180910390fd5b600160049081556002546040516370a0823160e01b815230928101929092525f916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561057a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061059e91906112c5565b6001546002546040519293506001600160a01b039182169263e0232b42929091169088906105da908e908e908e908e908d908d90602001611303565b6040516020818303038152906040526040518463ffffffff1660e01b8152600401610607939291906113dc565b5f604051808303815f87803b15801561061e575f80fd5b505af1158015610630573d5f803e3d5ffd5b50506002546040516370a0823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa15801561067c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106a091906112c5565b90508181116106af575f6106b9565b6106b982826112f0565b9250848310156106e65760405163c7cdcdad60e01b81526004810184905260248101869052604401610326565b5f6004558015610726576002545f546040516001600160a01b0391821660248201526044810184905261072692919091169063a9059cbb90606401610377565b5050979650505050505050565b6005546001600160a01b0316331415806107505750600454600114155b1561076e57604051630d84beff60e31b815260040160405180910390fd5b6003546002545f916001600160a01b0390811691161061078e5783610790565b845b90505f81136107b257604051630d84beff60e31b815260040160405180910390fd5b600254604051336024820152604481018390526107e1916001600160a01b03169063a9059cbb90606401610377565b5050505050565b5f5b815181101561086d5781818151811061080557610805611424565b60200260200101516001600160a01b03166354efc6e55f6040518263ffffffff1660e01b815260040161083c911515815260200190565b5f604051808303815f87803b158015610853575f80fd5b505af1925050508015610864575060015b506001016107ea565b5060035460408051630d6eb59160e41b815290515f926001600160a01b031691634346f03e91839163d6eb59109160048083019260209291908290030181865afa1580156108bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e191906112c5565b6040518263ffffffff1660e01b81526004016108ff91815260200190565b602060405180830381865afa15801561091a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061093e91906112c5565b905066038d7ea4c6800081101561096857604051638dc8d9b360e01b815260040160405180910390fd5b5f5b83518110801561097957505f82115b156109bf576109a184828151811061099357610993611424565b602002602001015183610cfe565b6109ab90836112f0565b9150806109b781611438565b91505061096a565b506003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610a06573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a2a91906112c5565b9050805f03610a4c57604051638dc8d9b360e01b815260040160405180910390fd5b600354604051630852cd8d60e31b8152600481018390526001600160a01b03909116906342966c68906024015f604051808303815f87803b158015610a8f575f80fd5b505af1158015610aa1573d5f803e3d5ffd5b50506003546040516370a0823160e01b81523060048201526001600160a01b0390911692506370a082319150602401602060405180830381865afa158015610aeb573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b0f91906112c5565b90508015610b335760405163214876d360e11b815260048101829052602401610326565b50505050565b81831015610b645760405163c7cdcdad60e01b81526004810184905260248101839052604401610326565b5f61271082610b7385876112f0565b610b7d9190611450565b610b879190611467565b6002549091506001600160a01b031663d0e30db0610ba583886112f0565b6040518263ffffffff1660e01b81526004015f604051808303818588803b158015610bce575f80fd5b505af1158015610be0573d5f803e3d5ffd5b5050505050805f146107e1576040515f90419083908381818185875af1925050503d805f8114610c2b576040519150601f19603f3d011682016040523d82523d5f602084013e610c30565b606091505b5050905080610c5257604051632121f3dd60e01b815260040160405180910390fd5b505050505050565b5f80836001600160a01b031683604051610c749190611486565b5f604051808303815f865af19150503d805f8114610cad576040519150601f19603f3d011682016040523d82523d5f602084013e610cb2565b606091505b5091509150811580610ce05750805115801590610ce0575080806020019051810190610cde91906114a1565b155b15610b3357604051631fa04fcd60e11b815260040160405180910390fd5b6003546002546040516370a0823160e01b81523060048201525f926001600160a01b0392831692169182119183916370a0823190602401602060405180830381865afa158015610d50573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d7491906112c5565b8551600580546001600160a01b0319166001600160a01b03909216918217905590915063128acb083084610da7886114c0565b60208a01516040516001600160e01b031960e087901b1681526001600160a01b0394851660048201529215156024840152604483019190915291909116606482015260a060848201525f60a482015260c40160408051808303815f875af1925050508015610e32575060408051601f3d908101601f19168201909252610e2f918101906114da565b60015b15610e3a5750505b600580546001600160a01b03191690556003546040516370a0823160e01b815230600482015282916001600160a01b0316906370a0823190602401602060405180830381865afa158015610e90573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610eb491906112c5565b610ebe91906112f0565b925050505b92915050565b5f8083601f840112610ed9575f80fd5b50813567ffffffffffffffff811115610ef0575f80fd5b602083019150836020828501011115610f07575f80fd5b9250929050565b5f805f60408486031215610f20575f80fd5b83359250602084013567ffffffffffffffff811115610f3d575f80fd5b610f4986828701610ec9565b9497909650939450505050565b6001600160a01b0381168114610478575f80fd5b5f60208284031215610f7a575f80fd5b8135610f8581610f56565b9392505050565b5f8083601f840112610f9c575f80fd5b50813567ffffffffffffffff811115610fb3575f80fd5b6020830191508360208260051b8501011115610f07575f80fd5b5f805f805f805f60a0888a031215610fe3575f80fd5b873567ffffffffffffffff80821115610ffa575f80fd5b818a0191508a601f83011261100d575f80fd5b81358181111561101b575f80fd5b8b60208260061b850101111561102f575f80fd5b602092830199509750908901359080821115611049575f80fd5b506110568a828b01610f8c565b989b979a50986040810135976060820135975060809091013595509350505050565b5f805f806060858703121561108b575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110af575f80fd5b6110bb87828801610ec9565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff811182821017156110fe576110fe6110c7565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561112d5761112d6110c7565b604052919050565b5f67ffffffffffffffff82111561114e5761114e6110c7565b5060051b60200190565b5f82601f830112611167575f80fd5b8135602061117c61117783611135565b611104565b8083825260208201915060208460051b87010193508684111561119d575f80fd5b602086015b848110156111c25780356111b581610f56565b83529183019183016111a2565b509695505050505050565b5f805f80608085870312156111e0575f80fd5b843567ffffffffffffffff808211156111f7575f80fd5b818701915087601f83011261120a575f80fd5b8135602061121a61117783611135565b82815260069290921b8401810191818101908b841115611238575f80fd5b948201945b8386101561128c576040868d031215611254575f80fd5b61125c6110db565b863561126781610f56565b81528684013561127681610f56565b818501528252604095909501949082019061123d565b985050880135925050808211156112a1575f80fd5b506112ae87828801611158565b949794965050505060408301359260600135919050565b5f602082840312156112d5575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115610ec357610ec36112dc565b608080825281018690525f8760a08301825b8981101561135c57823561132881610f56565b6001600160a01b0390811683526020908482013561134581610f56565b169083015260409283019290910190600101611315565b508381036020858101919091528782529150879082015f5b888110156113a257823561138781610f56565b6001600160a01b031682529183019190830190600101611374565b50604085019690965250505060600152949350505050565b5f5b838110156113d45781810151838201526020016113bc565b50505f910152565b60018060a01b0384168152826020820152606060408201525f825180606084015261140e8160808501602087016113ba565b601f01601f191691909101608001949350505050565b634e487b7160e01b5f52603260045260245ffd5b5f60018201611449576114496112dc565b5060010190565b8082028115828204841417610ec357610ec36112dc565b5f8261148157634e487b7160e01b5f52601260045260245ffd5b500490565b5f82516114978184602087016113ba565b9190910192915050565b5f602082840312156114b1575f80fd5b81518015158114610f85575f80fd5b5f600160ff1b82016114d4576114d46112dc565b505f0390565b5f80604083850312156114eb575f80fd5b50508051602090910151909290915056fea264697066735822122070b43b236d00192d1d1e07ebba255549471ace2792c47fd00886c48ad259a48e64736f6c63430008180033"
