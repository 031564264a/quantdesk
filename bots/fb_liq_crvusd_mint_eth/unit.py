"""fb_liq_crvusd_mint_eth：Ethereum の crvUSD の発行市場（工場 ControllerFactory、9 市場）の清算を見張り、割れた時に、元手なしの清算（本番と同じ取引）を試算し、プラスなら依頼を出す。取られた後は「勝者はいくら払ったか」を数字で残す。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし（この単位は試算と依頼まで。送るのは審査の後の送る係だけ）。
本番用の契約 live/Contract.sol（CrvusdLiquidator、12-25 16:50に追加。審査前・どこにもデプロイしていない）：Morpho の flashLoan（USDC・手数料 0）→ Curve crvUSD/USDC で crvUSD に
  → Controller.liquidate(user, 0) → 担保を USDC に売る（sfrxETH は redeem → Curve frxETH/WETH → Uniswap v3、ほかは Uniswap v3 のプール直）→ 残った crvUSD を USDC に戻す → 返す
  → USDC の増分が minProfit 未満・担保や crvUSD・frxETH の売り残しは取り消し → minProfit を越えた分の BID_BPS を WETH にほどいて block.coinbase に払い、残りは全部 owner へ。
まねた相手（notes/earners/2026-12-25-ethereum-crvusd-mint-near-zero-health.md・notes/earners/2026-12-22-ethereum-llamalend-liq-0x5aca530c.md）：
  0x5aca530c36b8f4605786c485796e80a66ef42830 → 契約 0x54579aec48060bfb66646fa5182b0c69bc83f38d：
    0x279ad3c7b98436e469111e757a447580cca302493762f7571d96bc7fdc74cd6a（ブロック 26,659,111・位置 0。担保 226,375 CRV ＋ 21,670 crvUSD を受け取り 41,711 crvUSD を返済。
    ほどいた 6.556 ETH のうち 6.30 ETH を作り手が提案者へ払い、送り主の残りは +0.00007 ETH）。
  0xf2f039a3… → 契約 0x92f10e5c…：12-05 の値下がりの日に元手なしで閉じた 2 件（ブロック 26,558,465・26,564,573。取引の番号はノートに先頭 10 桁だけ）。
  関数：Controller.liquidate(user, min_x)（0xbcbaf487）。開いた印は health(user, true) < 0。清算の印は Liquidate(address indexed liquidator, address indexed user, uint256, uint256, uint256)。
作り手への払い（BID_BPS＝9,990＝99.9%）の根拠（12-25 16:45 稼ぎ手の実測。前後のブロックの native の残高の差）：
  0x279ad3c7…：取り手の契約が WETH 6.556474 をほどき、送り主の差は +0.00006908 ETH（ガス 0.00059765 ETH の後）＝ほどいた額の 約 99.99% を払っている（作り手 → 提案者の 6.30 ETH との差 約 0.255 ETH は作り手の取り分とみられる）。
  0x9c80178c…：WETH 13.868075 をほどき、送り主の差は +0.00541612 ETH（ガス 0.00845195 ETH の後）＝約 99.90% を払っている。勝つには 約 99.9% 以上が要る。契約の上限は 99.99%。
純益は未確認：大口が割れた時の本番と同じ取引は、まだ 1 回も流れていない（借金 1 万以上で割れた人が 0 人）。12-25 に本物の状態で流せた道はノートに書いた分だけ（notes/fb/2026-12-25-1655-fb_liq_crvusd_mint_eth-live.md）。
  positive・est_net_usd に数えるのは、契約の試算（state override の eth_call。下限と払いを入れた、送るのと同じ calldata）が通った分だけ。売り場の見積もりは quote_* に別に出す。
期待値：ふだんは 0（依頼も 0）。大口 6 口（借金の合計 約 525 万 crvUSD）が割れた時の差し引きは 1 口 約 5.6 万〜24.4 万 crvUSD（12-25 の見積もり）だが、取り合いは「利益から作り手に払う額の競り」で、
  勝者は 約 99.9〜99.99% を払う。99.9% を払う設定で勝てた時に owner に残るのは「ガス代の 1.5 倍 ＋ 越えた分の 0.1%」＝ガス代を引いて 1 回 数ドル〜数十ドル（相手の実績は 1 回 約 0.1〜8.5 ドル）。
  相手が 99.99% を払えば負ける。払った後の残りがガス代の 1.5 倍に届かない時は依頼を出さない。割れた時の「試算の取り分・勝者の順番・勝者がほどいて払った額」も並べて残す。
うまくいっている印：watched が 約 100 以上（12-25：110 人・借金の合計 約 2,011 万 crvUSD）、lowest に health が毎回出る、errors が 0。割れた時に candidates に quote_net_crvusd・open・sim_usdc（契約の試算の利益）・kept_usdc が出て intents が 1 回出る。取られた後 gone に taker・tx_index・taker_unwrapped_eth・builder_paid_eth が入る。
だめな印：watched が 0・lowest が空（工場か Controller が読めない）。broken_now が 1 以上なのに candidates の result が not_sellable・quote_failed ばかり。gone の kind が unknown ばかり（ログが読めていない）。quote_net_crvusd がプラスなのに sim が sim_revert・bid_revert ばかり（契約の道が合っていない・中継が上書きを通さない）。
待っている出来事：大口の health(user, true) が 0 を割る（値段が帯に入って AMM の中の売り買いで損が積もる時。値段だけからは時刻を計算できない）。
  最後に起きた日時とブロック：12-05 の値下がり、ブロック 26,558,465〜26,564,573（他人による清算 67 件・取り手 8 者以上）。次に起きうる時刻：不定（sfrxETH の 0xf20317d9… は health 0.13%、係の値段が今より 約 6% 下の 1,690 で帯に入る）。
一度きり：いいえ（借り手は 約 380 人。値下がりのたびに起きる）。
正直な限界：
  - 見積もりは「担保を Uniswap v3（sfrxETH は redeem → Curve の frxETH/WETH）で USDC に売り、Curve の crvUSD/USDC で crvUSD に戻す」道の eth_call の答え。フラッシュの手数料は 0 と置く。ガスは GAS_EST の仮の数字。
  - 見るのは 30 秒おき。相手は割れたブロックの先頭で取るので、割れたのを見る前に取られる（lost_race）のが普通の見込み。
  - tBTC は売り場が浅い（12-25：6.18 tBTC は 301,714 USDC＝係の値段の 98.8% で売れるが、23.97 tBTC は 399,087 USDC＝33.7%。Curve の crvUSD/tBTC/wstETH でも 24 tBTC は 433,516 crvUSD）。売り値が係の値段の 9 割に届かない担保は not_sellable とし、機会に数えない。
  - 借金 1 万 crvUSD 未満の人は見ない（health<0 の端数の人が 66 人・借金の合計 約 57 crvUSD いる）。LBTC の市場は売り道を持たない（借金 1 crvUSD）。
  - 契約の道を本物の状態で通しで流せたのは、端数の人がいた市場だけ（ノートに一覧）。ほかの担保は、同じコードの売りの段と工場の getPool で確かめたプールの番地だが、通しでは流していない。
  - 30 秒おきなので、割れたブロックの先頭には届かない。gone の builder_paid_eth は作り手 → 提案者の額（ブロック全体の分）で、取り手が払った額の上限でも下限でもない。競りの相手の値に近いのは taker_unwrapped_eth。
やること（30 秒ごと。呼び出しはふだん 2 本、名簿の読み直しの回は 約 10 本）：
  1. 30 分に 1 回、工場の全市場の借り手（loans(i)）と借金を読み、借金 1 万 crvUSD 以上の人の health(user, true) を読む（名簿）。
  2. 毎回、health が 5% 未満の人（多くて 40 人）の health・借金・user_state・tokens_to_liquidate を 1 本で読む。
  3. health < 0 の人が出たら、受け取る担保の売り値を見積もり、「crvUSD に戻した額 ＋ AMM の中の crvUSD − 借金」を出す。liquidate が開いているか（"Not enough rekt" でないか）も 1 回読む。
     開いていれば、契約の試算（売り道 × 借りる額の案）で払う前の利益を出し、ガス代の 1.5 倍を越えれば、下限と払いを入れた同じ取引をもう 1 回試してから依頼（intents）を出す。同じ人は 60 秒あけて出し直す（60 秒以内は、利益が 2 割増えた時だけ）。
  4. 見ていた人の借金が消えたら、Liquidate の印から取った取引のブロック・順番・取り手を読み、そのブロックの最後の取引で作り手が提案者に払った額を読む。won_race / lost_race / unknown を付ける。
割り込みはしない。未確定の取引は見ない。清算は公開の関数で、値段や他人の取引に触らない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_crvusd_mint_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

# 12-25 に公開 RPC（tools/rpc_quick.py）で確かめた番地。工場の n_collaterals()＝9・stablecoin()＝CRVUSD、各 Controller の amm()・collateral_token() が工場の表と合う
FACTORY = "0xc9332fdcb1c491dcc683bae86fe3cb70360738bc"
CRVUSD = "0xf939e0a03fb07f59a73314e73794be0e57ac1b4e"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
TBTC = "0x18084fba666a33d37592fa2633fd49a74dd93a88"
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
WEETH = "0xcd5fe23c85820f7b72d0926fc9b05b43e359b7ee"
SFRXETH = "0xac3e018457b222d93114458476f3e3416abbe38f"      # ERC4626。asset()＝frxETH 0x5e8422…。previewRedeem(178 枚)＝209.68 frxETH
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"       # Uniswap v3 QuoterV2。quoteExactInput(bytes,uint256)
CURVE_USDC = "0x4dece678ceceb27446b35c672dc7d61f30bad69e"   # Curve crvUSD/USDC。coins(0)＝USDC・coins(1)＝crvUSD。get_dy(0,1, 200 万 USDC)＝2,001,216 crvUSD
CURVE_FRX = "0x9c3b46c0ceb5b9e304fcd6d88fc50f7dd24b31bc"    # Curve WETH/frxETH。coins(0)＝WETH・coins(1)＝frxETH。get_dy(1,0, 180 frxETH)＝178.94 WETH
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue。flashLoan(token, assets, data)・手数料 0
UW5 = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"          # Uniswap v3 USDC/WETH 0.05%（売りの最後の段と、作り手への払いの分の両替）
# Uniswap v3 のプール。12-25 に工場 0x1f98431c… の getPool(tokenA, tokenB, fee) で確かめた番地
P_WBTC_WETH = "0x4585fe77225b41b697c938b018e2ac67ac5a20c0"   # 0.05%
P_WBTC_USDC = "0x99ac8ca7087fa4a2a1fb6357269965a2014abc35"   # 0.3%
P_WSTETH_WETH = "0x109830a1aaad605bbf02a9dfa7b0b92ec2fb7daa"  # 0.01%
P_TBTC_WBTC5 = "0xdbac78be00503d10ae0074e5e5873a61fc56647c"   # 0.05%
P_TBTC_WBTC1 = "0x73a38006d23517a1d383c88929b2014f8835b38b"   # 0.01%
P_CBBTC_WBTC = "0xe8f7c89c5efa061e340f2d2f206ec78fd8f7e124"   # 0.01%
P_CBBTC_USDC = "0x4548280ac92507c9092a511c7396cbea78fa9e49"   # 0.3%
P_WEETH_WETH = "0x202a6012894ae5c288ea824cbc8a9bfb26a49b93"   # 0.01%
MODEL = "0x5aca530c36b8f4605786c485796e80a66ef42830"        # まねた相手（送り主）
DRY_FROM = "0x00000000000000000000000000000000000fb0e3"     # eth_call の from に使うだけの番地（残高なし）
DRY_ADDR = "0x00000000000000000000000000000000000fb0e5"     # 契約の試算のときだけ、ここに契約のコードを仮に置く（state override）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e6"    # 仮の owner
ZERO = "0x" + "0" * 40

# 担保 → (記号, 桁, USDC までの Uniswap v3 の道の案（トークン, 手数料, トークン…）)。sfrxETH は先に redeem → Curve で WETH にしてから WETH の道。
# 12-25 の見積もり：21 WBTC → 1,019,986 USDC（WETH 経由）・100 WETH → 157,048・100 wstETH → 196,481・3.56 cbBTC → 175,561（WBTC 経由）・50 weETH → 87,285
ROUTES = {
    WBTC: ("WBTC", 8, [(WBTC, 500, WETH, 500, USDC), (WBTC, 3000, USDC)]),
    WETH: ("WETH", 18, [(WETH, 500, USDC)]),
    WSTETH: ("wstETH", 18, [(WSTETH, 100, WETH, 500, USDC)]),
    TBTC: ("tBTC", 18, [(TBTC, 500, WBTC, 3000, USDC), (TBTC, 100, WBTC, 3000, USDC)]),
    CBBTC: ("cbBTC", 8, [(CBBTC, 100, WBTC, 3000, USDC), (CBBTC, 3000, USDC)]),
    WEETH: ("weETH", 18, [(WEETH, 100, WETH, 500, USDC)]),
    SFRXETH: ("sfrxETH", 18, [(WETH, 500, USDC)]),
}

# 契約に渡す売り道：担保 → (ほどく段 (curve, i, j, 出るトークン)、[道＝(プール, 出るトークン) の並び])。最後は必ず USDC。ROUTES（見積もり用）と同じ道
NO_UNWRAP = (ZERO, 0, 0, ZERO)
LIVE = {
    WBTC: (NO_UNWRAP, [[(P_WBTC_WETH, WETH), (UW5, USDC)], [(P_WBTC_USDC, USDC)]]),
    WETH: (NO_UNWRAP, [[(UW5, USDC)]]),
    WSTETH: (NO_UNWRAP, [[(P_WSTETH_WETH, WETH), (UW5, USDC)]]),
    TBTC: (NO_UNWRAP, [[(P_TBTC_WBTC5, WBTC), (P_WBTC_USDC, USDC)], [(P_TBTC_WBTC1, WBTC), (P_WBTC_USDC, USDC)]]),
    CBBTC: (NO_UNWRAP, [[(P_CBBTC_WBTC, WBTC), (P_WBTC_USDC, USDC)], [(P_CBBTC_USDC, USDC)]]),
    WEETH: (NO_UNWRAP, [[(P_WEETH_WETH, WETH), (UW5, USDC)]]),
    SFRXETH: ((CURVE_FRX, 1, 0, WETH), [[(UW5, USDC)]]),
}
BID_BPS = 9_990                # 利益のうち下限を越えた分から作り手に払う割合（1 万分率）。勝者は 約 99.90〜99.99% を払っている（先頭のコメント）。契約の上限は 9,999
FLASH_PCT = (1003, 1020)       # 借りる USDC ＝ 払う crvUSD × この千分率（Curve の手数料と滑りの分の余裕）。1 つ目で足りなければ 2 つ目
RESEND_SEC = 60
TAKE_GAS = 12_000_000          # 契約の試算のガス上限
GAS_GUESS = 1_800_000          # eth_estimateGas が読めない時の仮の数字（12-25 の本物の状態での見積もり：143 万〜177 万）
T_WITHDRAWAL = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"   # WETH の Withdrawal(address indexed src, uint256 wad)

E18 = 10 ** 18
MIN_DEBT = 10_000 * E18        # これより小さい借金の人は見ない
HOT_HEALTH = 5 * 10 ** 16      # health 5% 未満を毎回読む
HOT_MAX = 40
ROSTER_EVERY_SEC = 1800
MARKETS_EVERY_SEC = 86_400
REREAD_SEC = 300               # 12-27：名簿・市場に読めない所があった時、次に読み直すまで
CHUNK = 40                     # health をまとめて読む人数（1 人 約 20〜30 万ガス）
READ_GAS = 45_000_000
SIM_GAS = 3_000_000
GAS_EST = 1_600_000            # 売り場の見積もりの段で使う仮の数字（12-25 の契約の eth_estimateGas：143 万〜177 万）
SELLABLE_MIN = 0.90            # 売り値 ÷ 係の値段がこれ未満の担保は機会に数えない
LOG_BACK = 400                 # 取った取引を探すブロックの幅の上限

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


S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_NCOLL, S_CTRL, S_AMM, S_COLL = sel("n_collaterals()"), sel("controllers(uint256)"), sel("amms(uint256)"), sel("collaterals(uint256)")
S_NLOANS, S_LOANS, S_DEBT = sel("n_loans()"), sel("loans(uint256)"), sel("debt(address)")
S_HEALTH, S_STATE, S_TTL = sel("health(address,bool)"), sel("user_state(address)"), sel("tokens_to_liquidate(address)")   # 0x8908ea82・0xec74d0a8・0x1b25cdaf
S_LIQ = sel("liquidate(address,uint256)")                                                                                 # 0xbcbaf487
S_ORACLE = sel("price_oracle()")
TAKE_TYPES = ["address", "address", "uint256", "(address,int128,int128,address)", "(address,address)[]", "uint256", "uint256"]
S_TAKE = sel("liquidate(address,address,uint256,(address,int128,int128,address),(address,address)[],uint256,uint256)")   # 0x5949207c（live/Contract.sol の入口）
REVERTS = {"0x" + sel(x).hex(): (k, x.split("(")[0]) for k, x in (
    ("sim_negative", "NotEnoughProfit(uint256,uint256)"), ("sim_revert_swap", "SwapShort(uint256,uint256)"), ("sim_revert_swap", "NotAllSold(address,uint256)"),
    ("sim_revert_route", "BadRoute()"), ("sim_revert_route", "TokenCallFailed()"), ("sim_revert_route", "BadBid()"))}
S_QUOTE, S_GETDY, S_PREVIEW = sel("quoteExactInput(bytes,uint256)"), sel("get_dy(int128,int128,uint256)"), sel("previewRedeem(uint256)")
T_LIQUIDATE = "0x" + kec(b"Liquidate(address,address,uint256,uint256,uint256)").hex()   # 0x642dd4d3…（12-05 の印 84 件と同じ番号）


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


def rpc(method, params, timeout=25):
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


def read_many(calls):
    """まとめて読む。→ [bytes か None]"""
    if not calls:
        return []
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(READ_GAS)}, "latest"])
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def word_sint(b, i=0):
    v = word_int(b, i)
    return v - (1 << 256) if v >> 255 else v


def word_addr(b, i=0):
    return "0x" + bytes(b)[32 * i + 12:32 * i + 32].hex()


def u256(v):
    return encode(["uint256"], [v])


def addr_arg(a):
    return encode(["address"], [a])


def rpc_kind(e):
    m = str(e).lower()
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def v3_path(hops):
    """(トークン, 手数料, トークン, …) → Uniswap v3 の道のバイト列。"""
    b = b""
    for x in hops:
        b += bytes.fromhex(x[2:]) if isinstance(x, str) else int(x).to_bytes(3, "big")
    return b


def quote_call(hops, amount):
    return (QUOTER, S_QUOTE + encode(["bytes", "uint256"], [v3_path(hops), amount]))


def getdy_call(pool, i, j, amount):
    return (pool, S_GETDY + encode(["int128", "int128", "uint256"], [i, j, amount]))


def quote_profit(crv_out, stable, debt):
    """清算の差し引き（crvUSD、18 桁）：担保を売って戻した crvUSD ＋ AMM の中の crvUSD − 借金。フラッシュの手数料とガスは含まない。"""
    return crv_out + stable - debt


def sell_ratio(usdc_out, coll, dec, oracle):
    """売り値 ÷ 係の値段（1 に近いほど売り場が深い）。"""
    worth = coll * oracle / 10 ** dec / E18
    return usdc_out / 1e6 / worth if worth > 0 else 0.0


def flash_for(ttl, pct):
    """借りる USDC（6 桁）。ttl は払う crvUSD（18 桁）。少なくとも 1 USDC（Morpho は 0 を断る）。"""
    return max(ttl * pct // 1000 // 10 ** 12 + 10 ** 6, 10 ** 6)


def take_data(controller, user, flash, unwrap, route, min_profit=0, bid=0):
    """本番で送るのと同じ calldata（探すときは min_profit 0・払い 0＝払う前の利益が返る）。"""
    return S_TAKE + encode(TAKE_TYPES, [controller, user, flash, tuple(unwrap), [tuple(h) for h in route], min_profit, bid])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((DRY_OWNER, MORPHO, USDC, CRVUSD, WETH, CURVE_USDC, UW5))}}}


def min_profit_for(got, cost):
    """本番の下限（USDC の 6 桁、作り手に払った後に owner に残る額）：ガス代の 1.5 倍。届かないときは None（依頼を出さない）。"""
    return None if got < cost * 1.5 else max(1, int(cost * 1.5) + 1)


def kept_after_bid(got, mp):
    """作り手に払った後に owner に残る見込み（USDC の 6 桁）。契約の計算と同じ。"""
    return got - (got - mp) * BID_BPS // 10_000 if mp and got >= mp else got


def revert_kind(e):
    """試算の失敗 → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERTS:
        return REVERTS[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), m[:60]


def view(key, e):
    mi, user = key.split(":")
    return {"market": int(mi), "user": user, "health_pct": round(e["h"] / 1e16, 4), "debt": round(e["d"] / E18, 2)}


def judge_kind(w, log):
    """消えた人の判定。log：Liquidate の印（無ければ None）。
    印が無い・本人が閉じた → unknown。他人が取った：その前のブロックで見積もりのプラスを見ていた → won_race、そうでなければ lost_race。"""
    if not log or log["liquidator"] == log["user"]:
        return "unknown"
    return "won_race" if w.get("quote_positive_block") and w["quote_positive_block"] < log["block"] else "lost_race"


# ---------- 読む ----------

def read_markets(old=()):
    """工場の全市場 → ([{i, controller, amm, collateral}], 全部読めたか)。工場が読めなければ (None, False)。12-27：読めない市場は前の分（old）を残す。"""
    r = read_many([(FACTORY, S_NCOLL)])
    if not r or r[0] is None:
        return None, False
    n = min(word_int(r[0]), 40)
    q = read_many([(FACTORY, s + u256(i)) for i in range(n) for s in (S_CTRL, S_AMM, S_COLL)])
    out, before = [], {m["i"]: m for m in old}
    for i in range(n):
        c, a, t = q[3 * i:3 * i + 3]
        if c is None or a is None or t is None:
            out += [before[i]] if i in before else []
            continue
        out.append({"i": i, "controller": word_addr(c), "amm": word_addr(a), "collateral": word_addr(t)})
    return out, None not in q


def read_roster(markets, old=()):
    """全市場の借り手を読み、借金 MIN_DEBT 以上の人の health を読む。→ ({"市場:人": {h, d}}, 全員の数, 読めない所のあった市場)。
    12-27：前は読めない件数を 0 人とみなし、その市場の借り手が次の名簿まで 30 分見えなくなった。読めない所のある市場は、前の名簿（old）の人を残す。"""
    r = read_many([(m["controller"], S_NLOANS) for m in markets])
    miss = {m["i"] for m, x in zip(markets, r) if x is None}
    q, owner = [], []
    for m, x in zip(markets, r):
        for j in range(min(word_int(x) if x else 0, 400)):
            q.append((m["controller"], S_LOANS + u256(j)))
            owner.append(m)
    users = []
    for k in range(0, len(q), 400):
        for m, x in zip(owner[k:k + 400], read_many(q[k:k + 400])):
            if x is None:
                miss.add(m["i"])
            elif word_addr(x) != ZERO:
                users.append((m, word_addr(x)))
    debts = []
    for k in range(0, len(users), 400):
        debts += read_many([(m["controller"], S_DEBT + addr_arg(a)) for m, a in users[k:k + 400]])
    miss |= {m["i"] for (m, _), d in zip(users, debts) if d is None}
    big = [(m, a, word_int(d)) for (m, a), d in zip(users, debts) if d is not None and word_int(d) >= MIN_DEBT]
    roster = {}
    for k in range(0, len(big), CHUNK):
        part = big[k:k + CHUNK]
        hs = read_many([(m["controller"], S_HEALTH + encode(["address", "bool"], [a, True])) for m, a, _ in part])
        for (m, a, d), h in zip(part, hs):
            if h is not None:
                roster[f"{m['i']}:{a}"] = {"h": word_sint(h), "d": d}
            else:
                miss.add(m["i"])
    return {**{k: old[k] for k in old if int(k.split(":")[0]) in miss}, **roster}, len(users), sorted(miss)


def read_hot(markets, keys):
    """見張る人の health・借金・user_state・払う crvUSD。→ {key: {h, d, coll, stable, ttl}}（読めない人は入らない）。"""
    by_i = {m["i"]: m for m in markets}
    calls = []
    for key in keys:
        mi, a = key.split(":")
        c = by_i[int(mi)]["controller"]
        calls += [(c, S_HEALTH + encode(["address", "bool"], [a, True])), (c, S_DEBT + addr_arg(a)), (c, S_STATE + addr_arg(a)), (c, S_TTL + addr_arg(a))]
    r = read_many(calls)
    out = {}
    for n, key in enumerate(keys):
        h, d, st, ttl = r[4 * n:4 * n + 4]
        if d is None:
            continue
        debt = word_int(d)
        if debt == 0:
            out[key] = {"h": 0, "d": 0, "coll": 0, "stable": 0, "ttl": 0}
        elif h is not None and st is not None and len(st) >= 128:
            # user_state：(担保, AMM の中の crvUSD, 借金, 帯の数)
            out[key] = {"h": word_sint(h), "d": debt, "coll": word_int(st, 0), "stable": word_int(st, 1), "ttl": word_int(ttl) if ttl else None}
    return out


def quote_sale(m, coll):
    """担保 coll を売って戻る crvUSD の見積もり。→ {usdc, crv, oracle, ratio, eth_usd} か None（道が無い・読めない）。"""
    route = ROUTES.get(m["collateral"])
    if not route or coll <= 0:
        return None
    _, dec, paths = route
    amount = coll
    if m["collateral"] == SFRXETH:      # redeem → frxETH → Curve で WETH
        r = read_many([(SFRXETH, S_PREVIEW + u256(coll))])
        if not r or r[0] is None:
            return None
        r = read_many([getdy_call(CURVE_FRX, 1, 0, word_int(r[0]))])
        if not r or r[0] is None:
            return None
        amount = word_int(r[0])
    r = read_many([quote_call(p, amount) for p in paths] + [quote_call((WETH, 500, USDC), E18), (m["amm"], S_ORACLE)])
    outs = [word_int(x) for x in r[:len(paths)] if x is not None]
    if not outs or r[-1] is None:
        return None
    usdc = max(outs)
    c = read_many([getdy_call(CURVE_USDC, 0, 1, usdc)])
    if not c or c[0] is None:
        return None
    oracle = word_int(r[-1])
    return {"usdc": usdc, "crv": word_int(c[0]), "oracle": oracle, "ratio": sell_ratio(usdc, coll, dec, oracle),
            "eth_usd": word_int(r[-2]) / 1e6 if r[-2] is not None else 0.0}


def liquidate_open(m, user):
    """liquidate(user, 0) を残高の無い番地から試す。"Not enough rekt" なら閉じている。それ以外の取り消し（crvUSD を払えない）は開いている印。"""
    try:
        rpc("eth_call", [{"from": DRY_FROM, "to": m["controller"], "data": "0x" + (S_LIQ + encode(["address", "uint256"], [user, 0])).hex(), "gas": hex(SIM_GAS)}, "latest"])
        return "ok"
    except RpcError as e:
        d, msg = e.data, str(e)
        if d[:10] == "0x08c379a0":
            try:
                msg = decode(["string"], bytes.fromhex(d[10:]))[0]
            except Exception:  # noqa: BLE001
                pass
        if "rekt" in msg.lower():
            return "closed"
        return "open" if ("revert" in msg.lower() or d or e.err.get("code") == 3) else "unread"
    except Exception:  # noqa: BLE001
        return "unread"


def simulate(m, user, flash, unwrap, route, min_profit=0, bid=0):
    """本番と同じ取引を、契約のコードを仮に置いて試す。→ owner に残る USDC（6 桁の整数。bid が 0 なら払う前の利益）"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(m["controller"], user, flash, unwrap, route, min_profit, bid).hex(), "gas": hex(TAKE_GAS)}
    r = rpc("eth_call", [tx, "latest", dry_override()], 30)
    if not isinstance(r, str) or len(r) != 66:
        raise RpcError({"message": "override is not applied"})      # state override を知らない提供元は空を返す
    return int(r, 16)


def best_take(m, user, ttl, res):
    """売り道 × 借りる額の案を試し、払う前の利益がいちばん多い組を返す。→ (利益, 借りる額, ほどく段, 道の番号) か None"""
    live = LIVE.get(m["collateral"])
    if not live:
        return None
    unwrap, routes = live
    best = None
    for pct in FLASH_PCT:
        flash = flash_for(ttl, pct)
        for ri, route in enumerate(routes):
            try:
                got = simulate(m, user, flash, unwrap, route)
            except Exception as e:  # noqa: BLE001
                kind, name = revert_kind(e)
                fail(res, kind, f"sim {user[:10]} 道{ri}: {name}")
                continue
            if best is None or got > best[0]:
                best = (got, flash, unwrap, ri)
        if best:
            break                # 1 つ目の額で通ったら、多く借りる案は試さない
    return best


def gas_for(m, user, flash, unwrap, route, mp):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(m["controller"], user, flash, unwrap, route, mp, BID_BPS).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16)
    except Exception:  # noqa: BLE001
        return GAS_GUESS


def try_take(state, m, user, cur, w, row, q, gas_price, res):
    """契約の試算。プラスなら数え、依頼を出す。"""
    ttl = cur["ttl"] if cur["ttl"] is not None else max(cur["d"] - cur["stable"], 0)
    best = best_take(m, user, ttl, res)
    if best is None:
        row["sim"] = "sim_revert"
        return
    got, flash, unwrap, ri = best
    route = LIVE[m["collateral"]][1][ri]
    gas = gas_for(m, user, flash, unwrap, route, 1)
    cost = int(gas * gas_price * q["eth_usd"] / E18 * 1e6)          # ガス代（USDC の 6 桁）
    mp = min_profit_for(got, cost)
    row.update({"sim_usdc": round(got / 1e6, 2), "flash_usdc": round(flash / 1e6, 2), "route": ri, "gas": gas, "gas_usd": round(cost / 1e6, 4)})
    if mp is None:
        row["sim"] = "below_gas"     # 利益がガス代の 1.5 倍に届かない：依頼を出さない
        fail(res, "sim_negative")
        return
    try:
        kept = simulate(m, user, flash, unwrap, route, mp, BID_BPS)   # 送るのと同じ calldata（下限と払いつき）
    except Exception as e:  # noqa: BLE001
        kind, name = revert_kind(e)
        fail(res, kind, f"sim(bid) {user[:10]}: {name}")
        row["sim"] = "bid_revert"
        return
    net = (kept - cost) / 1e6
    row.update({"sim": "positive", "kept_usdc": round(kept / 1e6, 2), "bid_usdc": round((got - kept) / 1e6, 2), "net_usd": round(net, 2)})
    if kept <= cost:
        row["sim"] = "below_gas"     # 払った後の残りがガス代を下回る（下限があるので起きないはず。念のため）
        fail(res, "sim_negative")
        return
    res["sim_positive_step"] += 1
    if not w.get("sim_positive_block"):
        w["sim_positive_block"] = res["head"]
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    key = f"{m['i']}:{user}"
    asked, now = state.setdefault("asked", {}), time.time()
    old = asked.get(key)
    if old and now - old["t"] < RESEND_SEC and got < old["got"] * 1.2:
        return                   # 同じ人・同じ機会は、状況が変わるまで出し直さない
    asked[key] = {"t": now, "got": got}
    for k in [k for k, v in asked.items() if now - v["t"] > 3600]:
        asked.pop(k)
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"crvUSD の清算 市場 {m['i']} {user[:10]} 残る見込み {net:.2f} ドル（作り手へ {(got - kept) / 1e6:.2f} USDC 払った後）",
                                          "data": "0x" + take_data(m["controller"], user, flash, unwrap, route, mp, BID_BPS).hex()})


def read_taker(m, user, from_block, to_block):
    """この人の Liquidate の印を探し、取った取引とブロックの中身を読む。→ 記録か None（印が無い）。"""
    topic_user = "0x" + "0" * 24 + user[2:]
    logs = rpc("eth_getLogs", [{"address": m["controller"], "topics": [T_LIQUIDATE, None, topic_user],
                                "fromBlock": hex(max(0, from_block)), "toBlock": hex(to_block)}])
    if not logs:
        return None
    lg = logs[-1]
    data = bytes.fromhex(lg["data"][2:])
    out = {"liquidator": "0x" + lg["topics"][1][-40:], "user": user, "block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"],
           "tx_index": int(lg.get("transactionIndex", "0x0"), 16), "collateral_received": word_int(data, 0), "stablecoin_received": word_int(data, 1),
           "debt": round(word_int(data, 2) / E18, 2)}
    try:
        blk = rpc("eth_getBlockByNumber", [lg["blockNumber"], True])
        txs = blk.get("transactions") or []
        mine = next((t for t in txs if t.get("hash") == lg["transactionHash"]), None)
        if mine:
            out.update({"sender": mine.get("from"), "to": mine.get("to")})
        out["block_txs"] = len(txs)
        # 作り手 → 提案者の支払い：ブロックの最後の取引が作り手（miner）からの送金なら、その額
        last = txs[-1] if txs else None
        paid = int(last["value"], 16) if last and (last.get("from") or "").lower() == (blk.get("miner") or "").lower() else 0
        out.update({"builder": blk.get("miner"), "builder_paid_eth": round(paid / E18, 6)})
    except Exception as e:  # noqa: BLE001
        out["block_unread"] = str(e)[:80]
    try:
        # 取り手の契約がこの取引でほどいた WETH の合計（競りで払った額に近い。builder_paid_eth はブロック全体の分で、上限でも下限でもない）
        rc = rpc("eth_getTransactionReceipt", [lg["transactionHash"]])
        src = "0x" + "0" * 24 + (rc.get("to") or ZERO)[2:].lower()
        wad = sum(int(x["data"], 16) for x in rc.get("logs") or [] if x["address"].lower() == WETH and x["topics"][0] == T_WITHDRAWAL and x["topics"][1].lower() == src)
        out["taker_unwrapped_eth"] = round(wad / E18, 6)
    except Exception as e:  # noqa: BLE001
        out["receipt_unread"] = str(e)[:80]
    return out


def judge_gone(state, markets, now_hot, head, res):
    """見ていた人の借金が消えた：印を読んで won_race / lost_race / unknown を付ける。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    by_i = {m["i"]: m for m in markets}
    for key, w in list(state.get("watch", {}).items()):
        cur = now_hot.get(key)
        if cur is None or cur["d"] > 0:
            continue
        mi, user = key.split(":")
        log = None
        try:
            log = read_taker(by_i[int(mi)], user, max(w.get("last_block", head) - 1, head - LOG_BACK), head)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "getLogs: " + str(e)[:100])
        kind = judge_kind(w, log)
        cum[kind] += 1
        if kind == "lost_race":
            fail(res, "race_lost")
        row = {"market": int(mi), "user": user, "kind": kind, "seen_block": w.get("last_block"), "broken_block": w.get("broken_block"),
               "quote_positive_block": w.get("quote_positive_block"), "our_quote_net_crvusd": w.get("quote_net_crvusd"), "last_health_pct": w.get("health_pct")}
        if log:
            row.update({k: log[k] for k in log if k != "user"})
            row["collateral_received"] = str(log["collateral_received"])
            row["stablecoin_received"] = str(log["stablecoin_received"])
        state["gone"] = (state.get("gone") or [])[-19:] + [row]
        state["watch"].pop(key)
        state.get("roster", {}).pop(key, None)


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "broken_now": 0, "quote_positive_now": 0})
    if not state.get("markets") or t0 - state.get("markets_t", 0) >= MARKETS_EVERY_SEC:
        mk, whole = read_markets(state.get("markets") or ())
        if not mk and not state.get("markets"):
            fail(res, "no_opportunity", "工場が読めない")
            return
        state["markets"], state["markets_t"] = mk or state["markets"], t0 if whole else t0 - MARKETS_EVERY_SEC + REREAD_SEC
    markets = state["markets"]
    if "roster" not in state or t0 - state.get("roster_t", 0) >= ROSTER_EVERY_SEC:
        state["roster"], state["n_borrowers"], miss = read_roster(markets, state.get("roster") or {})
        state["roster_t"] = t0 - ROSTER_EVERY_SEC + REREAD_SEC if miss and not state.get("roster_miss") else t0      # 早い読み直しは 1 回だけ（ずっと読めない市場で呼び出しを増やさない）
        state["roster_miss"] = miss
    roster = state["roster"]
    watch = state.setdefault("watch", {})
    hot_keys = sorted((k for k, e in roster.items() if e["h"] < HOT_HEALTH or k in watch), key=lambda k: roster[k]["h"])[:HOT_MAX]
    hot = read_hot(markets, hot_keys)
    for key, cur in hot.items():
        if cur["d"] > 0:
            roster[key] = {"h": cur["h"], "d": cur["d"]}
    judge_gone(state, markets, hot, head, res)
    live_keys = [k for k in hot_keys if k in hot and hot[k]["d"] > 0]
    for key in live_keys:
        w = watch.setdefault(key, {"first_block": head})
        w.update({"last_block": head, "health_pct": round(hot[key]["h"] / 1e16, 4)})
    ranked = sorted(roster.items(), key=lambda kv: kv[1]["h"])
    res.update({"watched": len(roster), "borrowers": state.get("n_borrowers"), "hot": len(live_keys), "markets": len(markets),
                "lowest": [view(k, e) for k, e in ranked[:6]], "watched_debt": round(sum(e["d"] for e in roster.values()) / E18),
                "race_cum": state.get("race_cum"), "gone": (state.get("gone") or [])[-3:]})
    broken = [k for k in live_keys if hot[k]["h"] < 0]
    res["broken_now"] = len(broken)
    if not broken:
        fail(res, "no_opportunity")
        res["sec"] = round(time.time() - t0, 2)
        return
    by_i = {m["i"]: m for m in markets}
    gas_price = None
    for key in broken:
        mi, user = key.split(":")
        m, cur, w = by_i[int(mi)], hot[key], watch[key]
        new = "broken_block" not in w
        w.setdefault("broken_block", head)
        row = {"market": int(mi), "user": user, "health_pct": round(cur["h"] / 1e16, 4), "debt": round(cur["d"] / E18, 2),
               "stable_in_amm": round(cur["stable"] / E18, 2), "pay_crvusd": round(cur["ttl"] / E18, 2) if cur["ttl"] is not None else None}
        res.setdefault("candidates", []).append(row)
        try:
            q = quote_sale(m, cur["coll"])
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "quote: " + str(e)[:100])
            row["result"] = "quote_failed"
            continue
        if q is None:
            row["result"] = "quote_failed"
            fail(res, "sim_revert_route", "売りの見積もりが読めない " + ROUTES.get(m["collateral"], ("?",))[0])
            continue
        row.update({"sell_usdc": round(q["usdc"] / 1e6, 2), "sell_ratio": round(q["ratio"], 4)})
        if q["ratio"] < SELLABLE_MIN:
            row["result"] = "not_sellable"       # 売り場が浅い担保は機会に数えない
            fail(res, "sim_revert_swap", "売り値が係の値段の 9 割未満")
            continue
        if new:
            res["opportunities"] += 1
        if not gas_price:                            # 12-27：読めなかった 0 を覚えて、後の人までガス代 0 で数えていた。次の人で読み直す
            try:
                gas_price = int(rpc("eth_gasPrice", []), 16)
            except Exception:  # noqa: BLE001
                gas_price = 0
        net = quote_profit(q["crv"], cur["stable"], cur["d"])
        if gas_price <= 0 or q["eth_usd"] <= 0:      # 12-27：ガス代が分からない回は、費用 0 の黒字にせず依頼も出さない（次の回に読み直す）
            row.update({"result": "price_unreliable", "quote_net_crvusd": round(net / E18, 2)})
            fail(res, "price_unreliable")
            continue
        gas_usd = GAS_EST * gas_price / E18 * q["eth_usd"]
        row.update({"result": "quoted", "quote_net_crvusd": round(net / E18, 2), "gas_usd_assumed": round(gas_usd, 4), "open": liquidate_open(m, user)})
        w["quote_net_crvusd"] = row["quote_net_crvusd"]
        if net / E18 - gas_usd <= 0:
            fail(res, "sim_negative")
            continue
        res["quote_positive_now"] += 1
        if not w.get("quote_positive_block"):
            # 見積もりのプラスを見たブロック（取り合いの判定に使う）。契約の試算ではないので positive・est_net_usd には数えない
            w["quote_positive_block"] = head
            state["quote_positive_cum"] = state.get("quote_positive_cum", 0) + 1
            state["quote_net_crvusd_cum"] = round(state.get("quote_net_crvusd_cum", 0.0) + net / E18, 2)
        if row["open"] != "closed":
            try_take(state, m, user, cur, w, row, q, gas_price, res)
    res.update({"quote_positive_cum": state.get("quote_positive_cum", 0), "quote_net_crvusd_cum": state.get("quote_net_crvusd_cum", 0.0)})
    res["sec"] = round(time.time() - t0, 2)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:200])
    return res


# live/Contract.sol（CrvusdLiquidator）を solc 0.8.24 --optimize --optimize-runs 200 で作った実行コード。試算のときだけ DRY_ADDR に仮に置く。テストがソースと同じことを確かめる
RUNTIME = "0x60806040526004361061009d575f3560e01c806366fe1add1161006257806366fe1add14610170578063839006f21461018f5780638da5cb5b146101ae578063d8fbc833146101cc578063eaed5d6f146101eb578063fa461e331461020a575f80fd5b80631f1cb62b146100a857806331f57072146100e45780633e413bee146101055780633fc8cef3146101245780635949207c14610143575f80fd5b366100a457005b5f80fd5b3480156100b3575f80fd5b506005546100c7906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100ef575f80fd5b506101036100fe3660046118ba565b610229565b005b348015610110575f80fd5b506002546100c7906001600160a01b031681565b34801561012f575f80fd5b506004546100c7906001600160a01b031681565b34801561014e575f80fd5b5061016261015d366004611916565b61064d565b6040519081526020016100db565b34801561017b575f80fd5b506006546100c7906001600160a01b031681565b34801561019a575f80fd5b506101036101a93660046119e1565b610aa6565b3480156101b9575f80fd5b505f546100c7906001600160a01b031681565b3480156101d7575f80fd5b506001546100c7906001600160a01b031681565b3480156101f6575f80fd5b506003546100c7906001600160a01b031681565b348015610215575f80fd5b50610103610224366004611a03565b610b6c565b6001546001600160a01b0316331415806102465750600754600114155b1561026457604051630d84beff60e31b815260040160405180910390fd5b5f80808061027485870187611baa565b93509350935093505f846001600160a01b0316632621db2f6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156102b9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102dd9190611c6d565b6002549091506001600160a01b038083169116148061030957506003546001600160a01b038281169116145b156103275760405163c4c321d160e01b815260040160405180910390fd5b5f6103348686848c610c0f565b905080156103eb57835182906001600160a01b03161561035f57610359858484610f02565b90925090505b5f5b84518110156103ba5761038e85828151811061037f5761037f611c88565b60200260200101518385611441565b92508481815181106103a2576103a2611c88565b60209081029190910181015101519150600101610361565b506002546001600160a01b038281169116146103e95760405163c4c321d160e01b815260040160405180910390fd5b505b6003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610431573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104559190611c9c565b9050801561058c5760035460055461047a916001600160a01b03908116911683611799565b600554604051630f7c084960e21b8152600160048201525f602482018190526044820184905260648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b1580156104d1575f80fd5b505af11580156104e3573d5f803e3d5ffd5b50506003546040516370a0823160e01b81523060048201526001600160a01b0390911692506370a082319150602401602060405180830381865afa15801561052d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105519190611c9c565b9050801561058c57600354604051621d3a8360e31b81526001600160a01b039091166004820152602481018290526044015b60405180910390fd5b6002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156105d2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105f69190611c9c565b90508a8110156106235760405163ba0e3cc360e01b815260048101829052602481018c9052604401610583565b600254600154610640916001600160a01b0390811691168d611799565b5050505050505050505050565b5f80546001600160a01b03163314610678576040516330cd747160e01b815260040160405180910390fd5b6007541561069957604051633ef3337560e01b815260040160405180910390fd5b60038411156106bb5760405163c4c321d160e01b815260040160405180910390fd5b61270f8211156106de57604051632121f3dd60e01b815260040160405180910390fd5b60016007556002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610729573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061074d9190611c9c565b6001546002546040519293506001600160a01b039182169263e0232b4292909116908b90610787908f908f908e908e908e90602001611cb3565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016107b493929190611d9f565b5f604051808303815f87803b1580156107cb575f80fd5b505af11580156107dd573d5f803e3d5ffd5b50506002546040516370a0823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa158015610829573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061084d9190611c9c565b905081811161085c575f610866565b6108668282611dfb565b9250848310156108935760405163c7cdcdad60e01b81526004810184905260248101869052604401610583565b5f612710856108a28887611dfb565b6108ac9190611e14565b6108b69190611e2b565b90505f81156109d357604080518082019091526006546001600160a01b039081168252600454811660208301526002546108f292911684611441565b60048054604051632e1a7d4d60e01b81529293506001600160a01b031691632e1a7d4d916109269185910190815260200190565b5f604051808303815f87803b15801561093d575f80fd5b505af115801561094f573d5f803e3d5ffd5b50506040515f925041915083908381818185875af1925050503d805f8114610992576040519150601f19603f3d011682016040523d82523d5f602084013e610997565b606091505b50509050806109b957604051632121f3dd60e01b815260040160405180910390fd5b6109c38387611dfb565b95506109cf8385611dfb565b9350505b5f6007558215610a40576002545f546040516001600160a01b03918216602482015260448101869052610a4092919091169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506117cb565b8b6001600160a01b03168d6001600160a01b03167f1f0c6615429d1cdae0dfa233abf91d3b31cdbdd82c8081389832a61e1072f1ea8784604051610a8e929190918252602082015260400190565b60405180910390a35050505098975050505050505050565b5f546001600160a01b03163314610ad0576040516330cd747160e01b815260040160405180910390fd5b5f546040516370a0823160e01b8152306004820152610b6991839163a9059cbb916001600160a01b0390811691908416906370a0823190602401602060405180830381865afa158015610b25573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b499190611c9c565b6040516001600160a01b0390921660248301526044820152606401610a0f565b50565b6008546001600160a01b031633141580610b895750600754600114155b15610ba757604051630d84beff60e31b815260040160405180910390fd5b5f808513610bb55783610bb7565b845b90505f8113610bd957604051630d84beff60e31b815260040160405180910390fd5b60095460405133602482015260448101839052610c08916001600160a01b03169063a9059cbb90606401610a0f565b5050505050565b6040516370a0823160e01b81523060048201525f9081906001600160a01b038516906370a0823190602401602060405180830381865afa158015610c55573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c799190611c9c565b6002546005549192504791610c9b916001600160a01b03908116911686611799565b600554604051630f7c084960e21b81525f60048201819052600160248301526044820187905260648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b158015610cf2575f80fd5b505af1158015610d04573d5f803e3d5ffd5b50506003546040516370a0823160e01b8152306004820152610d7f93506001600160a01b039091169150899082906370a0823190602401602060405180830381865afa158015610d56573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d7a9190611c9c565b611799565b60405163bcbaf48760e01b81526001600160a01b0387811660048301525f602483015288169063bcbaf487906044015f604051808303815f87803b158015610dc5575f80fd5b505af1158015610dd7573d5f803e3d5ffd5b5050600354610df392506001600160a01b03169050885f611799565b80471115610e85576004546001600160a01b03868116911614610e295760405163c4c321d160e01b815260040160405180910390fd5b6004546001600160a01b031663d0e30db0610e448347611dfb565b6040518263ffffffff1660e01b81526004015f604051808303818588803b158015610e6d575f80fd5b505af1158015610e7f573d5f803e3d5ffd5b50505050505b6040516370a0823160e01b815230600482015282906001600160a01b038716906370a0823190602401602060405180830381865afa158015610ec9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610eed9190611c9c565b610ef79190611dfb565b979650505050505050565b5f805f846001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f41573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f659190611c6d565b905085606001519150816001600160a01b0316816001600160a01b03161480610f9f5750816001600160a01b0316856001600160a01b0316145b15610fbd5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9085906001600160a01b038816906370a0823190602401602060405180830381865afa158015611003573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110279190611c9c565b6110319190611dfb565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038416906370a0823190602401602060405180830381865afa158015611078573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061109c9190611c9c565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038616906370a0823190602401602060405180830381865afa1580156110e3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111079190611c9c565b604051635d043b2960e11b815260048101899052306024820181905260448201529091506001600160a01b0389169063ba087652906064016020604051808303815f875af115801561115b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061117f9190611c9c565b506040516370a0823160e01b81523060048201525f9083906001600160a01b038716906370a0823190602401602060405180830381865afa1580156111c6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111ea9190611c9c565b6111f49190611dfb565b9050611204858b5f015183611799565b895160208b01516040808d01519051630f7c084960e21b8152600f92830b6004820152910b6024820152604481018390525f60648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b158015611267575f80fd5b505af1158015611279573d5f803e3d5ffd5b5050505061128b858b5f01515f611799565b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa1580156112cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112f39190611c9c565b905084811461132657604051621d3a8360e31b81526001600160a01b038b16600482015260248101829052604401610583565b6040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa158015611368573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061138c9190611c9c565b90508381146113bf57604051621d3a8360e31b81526001600160a01b038716600482015260248101829052604401610583565b6040516370a0823160e01b815230600482015283906001600160a01b038916906370a0823190602401602060405180830381865afa158015611403573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114279190611c9c565b6114319190611dfb565b9750505050505050935093915050565b5f8115806114645750826001600160a01b031684602001516001600160a01b0316145b156114825760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9083906001600160a01b038616906370a0823190602401602060405180830381865afa1580156114c8573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114ec9190611c9c565b6114f69190611dfb565b60208601516040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015611543573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906115679190611c9c565b60208701518751600880546001600160a01b03199081166001600160a01b03938416908117909255600980548b851692168217905593945091169091109063128acb08308388816115cc5773fffd8963efd1fc6a506488495d951d5263988d256115d3565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561163a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061165e9190611e4a565b5050600880546001600160a01b03199081169091556009805490911690556040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa1580156116c0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906116e49190611c9c565b905083811461171757604051621d3a8360e31b81526001600160a01b038816600482015260248101829052604401610583565b60208801516040516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa15801561175f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906117839190611c9c565b61178d9190611dfb565b98975050505050505050565b6040516001600160a01b0383166024820152604481018290526117c690849063095ea7b390606401610a0f565b505050565b5f80836001600160a01b0316836040516117e59190611e6c565b5f604051808303815f865af19150503d805f811461181e576040519150601f19603f3d011682016040523d82523d5f602084013e611823565b606091505b5091509150811580611851575080511580159061185157508080602001905181019061184f9190611e87565b155b1561186f57604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b5f8083601f840112611885575f80fd5b50813567ffffffffffffffff81111561189c575f80fd5b6020830191508360208285010111156118b3575f80fd5b9250929050565b5f805f604084860312156118cc575f80fd5b83359250602084013567ffffffffffffffff8111156118e9575f80fd5b6118f586828701611875565b9497909650939450505050565b6001600160a01b0381168114610b69575f80fd5b5f805f805f805f80888a0361014081121561192f575f80fd5b893561193a81611902565b985060208a013561194a81611902565b975060408a013596506080605f1982011215611964575f80fd5b5060608901945060e089013567ffffffffffffffff80821115611985575f80fd5b818b0191508b601f830112611998575f80fd5b8135818111156119a6575f80fd5b8c60208260061b85010111156119ba575f80fd5b999c989b509699959860209190910197909650610100860135956101200135945092505050565b5f602082840312156119f1575f80fd5b81356119fc81611902565b9392505050565b5f805f8060608587031215611a16575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611a3a575f80fd5b611a4687828801611875565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff81118282101715611a8957611a89611a52565b60405290565b6040516080810167ffffffffffffffff81118282101715611a8957611a89611a52565b604051601f8201601f1916810167ffffffffffffffff81118282101715611adb57611adb611a52565b604052919050565b8035600f81900b8114611af4575f80fd5b919050565b5f82601f830112611b08575f80fd5b8135602067ffffffffffffffff821115611b2457611b24611a52565b611b32818360051b01611ab2565b82815260069290921b84018101918181019086841115611b50575f80fd5b8286015b84811015611b9f5760408189031215611b6b575f80fd5b611b73611a66565b8135611b7e81611902565b815281850135611b8d81611902565b81860152835291830191604001611b54565b509695505050505050565b5f805f8084860360e0811215611bbe575f80fd5b8535611bc981611902565b94506020860135611bd981611902565b93506080603f1982011215611bec575f80fd5b50611bf5611a8f565b6040860135611c0381611902565b8152611c1160608701611ae3565b6020820152611c2260808701611ae3565b604082015260a0860135611c3581611902565b6060820152915060c085013567ffffffffffffffff811115611c55575f80fd5b611c6187828801611af9565b91505092959194509250565b5f60208284031215611c7d575f80fd5b81516119fc81611902565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611cac575f80fd5b5051919050565b5f60e0820160018060a01b0380891684526020818916602086015260408835611cdb81611902565b83166040870152611cee60208a01611ae3565b600f0b6060870152611d0260408a01611ae3565b600f0b60808701526060890135611d1881611902565b831660a087015260e060c087015292869052869261010086015f5b88811015611d6d578535611d4681611902565b8516825285840135611d5781611902565b8516828501529482019490820190600101611d33565b509b9a5050505050505050505050565b5f5b83811015611d97578181015183820152602001611d7f565b50505f910152565b60018060a01b0384168152826020820152606060408201525f8251806060840152611dd1816080850160208701611d7d565b601f01601f191691909101608001949350505050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115611e0e57611e0e611de7565b92915050565b8082028115828204841417611e0e57611e0e611de7565b5f82611e4557634e487b7160e01b5f52601260045260245ffd5b500490565b5f8060408385031215611e5b575f80fd5b505080516020909101519092909150565b5f8251611e7d818460208701611d7d565b9190910192915050565b5f60208284031215611e97575f80fd5b815180151581146119fc575f80fdfea2646970667358221220138ad7a7474cca19888927782203e549b7140e63beb3cc068b3f225a610ea1bb64736f6c63430008180033"
