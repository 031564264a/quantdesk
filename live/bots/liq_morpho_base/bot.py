"""liq_morpho_base：Morpho Blue（Base）の清算を 1 取引で行う本番用 bot（MODE=dryrun／send）。

なぜ（オーナー指示 2026-12-15 19:34「大手の活発な市場でも拾える利益は必ず拾い切る。手法ではなく利益を最優先」）：
  u_liq_missed の 24 時間で、遅い bot でも取れた清算（slow_catchable）は 14 市場で 1.99 ドル、そのうち 1.89 ドル（7 件）が Morpho Base。
  本番の liq_flash_l2 は Aave しか見ていないので、この分を取る。fast_morpho_base（paper）は見張り外の清算が 95/95 だった。
まねた相手：u_liq_missed の morpho_base の top_liquidators（Morpho の liquidate を呼んで稼いでいる清算者。wiki status/runner.scoreboard.json）。
  見張りと健全度の計算は bots/fast_morpho_base を写した（import はしない。bot は自己完結）。署名・上限は live/bots/liq_flash_l2 を写した。
v2（12-15 22:50 Opus、オーナー指示「Aerodrome でも売れる清算プログラムを作る」）：
  Base の Morpho で清算されている担保は小型トークン（TOSHI・WMTX・KTA・USR など）で、流動性は Aerodrome にある（notes/2026-12-15-2105-morpho-missed.md）。
  v1 は Uniswap v3 の直のプールだけだったので試算が全部リバートしていた。v2 の契約はルーターを使わずプールを直接呼び、
  Uniswap v3・Aerodrome Slipstream・Aerodrome 旧プール・Aero の新プール・Uniswap v2 を最大 3 段（WETH・USDC 経由）で通す。
  借り手の担保が足りない（不良債権）ときの桁あふれ（Panic 0x11）を避けるため、清算量も全量・半分・9 割を試す。
仕組み：
  1. 60 秒ごとに Morpho API から Base の HF ≤ 1.15 の借り手を全部（最大 1,000）取る。20 秒ごとに量を読み直す。
  2. 新しいブロックごとに oracle の価格だけ読み、手元で健全度を計算。HF<1 の借り手は、清算の取引そのものを eth_call で試算する
     （dryrun は MorphoLiquidator を state override で仮のアドレスに置く。send はデプロイ済みの契約）。
  3. 利益（借入の資産で受け取る額）がガス代＋0.01 ドルを超えるなら、send は KMS で署名して送る。小さくても拾う（オーナー指示）。
最大損失の保証（guarantor: atomic_revert）：利益が minProfit 未満なら契約ごとリバート。失うのはガス代だけ。
  送る前に停止スイッチ・1 回と 1 日の損失上限・ガス価格の上限（live/limits.yaml）を確かめる。
"""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent.parent
NAME = "liq_morpho_base"
MODE = os.environ.get("MODE", "dryrun")
LANE = "live" if MODE == "send" else "paper"
CHAIN = "base"
CHAIN_ID = 8453
RELAY = f"http://127.0.0.1:8545/{LANE}/{CHAIN}"
LOG_SPAN_MAX = 400          # 1 回の eth_getLogs で読む幅の上限（中継が 10 ブロックずつ最大 40 回に分けられる幅）
LOG_LAG = 60              # 他人の清算ログは最新から 60 ブロック（約 2 分）手前まで読む（P54）。
# 12-16 05:20 Opus（P54 の 2 回目）：LOG_LAG 5 では liqs_seen 8／9,447 ブロック（u_liq_missed は Morpho Base 24h 122 件＝約 1 件／700 ブロック）。
# 中継の提供元は最大 90 ブロック遅れ（last_error「beyond the latest block … of this node」）、遅れた提供元は空を返して範囲を飛ばす。
# 測定と copy_route 用なので 2 分遅れで困らない。
HDR = {"X-QD-Caller": NAME, "X-QD-Fresh": "1"}
KILL = Path("/etc/quantdesk/KILL")
API = "https://api.morpho.org/graphql"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"          # Morpho Blue（Base。bots/fast_morpho_base と同じ）
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
CBBTC = "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf"   # 12-16 23:50：他人の清算は「担保 → cbBTC → USDC」が多い（u_liq_missed の routes）
MIDS = (WETH, USDC, CBBTC)
MIN_POTENTIAL_USD = 0.03    # 12-16 23:50：清算報酬の見込み（返済できる額 ×（LIF − 1））がこれ未満の借り手は試算しない（ほこり）
# プールを探す工場（どれも公式の配置一覧で確かめた：docs.base.org の Uniswap、aerodrome-finance/contracts・slipstream の README、
# dromos-labs/metadex-public・metadex-slipstream-public の deployment-addresses/*-base.json）。
# 種類：0=集中流動性（swap＋uniswapV3SwapCallback）、1=Aerodrome 旧プール、2=Aero 新プール（MEV 税込みの見積もり）、3=Uniswap v2
UNI_V3_FACTORY = "0x33128a8fC17869897dcE68Ed026d694621f6FDfD"
UNI_V3_FEES = (100, 500, 3000, 10000)
CL_FACTORIES = ("0x5e7BB104d84c7CB9B682AaC2F3d509f5F406809A",   # Slipstream 初期
                "0xaDe65c38CD4849aDBA595a4323a8C7DdfE89716a",   # Slipstream Gauge Caps
                "0xf8f2eB4940CFE7d13603DDDD87f123820Fc061Ef",   # Slipstream Gauges V3
                "0x9CB220581b91b0C83223012FE69688b92aD07a76")   # Aero の新しい CL（2026-10）
CL_TICKS = (1, 10, 50, 100, 200, 2000)
AERO_V2_FACTORY = "0x420DD381b31aEf6683db6B902084cB0FFECe40Da"     # getPool(a,b,bool stable)
AERO_NEW_FACTORIES = ("0x8E6a9FCd1d638CC760Ffba397605Fe3355dE76D2", "0x78589E876edcEbdce72ee3436ab3c9AD3a7cEF2D")  # getPool(a,b)
UNI_V2_FACTORY = "0x8909Dc15e40173Ff4699343b6eB8132c65e18eC6"     # getPair(a,b)
MAX_ROUTES = 12             # 1 件ずつ試すとき（まとめ読みが使えないとき）のルートの数
# 12-23（稼ぎ手）：ルートは市場ごとに約 30 本あり、12 本の打ち切りで、深い WETH・cbBTC 経由の道が落ちていた。
# 契約に「届くはずのない最低利益」を渡すと、取り消しの中身 NotEnoughProfit(実際の利益, …) に利益が入って返る。Multicall3 で 1 回の eth_call に
# 何通りも入れ、全部のルートを試す（owner の欄だけ、読み取りの中で Multicall3 に置き換える。チェーンの上は何も変わらない）。
# 12-05 の再現（実際の清算の 1 秒前に割れていた 33 人、ガスの前）：黒字 13 → 28 人、合計 187 → 860 ドル（うち 1 人が 519 ドル）。notes/fb/2026-12-23-1020-morpho-base-all-routes.md
MAX_ROUTES_BATCH = 40
BATCH = 10                  # 1 回の eth_call に入れる数（深いプールを端まで売る試算はガスが重く、44 件で上限を超えた）
PROBE = (10, 100)           # 1 段目：借金の 1/10 と 1/100 で全部のルート
TOP_ROUTES = 5              # 2 段目：良い順にこの本数だけ、全部の額で試す
GOOD_SEC = 10               # 同じ市場の良いルートを使い回す秒数（値下がりの日は同じ市場で何百人も同時に割れる）
BATCH_OFF_SEC = 600         # まとめ読みが断られたら、この間は 1 件ずつの形に戻す
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
OWNER = os.environ.get("KMS_ADDRESS", "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3")
DRY_ADDR = "0x00000000000000000000000000000000000f1a55"
ART = json.loads((HERE / "MorphoLiquidator.json").read_text())
RUNTIME = ART["deployedBytecode"]
CONTRACT = os.environ.get("CONTRACT_BASE", "") if MODE == "send" else DRY_ADDR

HEAD_POLL_SEC = 0.3
# 12-20（要因 1、liq_flash_l2 と同じ）：Base の Flashblocks の「pending」でオラクルの値段を 200ms おきに読み、
# 値段が変わったらブロックが閉じるのを待たずに試算して送る。QD_PENDING=0 で前の動き
PENDING = os.environ.get("QD_PENDING", "1") != "0"
PENDING_POLL_SEC = 0.2
WATCH_HF = 1.15
WATCH_SEC = 60
SNAP_SEC = 20
CHUNK = 120
# 12-22（見張りの空白）：測ると 60 秒のうち約 47 秒、見張り一覧の取り直し（15 秒）と建玉の読み直し（10.9 秒 × 3）で
# 新しいブロックを見ていなかった。一覧は裏で取り、建玉は 400 件ずつ・4 本並べて読み、報酬が塵にしかならない借り手は読まない
# （実際の run() を 30 秒動かして見たブロック：前 8 個 → 後 36 個。notes/2026-12-22-2000-live-loss-fix.md）
SNAP_CHUNK = 400
SNAP_WORKERS = 4
GAS_DRYRUN = 800_000
GAS_LIMIT_MAX = 2_000_000
L1_FEE_USD = 0.001         # 12-22：Base の自分の受領書 6 件の l1Fee は最大 1.04e-8 ETH（約 0.000015 ドル）。前の 0.02 は L2 のガス代より大きく、小口を捨てていた
# 12-18 16:55 オーナー指示「dry run でガス代を引いてプラスになればいい。でも sUSDX のように閉じ込められてしまうことは絶対ないようにして」
# 契約は担保を同じ取引の中で全部売り、利益を借入の資産で残す。借入の資産が換金できるお金（ラップした native・WETH・USDC・USDT・DAI）
# でなければ、利益が売れないトークンで残る恐れがあるので送らない。（bot は自己完結なので表をここに持つ。live/ai_live.py の CASH と同じ）
CASH_TOKENS = {
    "ethereum": {"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
                 "0xdac17f958d2ee523a2206206994597c13d831ec7", "0x6b175474e89094c44da98b954eedeac495271d0f"},
    "base": {"0x4200000000000000000000000000000000000006", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
             "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", "0x50c5725949a6f0c72e6c4a641f24049a917db0cb"},
    "arbitrum": {"0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
                 "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9",
                 "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1"},
    "optimism": {"0x4200000000000000000000000000000000000006", "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
                 "0x7f5c764cbc14f9669b88837ca1490cca17c31607", "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58",
                 "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1"},
    "polygon": {"0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619",
                "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359", "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
                "0xc2132d05d31c914a87c6611c10748aeb04b58e8f", "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063"},
    "scroll": {"0x5300000000000000000000000000000000000004", "0x06efdbff2a14a7c8e15944d1f4a48f9f95f663a4"},
    "gnosis": {"0xe91d153e0b41518a2ce8dd3d7944fa863463a97d", "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83"},
    "ink": {"0x4200000000000000000000000000000000000006"},
}
SAFETY_USD = 0.01           # 19:34 オーナー指示：小さくても利益が出るなら拾う
RETRY_SEC = 20              # 同じ借り手を試し直す間隔
# 12-20 04:40（P110）：作り物の市場（オラクルの値段だけ高い。notes/earners/base-0x0b1fa504.md）の借り手が
# 「清算できる・見込み 3,489 万ドル」に見え、見込みの大きい順に毎ブロック 4 秒の枠を使い切っていた（sim_deferred 54.6 万回、
# 試算の失敗 21 万回、試算プラス 0）。API が付けた担保の USD と、オラクルで計算した担保の USD が FAKE_ORACLE_X 倍以上違えば試さない。
FAKE_ORACLE_X = 3.0
FRESH_SEC = 1800            # 12-23（稼ぎ手）：割れてからこの間は、失敗しても待ちを FRESH_MAX_SEC までにする。値下がりの最中は、いま赤字でも
FRESH_MIN_USD = 0.5         # 清算報酬の見込みがこれ以上の人だけ
FRESH_RETRY_SEC, FRESH_MAX_SEC = 2, 15          # 数秒後に黒字になる（市場の値段がオラクルに追いつく）。前は 20 秒から倍々で最大 1 時間
RETRY_MAX_SEC = 3600        # 12-15 21:20 Opus：試算が続けて失敗する借り手は間隔を倍々に。12-16 02:20：640→3600 秒（P56）
BLOCK_BUDGET_SEC = 4.0      # 12-16 02:20 Opus（P56）：1 ブロックで試算に使う時間の上限。超えたら残りは次のブロックへ（sim_deferred）。
                            # 試算 1 件＝ルート最大 12×量 5＝60 回の eth_call で約 10 秒かかり、1 回の on_block が数十分続いて
                            # ブロック（8,824→8,826／55 分）も他人の清算ログも読めていなかった
WATCH_PAGES = 5
HOT_MAX = 15                # 他人が清算した市場は、その市場だけで別に問い合わせる（最大 15 市場）

Q = """query($c:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { healthFactor user{address}
  market{marketId lltv loanAsset{address decimals} collateralAsset{address decimals}}
  state{borrowAssets borrowAssetsUsd collateralUsd} } } }""" % WATCH_HF


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b if isinstance(b, bytes) else b.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


T_LIQ = "0x" + kec("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_RATE = sel("borrowRateView((address,address,address,address,uint256),(uint128,uint128,uint128,uint128,uint128,uint128))")
S_MC_TS, S_MC_BN = sel("getCurrentBlockTimestamp()"), sel("getBlockNumber()")
BLOCK_SEC = 0.2           # Base のブロックの間隔（12-23 に時刻で確かめた：100 ブロックで 20 秒）。前は 2 で、利息を最大 約 180 秒先まで
                          # 足しすぎ、まだ割れていない人を試しては待ちに入っていた。動いている間は実際の時刻から測り直す（read_rates）
S_PARAMS = sel("idToMarketParams(bytes32)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_LIQ = sel("liquidate((address,address,address,address,uint256),address,uint256,uint256,(address,uint8,address)[],uint256)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_AEROPOOL = sel("getPool(address,address,bool)")
S_NEWPOOL = sel("getPool(address,address)")
S_PAIR = sel("getPair(address,address)")
ZERO = "0x" + "0" * 40
SIM_WORKERS = 6
_TL = threading.local()


class _Sessions:
    """スレッドごとの接続（試算を並べて投げるので、1 本の接続を取り合わない）。"""
    def post(self, *a, **k):
        s = getattr(_TL, "s", None)
        if s is None:
            s = _TL.s = requests.Session()
            s.trust_env = False
        return s.post(*a, **k)


SESSION = _Sessions()
SIM_POOL = ThreadPoolExecutor(SIM_WORKERS)


def load_limits(path=LIVE / "limits.yaml"):
    out = {}
    for line in Path(path).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith("{"):
            out[k.strip()] = {a.strip(): float(b) for a, b in (p.split(":") for p in v.strip("{}").split(",") if ":" in p)}
        elif v:
            try:
                out[k.strip()] = float(v)
            except ValueError:
                out[k.strip()] = v
    return out


# ---------- 損失の帳簿（日ごと、UTC） ----------
# 12-25（レビューの直し）：帳簿は live/bots/liq_flash_l2/bot.py と同じ形にした（bot は自己完結なので写し）。前は、あるのに読めない帳簿を
# 空とみなして今日の損を 0 に戻し、書く途中で止まると帳簿が壊れ、結果を待つ間の最悪の額を 1 日の上限に数えていなかった。
class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        try:
            self.d = json.loads(self.path.read_text())
        except FileNotFoundError:
            self.d = {}          # あるのに読めないときは例外（12-23 meta、P150：前は空とみなし、今日の損を 0 に戻していた）
        self.held, self.lock = 0.0, threading.RLock()
        self.held_path = None    # recover() を呼んだ本番だけ、押さえた額をファイルにも残す

    @staticmethod
    def _write(path, d):
        """別のファイルに書いて入れ替える（途中で止まっても、前の中身か新しい中身のどちらかが残る）。"""
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=1))
        os.replace(tmp, path)

    def recover(self):
        """本番の起動時に 1 度：前の回が結果を待つ間に止まっていたら、押さえていた最悪の額をその日の損に数える（P150）。
        以後は、押さえた額を送る前にファイルへ残す。戻り値は数えた額。"""
        with self.lock:
            p = self.path.with_name("ledger_held.json")
            try:
                h = json.loads(p.read_text())
            except FileNotFoundError:
                h = {}
            usd = float(h.get("usd") or 0.0)
            if usd > 0:
                day = self.d.setdefault(h["day"], {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})
                day["loss_usd"] = round(day["loss_usd"] + usd, 6)
                day["held_lost_usd"] = round(day.get("held_lost_usd", 0.0) + usd, 6)
                self._write(self.path, self.d)
                self._write(p, {"day": h["day"], "usd": 0.0})      # 損に数えた後で消す（間で止まれば 2 重に数える＝安全な側）
            self.held_path = p
            return usd

    def today(self):
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def hold(self, usd, day_cap):
        """送る直前に最悪の額を押さえる。1 日の上限を超えるなら押さえず False（確かめと押さえを同時にして、並んだ送信が一緒に超えないように）。"""
        with self.lock:
            if self.loss_today() + usd > day_cap:
                return False
            if self.held_path:        # 送る前に残す。書けなければ例外（送らない）
                self._write(self.held_path, {"day": self.today(), "usd": self.held + usd})
            self.held += usd
            if self.held_path and self.loss_today() > day_cap:      # 12-27：書いた後でもう一度。別のプログラムと同時に押さえても、必ずどちらかが相手の分を見て引く
                self.release(usd)
                return False
            return True

    def release(self, usd):
        with self.lock:
            self.held = max(0.0, self.held - usd)
            if self.held < 1e-9:
                self.held = 0.0
            if self.held_path:
                try:
                    self._write(self.held_path, {"day": self.today(), "usd": self.held})
                except OSError as e:      # 消せなければ、次の起動で損に数える（多めに数える側）。後始末は続ける
                    print("ledger_held", str(e)[:120], flush=True)

    others = ()          # ほかの本番 bot の帳簿。1 日の上限は全部の bot の合計で数える（12-23 オーナー指示「1 日の上限 20 ドル」。前は bot ごとに別々だった）

    def own_today(self):
        return self.d.get(self.today(), {}).get("loss_usd", 0.0)

    def loss_today(self):
        """今日の損＋結果を待っている取引の最悪の額（12-23：結果を待たずに次を送るので、待っている分も上限に数える）＋ほかの bot の損。"""
        n = self.own_today() + self.held
        for p in self.others:
            for _ in range(3):
                try:
                    n += self._other_held(p) + self._other_loss(p)      # 結果待ちを先に読む（逆だと、帳簿に移る途中の額を両方で見落とす）
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(0.02)          # 書いている途中。読み直す
            else:
                return float("inf")           # あるのに読めない：数えられないので送らない
        return n

    def _other_loss(self, p):
        """ほかの bot が今日失った額。帳簿がまだ無ければ 0。"""
        try:
            d = json.loads(Path(p).read_text(encoding="utf-8")).get(self.today()) or {}
        except FileNotFoundError:
            return 0.0
        return max(0.0, d.get("loss_usd", 0.0) - d.get("deploy_usd", 0.0))      # デプロイ費は 1 日の上限に数えない（今までどおり）

    def _other_held(self, p):
        """ほかの bot が結果を待っている送信の、最悪の額（12-27。前は終わった分だけを数え、待っている間は互いに見えなかった）。"""
        ai = Path(p).name == "ai_ledger.json"      # 送る係（live/ai_live.py）は取引ごとに残す
        try:
            h = json.loads(Path(p).with_name("ai_pending.json" if ai else "ledger_held.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return 0.0
        if ai:
            return sum(float(j.get("cost") or 0.0) for j in (h.get("jobs") or {}).values())
        return max(0.0, float(h.get("usd") or 0.0)) if h.get("day") == self.today() else 0.0

    def add(self, loss_usd=0.0, profit_usd=0.0):
        with self.lock:
            day = self.d.setdefault(self.today(), {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})
            day["loss_usd"] = round(day["loss_usd"] + loss_usd, 6)
            day["profit_usd"] = round(day["profit_usd"] + profit_usd, 6)
            day["sent"] += 1
            self._write(self.path, self.d)


def preflight(cost_cap_usd, limits, ledger, chain, max_fee_wei, base_fee_wei):
    """送ってよいかの最終確認。理由（文字列）を返す。None なら送ってよい。"""
    if KILL.exists():
        return "kill_switch"
    if cost_cap_usd > limits.get("x_per_tx_usd", 0):
        return "gas_cost_over_per_tx_limit"
    if ledger.loss_today() + cost_cap_usd > limits.get("n_daily_loss_usd", 0):
        return "daily_loss_limit"
    cap_gwei = limits.get("max_gas_gwei", {}).get(chain, 0)
    if cap_gwei <= 0:
        return "chain_not_allowed"
    if max_fee_wei > cap_gwei * 1e9 or base_fee_wei > cap_gwei * 1e9:
        return "gas_price_over_cap"
    return None


# 12-22 22:10 オーナー許可「チップを利益に応じて上げるように変えて反映して」（notes/2026-12-22-2215-tip-by-profit.md）
TIP_SHARE = 0.4                  # 利益（base fee を引いた後）のうちチップに回す割合。Base の勝者 3 件は 27〜54% を払っていた
NO_TIP_RAISE = set()            # 12-23：arbitrum を外した。今はチップが実際に取られ、高い順に並ぶ（150 ブロックで次が安い 641 組・高い 127 組。notes/2026-12-23-0515-arbitrum-tip-order.md）


def bid(chain, profit_usd, base, tip, gas, native, l1_fee_usd, limits, loss_today, balance=None):
    """(maxFeePerGas, チップ)。利益に応じてチップを上げる。どの上限も超えない：
    max_gas_gwei（ガス価格）、x_per_tx_usd（1 回）、n_daily_loss_usd の残り、利益の 8 割（契約に渡す最低利益と同じ線）、
    財布の残高（wei。ガスの上限 × maxFeePerGas が残高を超えると送信そのものが断られる）。残高が読めないときは上げない。
    base fee が次のブロックで 12.5% 上がっても入る余裕を残せないとき・標準のチップも払えないときは、標準の値を返す（preflight が見送る）。"""
    name = chain.split("@")[0]
    std = base * 2 + tip
    cap = int(limits.get("max_gas_gwei", {}).get(name, 0) * 1e9)
    floor = base + base // 8
    if cap < floor + tip or gas <= 0 or native <= 0:
        return std, tip
    room = min(limits.get("x_per_tx_usd", 0), limits.get("n_daily_loss_usd", 0) - loss_today, profit_usd * 0.8 - SAFETY_USD) - l1_fee_usd
    top = min(cap, int(room / native * 1e18 / gas))
    if balance is None:
        return min(std, cap), tip
    top = min(top, int(balance * 0.95 - l1_fee_usd / native * 1e18) // gas)
    if top < floor + tip:
        return min(std, cap), tip
    want = 0
    if name not in NO_TIP_RAISE:
        want = int(TIP_SHARE * (profit_usd - l1_fee_usd - gas * base / 1e18 * native) / native * 1e18 / gas)
    new = max(tip, min(want, top - floor))
    return min(base * 2 + new, top), new


# ---------- 署名（EIP-1559、KMS） ----------
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def der_to_rs(der):
    """KMS が返す DER の ECDSA 署名を (r, s) にする。s は小さい側にそろえる（EIP-2）。"""
    assert der[0] == 0x30
    i = 2 if der[1] < 0x80 else 2 + (der[1] & 0x7F)
    assert der[i] == 0x02
    lr = der[i + 1]
    r = int.from_bytes(der[i + 2:i + 2 + lr], "big")
    j = i + 2 + lr
    assert der[j] == 0x02
    ls = der[j + 1]
    s = int.from_bytes(der[j + 2:j + 2 + ls], "big")
    if s > SECP_N // 2:
        s = SECP_N - s
    return r, s


def recover_v(digest, r, s, address):
    from eth_keys import keys
    for v in (0, 1):
        try:
            pub = keys.Signature(vrs=(v, r, s)).recover_public_key_from_msg_hash(digest)
        except Exception:  # noqa: BLE001
            continue
        if pub.to_checksum_address().lower() == address.lower():
            return v
    raise ValueError("signature does not match the KMS address")


class KmsSigner:
    """秘密鍵は KMS の外に出ない。サーバーの EC2 ロールでだけ署名できる。"""

    def __init__(self, key_id, address):
        import boto3
        self.kms = boto3.client("kms", region_name=os.environ.get("AWS_REGION", "us-east-1"))
        self.key_id, self.address = key_id, address

    def sign_digest(self, digest):
        der = self.kms.sign(KeyId=self.key_id, Message=digest, MessageType="DIGEST",
                            SigningAlgorithm="ECDSA_SHA_256")["Signature"]
        r, s = der_to_rs(der)
        return recover_v(digest, r, s, self.address), r, s


def _addr(a):
    return bytes.fromhex(a[2:]) if a else b""


def tx_fields(tx):  # noqa: D103
    return [tx["chainId"], tx["nonce"], tx["maxPriorityFeePerGas"], tx["maxFeePerGas"], tx["gas"],
            _addr(tx["to"]), tx["value"], bytes.fromhex(tx["data"][2:]), []]


def sign_tx(tx, signer):
    """EIP-1559 のトランザクションに署名し、eth_sendRawTransaction に渡す 16 進を返す。"""
    import rlp  # 送信のときだけ使う（試し打ちでは不要）
    digest = kec(b"\x02" + rlp.encode(tx_fields(tx)))
    v, r, s = signer.sign_digest(digest)
    return "0x" + (b"\x02" + rlp.encode(tx_fields(tx) + [v, r, s])).hex()


# ---------- RPC ----------
def rpc(method, params, timeout=8):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        j = SESSION.post(RELAY, json=body, headers=HDR, timeout=timeout).json()
    except requests.exceptions.ConnectionError:
        # 12-17 02:25：中継が使い回しの接続を切ると「Connection reset」になる（ブロックの約 4%）。1 回だけ新しい接続でやり直す。
        # 送信（eth_sendRawTransaction）も同じ署名済みの取引なので、二重に送っても同じ 1 件になる
        j = requests.post(RELAY, json=body, headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:300])
    return j["result"]


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, BLOCK_TAG[0]] + ([override] if override else []), 15)[2:])


BLOCK_TAG = ["pending" if PENDING else "latest"]   # 読めなければ run の中で "latest" に戻す


def multicall(calls, chunk=None, workers=1):
    chunk = chunk or CHUNK

    def one(i):
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + chunk]]))
        return decode(["(bool,bytes)[]"], ret)[0]
    starts = range(0, len(calls), chunk)
    if workers > 1 and len(starts) > 1:
        with ThreadPoolExecutor(workers) as ex:
            parts = list(ex.map(one, starts))
    else:
        parts = [one(i) for i in starts]
    return [x for part in parts for x in part]


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(OWNER), slot(1): word(MORPHO)}}}


NO_PROFIT = 2 ** 255        # 届かない最低利益。利益の額を取り消しの中身で受け取る
S_NEP = sel("NotEnoughProfit(uint256,uint256)")


def probe_override(target, dry):
    """まとめ読みの中だけ、契約の owner（slot 0）を Multicall3 に見せる。"""
    slot0 = "0x" + "0" * 64
    o = dry_override()[DRY_ADDR] if dry else {"stateDiff": {}}
    o["stateDiff"] = {**o["stateDiff"], slot0: "0x" + MULTICALL3[2:].lower().rjust(64, "0")}
    return {target: o}


def liq_data(mp, borrower, seized, shares, route, min_profit):
    """route は [(pool, kind, tokenOut), ...]（担保 → 借入の資産）。"""
    return S_LIQ + encode(["(address,address,address,address,uint256)", "address", "uint256", "uint256",
                           "(address,uint8,address)[]", "uint256"],
                          [mp, borrower, seized, shares, [tuple(h) for h in route], min_profit])


def pool_queries(a, b):
    """a→b の直のプールを探す呼び出し（工場, calldata, 種類）の一覧。"""
    out = []
    ab = encode(["address", "address"], [a, b])
    for f in UNI_V3_FEES:
        out.append((UNI_V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in CL_FACTORIES:
        for t in CL_TICKS:
            out.append((fac, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    for st in (False, True):
        out.append((AERO_V2_FACTORY, S_AEROPOOL + ab + encode(["bool"], [st]), 1))
    for fac in AERO_NEW_FACTORIES:
        out.append((fac, S_NEWPOOL + ab, 2))
    out.append((UNI_V2_FACTORY, S_PAIR + ab, 3))
    return out


def direct_pools(a, b):
    """a→b の直のプール [(pool, kind)]（重複なし）。"""
    qs = pool_queries(a, b)
    res = multicall([(f, d) for f, d, _ in qs])
    seen, out = set(), []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = "0x" + ret[12:32].hex()
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    return out


def find_routes(coll, loan):
    """担保 → 借入の資産のルート候補。直のプール全部、そのあと WETH・USDC 経由の 2 段（最大 MAX_ROUTES）。"""
    if coll.lower() == loan.lower():
        return [[]]
    routes = [[(p, k, loan)] for p, k in direct_pools(coll, loan)]
    for mid in MIDS:
        if mid.lower() in (coll.lower(), loan.lower()):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, loan) if first else []
        for p1, k1 in first[:4]:
            for p2, k2 in second[:3]:
                routes.append([(p1, k1, mid), (p2, k2, loan)])
    return routes[:MAX_ROUTES_BATCH]


LOCK = threading.Lock()


# 12-24 オーナー決定（案 C）：同じアドレスから送るプログラム（この bot・liq_flash_l2・送る係 live/ai_live.py）は、送った後に
# 「最後に出した番号と時刻」をチェーンごとのファイルに書き、番号を決める側は max(pending, 最後 + 1) を使う。ロックは持たない。
# 10 秒より古い記録は使わない。書けない・読めないときは今までどおり pending だけ。送る条件・上限・守りは変えない。
# 場所と中身は live/bots/liq_flash_l2/bot.py と同じ（bot は自己完結なので、同じ関数をここにも置く）：
# live/nonce/base.json（QD_NONCE_DIR で変えられる）、{"nonce": 番号, "t": UNIX 秒, "owner": 送り元（小文字）, "by": 書いたプログラム}
NONCE_KEEP_SEC, NONCE_CHAIN = 10, "base"
MAX_INFLIGHT = 4          # 結果を待ちながら出しておく取引の数（liq_flash_l2 と同じ）
SENT_ANYWAY = ("already known", "known transaction", "alreadyknown", "no_answer")     # 断りの文でも、取引はもう届いている・届いたか分からない（no_answer は中継が「どの提供元からも返事が無い」と返す印。12-27 に足した）


def nonce_dir():
    return Path(os.environ.get("QD_NONCE_DIR") or HERE.parents[1] / "nonce")


def nonce_shared(now=None):
    """ほかのプログラムも含めて、このアドレスが Base で最後に出した番号。無い・古い・読めない・別のアドレスのものは -1。"""
    try:
        j = json.loads((nonce_dir() / f"{NONCE_CHAIN}.json").read_text(encoding="utf-8"))
        if str(j.get("owner", "")).lower() == OWNER.lower() and 0 <= (time.time() if now is None else now) - float(j["t"]) < NONCE_KEEP_SEC:
            return int(j["nonce"])
    except Exception:  # noqa: BLE001
        pass
    return -1


def nonce_share(nonce):
    """送った番号を書く。もっと先の番号がもう書いてあれば書かない。失敗しても何も起こさない。"""
    try:
        if nonce_shared() > nonce:
            return False
        d = nonce_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".{NONCE_CHAIN}.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps({"nonce": int(nonce), "t": time.time(), "owner": OWNER.lower(), "by": "liq_morpho_base"}), encoding="utf-8")
        os.replace(tmp, d / f"{NONCE_CHAIN}.json")
        return True
    except Exception:  # noqa: BLE001
        return False


T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def received(rec, token, who):
    """受領書のログから、who が受け取った token の量（出た分を引く）。token の移動が 1 つも無ければ None（読めない）。"""
    n, seen, who = 0, False, who.lower()
    for lg in rec.get("logs") or []:
        t = lg.get("topics") or []
        if str(lg.get("address", "")).lower() != token.lower() or len(t) != 3 or t[0].lower() != T_TRANSFER:
            continue
        v = int(lg["data"][:66], 16)
        for a, sign in ((t[1], -1), (t[2], 1)):
            if "0x" + a[-40:].lower() == who:
                n, seen = n + sign * v, True
    return n if seen else None


def fee_usd_of(rec, max_fee, eth):
    """受領書から、実際に払ったガス代（USD）。L1 に書き込む分は、受領書にあればその値、無ければ決めておいた額。"""
    l1 = rec.get("l1Fee")
    return int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice") or hex(max_fee), 16) / 1e18 * eth + (int(l1, 16) / 1e18 * eth if l1 else L1_FEE_USD)


def log_event(ev):
    with LOCK, open(HERE / f"{MODE}.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def to_assets(shares, total_assets, total_shares):
    """Morpho の toAssetsUp（借入）と同じ丸め。"""
    return (shares * (total_assets + 1) + (total_shares + 10 ** 6) - 1) // (total_shares + 10 ** 6)


def with_interest(total_assets, rate, dt):
    """前の更新から dt 秒たった今の借入の合計。Morpho の _accrueInterest（wTaylorCompounded）と同じ計算。
    12-22（稼ぎ手）：前は更新の時の合計のままで健全度を見ていて、値段が動かず利息だけで割れた借り手が見えなかった
    （例：0x6d87cdedda…、ブロック 73530622。notes/fb/2026-12-22-2345-morpho-interest.md）。"""
    if rate <= 0 or dt <= 0:
        return total_assets
    a = rate * dt
    b = a * a // (2 * 10 ** 18)
    return total_assets + total_assets * (a + b + b * a // (3 * 10 ** 18)) // 10 ** 18


def lif_of(lltv):
    """Morpho の清算報酬の倍率：min(1.15, 1 / (0.3 × LLTV + 0.7))。"""
    return min(1.15, 1 / (0.3 * lltv / 1e18 + 0.7))


def potential_usd(borrowed, collateral, price, lltv, w):
    """清算報酬の見込み（USD）：返済できる額（担保で賄える分まで）×（LIF − 1）。"""
    lif = lif_of(lltv)
    coll_in_loan = collateral * price // 10 ** 36
    repay = min(borrowed, int(coll_in_loan / lif))
    return repay * (lif - 1) / 10 ** w["ldec"] * w["lpx"]


SWAP_TOPICS = {"0xc42079f9": "v3", "0xd78ad95f": "v2", "0xb3e27736": "aero_v2", "0x40e9cecb": "v4",
               "0x2170c741": "balancer", "0x19b47279": "v3_alt"}


def revert_kind(e):
    """eth_call の失敗の理由。Panic は理由の番号まで。data が無い失敗は nodata、提供元のエラーは rpc:<code>。"""
    s = str(e)
    dat = ""
    try:
        j = json.loads(s)
        dat = j.get("data") or ""
        if isinstance(dat, dict):
            dat = dat.get("data") or ""
        msg, code = str(j.get("message", "")), j.get("code")
    except Exception:  # noqa: BLE001
        dat = s.split('"data": "')[1].split('"')[0] if '"data": "' in s else ""
        msg, code = s, None
    if dat and dat != "0x":
        return dat[:10] + ("/" + hex(int(dat[10:74], 16)) if dat.startswith("0x4e487b71") and len(dat) >= 74 else "")
    if "revert" in msg.lower():
        return "nodata"
    return f"rpc:{code}"


def fake_oracle(coll, price, w):
    """オラクルで計算した担保の USD が、API の担保の USD の FAKE_ORACLE_X 倍以上（作り物の市場）。API が値段を付けられない担保も含む。"""
    by_oracle = coll * price / 10 ** 36 / 10 ** w["ldec"] * w["lpx"]
    api = w.get("coll_usd_api")
    if api is None:
        return False          # 古い形の見張り（API の値が無い）は今までどおり試す
    return by_oracle > FAKE_ORACLE_X * api + 5.0


def liquidatable(borrowed, collateral, price, lltv):
    """Morpho：借入 > 担保 × 価格 / 1e36 × lltv / 1e18 なら清算できる。"""
    return borrowed > collateral * price // 10 ** 36 * lltv // 10 ** 18


_TWIN = [0.0, False]


def live_twin() -> bool:
    """12-22 オーナー指示（本番を優先）：本番（send）が動いている間、試し打ちは 1 秒ごとで足りる（本番が止まれば元の速さに戻る）。"""
    if MODE == "send":
        return False
    if time.time() - _TWIN[0] > 60:
        try:
            on = time.time() - float(json.loads((HERE / "stats_send.json").read_text()).get("updated") or 0) < 600
        except Exception:  # noqa: BLE001
            on = False
        _TWIN[:] = [time.time(), on]
    return _TWIN[1]


class Bot:
    def __init__(self, limits, ledger, signer):
        self.limits, self.ledger, self.signer = limits, ledger, signer
        self.inflight, self.last_nonce = {}, -1     # 結果を待っている「借り手:市場」→ 取引、このプロセスが最後に出した番号
        try:
            self.s = json.loads((HERE / f"stats_{MODE}.json").read_text())
        except Exception:  # noqa: BLE001
            self.s = {}
        for k in ("blocks", "candidates", "sim_ok", "sim_positive", "sim_revert", "skipped", "sent", "landed", "reverted",
                  "errors", "liqs_seen", "liqs_watched", "liqs_unwatched"):
            self.s.setdefault(k, 0)
        self.s.setdefault("sim_best_net_usd", None)
        self.watch = {}       # key user:market -> dict(market, user, lltv, loan, coll, ldec, lpx)
        self.params = {}      # market -> (loan, coll, oracle, irm, lltv)
        self.snap, self.mkt = {}, {}
        self.block_sec = BLOCK_SEC
        self.seen = {}        # 借り手 -> [見張りに最初に入った時刻, 最後に居た時刻]
        self.acc, self.clock = {}, None     # market -> (前の更新の時刻, 1 秒の利率)、(ブロック番号, その時刻)
        self.tried = {}
        self.fails = {}       # 借り手ごとの続けての試算失敗の回数（間隔を倍々に）
        self.routes = {}      # market -> [route, ...]（担保 → 借入。見つけたら覚えておく。1 時間で作り直す）
        self.routes_t = {}
        self.good = {}        # market -> (時刻, 良かったルート)
        self.open_since = None  # 借り手 -> 清算できるようになったのを最初に見た時刻（None は起動して最初の回）
        self.batch_off, self.batch_bad = 0.0, 0     # まとめ読みを使わない期限、続けて断られた回数
        self._cut = False
        self.best_route = {}  # market -> 前回プラスだったルート（先に試す）
        self.outdated = False # send で、デプロイ済みの契約が v2 でない（オーナーの再デプロイ待ち）
        self.checked = MODE != "send"      # send で、契約の版を確かめ終わったか。終わるまで見張りを始めない（12-27）
        self.eth_usd = None
        self.last_watch = self.last_snap = self.last_logs = 0
        self.log_from = None
        self.last_head = None
        self._gq = None
        self.last_px = None

    def refresh_watch(self):
        self.apply_watch(self.fetch_watch(list(self.s.get("hot_markets") or [])))

    def fetch_watch(self, hot_markets):
        """見張りの一覧と ETH の価格を取るだけ（裏のスレッドで動く。self は書き換えない）。→ (items, stats に足す値, 消す鍵, ETH の価格)"""
        st, drop, eth = {"watch_partial": False}, [], None      # watch_partial：途中で読めなくなった（apply_watch が前の一覧を残す）
        # 12-15 21:20 Opus：1 ページ（1,000 件）で上限に当たり（watching 1000）、他人の清算 2/2 が見張り外だった。
        # 2 ページ目から skip で続きを読む（最大 WATCH_PAGES ページ）。1 ページ目は従来の問い合わせのまま（skip 非対応でも壊れない）。
        items = []
        for page in range(WATCH_PAGES):
            q = Q if page == 0 else Q.replace("marketPositions(first:1000,", f"marketPositions(first:1000, skip:{page * 1000},")
            r = requests.post(API, json={"query": q, "variables": {"c": [CHAIN_ID]}}, timeout=30).json()
            mp = (r.get("data") or {}).get("marketPositions")
            if r.get("errors") or mp is None:
                st["api_error"], st["watch_partial"] = json.dumps(r.get("errors") or "no data")[:200], True
                break
            got = mp.get("items") or []
            items += got
            if page == 0:
                drop.append("api_error")   # 12-15 23:20 Opus：古い api_error（priceUsd）が残り続けていた
            if len(got) < 1000:
                break
        st["watch_pages"] = page + 1
        # 12-16 00:20 Opus（P47 の 2 回目）：BorrowShares は市場ごとに単位が違う（借入トークンの桁 + 1e6）。
        # 全市場をまとめて上位 5,000 件にすると、6 桁の USDC 市場の大口が 18 桁の市場のほこりに押し出される
        # （liqs_watched 0／他人の清算 9 件すべて見張り外）。他人が清算した市場は市場ごとに別に問い合わせる。
        hot = hot_markets[-HOT_MAX:]
        if hot:
            qh = Q.replace("chainId_in:$c}", "chainId_in:$c, marketUniqueKey_in:$m}").replace("query($c:[Int!])", "query($c:[Int!], $m:[String!])")
            got_hot = 0
            for m in hot:
                try:
                    r = requests.post(API, json={"query": qh, "variables": {"c": [CHAIN_ID], "m": [m]}}, timeout=30).json()
                except Exception as e:  # noqa: BLE001
                    st["hot_error"], st["watch_partial"] = str(e)[:200], True
                    break
                mp = (r.get("data") or {}).get("marketPositions")
                if r.get("errors") or mp is None:
                    st["hot_error"], st["watch_partial"] = json.dumps(r.get("errors") or "no data")[:200], True
                    break
                g = mp.get("items") or []
                got_hot += len(g)
                items += g
            else:
                drop.append("hot_error")
            st["hot_items"] = got_hot
        try:
            j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=10).json()
            eth = float(j["coins"]["coingecko:ethereum"]["price"])
        except Exception:  # noqa: BLE001
            pass
        return items, st, drop, eth

    def apply_watch(self, got):
        items, st, drop, eth = got
        for k in drop:
            self.s.pop(k, None)
        self.s.update(st)
        if eth:
            self.eth_usd = eth
        w = {}
        for it in items:
            m = it["market"]
            la, ca = m.get("loanAsset") or {}, m.get("collateralAsset") or {}
            if not la.get("address") or not ca.get("address"):
                continue
            # 12-15 20:25 Opus：API が Asset の価格欄を廃止（GRAPHQL_VALIDATION_FAILED で watching 0・candidates 0）。
            # 借入額の USD ÷ 借入量 で借入トークンの価格を出す。
            stt = it.get("state") or {}
            ldec = int(la.get("decimals") or 18)
            bamt = float(stt.get("borrowAssets") or 0) / 10 ** ldec
            if bamt <= 0:
                continue
            lpx = float(stt.get("borrowAssetsUsd") or 0) / bamt
            coll_usd_api = float(stt.get("collateralUsd") or 0)
            key = f"{it['user']['address'].lower()}:{m['marketId'].lower()}"
            w[key] = {"market": m["marketId"].lower(), "user": it["user"]["address"].lower(), "lltv": int(m["lltv"]),
                      "loan": la["address"], "coll": ca["address"], "ldec": ldec,
                      "lpx": lpx, "debt_usd": float(stt.get("borrowAssetsUsd") or 0), "coll_usd_api": coll_usd_api}
        if st.get("watch_partial"):      # 12-27：読めなかった分は前の一覧のまま（前は、API がエラーを返すと見張りが空になった）。借金は毎回チェーンから読むので、古くても害は無い
            w = {**{k: v for k, v in self.watch.items() if self.snap.get(k, (1,))[0]}, **w}      # 返し終わった人は残さない
        self.watch = w
        now = time.time()
        self.seen = {k: v for k, v in self.seen.items() if now - v[1] < 600}
        for k in w:
            self.seen.setdefault(k, [now, now])[1] = now
        need = sorted({x["market"] for x in w.values()} - set(self.params))
        if need:
            res = multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need])
            for m, (ok, b) in zip(need, res):
                if ok:
                    self.params[m] = decode(["address", "address", "address", "address", "uint256"], b[:160])
        self.s["watching"] = len(w)

    def snapshot(self):
        mids = sorted({x["market"] for x in self.watch.values()})
        # 報酬の見込みの上限（借入の全額 ×（LIF − 1））の 2 倍でも塵（MIN_POTENTIAL_USD 未満）の借り手は、読んでも on_block で必ず飛ばされる
        keys = [k for k, x in self.watch.items() if 2 * x["debt_usd"] * (lif_of(x["lltv"]) - 1) >= MIN_POTENTIAL_USD]
        self.s["snap_users"] = len(keys)
        calls = [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids]
        calls += [(MORPHO, S_POS + bytes.fromhex(self.watch[k]["market"][2:]) + encode(["address"], [self.watch[k]["user"]]))
                  for k in keys]
        res = multicall(calls, SNAP_CHUNK, SNAP_WORKERS)
        mkt, full = {}, {}
        for m, (ok, b) in zip(mids, res[:len(mids)]):
            if ok:
                v = decode(["uint128"] * 6, b[:192])
                mkt[m], full[m] = (v[2], v[3]), v
        snap = {}
        for k, (ok, b) in zip(keys, res[len(mids):]):
            if ok:
                _, bs, coll = decode(["uint256", "uint128", "uint128"], b[:96])
                snap[k] = (bs, coll)
        self.mkt, self.snap = mkt, snap
        try:
            self.read_rates(full)
        except Exception as e:  # noqa: BLE001
            self.acc = {}         # 読めないときは利息なし（前と同じ見方）で続ける
            self.s["rate_errors"] = self.s.get("rate_errors", 0) + 1
            self.s["rate_error"] = str(e)[:120]

    def read_rates(self, full):
        """市場ごとの利率と前の更新の時刻、いまのブロックの番号と時刻。"""
        ms = [m for m in full if m in self.params and int(self.params[m][3], 16)]
        mp_t, mk_t = "(address,address,address,address,uint256)", "(uint128,uint128,uint128,uint128,uint128,uint128)"
        res = multicall([(MULTICALL3, S_MC_BN), (MULTICALL3, S_MC_TS)]
                        + [(self.params[m][3], S_RATE + encode([mp_t, mk_t], [tuple(self.params[m]), tuple(full[m])])) for m in ms],
                        SNAP_CHUNK, SNAP_WORKERS)
        n = [int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else 0 for ok, b in res]
        old, self.clock = self.clock, (n[0], n[1]) if n[0] and n[1] else None
        if old and self.clock and self.clock[0] - old[0] >= 50 and 0.05 <= (self.clock[1] - old[1]) / (self.clock[0] - old[0]) <= 15:
            self.block_sec = (self.clock[1] - old[1]) / (self.clock[0] - old[0])
            self.s["block_sec"] = round(self.block_sec, 3)
        self.acc = {m: (full[m][4], x) for m, x in zip(ms, n[2:])}
        self.s["rates_read"] = sum(1 for x in n[2:] if x)

    def borrow_total(self, m, head):
        """借入の合計（次に送る取引が入るブロックの時刻までの利息込み）と持分の合計。"""
        ta, ts = self.mkt[m]
        if not self.clock or m not in self.acc:
            return ta, ts
        last, rate = self.acc[m]
        at = self.clock[1] + int(self.block_sec * (head + (BLOCK_TAG[0] == "pending") - self.clock[0]))
        return with_interest(ta, rate, at - last), ts

    def read_prices(self):
        mids = sorted(m for m in self.mkt if m in self.params)
        oracles = sorted({self.params[m][2] for m in mids})
        if not oracles:
            return {}
        res = multicall([(o, S_PRICE) for o in oracles])
        return {o: decode(["uint256"], b[:32])[0] for o, (ok, b) in zip(oracles, res) if ok}

    def on_block(self, head, px=None):
        px = self.read_prices() if px is None else px
        if not px:
            return
        now = time.time()
        # 12-16 23:50：清算できる借り手を先に全部数え、清算報酬の見込みが大きい順に試す。見込みが MIN_POTENTIAL_USD 未満
        # （ほこり・回収できない借金）は試さない。以前は「長く試していない順」で、時間切れの後回しが約 40 万回（sim_deferred）
        # になり、ほこりに時間を使っていた。
        cands = []
        for k, w in self.watch.items():
            m = w["market"]
            if k not in self.snap or m not in self.mkt or m not in self.params:
                continue
            bs, coll = self.snap[k]
            if bs == 0 or coll == 0:
                continue
            p = self.params[m]
            if p[2] not in px:
                continue
            # 12-15 22:40 Opus（P50）：価格 0 の神託（作りかけ・偽の市場）では誰でも「清算できる」に見え、試算はゼロ割りで必ず失敗する
            if px[p[2]] == 0:
                self.s["skip_zero_price"] = self.s.get("skip_zero_price", 0) + 1
                continue
            borrowed = to_assets(bs, *self.borrow_total(m, head))
            if not liquidatable(borrowed, coll, px[p[2]], p[4]):
                continue
            by_interest = not liquidatable(to_assets(bs, *self.mkt[m]), coll, px[p[2]], p[4])
            if fake_oracle(coll, px[p[2]], w):
                self.s["skip_fake_oracle"] = self.s.get("skip_fake_oracle", 0) + 1
                continue
            pot = potential_usd(borrowed, coll, px[p[2]], p[4], w)
            if pot < MIN_POTENTIAL_USD:
                self.s["skip_dust"] = self.s.get("skip_dust", 0) + 1
                continue
            if by_interest and k not in self.tried:      # 利息を足さなければ見えなかった借り手（前後の比べ）
                self.s["interest_only"] = self.s.get("interest_only", 0) + 1
                self.s["interest_only_last"] = {"user": w["user"], "market": m, "head": head, "potential_usd": round(pot, 4)}
            cands.append((pot, k, w, bs, coll))
        # 12-20（P110）：失敗の少ない借り手を先に（前は見込みの大きい順だけで、毎回失敗する相手が枠を取り続けた）
        cands.sort(key=lambda c: (self.fails.get(c[1], 0), -c[0]))
        self.s["liquidatable_now"] = len(cands)
        self.s["best_potential_usd"] = round(cands[0][0], 4) if cands else 0
        # 最初の 1 回に既に割れている人は、何日も残っている不良の借り手とみる（起動のたびに速く試し直して中継を混ませない）
        since = now if self.open_since is not None else now - FRESH_SEC
        self.open_since = {c[1]: (self.open_since or {}).get(c[1], since if c[0] >= FRESH_MIN_USD else now - FRESH_SEC) for c in cands}
        for pot, k, w, bs, coll in cands:
            n = min(self.fails.get(k, 0), 12)
            fresh = now - self.open_since[k] < FRESH_SEC
            wait = min(FRESH_RETRY_SEC * 2 ** n, FRESH_MAX_SEC) if fresh else min(RETRY_SEC * 2 ** n, RETRY_MAX_SEC)
            if now - self.tried.get(k, 0) > wait:
                if time.time() - now > BLOCK_BUDGET_SEC:
                    self.s["sim_deferred"] = self.s.get("sim_deferred", 0) + 1
                    continue
                self.tried[k] = now
                try:
                    r = self.handle(w, bs, coll, head, now + BLOCK_BUDGET_SEC)
                    if r is not None:      # None は時間切れ（12-27：前は失敗に数え、次に試すまでの間が倍になっていた）
                        self.fails[k] = 0 if r else self.fails.get(k, 0) + 1
                except Exception as e:  # noqa: BLE001
                    self.s["errors"] += 1
                    self.s["last_error"] = str(e)[:200]
                    self.s["last_error_at"] = int(time.time())

    def market_routes(self, m, p):
        now = time.time()
        if m not in self.routes or now - self.routes_t.get(m, 0) > 3600:
            try:
                self.routes[m] = find_routes(p[1], p[0])
                self.routes_t[m] = now
            except Exception as e:  # noqa: BLE001
                # 12-15 23:20 Opus：中継の再起動中（接続拒否）に「ルート無し」を 1 時間覚えていた（no_route 38/40）。
                # 失敗は覚えず、60 秒後に探し直す。route_errors で数える。
                self.s["route_error"] = str(e)[:120]
                self.s["route_errors"] = self.s.get("route_errors", 0) + 1
                self.routes[m] = []
                self.routes_t[m] = now - 3600 + 60
            rs = self.s.setdefault("routes_found", {})
            rs["markets"] = len(self.routes)
            rs["no_route"] = sum(1 for r in self.routes.values() if not r)
        rs = list(self.routes[m])
        b = self.best_route.get(m)
        if b in rs:
            rs.remove(b)
            rs.insert(0, b)
        return rs

    def simulate_batch(self, w, bs, coll, deadline=None):
        """全部のルート × 額を、まとめ読み 2 往復で試す → 良いもの（無ければ None）。読み取りが断られたら例外のまま返す。"""
        m = w["market"]
        p = self.params[m]
        mp = (p[0], p[1], p[2], p[3], p[4])
        dry = MODE != "send" or self.outdated
        target = DRY_ADDR if dry else CONTRACT
        override = probe_override(target, dry)
        lock = threading.Lock()
        got = {}

        def ask(part):
            calls = [(target, liq_data(mp, w["user"], seized, shares, route, NO_PROFIT)) for route, seized, shares in part]
            try:
                ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]), override=override)
            except RuntimeError as e:
                if "gas" not in str(e).lower():
                    raise
                if len(part) == 1:
                    return                      # 1 つでも重すぎる試算は、取れないものとして飛ばす
                k = len(part) // 2
                ask(part[:k])
                ask(part[k:])
                return
            with lock:
                for (route, seized, shares), (_, d) in zip(part, decode(["(bool,bytes)[]"], ret)[0]):
                    if d[:4] == S_NEP:
                        profit = int.from_bytes(d[4:36], "big")
                        if profit > 0:
                            got[(tuple(route), seized, shares)] = profit
                    else:
                        self.s["sim_revert"] += 1
                        rk = self.s.setdefault("revert_by_kind", {})
                        kind = "batch:0x" + d[:4].hex() if d else "batch:nodata"
                        rk[kind] = rk.get(kind, 0) + 1

        def ask_all(trials):
            trials = [t for t in trials if t[1] or t[2]]
            list(SIM_POOL.map(ask, [trials[i:i + BATCH] for i in range(0, len(trials), BATCH)]))

        t0 = time.time()
        routes = [list(map(tuple, r)) for r in self.market_routes(m, p)]
        if not routes:
            rk = self.s.setdefault("revert_by_kind", {})
            rk["no_route"] = rk.get("no_route", 0) + 1
            return None
        at, good = self.good.get(m, (0, []))
        reused = bool(good) and t0 - at < GOOD_SEC
        while True:
            if not reused:
                # 借金より担保が少ない人は、借金の 1/10 でも担保を超えることがあるので、担保の 1/10 も試す
                ask_all([x for r in routes for x in [(r, 0, bs // n) for n in PROBE] + [(r, coll // 10, 0)]])
                top = {}
                for (r, _, _), v in got.items():
                    top[r] = max(top.get(r, 0), v)
                good = [list(r) for r in sorted(top, key=lambda r: -top[r])[:TOP_ROUTES]]
                self.good[m] = (t0, good)
            if good and (deadline is None or time.time() < deadline + 4):
                ask_all([x for r in good for x in [(r, 0, bs // n) for n in (1, 2, 4, 20, 50)] + [(r, 0, bs // 100)] * reused
                         + [(r, 0, bs // 10)] * reused + [(r, coll, 0), (r, coll * 9 // 10, 0), (r, coll // 2, 0), (r, coll // 10, 0)]])
            if got or not reused:
                break
            if deadline is not None and time.time() > deadline:
                self._cut = True      # 覚えていた道だけで時間が尽きた：この人が取れないと決まったわけではない
                break
            reused = False            # 12-27：同じ市場の別の人で覚えた道が全滅。前はここで失敗に数え、全部の道を探すのは次の回だった
            self.s["good_refound"] = self.s.get("good_refound", 0) + 1
        self.s["batch_sims"] = self.s.get("batch_sims", 0) + 1
        self.s["batch_ms_last"] = round((time.time() - t0) * 1000)
        if not got:
            self.good.pop(m, None)
            return None
        (route, seized, shares), profit = max(got.items(), key=lambda x: x[1])
        route = list(route)
        self.best_route[m] = route
        kinds = self.s.setdefault("sim_ok_by_kind", {})
        k = "+".join(str(h[1]) for h in route) or "same"
        kinds[k] = kinds.get(k, 0) + 1
        i = routes.index(route) if route in routes else -1
        if i >= MAX_ROUTES:
            self.s["best_beyond_12"] = self.s.get("best_beyond_12", 0) + 1       # 前の打ち切りなら捨てていた道
        return {"mp": mp, "seized": seized, "shares": shares, "route": route, "profit": profit,
                "profit_usd": round(profit / 10 ** w["ldec"] * w["lpx"], 6)}

    def simulate(self, w, bs, coll, deadline=None):
        self._cut = False      # 時間切れで調べ終わらなかったか（on_block が、取れないと分かった人と分ける）
        if time.time() >= self.batch_off:
            if deadline is not None and time.time() > deadline:
                self.s["sim_cut"] = self.s.get("sim_cut", 0) + 1
                self._cut = True
                return None
            try:
                best = self.simulate_batch(w, bs, coll, deadline)
                self.batch_bad = 0
                return best
            except Exception as e:  # noqa: BLE001
                self.batch_bad += 1
                if self.batch_bad >= 3:         # 1 回の接続切れでは戻さない
                    self.batch_off, self.batch_bad = time.time() + BATCH_OFF_SEC, 0
                self.s["batch_errors"] = self.s.get("batch_errors", 0) + 1
                self.s["batch_last_error"] = str(e)[:200]
        return self.simulate_one(w, bs, coll, deadline)

    def simulate_one(self, w, bs, coll, deadline=None):
        """前からの形：1 件ずつ eth_call する。まとめ読みが使えないときだけ。"""
        p = self.params[w["market"]]
        mp = (p[0], p[1], p[2], p[3], p[4])
        dry = MODE != "send" or self.outdated
        override = dry_override() if dry else None
        target = DRY_ADDR if dry else CONTRACT
        routes = self.market_routes(w["market"], p)[:MAX_ROUTES]
        if not routes:
            rk = self.s.setdefault("revert_by_kind", {})
            rk["no_route"] = rk.get("no_route", 0) + 1
            return None
        best = None
        # 12-16 23:50：全額では売るときの値崩れで返済額に届かない（SwapShort 約 6 万回）、担保の全部では借金を超えて
        # 計算がはみ出す（Panic 0x11 約 3.7 万回）。小さく分けた清算も試す（Base はガス代が安く、小口でも報酬が残る）。
        sizes = ((0, bs), (coll, 0), (0, bs // 2), (0, bs // 4), (0, bs // 10), (0, bs // 20), (coll * 9 // 10, 0), (coll // 2, 0), (coll // 10, 0))
        cut = False
        lock = threading.Lock()

        def trial(route, seized, shares):
            nonlocal best
            if seized == 0 and shares == 0:
                return False
            data = liq_data(mp, w["user"], seized, shares, route, 0)
            try:
                ret = call(target, data, frm=OWNER, override=override)
            except RuntimeError as e:
                # 12-15 22:40 Opus（P50）：Panic（0x4e487b71）は理由の番号（0x11 桁あふれ／0x12 ゼロ割り）まで残す
                kind = ("seize" if seized else "shares") + ":" + revert_kind(e)
                with lock:
                    self.s["sim_revert"] += 1
                    rk = self.s.setdefault("revert_by_kind", {})
                    rk[kind] = rk.get(kind, 0) + 1
                return False
            profit = decode(["uint256"], ret)[0]
            usd = profit / 10 ** w["ldec"] * w["lpx"]
            with lock:
                if best is None or usd > best["profit_usd"]:
                    best = {"mp": mp, "seized": seized, "shares": shares, "route": route, "profit": profit,
                            "profit_usd": round(usd, 6)}
            return True

        # 1 段目：小さめの量（借金の 1/10、だめなら担保の 1/10）で全ルートを当て、通ったルートを残す
        ok_routes = []
        # 12-22（速さ）：6 本ずつ並べて試す（前は 1 本ずつで、1 人に最大 24 回の往復。新しいブロックを見るのが約 8 秒に 1 回だった）
        for i in range(0, len(routes), SIM_WORKERS):
            if deadline is not None and time.time() > deadline and best is None:
                cut = True
                break
            part = routes[i:i + SIM_WORKERS]
            hits = list(SIM_POOL.map(lambda r: trial(r, 0, bs // 10) or trial(r, coll // 10, 0), part))
            ok_routes += [r for r, hit in zip(part, hits) if hit]
        # 2 段目：通ったルート（最大 2 本）で量を変えて、いちばん利益の大きい量を探す
        for route in ok_routes[:2]:
            if deadline is not None and time.time() > deadline + 4:
                cut = True
                break
            list(SIM_POOL.map(lambda x, r=route: trial(r, *x), sizes))
        if cut:
            self.s["sim_cut"] = self.s.get("sim_cut", 0) + 1
            self._cut = best is None
        if best is not None:
            self.best_route[w["market"]] = best["route"]
            kinds = self.s.setdefault("sim_ok_by_kind", {})
            k = "+".join(str(h[1]) for h in best["route"]) or "same"
            kinds[k] = kinds.get(k, 0) + 1
        return best

    def gas_quote(self):
        # 12-20（要因 1）：同じブロックの中では使い回す
        if self._gq and self._gq[0] == self.last_head:
            return self._gq[1]
        blk = rpc("eth_getBlockByNumber", ["latest", False])
        base = int(blk["baseFeePerGas"], 16)
        try:
            tip = int(rpc("eth_maxPriorityFeePerGas", []), 16)
        except RuntimeError:
            tip = 0
        self._gq = (self.last_head, (base, base * 2 + tip, tip))
        return base, base * 2 + tip, tip

    def handle(self, w, bs, coll, head, deadline=None):
        self.s["candidates"] += 1
        best = self.simulate(w, bs, coll, deadline)
        ev = {"block": head, "user": w["user"], "market": w["market"], "t": time.time(), "mode": MODE}
        if best is None:
            if self._cut:      # 時間切れ：失敗の数は増やさない（待ちを倍にしない）
                return None
            log_event({"event": "sim_revert", **ev})
            return False
        self.s["sim_ok"] += 1
        base, max_fee, tip = self.gas_quote()
        eth = self.eth_usd or 3000.0
        if MODE != "send" or self.outdated:
            cost = GAS_DRYRUN * max_fee / 1e18 * eth + L1_FEE_USD
            net = best["profit_usd"] - cost
            if net > 0:
                self.s["sim_positive"] += 1
                self.s["sim_best_net_usd"] = max(self.s["sim_best_net_usd"] or net, net)
            log_event({"event": "dryrun" if not self.outdated else "outdated_sim", **ev, "profit_usd": best["profit_usd"],
                       "gas_cost_usd": round(cost, 6), "net_usd": round(net, 6), "route": best["route"],
                       "by": "seize" if best["seized"] else "shares"})
            return True
        if not self.eth_usd:          # 12-25：ETH の値段を読めていないのに 3000 ドルと仮定して送っていた。ガス代を数えられないので送らない
            self.s["skipped"] += 1
            self.s["skip_no_price"] = self.s.get("skip_no_price", 0) + 1
            log_event({"event": "skip_no_price", **ev})
            return True
        self.send(best, ev, base, max_fee, tip, eth, w)
        return True

    def send(self, best, ev, base, max_fee, tip, eth, w):
        if str(best["mp"][0]).lower() not in CASH_TOKENS.get(CHAIN, set()):
            self.s["skipped"] += 1
            self.s["skip_not_cash"] = self.s.get("skip_not_cash", 0) + 1
            log_event({"event": "skip_not_cash", **ev})   # 利益（借入の資産）が換金できないトークンで残る恐れ
            return
        data0 = liq_data(best["mp"], w["user"], best["seized"], best["shares"], best["route"], 0)
        bal_job = SIM_POOL.submit(rpc, "eth_getBalance", [OWNER, "latest"])      # ガスの見積もりと同時に読む（送るのを遅らせない）
        est = int(rpc("eth_estimateGas", [{"from": OWNER, "to": CONTRACT, "data": "0x" + data0.hex()}]), 16)
        if est > GAS_LIMIT_MAX:      # 12-27：前は上限で切って送る形だった。足りないガスで送れば必ず取り消しになり、ガス代だけを失う
            self.s["skipped"] += 1
            self.s["skip_gas_over"] = self.s.get("skip_gas_over", 0) + 1
            log_event({"event": "skip_gas_over", **ev, "est": est})
            return
        gas = min(int(est * 1.3), GAS_LIMIT_MAX)
        tip_std = tip
        try:
            bal = int(bal_job.result(), 16)
        except Exception:  # noqa: BLE001
            bal = None           # 読めなければチップを上げない（標準で送る）
        max_fee, tip = bid(CHAIN, best["profit_usd"], base, tip, gas, eth, L1_FEE_USD, self.limits, self.ledger.loss_today(), bal)
        cost = gas * max_fee / 1e18 * eth + L1_FEE_USD           # 上限（実際は base fee 分だけ、もっと安い）
        net = best["profit_usd"] - cost
        ev = {**ev, "profit_usd": best["profit_usd"], "gas": gas, "gas_cost_cap_usd": round(cost, 6), "net_usd": round(net, 6),
              "base_gwei": base / 1e9, "tip_gwei": tip / 1e9, "tip_std_gwei": tip_std / 1e9, "max_fee_gwei": max_fee / 1e9}
        if net < SAFETY_USD:
            self.s["skipped"] += 1
            log_event({"event": "skip_unprofitable", **ev})
            return
        self.s["sim_positive"] += 1
        why = preflight(cost, self.limits, self.ledger, CHAIN, max_fee, base)
        if why:
            self.s["skipped"] += 1
            log_event({"event": "skip_" + why, **ev})
            return
        need = int((cost + SAFETY_USD) / max(w["lpx"], 1e-12) * 10 ** w["ldec"]) + 1
        min_profit = min(best["profit"], max(best["profit"] * 8 // 10, need))      # 端数の切り上げで、試算の利益を 1 単位超えることがある（必ず取り消しになる）
        data = liq_data(best["mp"], w["user"], best["seized"], best["shares"], best["route"], min_profit)
        key = w["user"] + ":" + w["market"]
        if key in self.inflight or len(self.inflight) >= MAX_INFLIGHT:      # 同じ人の結果を待っている・待ちが多い：重ねて送らない
            self.s["skipped"] += 1
            self.s["skip_inflight"] = self.s.get("skip_inflight", 0) + 1
            return
        nonce = max(int(rpc("eth_getTransactionCount", [OWNER, "pending"]), 16), nonce_shared() + 1, self.last_nonce + 1)
        tx = {"chainId": CHAIN_ID, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee, "gas": gas,
              "to": CONTRACT, "value": 0, "data": "0x" + data.hex()}
        raw = sign_tx(tx, self.signer)
        if not self.ledger.hold(cost, self.limits.get("n_daily_loss_usd", 0)):     # 結果を待つ間の最悪の額を先に押さえる（並んだ送信が一緒に上限を超えない）
            self.s["skipped"] += 1
            log_event({"event": "skip_daily_loss_limit", **ev})
            return
        try:
            h = rpc("eth_sendRawTransaction", [raw])
        except Exception as e:  # noqa: BLE001
            if isinstance(e, RuntimeError) and not any(x in str(e).lower() for x in SENT_ANYWAY):
                self.ledger.release(cost)        # 断られた：出ていない
                raise
            # 返事が来ない・「もう受け取っている」：届いたかもしれないので、損の枠を押さえたまま、ハッシュで結果を見る
            self.s["send_unknown"] = self.s.get("send_unknown", 0) + 1
            self.s["last_error"], self.s["last_error_at"] = "send: " + str(e)[:180], int(time.time())
            h = "0x" + kec(bytes.fromhex(raw.removeprefix("0x"))).hex()
        self.last_nonce = nonce
        nonce_share(nonce)
        self.s["sent"] += 1
        self.inflight[key] = h
        t = threading.Thread(target=self._finish, args=(key, h, best["profit_usd"], cost, max_fee, eth, (str(best["mp"][0]), w["ldec"], w["lpx"])), daemon=True)
        try:
            log_event({"event": "sent", **ev, "tx": h, "min_profit": min_profit})
        finally:
            t.start()
        return t

    def _finish(self, key, h, profit_usd, cost, max_fee, eth, pay=None):
        """裏で受領書を待ち、損益を帳簿に書き、押さえた枠を返す（前は見張りを最長 60 秒止めて待っていた）。何が起きても枠と借り手は戻す。"""
        booked = False
        try:
            rec = None
            for gap in [0.2] * 15 + [1] * 57:
                time.sleep(gap)
                try:
                    rec = rpc("eth_getTransactionReceipt", [h])
                except Exception:  # noqa: BLE001
                    rec = None
                if rec:
                    break
            if not rec:
                booked = True
                self.ledger.add(loss_usd=cost)      # 届いたか分からない：最悪の額を損に数える
                log_event({"event": "no_receipt", "tx": h, "loss_assumed_usd": cost})
                return
            fee_usd = fee_usd_of(rec, max_fee, eth)
            if rec["status"] == "0x1":
                got = received(rec, pay[0], OWNER) if pay else None
                usd = None if got is None else got / 10 ** pay[1] * pay[2]
                booked = True
                self.s["landed"] += 1
                if usd is None:      # 受け取った額が読めない：見込みを利益に足さない（件数と見込みを別に残す）
                    self.s["unpriced"] = self.s.get("unpriced", 0) + 1
                    self.s["profit_est_usd"] = round(self.s.get("profit_est_usd", 0.0) + profit_usd - fee_usd, 6)
                net = -fee_usd if usd is None else usd - fee_usd
                self.ledger.add(loss_usd=max(-net, 0.0), profit_usd=max(net, 0.0))      # 12-27：受領書の実際の受け取り（前は送る前の試算の額）
                log_event({"event": "landed", "tx": h, "fee_usd": fee_usd, "profit_usd_est": profit_usd, "received_usd": usd})
            else:
                booked = True
                self.s["reverted"] += 1
                self.ledger.add(loss_usd=fee_usd)
                log_event({"event": "reverted", "tx": h, "fee_usd": fee_usd})
        except Exception as e:  # noqa: BLE001
            self.s["errors"] += 1
            self.s["last_error"], self.s["last_error_at"] = "finish: " + str(e)[:180], int(time.time())
            if not booked:
                self.ledger.add(loss_usd=cost)
        finally:
            self.ledger.release(cost)
            self.inflight.pop(key, None)

    def check_logs(self, head):
        """誰かの清算と比べる：見張っていた借り手か（取りこぼしの測定、昇格基準の較正に使う）。"""
        if self.log_from is None:
            self.log_from = head
            return
        # 12-16 01:20 Opus（P54）：試し打ち（paper レーン）は他人の清算を 8,824 ブロックで 2 件しか見ていない（本番 live レーンは
        # 4,700 ブロックで 10 件）。head を返したノードより遅れたノードが「まだ無いブロック」を空で返し、その範囲を飛ばしていた疑い。
        # 最新から LOG_LAG ブロック手前までだけ読む（数秒遅れるだけで、取りこぼしは無くなる）。logs_calls・logs_nonempty で数える。
        # 12-20 04:40（P110）：止まった後に幅が 400 ブロックを超えると、中継が「40 回に分けても読めない」と断り、
        # log_from が進まないので幅が広がり続け、他人の清算を二度と読めなくなっていた（last_error「log range 573 needs more than 40 chunks」）
        to = min(head - LOG_LAG, self.log_from + LOG_SPAN_MAX - 1)
        if to < self.log_from:
            return
        logs = rpc("eth_getLogs", [{"address": MORPHO, "topics": [T_LIQ], "fromBlock": hex(self.log_from), "toBlock": hex(to)}], 15)
        self.log_from = to + 1
        self.s["logs_calls"] = self.s.get("logs_calls", 0) + 1
        self.s["logs_nonempty"] = self.s.get("logs_nonempty", 0) + (1 if logs else 0)
        for lg in logs:
            self.s["liqs_seen"] += 1
            key = "0x" + lg["topics"][3][-40:].lower() + ":" + lg["topics"][1].lower()
            hit = key in self.watch
            # 12-23：ログは清算の 12〜40 秒後に読むので、その間に一覧が入れ替わると、清算されて消えた人まで「見張り外」と数えていた。
            # 清算の時刻より前から一覧に居たかで数え直す
            at = time.time() - (head - int(lg["blockNumber"], 16)) * self.block_sec
            was = self.seen.get(key)
            before = bool(was) and was[0] <= at and was[1] >= at - 2 * WATCH_SEC
            kb = "liqs_listed_before" if before else "liqs_not_listed_before"
            self.s[kb] = self.s.get(kb, 0) + 1
            mid = lg["topics"][1].lower()
            hot = self.s.setdefault("hot_markets", [])
            if mid in hot:
                hot.remove(mid)
            hot.append(mid)
            del hot[:-HOT_MAX]
            self.s["liqs_watched" if hit else "liqs_unwatched"] += 1
            log_event({"event": "liq_by_other", "block": int(lg["blockNumber"], 16), "key": key, "watched": hit, "listed_before": before,
                       "we_tried": key in self.tried, "liquidator": "0x" + lg["topics"][2][-40:], "tx": lg["transactionHash"]})
            self.copy_route(lg, mid)

    def copy_route(self, lg, mid):
        """12-16 04:20 Opus（P50 の 4 回目・手を変える）：自分の試算は sim_ok 0（SwapShort が最多）。他人が実際に取った清算の
        receipt から、換金に使ったプール（Transfer・Approval・Morpho 以外のログを出した契約）と量を写す。
        自分のルート候補にそのプールが入っているか（copied_pools_ours／copied_pools_missing）で、ルート探しの欠けを数える。"""
        try:
            rc = rpc("eth_getTransactionReceipt", [lg["transactionHash"]])
        except Exception as e:  # noqa: BLE001
            self.s["copy_errors"] = self.s.get("copy_errors", 0) + 1
            self.s["copy_error"] = str(e)[:120]
            return
        if not isinstance(rc, dict):
            return
        skip = {MORPHO.lower()}
        pools = []
        for x in rc.get("logs", []):
            a, t = x.get("address", "").lower(), (x.get("topics") or ["0x"])[0]
            if a in skip or t[:10] not in SWAP_TOPICS or a in [p for p, _ in pools]:
                continue
            pools.append((a, t[:10]))
            sk = self.s.setdefault("copied_swap_kinds", {})
            sk[SWAP_TOPICS[t[:10]]] = sk.get(SWAP_TOPICS[t[:10]], 0) + 1
        if not pools:
            self.s["copied_no_swap"] = self.s.get("copied_no_swap", 0) + 1   # 手持ちの資金で清算して担保を持つ（まねられない）
        ours = {h[0].lower() for r in self.routes.get(mid, []) for h in r}
        hit = [p for p, _ in pools if p in ours]
        self.s["copied"] = self.s.get("copied", 0) + 1
        self.s["copied_pools_ours"] = self.s.get("copied_pools_ours", 0) + len(hit)
        self.s["copied_pools_missing"] = self.s.get("copied_pools_missing", 0) + len(pools) - len(hit)
        d = lg.get("data", "0x")[2:]
        amt = [int(d[i:i + 64], 16) for i in range(0, min(len(d), 192), 64)] if len(d) >= 192 else []
        cp = self.s.setdefault("copied_routes", {})
        cp[mid] = {"tx": lg["transactionHash"], "to": rc.get("to"), "pools": pools[:6], "in_ours": hit,
                   "repaid": amt[0] if amt else None, "seized": amt[2] if amt else None, "gas_used": int(rc.get("gasUsed", "0x0"), 16)}
        while len(cp) > HOT_MAX:
            cp.pop(next(iter(cp)))
        log_event({"event": "copy_route", "market": mid, **cp[mid]})
        # 12-23（監査 b）：負けた理由（位置・ガスの単価・払った額）が残っておらず、毎回オンチェーンを読み直していた。記録だけで、送る判断には使わない
        win = {k: int(rc.get(f) or "0x0", 16) for k, f in (("idx", "transactionIndex"), ("gas_used", "gasUsed"), ("gas_price", "effectiveGasPrice"), ("l1_fee", "l1Fee"))}
        log_event({"event": "winner", "market": mid, "tx": lg["transactionHash"], "block": int(lg.get("blockNumber") or "0x0", 16), "idx": win["idx"], "gas_used": win["gas_used"],
                   "gas_gwei": win["gas_price"] / 1e9, "cost_eth": (win["gas_used"] * win["gas_price"] + win["l1_fee"]) / 1e18, "to": rc.get("to")})

    def save(self):
        self.s["updated"] = int(time.time())
        self.s["mode"] = MODE
        self.s["loss_today_usd"] = self.ledger.own_today()
        (HERE / f"stats_{MODE}.json").write_text(json.dumps(self.s, indent=1))

    def check_contract(self):
        """send のとき、デプロイ済みの契約が今の版（v2）か確かめる。古ければ送らず、v2 を仮に置いた試算だけ記録する。"""
        if MODE != "send":
            return
        try:
            code = rpc("eth_getCode", [CONTRACT, "latest"]).lower()
            if len(code) <= 2:      # 遅れている提供元は空を返すことがある：読めるまで確かめ直す（前は「古い契約」と決めて、起動し直すまで送らなかった）
                raise RuntimeError("empty code")
            self.outdated = code != "0x" + RUNTIME.lower().removeprefix("0x")
            self.s["contract_outdated"], self.checked = self.outdated, True
            self.s.pop("contract_check_error", None)
        except Exception as e:  # noqa: BLE001
            self.s["contract_check_error"] = str(e)[:120] or type(e).__name__

    def run(self):
        self.check_contract()
        last_save = 0
        pool, watch_job = ThreadPoolExecutor(1), None
        while True:
            now = time.time()
            try:
                if not self.checked:      # 12-27：前は、起動のときに契約を読めなくても見張りを始め、読み直すのは 30 秒後だった
                    self.check_contract()
                    if not self.checked:
                        raise RuntimeError("contract not checked: " + self.s["contract_check_error"])
                if watch_job is None and now - self.last_watch > WATCH_SEC:
                    watch_job = pool.submit(self.fetch_watch, list(self.s.get("hot_markets") or []))
                    self.last_watch = now
                if watch_job is not None and (watch_job.done() or not self.watch):
                    job, watch_job = watch_job, None
                    try:
                        self.apply_watch(job.result())     # 最初の 1 回だけ待つ。あとは裏で終わってから入れ替える
                    except Exception:
                        self.last_watch = now - WATCH_SEC + 5   # 取れなければ 5 秒後にやり直す（前の一覧のまま見張りは続ける）
                        raise
                    self.last_snap = 0
                if now - self.last_snap > SNAP_SEC and self.watch:
                    t0 = time.time()
                    self.snapshot()
                    self.s["snapshot_ms"] = round((time.time() - t0) * 1000)
                    self.last_snap = now
                head = int(rpc("eth_blockNumber", []), 16)
                if self.last_head is None or head > self.last_head:
                    self.last_head = head
                    self.s["blocks"] += 1
                    if self.snap:
                        self.last_px = self.read_prices()
                        self.on_block(head, self.last_px)
                elif BLOCK_TAG[0] == "pending" and self.snap:
                    # ブロックの途中：オラクルの値段が変わったときだけ試す（変わらなければ呼び出し 1 回で終わる）
                    px = self.read_prices()
                    self.s["pending_checks"] = self.s.get("pending_checks", 0) + 1
                    if px and px != self.last_px:
                        self.s["pending_price_moves"] = self.s.get("pending_price_moves", 0) + 1
                        self.last_px = px
                        self.on_block(head, px)
                if now - self.last_logs > 30:
                    self.check_logs(head)
                    self.last_logs = now
            except Exception as e:  # noqa: BLE001
                self.s["errors"] += 1
                self.s["last_error"] = str(e)[:200]
                self.s["last_error_at"] = int(time.time())
                s_err = str(e).lower()
                if BLOCK_TAG[0] == "pending" and "revert" not in s_err and "pending" in s_err and \
                        any(x in s_err for x in ("unsupported", "not supported", "invalid", "unknown block")):
                    BLOCK_TAG[0] = "latest"
                    self.s["pending_off"] = str(e)[:160]
                time.sleep(1)
            if now - last_save > 30:
                self.s["tag"] = BLOCK_TAG[0]
                self.save()
                last_save = now
            time.sleep(1.0 if live_twin() else PENDING_POLL_SEC if BLOCK_TAG[0] == "pending" else HEAD_POLL_SEC)


def main():
    limits = load_limits()
    ledger = Ledger(HERE / "ledger.json")
    ledger.others = [HERE.parents[1] / "ai_ledger.json", HERE.parent / "liq_flash_l2" / "ledger.json", HERE.parent / "arb_cycle_polygon" / "ledger.json", HERE.parent / "morpho_hold_base" / "ledger.json"]
    signer = None
    if MODE == "send":
        lost = ledger.recover()       # 前の回が結果を待つ間に止まっていたら、押さえていた額を損に数える
        if lost:
            log_event({"event": "held_lost", "usd": lost})
        if not CONTRACT:
            raise SystemExit("CONTRACT_BASE が無い（オーナーがデプロイして環境ファイルに書く）")
        signer = KmsSigner(os.environ["KMS_KEY_ID"], OWNER)
    Bot(limits, ledger, signer).run()


if __name__ == "__main__":
    main()
