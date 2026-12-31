"""liq_flash_l2：Aave v3 の小口の清算を、フラッシュローンで 1 つのトランザクションにまとめて行う本番用 bot。

まねた相手：notes/earners/ethereum-0xaa8931c0.md（Aave Pool の liquidationCall を呼ぶ、本物と確認済みの清算者）。
見つけ方は bots/fast_aave_small（paper）と同じ考え方で書き直した（import はしない。bot は自己完結）。

モード（環境変数 MODE）：
  dryrun（既定）：送信しない。契約をまだデプロイしていなくても、eth_call の state override で
                   FlashLiquidator を仮のアドレスに置き、同じトランザクションをそのまま試算する（本番の条件 1A の証拠）。
                   中継の paper レーンを使う。鍵・署名は使わない。
  send          ：オーナーが live/gate.py を通して起動したときだけ。KMS で署名して送る。中継の live レーンを使う。

1 回の最大損失の保証（manifest の guarantor: flashloan_revert）：
  - 契約は利益が minProfit に届かなければリバート → 失うのはガス代だけ。
  - 送る前に「ガス上限 × maxFeePerGas × 現地通貨の価格（＋Base の L1 手数料の目安）」が x_per_tx_usd 以下か確かめる。
  - maxFeePerGas は live/limits.yaml の max_gas_gwei を超えない。
  - リバートで失ったガス代を日ごとに足し、n_daily_loss_usd に届いたらその日は送らない。
  - 送るたびに停止スイッチ /etc/quantdesk/KILL を確かめる。
"""
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent.parent  # live/
NAME = "liq_flash_l2"
MODE = os.environ.get("MODE", "dryrun")
LANE = "live" if MODE == "send" else "paper"
RELAY = f"http://127.0.0.1:8545/{LANE}/"
HDR = {"X-QD-Caller": NAME, "X-QD-Fresh": "1"}
KILL = Path("/etc/quantdesk/KILL")
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
OWNER = os.environ.get("KMS_ADDRESS", "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3")  # live/README.md（公開情報）
DRY_ADDR = "0x00000000000000000000000000000000000f1a54"  # 試し打ちで契約を置く仮のアドレス
ART = json.loads((HERE / "FlashLiquidator.json").read_text())
RUNTIME = ART["deployedBytecode"]
ART_SPLIT = json.loads((HERE / "FlashLiquidatorSplit.json").read_text())      # 担保を 4 本までの道に分けて売る版（12-23 オーナー許可、Polygon だけ）


ART_DODO = json.loads((HERE / "FlashLiquidatorDodo.json").read_text())      # 分けて売る版に、DODO V2 の売り場を足したもの（12-23 13:17 オーナー指示、Polygon だけ）

# 12-30：DODO の版に「勝った利益の一部で owner の POL を足す」を加えたもの（残高が 50 POL 未満のときだけ 25 POL）。置かない：次の版が全部含む（審査とテストの元として残す）
ART_GAS = json.loads((HERE / "FlashLiquidatorGas.json").read_text(encoding="utf-8"))

# 12-30：それに「手順」の形（Uniswap v3 の形・v2・DODO・Balancer・Uniswap v4 を 24 手まで）を足したもの。勝者と同じ売り場でも売れる（Polygon だけ。だれのどれだけをどこで売るかは book.py）
ART_WIDE = json.loads((HERE / "FlashLiquidatorWide.json").read_text(encoding="utf-8"))


def art_of(c):
    """その市場に置く契約。CHAINS の split が True なら分けて売る版。"""
    return ART_WIDE if c.get("wide") else ART_GAS if c.get("dodo") else ART_SPLIT if c.get("split") else ART


def same_code(code, art):
    return code.lower().removeprefix("0x") == art["deployedBytecode"].lower().removeprefix("0x")

def pending_unsupported(e):
    """「pending」を受け付けない提供元のエラーか（取引の失敗＝revert は含めない）。"""
    s = str(e).lower()
    return "revert" not in s and "pending" in s and any(w in s for w in ("unsupported", "not supported", "invalid", "unknown block"))


def is_zombie(coll, lt_bps):
    """清算しても取れる物が無い借り手か（担保 0、または清算の閾値が 1% 未満）。"""
    return coll == 0 or lt_bps < ZOMBIE_LT_BPS


def watch_order(pairs):
    """(借り手, HF) を見張る順に並べる：HF が 1 に近い順（前は低い順で、HF 0.007 の取れない相手が上に居座っていた）。"""
    return sorted(pairs, key=lambda x: abs(x[1] - 1.0))


# 12-20（要因 1：24 時間の利益の 79% は値段が動いた同じブロックで取られている。うちはブロックが閉じてから 0.5 秒おきに見て、
# 試算・見積もりに約 10 回の呼び出しを順に使うので、早くても 1〜2 ブロック後）：
# Base は Flashblocks（200ms ごとに確定した取引を流す）の「pending」の状態で借り手の HF と試算を読み、200ms おきに見る。
# 値段の更新の取引が入った 200ms 後に気づけるので、同じブロックの残りの時間に送れる。割り込み（先回り・挟み込み）ではない：
# 確定して並んだ後の状態を読むだけ。QD_PENDING_CHAINS で対象を変えられる（空にすると前の動き）
PENDING_CHAINS = {c for c in os.environ.get("QD_PENDING_CHAINS", "base").split(",") if c}
PENDING_POLL_SEC = 0.2
TWIN_POLL_SEC = 15.0      # 本番と同じ市場の試し打ち：見直しの時刻が来たかを見るだけ
# 12-22（オーナー指示「速さもできる限り改善して」）：見る間隔。ブロックが 1 秒以下のチェーンは 0.2 秒、それより遅いチェーンは 0.25 秒。
# 見張る借り手がいない市場は 1 秒（前は 0.2〜0.5 秒おきに番号だけ読み、中継の枠を使っていた）
FAST_BLOCK_SEC, SLOW_POLL_SEC, IDLE_POLL_SEC = 1.0, 0.25, 1.0
HEAD_SHARE_SEC = 0.15     # 同じチェーンの市場どうしでブロック番号を使い回す時間
# 12-23 meta（P172）：新しいブロックを見た直後、次がまだ来ない間は番号を聞かない（秒）。Polygon は 12 の時間帯の平均がどれも 1.44〜1.53 秒おき。
# dRPC の月の枠が切れて中継の空きが減り、待ちの割合が 0.22 → 0.83 になった。間隔が安定しているチェーンだけに書く
# 12-30：次が来るころだけ細かく聞く。新しいブロックは 1.41〜1.60 秒おき（5〜95%、最短 1.23。50 ブロックの実測）に見える。
# 前は 0.9 秒休んだ後 0.25 秒おきで、気づくのが平均 0.15 秒遅れていた（1 ブロックに聞く回数はほぼ同じ）
HEAD_QUIET_SEC = {"polygon": 1.25}
HEAD_SOON = {"polygon": (1.5, 0.04)}      # チェーン → (ブロックの間隔, 来るころに聞く間隔)。休んだ後 HEAD_SOON_SEC の間だけ
HEAD_SOON_SEC = 1.25
HEAD_KEEP_SEC = 6.0       # 新しいブロックがこの間見えなければ、前より小さい番号の答えも信じる（前の番号の方が間違いだったとき、追いつくまで何十ブロックも気づかないのを防ぐ）
TAG = threading.local()   # チェーンごとのスレッドで「latest」か「pending」か
FULL_SCAN_SEC = 600
SCAN_RETRY_WAITS = (5, 20)   # 全体の見直しで落ちた分を読み直すまでの秒
SCAN_GIVE_UP = 8             # 続けてこの回数落ちたら、その回はやめて間をあける
SCAN_MISS_MAX = 0.2          # 読めない割合がこれを超えたら、その見直しは使わない（前の一覧のまま）
SCAN_KEEP_SEC = 7200         # 試し打ちだけ：使わなかった見直しで読めた分を、次の見直しに持ち越す時間（12-25 meta、P236）
WATCH_HF = 1.05
# 12-23（notes/fb/2026-12-23-0347-flashl2-warm-list.md）：12-05 に割れた借金 1,000 ドル以上の 19 人のうち 5 人は、10 分前の HF が 1.05〜1.09 で、
# 10 分おきの見直しでは割れるまでに見張りに入らなかった。1.15 までの人を別の一覧（warm）で短い間隔で読み直し、近づいたら見張りに入れる
WARM_HF, WARM_MIN_USD, WARM_MAX = 1.15, 500.0, 1500
WARM_SEC, WARM_FAST_SEC = 60, 10      # ふだん／値段が動いているとき（前の読みから HF の真ん中の値が WARM_MOVE より大きく動いた）
WARM_MOVE = 0.004
DUE_DAYS = 7          # 利息だけで割れる人を探すとき、時刻をどれだけ進めて HF を読むか（12-23、due_by_interest。数えるだけで送らない）
# 12-20 04:05（オーナー指示「利益が出ない要因を全て修正して」、研究役の提案 2026-12-20-flashl2-debt-cap-zombies）：
# DEBT_MAX 5,000 → 50,000,000 ドル。24 時間の利益の 98%（1,052 ドル）を出した 2 件は借入 35,247・16,596 ドルで、見張りにすら入っていなかった。
# 損の上限は変わらない（フラッシュローンは足りなければ取引ごと取り消し＝損はガス代だけ。送る前の試算と閉じ込めの確認もそのまま）。
DEBT_MIN, DEBT_MAX = 20.0, 50_000_000.0
# 取れない借り手（ゾンビ）：担保が 0、または清算の閾値が 1% 未満（Aave が担保から外した資産。HF は永遠に 1 未満で、試算の 9 割を食っていた）
ZOMBIE_LT_BPS = 100
WATCH_MAX = 200
SMALL_USD, SMALL_HF = 200.0, 1.01      # 見張りが WATCH_MAX を超えるとき、先に外す人：借金がこれ未満で、HF がこれより上（12-23）
CHUNK = 150
# 12-23（notes/fb/2026-12-23-0305-flashl2-backfill.md）：30 日 → 400 日。サブグラフの鍵が無いので、30 日より前に借りたままの人は一覧に居なかった
BACKFILL_SEC = 400 * 86400
# 12-14 22:30 Opus（P24）：直近 30 日の Borrow ログだけでは借り手が 132〜320 人（Aave Base の借り手は約 6 万）。
# bots/liq_paper_aave の graph_backfill と同じやり方（Aave 公式サブグラフ、借入のある利用者）を写す（自己完結）。
# GRAPH_API_KEY は起動スクリプトが Secrets Manager から環境変数に入れる（無ければ今までどおりログだけ）。
GRAPH_API_KEY = os.environ.get("GRAPH_API_KEY", "")
GRAPH_PAGES_PER_CYCLE = 10  # 1 ページ 1,000 人・1 クエリ（無料枠は月 10 万クエリ）。取り切ったら終わり
# 既知のリバートの名前（keccak で照合済み、12-15 07:20 Opus）。Aave v3.3+ の Errors と自作契約・Uniswap
REVERT_NAMES = {"0x2075cc10": "InvalidBurnAmount", "0xb629b0e4": "MustNotLeaveDust", "0x930bb771": "HealthFactorNotBelowThreshold",
                "0x979b5ce8": "CollateralCannotBeLiquidated", "0x3653732b": "SpecifiedCurrencyNotBorrowedByUser",
                "0x08c379a0": "Error(string)", "0x4e487b71": "Panic", "0x6d305815": "ReserveFrozen", "0xd37f5f1c": "ReservePaused",
                "0x9e3e6060": "LiquidationGraceSentinelCheckFailed", "0x91037009": "PriceOracleSentinelCheckFailed"}
FEES = (500, 3000, 100, 10000)  # Uniswap v3 の手数料の段階。試算で一番よいものを使う
GAS_LIMIT_MAX = 3_000_000
BAL_AGE_SEC = 1.5        # 見張りと一緒に読んだ残高を使ってよい時間（1 ブロック）
# 割れそうな人（HF が READY_HF 未満）は、持ち高の量・値段・番号を先に読み、試算も済ませておく。過去 3 回の急落（12-03・12-05）で新しく割れた 49 人は、
# 全員が割れる 6 ブロック（9 秒）以上前から HF 1.01 未満だった
READY_HF, READY_MAX, CONF_SEC = 1.01, 36, 300      # HF・人数・資産の並びを読み直す秒
HELD_SEC, HELD_MAX_SEC = 5.0, 30.0      # 量を読み直す間隔・使ってよい時間（見張りで読む借金の合計と合わなければ、すぐ読み直す）
# 12-30：残高の配り方（Chain.shares）。まず見込みの大きい人から「次のブロックに入れる値段」の分を渡し、残りで、大きい人から RAISE 倍まで上げる。
# 12-03〜05 に清算があった 660 ブロックでは、目安の 1 倍で 97.0%、1.5 倍で 99.4% が次のブロックに入る（番号は値段の高い順なので、先頭が入れないと後ろも全部止まる）。
# それより上は、相手より前に並べる割合が少し増えるだけ（手取りで 41 → 43〜46%）なので、余っている残高だけで上げる。測った数字は notes/2026-12-30-0800-polygon-crash-day.md
SHARED, RAISE, RAISE_PART = {"polygon"}, 1.5, 0.1      # RAISE_PART：値段を上げる分の費用は、その人の利益の 1 割まで
# 12-30：残高を切らさない。時間どおりの再現で、値動きの激しい 30 ブロックに見込み 0.1〜12 ドルの清算を 20 本出して 16 本が取り消され（60 POL）、
# そのすぐ後の 182・155・95 ドルの清算を、残高が無くて 1 本も出せなかった。使ったガスの 64% は、そのブロックに入れた一番安い値段より上げた分だった。
# 見込み BIG_USD 未満の人は、次の大きい人のために KEEP_GAS（入れる値段で払えるガスの量）を残せるときだけ出す。後ろの数は、勝っても契約が POL を足さない小口の分
# （足すのは、利益の半分で 25 POL を買えるときだけ＝ 50 POL の値段以上の利益。FILL_POL はその余裕つき）。1.5 倍より上げるのは、SPARE_WEI を超えて余っている分だけ
# しかも、はじめから RAISE 倍（ほぼ必ず次のブロックに入る値段）を払えるときだけ：見込み 0.1 ドルの 1 本が 499 gwei で 8 ブロック入れず、後ろの 5 本（見込み 287 ドル）を止めた
BIG_USD, FILL_POL, KEEP_GAS, SPARE_WEI = 30.0, 55, (10_000_000, 30_000_000), 50 * 10 ** 18
# 12-30：次のブロックに入る割合（チップが、直前のブロックの「下から 10% の線」の何倍か → 割合）。清算が 3 件以上あったブロック 216（1〜2 月と 12 月の急落の日。再現の場面の外）で、1,000 万ガスを入れるとして数えた。
# 1 倍を境に急に変わるのは、同じ値段の取引が大量に続くため。清算の無いブロックを混ぜると 1.5 倍で 93%・2 倍で 96% と甘く出る（急落が始まると、次のブロックで線が跳ね上がる）
ENTER = ((0.25, 0.1), (0.5, 0.22), (0.75, 0.33), (0.95, 0.46), (1.0, 0.69), (1.1, 0.78), (1.25, 0.82), (1.5, 0.87), (2.0, 0.93), (2.5, 0.945), (3.0, 0.955), (4.0, 0.975), (6.0, 0.98))
MIN_TIP, ENTER_MIN, ENTER_OK = 25 * 10 ** 9, 0.3, 0.85      # これより入りにくい値段では番号を使わない・小口も、大口と同じ値段で続けて出してよい割合
KEEP_TENTHS = {"polygon": 2}      # 契約に渡す最低利益（試算の何割か。表に無いチェーンは 8）。費用＋余裕を下回ることは無い。12-30：8 割だと、相手の売りで値段が少し動いただけで自分から取り消していた
SAFETY_USD = 0.01  # 12-15 19:34 オーナー指示「小さくても利益が出るなら拾う」：0.02→0.01

# プール：bots/liq_paper_aave/markets.json で確かめ済み。ルーター：Uniswap の公式の配置一覧（SwapRouter02）。
CHAINS = {
    "polygon": {"chain_id": 137, "pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
                "router": "0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45", "split": True, "dodo": True, "wide": True,
                "wnative": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270", "block_sec": 1.5, "log_chunk": 2000, "l1_fee_usd": 0.0, "graph_id": "Co2URyXjnxaw8WqxKyVHdirq9Ahhm5vcTs4dMedAq211"},
    "arbitrum": {"chain_id": 42161, "pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
                 "router": "0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45",
                 "wnative": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", "block_sec": 0.25, "log_chunk": 10000, "l1_fee_usd": 0.0, "graph_id": "DLuE98kEb5pQNXAcKFQGQgfSQ57Xdou4jnVbAEqMfy3B"},
    "base": {"chain_id": 8453, "pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5",
             "router": "0x2626664c2603336E57B271c5C0b26F421741e481",
             "wnative": "0x4200000000000000000000000000000000000006", "block_sec": 2.0, "log_chunk": 2000, "l1_fee_usd": 0.02, "graph_id": "GQFbb95cE6d8mV989mL5figjaGaKCQB3xqYrr1bRyXqF"},
}


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b if isinstance(b, bytes) else b.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


T_BORROW = "0x" + kec("Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
# 12-18 16:00 Opus：Seamless（base@aave_auto_base_0x8f44fd）は新しい借入がほとんど無く、Borrow のログだけでは借り手 0 人のまま
# （dryrun 45,112 ブロックで 0 人。Base は 0.2 秒ごとのブロックで、10 分に 4 万ブロック＝約 2.2 時間分しかさかのぼれず、再起動で最初から）。
# サブグラフの無い市場（フォークなど）は、返済（Repay の user＝topics[2]）と清算（LiquidationCall の user＝topics[3]）の相手も借り手として集める。
T_REPAY = "0x" + kec("Repay(address,address,address,uint256,bool)").hex()
T_LIQCALL = "0x" + kec("LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_GAS_ADDED = "0x" + kec(b"GasAdded(uint256)").hex()
S_UAD = sel("getUserAccountData(address)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_TRYB = sel("tryBlockAndAggregate(bool,(address,bytes)[])")      # 同じもので、どのブロックの状態かも返る
S_RESERVES = sel("getReservesList()")
S_RDATA = sel("getReserveData(address)")
S_UCONF = sel("getUserConfiguration(address)")
S_BAL = sel("balanceOf(address)")
S_ETHBAL = sel("getEthBalance(address)")      # Multicall3 の関数
S_DEC = sel("decimals()")
S_PROVIDER = sel("ADDRESSES_PROVIDER()")
S_ORACLE = sel("getPriceOracle()")
S_PRICE = sel("getAssetPrice(address)")
S_REV = sel("POOL_REVISION()")
# 12-25：Aave v3.3（POOL_REVISION 6）より古い Pool は、HF 0.95〜1 では借金の半分までしか返せない。小口の「全額だけ」の決まりは v3.3 からなので当てはめない
HALF_ONLY_BELOW_REV = 6
S_LIQ = sel("liquidate(address,address,address,uint256,bytes,uint256)")   # 12-15 20:15 v2：手数料 1 つ → Uniswap の経路
E_NOT_ENOUGH = sel("NotEnoughProfit(uint256,uint256)")


# ---------- 上限（live/limits.yaml。読むだけ。書き換えない） ----------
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

    def add(self, loss_usd=0.0, profit_usd=0.0, landed=0, reverted=0):
        """終わった 1 本を今日の分に足す。12-31：成功（landed）・取り消し（reverted）の本数も残す。番号を空けただけの取引と、結果が読めない取引は、どちらにも数えない（昔の日の行には無い）。"""
        with self.lock:
            day = self.d.setdefault(self.today(), {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})
            day["loss_usd"] = round(day["loss_usd"] + loss_usd, 6)
            day["profit_usd"] = round(day["profit_usd"] + profit_usd, 6)
            day["sent"] += 1
            for k, n in (("landed", landed), ("reverted", reverted)):
                day[k] = day.get(k, 0) + n
            self._write(self.path, self.d)


NO_CAP_GWEI = 1e6   # limits.yaml に無いチェーンのガス価格の上限（実質なし。x_per_tx_usd と n_daily_loss_usd で守る）。12-22 オーナー指示「許可されたチェーンの一覧は取り下げ。選択肢を狭めたくない」


def preflight(cost_cap_usd, limits, ledger, chain, max_fee_wei, base_fee_wei):
    """送ってよいかの最終確認。理由（文字列）を返す。None なら送ってよい。"""
    if KILL.exists():
        return "kill_switch"
    if cost_cap_usd > limits.get("x_per_tx_usd", 0):
        return "gas_cost_over_per_tx_limit"
    if ledger.loss_today() + cost_cap_usd > limits.get("n_daily_loss_usd", 0):
        return "daily_loss_limit"
    # 12-18：「base@aave_auto_base_0x8f44fd」のような 2 つ目以降の市場も、ガスの上限は中継のチェーン名（@ の前）で引く
    cap_gwei = limits.get("max_gas_gwei", {}).get(chain.split("@")[0], NO_CAP_GWEI)
    if cap_gwei <= 0:
        return "chain_not_allowed"
    if max_fee_wei > cap_gwei * 1e9 or base_fee_wei > cap_gwei * 1e9:
        return "gas_price_over_cap"
    return None


def big_caps(limits, chain):
    """見込みの大きい清算（BIG_USD 以上）と、その前の番号を空ける取引だけに使う上限の表。limits.yaml の crash_max_gwei にこのチェーンの行（ふつうの上限より高い値）が
    あるときだけ、ガス価格の上限をその値に替えた写しを返す。行が無ければ同じ表＝今までどおり。1 回（x_per_tx_usd）・1 日（n_daily_loss_usd）の上限は変えないので、失いうる額の最大は同じ。"""
    name, cap = chain.split("@")[0], limits.get("max_gas_gwei") or {}
    up = (limits.get("crash_max_gwei") or {}).get(name)
    return {**limits, "max_gas_gwei": {**cap, name: up}} if up and 0 < cap.get(name, NO_CAP_GWEI) < up else limits


DAY_PART = ((30.0, 0.25), (100.0, 0.75))      # 1 日の損の上限のうち、見込み（ドル）がこの値に届かない人が使ってよい割合。届く人は満額


def day_caps(limits, profit_usd):
    """1 日の損の上限（n_daily_loss_usd）を、見込みの小さい人には少なく見せた写し。合計の上限は変えない。
    12-30：外れたときのガス代は大口も小口も同じくらい（0.1〜0.5 ドル）なので、急落の日は小口の外れが先に上限を使い切り、その後の大口を 1 日じゅう出せなくなっていた。
    12-05 の再現では、外れのガス代 1 ドルあたりの利益が、30 ドル未満 43 ドル・30〜100 ドル 246 ドル・100 ドル以上 6,000 ドル。"""
    part = next((p for usd, p in DAY_PART if profit_usd < usd), 1.0)
    return {**limits, "n_daily_loss_usd": limits.get("n_daily_loss_usd", 0) * part} if part < 1 else limits


# 12-22 22:10 オーナー許可「チップを利益に応じて上げるように変えて反映して」（notes/2026-12-22-2215-tip-by-profit.md）
TIP_SHARE = 0.4                  # 利益（base fee を引いた後）のうちチップに回す割合。Base の勝者 3 件は 27〜54% を払っていた
NO_TIP_RAISE = set()            # 12-23：arbitrum を外した。今はチップが実際に取られ、高い順に並ぶ（150 ブロックで次が安い 641 組・高い 127 組。notes/2026-12-23-0515-arbitrum-tip-order.md）


def bid(chain, profit_usd, base, tip, gas, native, l1_fee_usd, limits, loss_today, balance=None, share=None):
    """(maxFeePerGas, チップ)。利益に応じてチップを上げる。どの上限も超えない：
    max_gas_gwei（ガス価格）、x_per_tx_usd（1 回）、n_daily_loss_usd の残り、利益の 8 割（契約に渡す最低利益と同じ線）、
    財布の残高（wei。ガスの上限 × maxFeePerGas が残高を超えると送信そのものが断られる）。残高が読めないときは上げない。
    base fee が次のブロックで 12.5% 上がっても入る余裕を残せないとき・標準のチップも払えないときは、標準の値を返す（preflight が見送る）。"""
    name = chain.split("@")[0]
    std = base * 2 + tip
    cap = int(limits.get("max_gas_gwei", {}).get(name, NO_CAP_GWEI) * 1e9)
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
        want = int((share or TIP_SHARE) * (profit_usd - l1_fee_usd - gas * base / 1e18 * native) / native * 1e18 / gas)
    new = max(tip, min(want, top - floor))
    return min(base * 2 + new, top), new


def enter_odds(r):
    """チップが 10% の線の r 倍のとき、次のブロックに入る割合（ENTER の間はまっすぐつなぐ）。"""
    if r <= ENTER[0][0]:
        return 0.0
    for (a, p), (b, q) in zip(ENTER, ENTER[1:]):
        if r <= b:
            return p + (q - p) * (r - a) / (b - a)
    return ENTER[-1][1]


def top_price(free, gas, held):
    """gas（人ごとの枠）の全員が同じ値段を払うとき、払えるいちばん高い値段（wei）。free：使ってよい残高。held：その番号の前の取引が押さえている分（前から順。その番号の人だけが使える）。"""
    rows = sorted(((w, g) for g, w in zip(gas, [*held, *[0] * len(gas)])), key=lambda x: x[0] / x[1])
    price = g = w = 0
    for i, (b, a) in enumerate(rows):
        g, w = g + a, w + b
        price = (free + w) // g
        if all(price * a2 <= b2 for b2, a2 in rows[i + 1:i + 2]):      # 次の人は、自分の番号の分だけで足りる
            break
    return price


def fit_fee(max_fee, floor, gas, native, room_usd, balance=None):
    """maxFeePerGas を、払ってよい額（room_usd）と残高（wei）に収まるまで下げる。floor（次のブロックに入れる下限）を割るなら元のまま返す（後の判断が見送る）。
    12-23：標準の値は基本料金の 2 倍。実際に払うのは基本料金とチップだけなのに、2 倍で数えて 1 回の上限に当たっていた（12-05 の Arbitrum）。"""
    if gas <= 0 or native <= 0:
        return max_fee
    top = int(room_usd / native * 1e18 / gas)
    if balance is not None:
        top = min(top, balance // gas)
    return min(max_fee, top) if top >= floor else max_fee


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


def recover_v(digest, r, s, address, keep=None):
    """署名の v。keep：見つけた公開鍵（64 バイト）を渡す先。"""
    from eth_keys import keys
    for v in (0, 1):
        try:
            pub = keys.Signature(vrs=(v, r, s)).recover_public_key_from_msg_hash(digest)
        except Exception:  # noqa: BLE001
            continue
        if pub.to_checksum_address().lower() == address.lower():
            if keep is not None:
                keep(pub.to_bytes())
            return v
    raise ValueError("signature does not match the KMS address")


class KmsSigner:
    """秘密鍵は KMS の外に出ない。サーバーの EC2 ロールでだけ署名できる。"""

    def __init__(self, key_id, address):
        import boto3
        from botocore.config import Config
        # 12-30：つないだ口を保つ（live/ai_live.py の KmsSigner と同じ設定）。前は署名 1 回が 中央 264 ms・90% 420 ms で、送る係の 約 91 ms の 3 倍かかっていた
        self.kms = boto3.client("kms", region_name=os.environ.get("AWS_REGION", "us-east-1"),
                                config=Config(connect_timeout=2, read_timeout=3, retries={"max_attempts": 2}, tcp_keepalive=True, max_pool_connections=32))
        self.key_id, self.address = key_id, address
        self.fast, self.learning = None, threading.Lock()      # 署名の v を速く決める表（fastv.py）。無ければ今までの方法
        self.pings = []       # 接続を温めた往復の ms（最近 80 回）

    def learn(self, pub=None):
        """公開鍵から、署名の v を速く決める表を作る（約 0.05 秒。1 回だけ）。公開鍵が読めなければ、最初の署名で分かった公開鍵から作る。
        12-30：今までの計算は 1 本 10〜20 ミリ秒で、同時に署名しても 1 本ずつになる（12 人で 0.12 秒以上）。表を使うと 1 ミリ秒未満。"""
        if self.fast is not None or not self.learning.acquire(blocking=False):
            return
        try:
            import fastv
            pub = pub or self.kms.get_public_key(KeyId=self.key_id)["PublicKey"][-64:]
            if "0x" + kec(pub)[-20:].hex() == self.address.lower():
                self.fast = fastv.FastV(pub)
        except Exception:  # noqa: BLE001  速くならないだけ
            pass
        finally:
            self.learning.release()

    def parity(self, digest, r, s):
        if self.fast is not None:
            try:
                return self.fast(digest, r, s)
            except Exception:  # noqa: BLE001  合わない：今までの方法で確かめ直す
                pass
        return recover_v(digest, r, s, self.address, lambda pub: self.fast or POOL.submit(self.learn, pub))

    def warm(self):
        """KMS までの接続だけを開けておく。/ping は認証も鍵も要らない生存確認の口で、署名とは関係ない（費用もかからない）。"""
        from botocore.awsrequest import AWSRequest
        t = time.time()
        self.kms._endpoint.http_session.send(AWSRequest(method="GET", url=self.kms.meta.endpoint_url.rstrip("/") + "/ping").prepare())
        self.pings = self.pings[-79:] + [round((time.time() - t) * 1000)]

    def keep_warm(self, n=8):
        """使われずに切れた接続を、送る前につなぎ直しておく（裏のスレッド）。n：同時に署名する数だけ口を開けておく。"""
        self.learn()
        while True:
            try:
                wait([POOL.submit(self.warm) for _ in range(n)], timeout=10)
            except Exception:  # noqa: BLE001  温められなくても署名はできる
                pass
            time.sleep(KMS_WARM_SEC)

    def sign_digest(self, digest):
        der = self.kms.sign(KeyId=self.key_id, Message=digest, MessageType="DIGEST",
                            SigningAlgorithm="ECDSA_SHA_256")["Signature"]
        r, s = der_to_rs(der)
        return self.parity(digest, r, s), r, s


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
# 12-18 Opus（P71・P75）：借り手を集める過去のログ読み（30 日分のさかのぼり）は急がないので、send でも paper レーンで読む。
# live レーンは試算・見積もり・送信だけに空けておく（前は backfill が live の枠を使い切り「no capacity for lane live」、Base の 2 つの市場で借り手 0・311 で止まっていた）。
BULK_RELAY = "http://127.0.0.1:8545/paper/"


_TL = threading.local()   # スレッドごとの接続（1 回ごとに作り直さない）


def _session():
    s = getattr(_TL, "s", None)
    if s is None:
        s = _TL.s = requests.Session()
        s.trust_env = False
    return s


POOL = ThreadPoolExecutor(32)
# KMS への接続を温め直す間隔。12-31：20 → 3。署名 1 回の中央が 12 ms の時と 73 ms の時があり、15 秒おきに温めている送る係では、温める往復そのものが 中央 55 ms だった
# （notes/2026-12-26-moonwell-speed-04.md）＝使わない接続は、15 秒より前に切れている（推定）。往復の ms は統計の follow.kms_ping_ms に出る
KMS_WARM_SEC = 3

# 12-23（notes/fb/2026-12-23-0334-flashl2-async-receipt.md）：送った後の受領書を裏で待つ。前は最大 60 秒、同じチェーンのほかの借り手を試せなかった
# 12-30（notes/2026-12-30-0800-polygon-crash-day.md）：4 → 8。値下がりの日は同じブロックで何人も割れる。損の上限は、残高・1 回・1 日の押さえ（hold）がそのまま見る
MAX_INFLIGHT = 8          # 1 つの市場で、結果を待ちながら出しておく取引の数
NONCE_KEEP_SEC = 10       # 送った直後は、別の提供元の pending にまだ出ていないことがある
NONCE_AGE_SEC = 3.0       # 先に聞いた番号を使ってよい時間（それより後に自分やほかのプログラムが出した分は、手元の続きと共有の記録で足す）
QUOTE_AGE_SEC = 4.0       # 先に聞いた基本料金を使ってよい時間（急落の日の 900 ブロックで、2 ブロックの動きは −3〜+6%。送る値段には +12.5% の余裕がある）
SLOW_QUOTE_SEC = 20.0     # native の値段・標準のチップはゆっくり動くので、この間は聞き直さない
TRY_MAX = 8               # 1 回の見張りで試す人数の上限（1 人ずつ試すチェーン）
COLD_UNTIL = 0.35        # 前の試算の組が 1 つも通らなかった人を、道から探し直してよい時間（ブロックが来てから、ブロックの間隔の何倍か）
MID_WAIT_SEC = 0.4       # いまのブロックの混み具合の答えを待つ時間の上限（ふだんは約 50 ミリ秒で、試算より先に揃う）
QUOTE_WAIT_SEC = 0.35     # 先に聞いた答え（基本料金・チップ・値段・残高・番号）を、聞いた時から待つ長さ。過ぎたら、前のブロックで読めた値で進む
QUOTE_OLD_SEC = {"blk": 6.0, "bal": 10.0, "nonce": 8.0, "tip": 120.0, "native": 900.0}      # そのとき使ってよい、前の値の古さ（基本料金は 3 ブロックで最大 +6.4%。送る値段は 2 倍まで見てある。番号は NONCE_KEEP_SEC より短く：それより前に出した分は手元の記録で足せない）
FAN = 3                  # 続けて送るとき（1 秒以内の 2 本目から）に、1 本を出す口の数。1 本目は全部の口に出す
AGAIN_SEC, AGAIN_FOR = 0.3, 3.0      # 返事の無かった送信を、同じ署名のまま出し直す間隔と、続ける長さ（秒）
STUCK, STUCK_MAX = 1.8, 3 # まとめて試算できるチェーン：出してからブロックの間隔のこの倍たっても入っていない取引を、毎ブロック、番号の小さい方から何本出し直すか（1 本届かないと、番号が後の取引も入らない）
LATE_SEC = 0.4            # 新しいブロックが見えるこの秒数より前に出した取引は、そのブロックに入っていたはず（見えてから 1.1 秒以内に出せば 93% が次のブロック）
LOOK_SEC = 0.25           # 入れなかった取引を見直すとき（loosen）、混み具合・入った番号の数の答えを、新しいブロックが見えてからこの秒数まで待つ（見張りの本体なので短く）
GIVE_UP = 60              # 番号は入ったのに受領書が読めないとき、この回数で打ち切る
FRONT = 3                 # 新しいブロックが見えたら、番号の小さい方からこの本数の大口は、入った番号の数と同時に受領書も聞く
ASK_SOON = 0.03           # 新しいブロックが見えてから、値段・残高・番号を聞き始めるまで（見張りの読み取りを先に出す）
CLEAR_GAS = 21_000        # 番号を空けるだけの取引（自分あての 0 円）のガス
CUT_SEC = {"eth_blockNumber": 0.4, "eth_call": 0.8, "eth_simulateV1": 0.8, "eth_sendRawTransaction": 1.5, **dict.fromkeys(("eth_getTransactionCount", "eth_getBlockByNumber", "eth_getBalance", "eth_maxPriorityFeePerGas", "eth_feeHistory", "eth_getTransactionReceipt"), 0.6)}
CUT_ON = {"polygon"}      # 本番のとき、1 つの口を待つ長さの上限（CUT_SEC 秒）を中継に伝えるチェーン。過ぎたら次の口に聞く。12-30：主な 2 つの口だけ 8 秒待っていて、固まると最初の送信が 11 秒遅れた（1 秒なら 1.6 秒）。答えはふだん 0.05〜0.4 秒
WAVE_MAX = 16             # まとめて試算できるチェーン：1 回にまとめて試す人数と、結果を待ちながら出しておく取引の数（12-05 の急落では同じブロックで 12 人割れた）
ALONE_MAX = 2             # まとめて聞けなかったとき、前のやり方（1 人 20〜40 回）で同時に試す人数。残りは次のブロックで
LOST_MAX_SEC = 60.0       # 取り消された人を、次に試すまで空ける時間の上限（続けて 2 回までは待たず、3 回目から 2 → 4 → 8 …秒。試算が通るのに取り消され続ける人へ、残高を使い続けない）
RECEIPT_WAIT_SEC = 0.12   # 新しいブロックが見えたとき、出してある取引の受領書の答えを待つ時間の上限（着いていれば、その人も同じブロックのうちにもう一度試せる）
FRESH_SEC = 120           # 割れてからこの間は、駄目でも次のブロックで試し直す（前は小口が 30 秒 → 60 秒 → …、大口が 2 → 4 → 8 秒と空いていた）


# 12-23：Polygon の RAIN（live/ai_live.py の BURST）は、00:00 UTC の約 14 秒前に番号（nonce）を読み、8 本を続きの番号で送る。
# 同じアドレスのこの bot がその間に送ると番号がずれて RAIN の一部が届かない。1 日 32 秒だけ、こちらは送らない
# 12-24 オーナー指示「rainやめる」：RAIN を送らなくなったので空にした（前は {"polygon": (86400, 20, 12)}）。RAIN を戻すときは一緒に戻す
QUIET = {}      # チェーン: (周期の秒, 何秒前から, 何秒後まで)


def quiet(chain, now=None):
    q = QUIET.get(chain.split("@")[0])
    return bool(q) and ((time.time() if now is None else now) + q[1]) % q[0] < q[1] + q[2]


# 12-24 オーナー決定（案 C）：同じアドレスから送るプログラム（この bot・liq_morpho_base・送る係 live/ai_live.py）は、送った後に
# 「最後に出した番号と時刻」をチェーンごとのファイルに書き、番号を決める側は max(pending, 最後 + 1) を使う。ロックは持たない。
# 10 秒より古い記録は使わない。書けない・読めないときは今までどおり（pending と、このプロセスの中の記録だけ）。送る条件・上限・守りは変えない。
# 場所：live/nonce/<チェーン名>.json（環境変数 QD_NONCE_DIR で変えられる。チェーン名は中継の名前＝「@」の前）。
# 中身：{"nonce": 最後に出した番号, "t": 書いた時刻（UNIX 秒）, "owner": 送り元のアドレス（小文字）, "by": 書いたプログラム}
def nonce_dir():
    return Path(os.environ.get("QD_NONCE_DIR") or HERE.parents[1] / "nonce")


def nonce_shared(chain, now=None):
    """ほかのプログラムも含めて、このアドレスが最後に出した番号。無い・古い・読めない・別のアドレスのものは -1。"""
    try:
        j = json.loads((nonce_dir() / f"{chain.split('@')[0]}.json").read_text(encoding="utf-8"))
        if str(j.get("owner", "")).lower() == OWNER.lower() and 0 <= (time.time() if now is None else now) - float(j["t"]) < NONCE_KEEP_SEC:
            return int(j["nonce"])
    except Exception:  # noqa: BLE001
        pass
    return -1


def nonce_share(chain, nonce, by="liq_flash_l2"):
    """送った番号を書く。もっと先の番号がもう書いてあれば書かない。失敗しても何も起こさない（False を返すだけ）。"""
    try:
        name = chain.split("@")[0]
        if not name or nonce_shared(chain) > nonce:
            return False
        d = nonce_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".{name}.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps({"nonce": int(nonce), "t": time.time(), "owner": OWNER.lower(), "by": by}), encoding="utf-8")
        os.replace(tmp, d / f"{name}.json")      # 読む側が書きかけを見ないように、置き換えで出す
        return True
    except Exception:  # noqa: BLE001
        return False


class Outbox:
    """同じチェーンの市場どうしで、番号（nonce）と、待っている取引が使いうる残高（wei）を共有する。どの関数も lock の中で呼ぶ。"""
    def __init__(self, chain=""):
        self.lock, self.last, self.at, self.wei, self.chain = threading.Lock(), -1, 0.0, 0, chain
        self.claimed, self.holes = set(), []      # 押さえて、まだ送っていない番号／送れずに空いた番号（後の番号はもう出ている）
        self.recs, self.by = {}, {}               # 見張りの側が出して、まだブロックに入ったと分かっていない番号 → 控え（値段・押さえた残高など。_fire）／ブロックに入った番号 → そのハッシュ
        self.done = -1                            # この番号までは、もうブロックに入った
        self.out, self.pushed = {}, 0             # 出して、まだ入ったと分かっていない番号 → (署名済みの取引, 出した時刻)。follow.py の分も入る／最後に出し直したブロック

    def next_nonce(self, pending):
        own = self.last if time.time() - self.at < NONCE_KEEP_SEC else -1
        n = max(pending, self.done + 1, own + 1, (nonce_shared(self.chain) if self.chain else -1) + 1, max(self.claimed, default=-1) + 1)
        while n in self.recs or n in self.out:      # 10 秒より長く置き換えだけが続くと own は使えなくなる：まだ入っていない自分の番号は、ここで飛ばす
            n += 1
        return n

    def claim(self, pending):
        """番号を決めて押さえる。空いた番号があれば先に埋める（埋まるまで、後の番号の取引はブロックに入れない）。"""
        holes, self.holes = sorted(n for n in self.holes if n >= max(pending, self.done + 1)), []      # 小さい方から：大きい方を先に埋めても、小さい方が空いたままでは入らない
        n = holes.pop(0) if holes else self.next_nonce(pending)
        self.holes = holes
        self.claimed.add(n)
        return n

    def settle(self, nonce, sent, why="", raw=None):
        """押さえた番号の結果。送れなかったとき、後の番号がもう出ていれば、空いた番号として覚える（番号がもう使われていたという断りなら覚えない）。raw：入るまで出し直せるように覚える。"""
        self.claimed.discard(nonce)
        if sent:
            self.note(nonce)
            if raw:
                self.out[nonce] = (raw, time.time())
        elif nonce < max(self.last + 1, max(self.claimed, default=-1)) and unused(why):
            self.holes.append(nonce)
        top = max(self.last, max(self.claimed, default=-1))
        # 後ろに何も残っていない番号は、空きではなく「次の番号」（両方に数えると、同じ番号が 2 人に配られる。12-31 の審査）。
        # last ちょうどは残す：出したと数えた後で断られた番号（refused）で、next_nonce はその 1 つ後から配る。消すと誰も埋めず、後ろが全部止まる（01-01 の審査）
        self.holes = [n for n in self.holes if n < top or n == self.last]

    def refused(self, nonce, why, raw=None):
        """出したと数えた番号が、後でどの口にも断られた：空いた番号として返す。置き換えのつもりだったなら、前の取引がまだノードに残っているので、前の控えに戻す。"""
        if used_up(why):
            return self.mined(nonce)
        if raw is not None and self.out.get(nonce, (raw,))[0] != raw or not unused(why):      # もう別の取引がこの番号を使っている
            return None
        self.out.pop(nonce, None)
        now = self.recs.pop(nonce, None)
        old = now and now["old"]
        if old and not old["over"]:
            old["cost"], now["cost"] = now["cost"] - now["held"], now["held"]
            old["dead"], old["taken"], self.wei = 0.0, False, self.wei + old["wei"]
            self.recs[nonce], self.out[nonce] = old, (old["raw"], time.time())
        elif nonce not in self.holes and nonce > self.done:
            self.holes.append(nonce)
        return None

    def take(self, old, wei):
        """前の取引 old を、wei を使いうる取引で置き換え始める。受け付けられるまでは、大きい方の残高を押さえる（届くまで、ノードは前の取引の分を数えている）。"""
        old["taken"] = True
        self.wei += max(0, wei - old["wei"])

    def took(self, old, wei):
        """受け付けられた：前の取引の方が大きかった分を放す。"""
        self.wei = max(0, self.wei - max(0, old["wei"] - wei))

    def untake(self, old, wei):
        """置き換えなかった・断られた：前の取引が、まだその番号で残っている（待っている間に終わっていれば、その分も放す）。"""
        old["taken"] = False
        self.wei = max(0, self.wei - max(0, wei - old["wei"]) - (old["wei"] if old["over"] else 0))

    def drop(self, nonce, raw):
        """この取引はもう出し直さない。断られて空いた番号を、ほかの人の取引がもう使っていれば、そちらの控えは残す。"""
        if self.out.get(nonce, (None,))[0] == raw:
            del self.out[nonce]

    def mined(self, nonce):
        """この番号まではブロックに入った（受領書がまだ読めなくても、もう置き換えも出し直しもしない）。"""
        self.done = max(self.done, nonce)
        self.holes = [n for n in self.holes if n > nonce]
        for d in (self.out, self.recs):
            for n in [n for n in d if n <= nonce]:
                del d[n]
        for n in sorted(self.by)[:-64]:
            del self.by[n]

    def loose(self):
        """次の取引で置き換えてよい番号の控え（小さい順。loosen が決める）。"""
        return [r for _, r in sorted(self.recs.items()) if r["loose"] and not r["taken"]]

    def turns(self, pending=0):
        """次の取引が使う番号の順 → [(番号, 置き換える前の取引の控え。送れずに空いた番号なら None)]。この後は新しい番号。取引は番号の順にしか入らないので、小さい方から。"""
        rows = {n: None for n in self.holes if n >= max(pending, self.done + 1)}
        return sorted({**rows, **{r["nonce"]: r for r in self.loose()}}.items())

    def note(self, nonce):
        """出した番号を覚え、ほかのプログラムにも見えるように書く。"""
        self.last, self.at = max(nonce, self.last if time.time() - self.at < NONCE_KEEP_SEC else -1), time.time()
        if self.chain:
            nonce_share(self.chain, nonce)


def used_up(why):
    """断りの文から、その番号がもうブロックに入ったと言えるか。"""
    return bool(re.search(r"nonce.{0,12}too low|old ?nonce", why, re.I))


def unused(why):
    """断りの文から、その番号がまだ使われていないと言えるか。"""
    return bool(re.search("too high|gap", why, re.I) or not re.search("nonce|replacement", why, re.I))


_OUT, _OUT_LOCK = {}, threading.Lock()


def outbox(chain):
    with _OUT_LOCK:
        return _OUT.setdefault(chain.split("@")[0], Outbox(chain.split("@")[0]))


FILL_BELOW_WEI, FILL_GAS = 60 * 10 ** 18, 450_000      # 契約（FlashLiquidatorGas）が勝った利益でガスを足すのは、残高がガス代を引いて 50 POL 未満のとき。足すのに約 40.7 万ガスを残しておく


def gas_room(best, fill=False):
    """まとめた試算で分かった、実際に使うガスから決める枠（返金の分、使った後の数より多く要る）。
    fill：契約がガスを足す回。試算は足す手前で必ず取り消すので、足す分のガスは gas_used に入っていない（枠が足りないと、清算は通るが足されない）。"""
    return min(best["gas_max"], max(int(best["gas_used"] * 1.3) + 100_000, best["gas_used"] + FILL_GAS if fill else 0))


def bad_quotes(q):
    """聞いた値の中に、もう失敗と分かっているものがあるか（使い回さず聞き直す）。"""
    return any(j.done() and j.exception() is not None for j in (x[1] if isinstance(x, tuple) else x for x in q.values()) if hasattr(j, "exception"))


def submit(fn, *a):
    """裏のスレッドで動かす。「pending」「latest」の別は呼び出し元と同じにする。POOL の中から submit しないこと（詰まる）。"""
    tag = getattr(TAG, "v", "latest")

    def job():
        TAG.v = tag
        return fn(*a)
    return POOL.submit(job)


_HEADS, _HEAD_LOCKS, _HEAD_NEW = {}, {}, {}
_HEADS_LOCK = threading.Lock()


def head_of(chain):
    """最新のブロック番号。同じチェーンの市場どうしで HEAD_SHARE_SEC の間は使い回す。"""
    c = chain.split("@")[0]
    with _HEADS_LOCK:
        lk = _HEAD_LOCKS.setdefault(c, threading.Lock())
    with lk:
        t, h = _HEADS.get(c, (0.0, None))
        now = time.monotonic()
        if h is None or now - t > (HEAD_SOON[c][1] if soon(c, now) else HEAD_SHARE_SEC) and now - _HEAD_NEW.get(c, -1e9) >= HEAD_QUIET_SEC.get(c, 0.0):
            old, h = h, int(rpc(c, "eth_blockNumber", []), 16)
            if old is not None and old - 64 <= h < old and now - _HEAD_NEW.get(c, -1e9) < HEAD_KEEP_SEC:      # 遅れている口の答え：戻さない（大きすぎる番号を 1 回受け取ったときのために、新しいブロックがしばらく無ければ信じ直す）。12-30：戻すと、次に正しい番号を聞いたとき「新しいブロック」と数えてまた休み、本当の次のブロックに気づくのが 0.5 秒を超えて遅れていた（390 ブロック中 110 → 1）
                h = old
            t1 = time.monotonic()
            _HEADS[c] = (t1, h)
            if old is not None and h > old:
                if c in HEAD_SOON and c in _HEAD_NEW and _HEAD_NEW[c] + HEAD_SOON[c][0] * (h - old) <= t1:
                    # 試算などで見に来るのが遅れた分は、ブロックの間隔から届いた時刻を見積もる（前に聞いた時刻 t より後のはず）
                    _HEAD_NEW[c] = max(t, _HEAD_NEW[c] + HEAD_SOON[c][0] * (h - old))
                elif h == old + 1:      # 2 つ以上進んだとき（遅れているとき）は休まない
                    _HEAD_NEW[c] = t1
        return h


def soon(chain, now):
    """次のブロックが来るころか（HEAD_SOON の表にあるチェーンだけ）。"""
    dt = now - _HEAD_NEW.get(chain, -1e9) - HEAD_QUIET_SEC.get(chain, 0.0)
    return chain in HEAD_SOON and 0 <= dt < HEAD_SOON_SEC


RACE_ON = {"eth_simulateV1"}      # 12-31：速い 3 か所に同時に聞いて、最初の答えを使ってよい読み取り（中継の X-QD-Race。live/ai_live.py の _FAST と同じ頼み方）。1 回で 3 つの口の枠を使う


def head_lines(chain, method, bulk=False, fan=0):
    """中継への合図：fan（送信を出す口の数）・1 つの口を待つ長さの上限・急ぎの並走（_TL.race を立てたスレッドの読み取りだけ。follow.py が、割れる見込みの人がいるときだけ立てる）。"""
    live = MODE == "send" and not bulk
    cut = CUT_SEC.get(method) if live and chain.split("@")[0] in CUT_ON else None
    race = live and method in RACE_ON and getattr(_TL, "race", False) is True
    return {**HDR, **({"X-QD-Fan": str(fan)} if fan else {}), **({"X-QD-Cut": str(cut)} if cut else {}), **({"X-QD-Race": "1"} if race else {})}


def rpc(chain, method, params, timeout=8, bulk=False, fan=0):
    # 12-16 06:30：targets.json の「base@zerolend」のような名前は、中継のチェーン名（@ の前）で呼ぶ
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    url = (BULK_RELAY if bulk else RELAY) + chain.split("@")[0]
    try:
        j = _session().post(url, json=body, headers=head_lines(chain, method, bulk, fan), timeout=timeout).json()
    except requests.exceptions.ConnectionError:   # 12-17 02:30：中継の接続切れは 1 回だけやり直す（送信も同じ署名済みの取引なので二重にならない）
        time.sleep(0.2)
        j = requests.post(url, json=body, headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:300])
    return j["result"]


def call(chain, to, data, frm=None, override=None, block="latest", gas=None):
    if block == "latest":
        block = getattr(TAG, "v", "latest")
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    params = [tx, block] + ([override] if override else [])
    return bytes.fromhex(rpc(chain, "eth_call", params, 15)[2:])


BEHIND_WAIT, BEHIND, STILL = (0.03, 0.05, 0.1), {}, {}      # 見えているブロックより古い答えのとき、聞き直すまでの秒／チェーン → 古い答えが来た回数


def read_many(chain, part, want=0, timeout=15, bulk=False):
    """part [(番地, 呼び出し)] を 1 回で読む → [(ok, 答え)]。want：見えているブロックの番号。それより古いブロックの状態で答えたら、少し待って聞き直す（0 なら確かめない）。
    12-30 の実測（Polygon の一番速い口）：番号が見えた直後に聞くと、106 回中 22 回が 1 つ前のブロックの状態だった（0.05 秒後なら 53 回中 1 回、0.1 秒後は 0 回）。
    前はそのまま使っていたので、割れた人に気づくのが 1 ブロック（1.5 秒）遅れることがあった。"""
    data = "0x" + ((S_TRYB if want else S_TRY) + encode(["bool", "(address,bytes)[]"], [False, part])).hex()
    for wait_sec in (*BEHIND_WAIT, None) if want else (None,):
        r = bytes.fromhex(rpc(chain, "eth_call", [{"to": MULTICALL3, "data": data}, getattr(TAG, "v", "latest")], timeout, bulk)[2:])
        if not want:
            return decode(["(bool,bytes)[]"], r)[0]
        n, _, rows = decode(["uint256", "bytes32", "(bool,bytes)[]"], r)
        if n >= want or wait_sec is None:
            if n < want:
                STILL[chain] = want      # 聞き直しても古いままだった：見張りは次の周でもう一度読む（tick）
            return rows
        BEHIND[chain] = BEHIND.get(chain, 0) + 1
        time.sleep(wait_sec)


def _mc(chain, part, want=0):
    try:
        return read_many(chain, part, want)
    except (RuntimeError, requests.exceptions.Timeout) as e:
        # 12-17 08:50：公開ノードのガス上限で 150 件まとめた呼び出しが「out of gas」になり、全体の見直し（full_scan）が毎回止まって
        # Polygon の見張りの一覧が 02:31 から更新されていなかった → 半分に分けて読み直す（10 件まで）
        # 12-20 live-ops：同じことが読み取りのタイムアウト（15 秒）でも起きていた（試し打ちの polygon の watch が 222 分更新なし、
        # last_error は Read timed out、1 時間でブロック 61 件しか進まず）→ タイムアウトも半分に分けて読み直す
        if ("out of gas" in str(e).lower() or isinstance(e, requests.exceptions.Timeout)) and len(part) > 10:
            h = len(part) // 2
            return list(_mc(chain, part[:h], want)) + list(_mc(chain, part[h:], want))
        raise


def multicall(chain, calls, par=False, want=0):
    """par=True は CHUNK 件ずつを並べて読む（見張りだけ。全体の見直しは枠を取り合わないよう順に読む）。want：これより古いブロックの答えなら聞き直す（read_many）"""
    parts = [calls[i:i + CHUNK] for i in range(0, len(calls), CHUNK)]
    if par and len(parts) > 1:
        jobs = [submit(_mc, chain, p, want) for p in parts]
        return [x for j in jobs for x in j.result()]
    return [x for p in parts for x in _mc(chain, p, want)]


def get_logs(chain, addr, topic, frm, to, depth=0):
    try:
        return rpc(chain, "eth_getLogs", [{"address": addr, "topics": [topic], "fromBlock": hex(frm), "toBlock": hex(to)}], 20, bulk=True)
    except RuntimeError as e:
        if to - frm >= 20 and depth < 7 and any(w in str(e).lower() for w in ("range", "limit", "too many", "block", "large")):
            mid = (frm + to) // 2
            return get_logs(chain, addr, topic, frm, mid, depth + 1) + get_logs(chain, addr, topic, mid + 1, to, depth + 1)
        raise


LOCK = threading.Lock()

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


def gas_added(rec, contract):
    """受領書のログから、契約が利益の一部で owner に足した native の量（wei）。前の版の契約なら 0。"""
    return sum(int(lg["data"][:66], 16) for lg in rec.get("logs") or [] if str(lg.get("address", "")).lower() == contract.lower() and (lg.get("topics") or [""])[0].lower() == T_GAS_ADDED)


# ガス代のほかに、受領書の l1Fee が別に引かれるチェーン（OP Stack と Scroll。live/ai_live.py の L1FEE と同じ）
L1FEE = frozenset({"base", "optimism", "ink", "unichain", "soneium", "worldchain", "mode", "zora", "lisk", "bob", "swellchain", "blast", "scroll"})
# 断りの文でも、取引はもう届いている・届いたか分からない（no_answer は中継が「どの提供元からも返事が無い」と返す印）。12-27：前はどれも「出ていない」として枠を返していた
SENT_ANYWAY = ("already known", "known transaction", "alreadyknown", "no_answer")


def maybe_sent(e):
    """送信の失敗が、取引が届いたかもしれない失敗か。はっきり断られた（RuntimeError で、上の文を含まない）ときだけ False。"""
    return not isinstance(e, RuntimeError) or any(x in str(e).lower() for x in SENT_ANYWAY)


def send_again(chain, raw, nonce):
    """返事の無かった送信を、返事が来るまで同じ署名済みの取引のまま出し直す（二重にはならない）。→ True：届いた／断りの文：どの口も断った（番号は空きとして返す）／None：最後まで返事が無い。
    12-30：中継が 0.3 秒つながらないだけで、続けて出した 12 本が 1 本も届かず、番号の穴が約 1 分埋まらずに、後の清算も全部止まっていた。"""
    end = time.time() + AGAIN_FOR
    while time.time() < end:
        time.sleep(AGAIN_SEC)
        if KILL.exists():
            break
        try:
            rpc(chain, "eth_sendRawTransaction", [raw], fan=FAN)
            return True
        except Exception as e:  # noqa: BLE001
            why = str(e)
            if not maybe_sent(e):
                box = outbox(chain)
                with box.lock:
                    box.refused(nonce, why, raw)
                return why if unused(why) else True      # 番号が古い：この取引か、同じ番号の取引がもう入った
            if isinstance(e, RuntimeError) and "no_answer" not in why.lower():      # もう受け取っている
                return True
    return None


def fee_usd_of(chain, rec, max_fee, native, l1_fixed):
    """受領書から、実際に払ったガス代（USD）。L1 に書き込む分は、受領書にあればその値、無ければ決めておいた額。"""
    l1 = rec.get("l1Fee") if chain.split("@")[0] in L1FEE else None
    return int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice") or hex(max_fee), 16) / 1e18 * native + (int(l1, 16) / 1e18 * native if l1 else l1_fixed)


def log_event(ev):
    with LOCK, open(HERE / f"{MODE}.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def v3_path(tokens, fees):
    """Uniswap v3 の経路（通貨 20 バイト + 手数料 3 バイト + 通貨 ...）。"""
    out = bytes.fromhex(tokens[0][2:])
    for f, t in zip(fees, tokens[1:]):
        out += f.to_bytes(3, "big") + bytes.fromhex(t[2:])
    return out


# 中継の通貨（2 段のスワップ用）。12-15 20:15：直のプールが無い担保が試算の大半を落としていた（P36）
USDC = {"polygon": "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", "arbitrum": "0xaf88d065e77c8cC2239327C5EDb3A432268e5831",
        "base": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        # 12-23：下の 3 つが無く、WAVAX → USDt 1 万ドル分が 263 ドルにしか売れない道だけを試していた（USDC を挟むと 9,969 ドル。
        # notes/fb/ の flashl2-usdc-route）。bsc・ink・scroll は USDC を挟んでも良くならなかったので足さない
        "avalanche": "0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E", "ethereum": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        "optimism": "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85"}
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
    # 12-19：avalanche・bsc（targets.json に市場がある。上限の表に入ったら出る）。symbol をサーバーの RPC で確かめた（live/ai_live.py の CASH と同じ）
    "avalanche": {"0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7", "0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab",
                  "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7",
                  "0xd586e7f844cea2f87f50152665bcbc2c279d8d70"},
    "bsc": {"0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c", "0x2170ed0880ac9a755fd29b2688956bd959f933f8",
            "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d", "0x55d398326f99059ff775485246999027b3197955",
            "0x1af3f329e8be154074d8769d1ffa4ee058b1dbc3"},
}
HOP_FEES = ((500, 500), (3000, 500), (500, 3000), (3000, 3000), (100, 500), (500, 100))


# 12-23（notes/fb/2026-12-23-0300-flashl2-partial.md）：大きい借金は、一部だけ返す。12-05 に他人が取った大口のうち 1 つ前のブロックで割れていた 12 件を
# この契約で再現すると、全額・半分では 1 件しか黒字にならず、1,000〜10,000 ドルに分けると 11 件が黒字だった（売り場が薄く、一度に売ると値が滑る）。
# Polygon は WETH を挟む道が無かった（wnative は WPOL）。大きい借金のときだけ足す（follow.py の見積もりの数は変えない）
PARTIAL_MIN_USD = 5000.0
# 30,000・100,000 は Arbitrum の 10 件の再現で合計 8,172 → 15,351 ドル、300,000・1,000,000 は Ethereum の 10 件で 4,536 → 10,358 ドルになったので足した（12-23）
PROBE_USD, PARTIAL_USD = 1000.0, (3000.0, 10000.0, 30000.0, 100000.0, 300000.0, 1000000.0)
PROBE_KEEP = 3            # 小さい額で通った道のうち、大きい額も試す数
WORTH_GAS = 900_000       # 2 段の道も試すかを決めるときのガスの見込み（1 回の清算の実測が 約 90 万）
# 一部だけ返す借り手を次に試すまで。12-05 は同じ借り手への次の清算が、Polygon で 1,142 回中 968 回・Optimism で 243 回中 165 回、30 秒以内だった
PARTIAL_WAIT = 2
PARTIAL_WAIT_MANY = 12    # まとめて試算できるチェーンの上限（1 人 1 回の問い合わせで済むので、120 秒も空けない）
PARTIAL_WAIT_MAX = 120    # 大きい借金は、売り場の値段が戻ればまた黒字になる。待ちを 1 時間まで延ばさない
WETH_MID = {"polygon": "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"}


def weth_routes(coll, debt, chain):
    mid = WETH_MID.get(chain.split("@")[0])
    if not mid or mid in (coll.lower(), debt.lower()) or coll.lower() == debt.lower():
        return []
    return [(f"hop:weth:{f1}/{f2}", v3_path([coll, mid, debt], [f1, f2])) for f1, f2 in HOP_FEES]


# 12-23：Polygon の DAI は USD₮0 とのプールがいちばん深いのに、それを挟む道が無かった（notes/fb/ の flashl2-usdc-route の追記）。
# 平常時の 1 万ドル分の見積もりでは DAI への売りが 826 → 約 9,900 ドル。12-05 の実例 32 件では、DAI の絡まない組は 1 件も良くならなかったので DAI だけ
USDT_MID = {"polygon": "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"}
USDT_ONLY = {"polygon": "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063"}
USDT_FEES = ((500, 100), (100, 500), (100, 100), (3000, 100), (500, 500), (3000, 500))


def usdt_routes(coll, debt, chain):
    mid = USDT_MID.get(chain.split("@")[0])
    if not mid or mid in (coll.lower(), debt.lower()) or coll.lower() == debt.lower():
        return []
    if USDT_ONLY[chain.split("@")[0]] not in (coll.lower(), debt.lower()):
        return []
    return [(f"hop:usdt:{f1}/{f2}", v3_path([coll, mid, debt], [f1, f2])) for f1, f2 in USDT_FEES]


# 12-30（notes/2026-12-30-0800-polygon-crash-day.md）：WBTC の売り場でいちばん厚いものの 1 つ（WBTC/USDC.e 500）を挟む道が無かった。12-03〜05 の勝者は 385 件のうち 65 件で使っていた
USDCE_MID = {"polygon": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"}
USDCE_FEES = ((500, 100), (3000, 100), (500, 500), (3000, 500))
# ドルどうしの、手数料 0.01% の売り場は厚いので、分けて売る 2 本の道が同じ所を通ってもよい（batch.py の thick）
STABLES = {"0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359", "0xc2132d05d31c914a87c6611c10748aeb04b58e8f",
           "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063"}


def usdce_routes(coll, debt, chain):
    n = chain.split("@")[0]
    mid, usdc = USDCE_MID.get(n), USDC.get(n)
    if not mid or coll.lower() == debt.lower():
        return []
    out = [(f"hop:usdce:{f1}/{f2}", v3_path([coll, mid, debt], [f1, f2])) for f1, f2 in USDCE_FEES] if mid not in (coll.lower(), debt.lower()) else []
    # native USDC を挟む道のうち、routes に無かった組（1 段目 0.3%・2 段目 0.01%）。1 段目が 0.05% の道と売り場が重ならないので、分けて売る先になる
    return out + ([("hop:usdc:3000/100", v3_path([coll, usdc, debt], [3000, 100]))] if usdc and usdc.lower() not in (coll.lower(), debt.lower()) and debt.lower() in STABLES else [])


def routes(coll, debt, chain_cfg, chain):
    """直のプール（手数料 4 段）を先に、だめなら 2 段（WETH／USDC 経由）。"""
    if coll.lower() == debt.lower():
        return [("same", v3_path([coll, debt], [500]))]
    out = [(f"direct:{f}", v3_path([coll, debt], [f])) for f in FEES]
    for mid in (chain_cfg["wnative"], chain_cfg.get("usdc") or USDC.get(chain.split("@")[0], "")):
        if not mid or mid.lower() in (coll.lower(), debt.lower()):
            continue
        for f1, f2 in HOP_FEES:  # noqa: B007
            out.append((f"hop:{mid[:6]}:{f1}/{f2}", v3_path([coll, mid, debt], [f1, f2])))
    return out


def liq_data(collateral, debt, user, amount, path, min_profit):
    return S_LIQ + encode(["address", "address", "address", "uint256", "bytes", "uint256"],
                          [collateral, debt, user, amount, path, min_profit])


def dry_override(c):
    """FlashLiquidator を仮のアドレスに置き、owner・pool・router をストレージに入れる（デプロイ前の試算）。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    word = lambda a: "0x" + bytes.fromhex(a[2:].rjust(64, "0")).hex()  # noqa: E731
    return {DRY_ADDR: {"code": art_of(c)["deployedBytecode"], "stateDiff": {slot(0): word(OWNER), slot(1): word(c["pool"]), slot(2): word(c["router"])}}}


_TWIN = [0.0, {}]


def live_twin(n: str) -> bool:
    """12-22 オーナー指示（本番を優先）：同じ市場を本番（send）が今見ているか。見ていれば試し打ちは一覧作りだけにする（本番が 10 分止まれば元の動きに戻る）。"""
    if MODE == "send":
        return False
    if time.time() - _TWIN[0] > 60:
        try:
            j = json.loads((HERE / "stats_send.json").read_text())
        except Exception:  # noqa: BLE001
            j = {}
        _TWIN[:] = [time.time(), j if isinstance(j, dict) and time.time() - float(j.get("updated") or 0) < 600 else {}]
    return n in _TWIN[1]


class Chain(threading.Thread):
    def __init__(self, name, cfg, stats, limits, ledger, signer):
        super().__init__(daemon=True)
        self.n, self.c = name, cfg
        self.limits, self.ledger, self.signer = limits, ledger, signer
        self.contract = os.environ.get(f"CONTRACT_{name.upper().replace('@', '_')}", "") if MODE == "send" else DRY_ADDR
        self.dodo = bool(cfg.get("dodo")) if MODE != "send" else False
        self.wide = art_of(cfg) is ART_WIDE if MODE != "send" else False      # 売り場を増やした版の契約か（book.py の手順を渡せる）
        self.fills = self.wide or art_of(cfg) is ART_GAS if MODE != "send" else False      # 勝った利益の一部でガスを足す版の契約か
        self.split = bool(cfg.get("split")) if MODE != "send" else False      # 本番は、置いてある契約を check_contract で見てから True にする
        self.s = stats.setdefault(name, {})
        for k in ("blocks", "candidates", "sim_ok", "sim_positive", "sim_revert", "skipped", "sent", "landed", "reverted", "errors"):
            self.s.setdefault(k, 0)
        self.s.setdefault("sim_best_net_usd", None)
        self.users, self.watch, self.tried = set(), [], {}
        # P60（12-17 18:40 Opus）：試算が全部落ちた借り手は 30 秒ごとに最大 48 回の eth_call を繰り返していた
        # （Arbitrum 16,720・Polygon 28,215 回、sim_ok 0、live レーンの容量切れ 671 回）。落ちるたびに待ちを倍（30 秒→最大 1 時間）。
        self.wait = {}
        self.big = set()      # 一部だけ返す形で試した借り手（待ちの上限が短い）
        self.rereads = 0      # このブロックで、あと何回 見張りを読み直してよいか（古い答えだったとき）
        self.inflight = {}    # 結果を待っている借り手 → 送る前の待ち
        self.live = {}        # 結果を待っている借り手 → いちばん新しい取引の記録（同じ借り手の前の取引が、後から終わったときに見分ける）
        self._mlock, self._mined = threading.Lock(), (-1, None)      # もう入った番号の数（is_in）：聞いたときのブロックの数, 答え
        self.asked = {}       # 結果を待っている取引 → 受領書を聞き終えたときのブロックの数（await_receipts）
        self.lost = {}        # 取り消された借り手 → (続けて取り消された回数, 次に試してよい時刻)
        self._tl = threading.local()
        self._cur = {"before": None, "sent": False}
        self.busy, self.fell, self._hands, self._jobs = set(), {}, None, set()      # いま試している人／HF が 1 を割った時刻／試すスレッドと仕事
        self.sent_calls = {}  # 結果を待っている清算の中身（batch.py が、それが入った後の状態で次を試すため）
        self._held, self._px, self._stock = {}, (0.0, {}), {}      # 借り手 → (読んだ時刻, 量)／(時刻, 資産の値段)／借りられる在庫
        self.uad = {}         # 割れた人 → 見張りで読んだ借金の合計（USD）
        self.batch = None     # まとめた試算（batch.py）。run() が、使えるチェーンでだけ作る
        self._quotes, self._qlock = {}, threading.Lock()
        self.was = {}         # 値段・チップ・番号・残高の、最後に読めた値 → (聞いた時刻, 値)。ask が書き、answer が使う
        self._prep, self._readying = (None, 0.0), None      # 割れる前の準備（裏のスレッド。最後に始めた分と、始めた時刻）
        self.mids_at = 0.0
        self.mids = []        # 直前のブロックたちの真ん中のチップ（mid_tip の仕事。いまのブロックと 1 つ前に聞いた分）
        self._conf, self._bal, self.head_at = {}, (0.0, None), 0.0      # 借り手 → (読んだ時刻, 使っている資産の並び)／(時刻, 残高)／いまのブロックが見えた時刻
        self.head_no = 0      # いま見えているブロックの番号
        self.back = self.fwd = None
        self.graph_state, self.graph_last = "", ""
        self.last_full = 0
        self._scan = None     # 全体の見直しのスレッド
        self.warm, self.warm_mid, self.warm_gap, self.warm_at, self._warm = [], None, WARM_SEC, 0.0, None
        self.hf = {}          # 見張りの借り手 → 最後に読んだ HF（予備と入れ替える時に比べる）
        self.reserves = None  # asset -> (id, aToken, vDebt, decimals)
        self.bonus = {}       # asset -> (清算の上乗せ込みの倍率, 上乗せのうち Aave が取る割合)
        self.old_pool = False  # v3.3 より古い Pool か（load_reserves が読む）
        self.oracle = None
        # 12-20 live-ops（提案 2026-12-20-flashl2-loop-cadence の案 1、数えるだけ）：1 周の時間・head の飛び・全体の見直しの秒
        self.t_loop, self.t_mc, self.t_gap, self.t_scan = [], [], [], []

    @property
    def _cur(self):
        """いま試している借り手（スレッドごと。12-30：数人を同時に試すので、市場に 1 つだけだと混ざる）"""
        cur = getattr(self._tl, "cur", None)
        if cur is None:
            cur = self._tl.cur = {"before": None, "sent": False}
        return cur

    @_cur.setter
    def _cur(self, v):
        self._tl.cur = v

    # --- 借り手の一覧と見張り（fast_aave_small と同じ考え方） ---
    def seed(self):
        """手元にある借り手（試し打ちが渡した一覧と、前に保存した一覧）を足す。RPC は使わない。"""
        # 12-17 02:15：本番が 01:21 に古い版で起動したまま、この読み込みが動いていなかった（qd-sync の再起動の判定を直した）
        if MODE == "send":     # 試し打ち（paper レーン・サブグラフで数万人）が選んだ見張りの借り手を足す（読むだけ。1 時間以内のものだけ）
            try:
                j = json.loads((HERE / f"watch_{self.n}.json").read_text())
                if time.time() - float(j.get("t", 0)) < 3600:
                    self.users.update(str(u).lower() for u in j.get("users", [])[:WATCH_MAX] + j.get("warm", [])[:WARM_MAX])
                    self.s["seeded_from_dryrun"] = len(j.get("users", []))
                    self.s["borrowers"] = len(self.users)
            except (OSError, ValueError):
                pass
        self.load_saved()

    def collect_borrowers(self, head):
        self.graph_backfill()   # ログの遡りが method_not_supported で例外になっても、サブグラフは先に取る
        self.seed()
        # サブグラフの無い市場は返済・清算の相手も集める（Borrow だけだと借入の少ない古い市場で 0 人になる）
        kinds = [(T_BORROW, 2)] if self.c.get("graph_id") else [(T_BORROW, 2), (T_REPAY, 2), (T_LIQCALL, 3)]

        def add(lo, hi):
            for topic, idx in kinds:
                logs = get_logs(self.n, self.c["pool"], topic, lo, hi)
                if logs and lo < (self.s.get("backfill_seen") or 1 << 60):
                    self.s["backfill_seen"] = lo      # ログが実際に返った、いちばん古い所。backfill_back だけが進むなら、古いログが空で返っている
                for lg in logs:
                    tp = lg.get("topics") or []
                    if len(tp) > idx:
                        self.users.add("0x" + tp[idx][-40:].lower())
        if self.fwd is None:
            self.fwd, self.back = head, head + 1      # back は読み終わったいちばん古いブロック。12-27：前は起点のブロックそのものをどちらからも読んでいなかった
        if head > self.fwd:
            if MODE == "dryrun":      # 12-27：借り手を足す前に数える（前は、サブグラフの無い市場で、今知ったばかりの人まで「前から知っていた」と数えていた）
                self.count_lost(self.fwd + 1, head)
            add(self.fwd + 1, head)
            self.fwd = head
        floor = head - int(BACKFILL_SEC / self.c["block_sec"])
        for _ in range(20):
            if self.back <= floor:
                break
            lo = max(floor, self.back - self.c["log_chunk"])
            add(lo, self.back - 1)
            self.back = lo
            self.save()
        self.s["borrowers"] = len(self.users)
        self.s["backfill_back"] = self.back
        self.save()

    # 12-20 live-ops（meta の依頼）：他人に取られた清算を、見張りにいた（読み遅れ）／借り手の表だけにいた／いなかった（母数不足）に分けて数える。
    # 試し打ち（paper レーン）だけで数える。live レーンには読みを足さない。
    def count_lost(self, lo, hi):
        try:
            logs = get_logs(self.n, self.c["pool"], T_LIQCALL, lo, hi)
        except Exception:  # noqa: BLE001  数えられなくても本体は止めない
            return
        watch = set(self.watch)
        lost = self.s.setdefault("lost_liq", {"watched": 0, "known": 0, "unknown": 0})
        for lg in logs:
            tp = lg.get("topics") or []
            if len(tp) < 4:
                continue
            u = "0x" + tp[3][-40:].lower()
            k = "watched" if u in watch else ("known" if u in self.users else "unknown")
            lost[k] += 1
            self.users.add(u)
            if k == "watched":
                self.s["lost_liq_last_watched"] = {"user": u, "tx": lg.get("transactionHash"), "block": lg.get("blockNumber")}

    # 12-18 16:00：集めた借り手とさかのぼった位置をファイルに残し、再起動しても続きから（前は再起動のたびに最初から）
    def _saved_path(self):
        return HERE / f"users_{MODE}_{self.n}.json"

    def load_saved(self):
        if getattr(self, "_loaded", False):
            return
        self._loaded = True
        try:
            j = json.loads(self._saved_path().read_text())
            self.users.update(str(u).lower() for u in j.get("users", []))
            if j.get("back") is not None and j.get("fwd") is not None:
                self.back, self.fwd = int(j["back"]), int(j["fwd"])
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            self._saved_path().write_text(json.dumps({"t": time.time(), "back": self.back, "fwd": self.fwd,
                                                      "users": sorted(self.users)[:100000]}))
        except OSError:
            pass

    def graph_backfill(self):
        if not GRAPH_API_KEY or not self.c.get("graph_id") or self.graph_state == "done":
            self.s["graph"] = self.graph_state or ("no_key:" + os.environ.get("GRAPH_KEY_SRC", "unset"))
            return
        url = f"https://gateway.thegraph.com/api/{GRAPH_API_KEY}/subgraphs/id/{self.c['graph_id']}"
        q = "query($last:String!){users(first:1000,orderBy:id,where:{id_gt:$last,borrowedReservesCount_gt:0}){id}}"
        try:
            for _ in range(GRAPH_PAGES_PER_CYCLE):
                j = requests.post(url, json={"query": q, "variables": {"last": self.graph_last}}, timeout=60).json()
                if "errors" in j or "data" not in j:
                    raise RuntimeError(str(j.get("errors") or j)[:200])
                users = j["data"]["users"]
                for u in users:
                    self.users.add(u["id"].lower())
                if len(users) < 1000:
                    self.graph_state = "done"
                    break
                self.graph_last = users[-1]["id"]
                self.graph_state = "running"
                time.sleep(0.5)
        except Exception as e:  # noqa: BLE001
            self.s["graph_error"] = str(e).replace(GRAPH_API_KEY, "***")[:200]
        self.s["graph"] = self.graph_state

    kept = {}      # 使わなかった見直しで読めた分 {借り手: (読んだ時刻, 結果)}。1 回で 8 割読めたら空に戻す

    def read_all(self, calls, strict=True):
        """全体の見直し用の読み取り。CHUNK ごとに読み、混雑などで落ちた分だけ間をあけて読み直す（2 回まで）。最後まで読めない分は None。
        12-23 18:50：Polygon は 45,246 人＝約 300 回に分けて読み、1 回でも「no capacity」や時間切れだと全体を捨てていた。
        そのため見張りの一覧が 87 分更新されず（1 回の失敗が 1% でも、全部通るのは 5%）、本番に古い一覧を渡していた。"""
        parts, out = [calls[i:i + CHUNK] for i in range(0, len(calls), CHUNK)], {}
        for wait in (0, *SCAN_RETRY_WAITS):
            left = [i for i in range(len(parts)) if i not in out]
            if not left:
                break
            time.sleep(wait)
            fails = 0
            for i in left:
                try:
                    out[i] = multicall(self.n, parts[i])
                    fails = 0
                except (RuntimeError, requests.exceptions.RequestException) as e:
                    self._error(e)
                    fails += 1
                    if fails >= SCAN_GIVE_UP:      # 続けて落ちる＝いまは提供元が居ない。間をあけてから残りを読む
                        break
        missed = len(parts) - len(out)
        self.s["scan_missed"] = missed
        if strict and missed > len(parts) * SCAN_MISS_MAX:
            raise RuntimeError(f"全体の見直し：{len(parts)} 回のうち {missed} 回が読めない")
        return [x for i, p in enumerate(parts) for x in (out.get(i) or [None] * len(p))]

    def carry_over(self, users, res):
        """12-25 meta（P236）：arbitrum は 1 回の見直しに 20〜40 分かかり、2 割より多く読めないと、読めた分も全部捨てていた（一覧が 5 時間止まった）。
        読めた分を SCAN_KEEP_SEC の間だけ持ち越し、合わせて 8 割そろったら使う。試し打ち（本番に渡す候補の一覧を作るだけ）だけで動かす。
        候補の HF は本番が自分で読み直すので、少し古い読みが混ざっても送る判断には入らない。"""
        now = time.time()
        got = {u: v for u, v in self.kept.items() if now - v[0] <= SCAN_KEEP_SEC}
        self.s["scan_carried"] = sum(1 for u, r in zip(users, res) if r is None and u in got)
        got.update((u, (now, r)) for u, r in zip(users, res) if r is not None)
        lack = sum(1 for u in users if u not in got)
        if lack > len(users) * SCAN_MISS_MAX:
            self.kept = got
            raise RuntimeError(f"全体の見直し：{len(users)} 人のうち {lack} 人が読めない（読めた分は次の回に持ち越す）")
        # 12-26 meta（P236 の続き）：この回だけでは足りず、持ち越しでそろった時は、読めた分を捨てずに次の回も使う（SCAN_KEEP_SEC まで）。
        # 捨てると次の回はまた 0 からで、arbitrum では一覧を書けるのが 3〜4 回に 1 回（約 90 分に 1 回）になる。
        self.kept = got if sum(1 for r in res if r is None) > len(users) * SCAN_MISS_MAX else {}
        return [got[u][1] if u in got else None for u in users]

    def full_scan(self):
        zombies, seen = 0, 0.0
        users = list(self.users)
        dry = MODE == "dryrun"
        if dry:
            users.sort(key=lambda u: self.kept.get(u, (0,))[0])      # まだ読めていない人、読みが古い人から読む
        res = self.read_all([(self.c["pool"], S_UAD + encode(["address"], [u])) for u in users], strict=not dry)
        if dry:
            res = self.carry_over(users, res)
        w, warm, small, mid = [], [], set(), set()
        keep = set(self.watch)
        for u, r in zip(users, res):
            if r is None and u in keep:      # 今回読めなかった人：前の見張りに居たなら残す（読めないうちに外さない）
                w.append((u, 1.0))
            if r is None or not r[0]:
                continue
            b = r[1]
            coll, debt, _, lt, _, hf = decode(["uint256"] * 6, b[:192])
            if debt == 0:
                self.users.discard(u)
                self.kept.pop(u, None)      # 残すと、また借りて表に戻った人を、古い「借金なし」の読みでもう一度外してしまう
                continue
            if is_zombie(coll, lt):
                zombies += 1
                continue
            seen += debt / 1e8
            if hf / 1e18 <= WATCH_HF and DEBT_MIN <= debt / 1e8 <= DEBT_MAX:
                w.append((u, hf / 1e18))
                if debt / 1e8 < SMALL_USD and hf / 1e18 > SMALL_HF:
                    small.add(u)
                if debt / 1e8 >= WARM_MIN_USD:
                    mid.add(u)
            elif WATCH_HF < hf / 1e18 <= WARM_HF and debt / 1e8 >= WARM_MIN_USD:
                warm.append((u, hf / 1e18))
        self.s["zombies_skipped"] = zombies
        self.s["debt_seen_usd"] = round(seen)     # プールの借金の合計と比べて、知らない借り手がどれだけ居るかを見る
        order = [u for u, _ in watch_order(w)]
        self.s["watch_over"], self.s["watch_small"] = max(0, len(order) - WATCH_MAX), len(small)
        if len(order) > WATCH_MAX:      # 枠が足りない（Arbitrum・Base は 200 人で頭打ち）：小さくて遠い人を後ろへ回す
            order = [u for u in order if u not in small] + [u for u in order if u in small]
        self.watch = order[:WATCH_MAX]
        over = [u for u in order[WATCH_MAX:] if u in mid][:WARM_MAX // 2]      # 12-27：枠からこぼれた人のうち、借金が予備の下限以上の人は予備で見る（前はどちらにも入らなかった）
        self.warm = (over + [u for u, _ in sorted(warm, key=lambda x: x[1])])[:WARM_MAX]
        self.hf = dict(w)
        self.s["warm"] = len(self.warm)
        if MODE == "dryrun":   # 12-17 01:25：本番（send）は live レーンで借り手を集められないので、試し打ちの見張りを渡す
            try:
                (HERE / f"watch_{self.n}.json").write_text(json.dumps({"t": time.time(), "users": self.watch, "warm": self.warm}))
            except OSError:
                pass
        self.s["watching"] = len(self.watch)

    def due_by_interest(self):
        """担保と借入が同じ 1 つの通貨の人（値段では割れず、利息だけで割れる）と、今の金利で割れる時刻を stats に出す。
        数えるだけ：送信・見張りの判断には使わない（notes/fb/2026-12-23-0357-interest-due.md）。試し打ち（paper レーン）だけで動かす。"""
        us = list(self.watch)
        if not us or self.reserves is None:
            return
        pool, by_id = self.c["pool"], {v[0]: a for a, v in self.reserves.items()}
        same = []
        for u, (ok, b) in zip(us, multicall(self.n, [(pool, S_UCONF + encode(["address"], [u])) for u in us])):
            cfg = int.from_bytes(b[:32], "big") if ok else 0
            debt, coll = ({i for i in by_id if cfg >> (2 * i + k) & 1} for k in (0, 1))
            if len(debt) == 1 and debt == coll:
                same.append((u, by_id[debt.pop()]))
        rows, now = [], int(time.time())
        if same:
            data = "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(pool, S_UAD + encode(["address"], [u])) for u, _ in same]])).hex()
            got = [decode(["(bool,bytes)[]"], bytes.fromhex(rpc(self.n, "eth_call", [{"to": MULTICALL3, "data": data}, "latest", *more])[2:]))[0]
                   for more in ((), ({}, {"time": hex(now + DUE_DAYS * 86400)}))]
            for (u, asset), (ok0, b0), (ok1, b1) in zip(same, *got):
                if not (ok0 and ok1):
                    continue
                debt, h0, h1 = int.from_bytes(b0[32:64], "big") / 1e8, *(int.from_bytes(b[160:192], "big") / 1e18 for b in (b0, b1))
                if h0 >= 1 > h0 - (h0 - h1) * 90 / DUE_DAYS and h1 < h0:      # 90 日以内に割れる人だけ（h1 が同じ＝時刻を進められない提供元）
                    rows.append({"user": u, "asset": asset, "debt_usd": round(debt, 2), "hf": round(h0, 8), "due_at": int(now + (h0 - 1) / (h0 - h1) * DUE_DAYS * 86400)})
        self.s["interest_same"] = len(same)
        self.s["interest_due"] = sorted(rows, key=lambda x: x["due_at"])[:20]

    def read_warm(self):
        """全体の見直しの間に、HF が WATCH_HF まで下がった人を見張りに足す。裏のスレッドで動く（見張りを止めない）。"""
        TAG.v = "latest"
        try:
            t0, warm = time.time(), list(self.warm)
            hfs, near = [], []
            for u, (ok, b) in zip(warm, multicall(self.n, [(self.c["pool"], S_UAD + encode(["address"], [u])) for u in warm])):
                if not ok:
                    continue
                _, debt, _, _, _, hf = decode(["uint256"] * 6, b[:192])
                if debt:
                    hfs.append(hf / 1e18)
                    if hf <= WATCH_HF * 1e18:
                        near.append((u, hf / 1e18))
            mid = sorted(hfs)[len(hfs) // 2] if hfs else None
            moved = mid is not None and self.warm_mid is not None and abs(mid / self.warm_mid - 1) > WARM_MOVE
            came = 0
            if near:
                have = set(self.watch)
                pool = [u for u, _ in sorted(near, key=lambda x: x[1]) if u not in have] + self.watch
                if len(pool) > WATCH_MAX:      # 入りきらない：いま HF が 1 に近い順に選ぶ（見張りの中でまだ読めていない人は残す側）
                    hf_now = {**self.hf, **dict(near)}
                    pool = [u for u, _ in watch_order([(u, hf_now.get(u, 1.0)) for u in pool])]
                self.watch, over = pool[:WATCH_MAX], pool[WATCH_MAX:]
                # 12-27：入らなかった人は予備に残す。前は条件に合った全員を予備から消し、見張りから押し出された人も戻さなかったので、次の全体の見直し（10 分後）まで誰も見ていなかった
                skip = {*self.watch, *over}
                self.warm = (over + [u for u in self.warm if u not in skip])[:WARM_MAX]
                came = sum(1 for u in self.watch if u not in have)
                self.s["warm_promoted"] = self.s.get("warm_promoted", 0) + came
                self.s["watching"] = len(self.watch)
            self.warm_mid, self.warm_gap = mid, WARM_FAST_SEC if moved or came else WARM_SEC
            self.s["warm_sec"] = round(time.time() - t0, 2)
        except Exception as e:  # noqa: BLE001
            self._error(e)

    def load_reserves(self):
        assets = decode(["address[]"], call(self.n, self.c["pool"], S_RESERVES))[0]
        res = multicall(self.n, [(self.c["pool"], S_RDATA + encode(["address"], [a])) for a in assets]
                        + [(a, S_DEC) for a in assets])
        info = {}
        for i, a in enumerate(assets):
            ok, b = res[i]
            okd, bd = res[len(assets) + i]
            if not (ok and okd):
                continue
            w = decode(["uint256"] * 15, b[:480])
            self.bonus[a.lower()] = ((w[0] >> 32 & 0xffff) / 1e4, (w[0] >> 152 & 0xffff) / 1e4)
            info[a.lower()] = (w[7], "0x" + w[8].to_bytes(32, "big")[-20:].hex(), "0x" + w[10].to_bytes(32, "big")[-20:].hex(),
                               decode(["uint8"], bd)[0])
        try:
            self.old_pool = decode(["uint256"], call(self.n, self.c["pool"], S_REV))[0] < HALF_ONLY_BELOW_REV
        except Exception:  # noqa: BLE001  読めなければ今までの動き
            self.old_pool = False
        self.s["old_pool"] = self.old_pool
        prov = decode(["address"], call(self.n, self.c["pool"], S_PROVIDER))[0]
        self.oracle = decode(["address"], call(self.n, prov, S_ORACLE))[0]
        self.reserves = info      # 最後に入れる（別のスレッドは reserves があれば oracle もあるとみなす）

    def read_conf(self, users):
        """借り手がどの資産を担保・借入にしているか（getUserConfiguration）をまとめて読む。CONF_SEC の間は使い回す。"""
        need = [u for u in users if time.time() - self._conf.get(u, (0.0,))[0] > CONF_SEC]
        if not need:
            return
        for u, (ok, b) in zip(need, multicall(self.n, [(self.c["pool"], S_UCONF + encode(["address"], [u])) for u in need], par=True)):
            cfg = int.from_bytes(b[:32], "big") if ok else 0
            self._conf[u] = (time.time() if ok else 0.0, [(a, t, dec, side) for side in (0, 1) for a, (rid, atok, vdebt, dec) in self.reserves.items()
                                                          if cfg >> (2 * rid + side) & 1 for t in (vdebt if side == 0 else atok,)])

    def read_held(self, users):
        """借り手ごとの、借入と担保の量をまとめて読む（値段は別。ブロックごとに read_watch が読む）。"""
        self.read_conf(users)
        who, calls = [], []
        for u in users:
            rows = self._conf.get(u, (0.0, []))[1]
            if rows:
                who.append((u, len(calls), rows))
                calls += [(t, S_BAL + encode(["address"], [u])) for _, t, _, _ in rows]
        got, now = self.many(calls) if calls else [], time.time()
        for u, i, rows in who:
            part = got[i:i + len(rows)]
            if all(ok and len(b) >= 32 for ok, b in part):
                self._held[u] = (now, [(a, int.from_bytes(b[:32], "big"), dec, side) for (a, _, dec, side), (_, b) in zip(rows, part)])

    def many(self, calls):
        """まとめ読み。まとめて試算できるチェーンは、いま見えているブロックより古い状態の答えなら聞き直す。"""
        want = self.head_no if self.batch is not None and getattr(TAG, "v", "latest") == "latest" else 0
        try:
            return multicall(self.n, calls, par=True, **({"want": want} if want else {}))
        finally:
            if want:
                self.s["behind"] = BEHIND.get(self.n, 0)

    def px_calls(self):
        """全部の資産の値段と、借りられる在庫を読む呼び出し。"""
        cash = CASH_TOKENS.get(self.n.split("@")[0], set())
        return ([(self.oracle, S_PRICE + encode(["address"], [a])) for a in self.reserves]
                + [(a, S_BAL + encode(["address"], [r[1]])) for a, r in self.reserves.items() if a in cash])

    def take_px(self, got):
        now, cash = time.time(), CASH_TOKENS.get(self.n.split("@")[0], set())
        names = [(0, a) for a in self.reserves] + [(1, a) for a in self.reserves if a in cash]
        px = {}
        for (kind, a), (ok, b) in zip(names, got):
            if ok and len(b) >= 32:
                v = int.from_bytes(b[:32], "big")
                if kind:
                    self._stock[a] = (now, v)
                else:
                    px[a] = v
        self._px = (now, px)

    def held(self, user, same=True):
        """先に読んだ量 × いまの値段 → (借入, 担保)。どちらかが古ければ None。same：借金の合計が見張りの値と 0.2% より違うとき（ほかの人が一部を清算した・本人が動かした）も None。"""
        (t, rows), (tp, px), now = self._held.get(user, (0.0, None)), self._px, time.time()
        if rows is None or now - t > HELD_MAX_SEC or now - tp > self.c["block_sec"]:
            return None
        out = ([], [])
        for a, n, dec, side in rows:
            out[side].append((a, n, dec, px.get(a, 0), n * px.get(a, 0) / 10 ** dec / 1e8))
        debt, seen = sum(x[4] for x in out[0]), self.uad.get(user)
        if same and seen is not None and abs(debt - seen) > 0.002 * seen:
            return None
        return tuple(sorted(x, key=lambda r: -r[4]) for x in out)

    def stock_of(self, asset):
        """借りられる在庫（まとめて読んだものが 5 秒以内にあれば。無ければ None＝在庫では絞らない）"""
        t, n = self._stock.get(asset.lower(), (0.0, None))
        return n if time.time() - t < 5 else None

    def positions(self, user):
        """借り手の借入と担保を資産ごとに（USD）。最大の借入資産と最大の担保資産を選ぶ。"""
        got = self.held(user)
        if got is not None:      # 12-30：先に読んでおいた量と、見張りと一緒に読んだ値段
            return got
        cfg = decode(["uint256"], call(self.n, self.c["pool"], S_UCONF + encode(["address"], [user])))[0]
        borrowed, colls = [], []
        for a, (rid, atok, vdebt, dec) in self.reserves.items():
            if cfg >> (2 * rid) & 1:
                borrowed.append((a, vdebt, dec))
            if cfg >> (2 * rid + 1) & 1:
                colls.append((a, atok, dec))
        calls = [(t, S_BAL + encode(["address"], [user])) for _, t, _ in borrowed + colls]
        calls += [(self.oracle, S_PRICE + encode(["address"], [a])) for a, _, _ in borrowed + colls]
        res = multicall(self.n, calls)
        k = len(borrowed + colls)
        rows = []
        for i, (a, _, dec) in enumerate(borrowed + colls):
            bal = decode(["uint256"], res[i][1])[0] if res[i][0] else 0
            px = decode(["uint256"], res[k + i][1])[0] if res[k + i][0] else 0
            rows.append((a, bal, dec, px, bal * px / 10 ** dec / 1e8))
        debts = sorted(rows[:len(borrowed)], key=lambda r: -r[4])
        cols = sorted(rows[len(borrowed):], key=lambda r: -r[4])
        return debts, cols

    def native_usd(self):
        return decode(["uint256"], call(self.n, self.oracle, S_PRICE + encode(["address"], [self.c["wnative"]])))[0] / 1e8

    def simulate(self, user):
        """同じトランザクションの eth_call（試し打ちは仮のアドレス、本番はデプロイ済みの契約）。最良の組み合わせを返す。"""
        if self.reserves is None:
            self.load_reserves()
        if self.batch is not None:      # 12-30：まとめて試算する。聞けなかったときだけ、下の前のやり方（1 本ずつ）で試す
            done, best = self.batch.simulate(user)
            if done:
                return best
        debts, cols = self.positions(user)
        if not debts or not cols:
            return None
        # 12-27：換金できる借入のうち最大のものを先頭に。前は、いちばん大きい借入が換金できない資産だと、試算が通っても送る所で必ず見送りになり、次に大きい借入を試さなかった
        cash = CASH_TOKENS.get(self.n.split("@")[0], set())
        i = next((i for i, d in enumerate(debts) if d[0].lower() in cash and d[4] > 0), 0)
        debts = [debts[i]] + debts[:i] + debts[i + 1:]
        if debts[0][4] >= PARTIAL_MIN_USD:
            self.big.add(user)
            return self.simulate_partial(user, debts, cols)
        self.big.discard(user)
        d_asset, d_bal, d_dec, d_px, _ = debts[0]
        # P36（12-15 10:20 Opus）：Arbitrum の InvalidBurnAmount 2,263 件は担保 0 ドルの借り手（見本 0x04511e23… 借入 21 ドル・WETH 担保 0）
        # への試し＝不良債権で、担保を受け取れずに必ず落ちる。半分の返済分の担保も無い借り手は試さない（送信にも使わない）。
        # P36（12-15 11:20 Opus 4 回目）：最大の担保だけを試すと、スワップの直のプールが無い担保（見本 Polygon DPI 0x8595…→USDT）で
        # full:nodata・Error(string) になり先へ進めない。返済の半分×1.05 以上ある担保を大きい順に 3 つまで試す。
        coll_opts = [c for c in cols[:3] if c[4] >= debts[0][4] * 0.5 * 1.05]
        if not coll_opts:
            self.s["skipped"] += 1
            self.s["skip_no_coll"] = self.s.get("skip_no_coll", 0) + 1
            return None
        # Aave v3.3：清算後に残る借入が 1,000 ドル未満なら MustNotLeaveDust（half:MustNotLeaveDust Polygon 1,159・Arbitrum 508）。
        # 借入 2,000 ドル未満では半分の返済は必ず落ちるので試さない（RPC の節約、送信の判断は変わらない）。
        kinds = [("full", d_bal + d_bal // 1000 + 1)]
        if debts[0][4] >= 2000 or self.old_pool:      # 古い Pool の小口は、全額だと売りの最低額（全額＋手数料）に届かず必ず取り消しになる
            kinds.append(("half", d_bal // 2))
        else:
            self.s["skip_half_dust"] = self.s.get("skip_half_dust", 0) + 1
        override = dry_override(self.c) if MODE != "send" else None
        best = None
        # Aave v3.3：小口は全額の清算が必要なことがある（残りが小さすぎると MustNotLeaveDust）→ 全額と半分の両方を試す
        # P36 10:20：full の MustNotLeaveDust（Polygon 413）は読んだ借入額が eth_call 時点より少ない（中継のキャッシュ・利息）疑い。
        # 0.1% 多く渡す（Aave は実際の借入額で止め、余りはフラッシュローンの返済に回る）。
        # 12-22（速さ）：同じ担保・同じ量の経路を並べて試す（前は 1 本ずつ。経路は最大 16 本）。直のプールで 1 本も通らなければ 2 段の経路。
        # 担保と量の順番は前と同じ。本番は最初に通った組の中でいちばん利益の大きい経路で送る
        for c_asset, _, _, _, _ in coll_opts:
            for kind, amount in kinds:
                rs = routes(c_asset, d_asset, self.c, self.n) + usdt_routes(c_asset, d_asset, self.n)
                for group in ([r for r in rs if not r[0].startswith("hop")], [r for r in rs if r[0].startswith("hop")]):
                    jobs = [(fee, path, submit(self._try, liq_data(c_asset, d_asset, user, amount, path, 0), override)) for fee, path in group]
                    hit = False
                    for fee, path, job in jobs:
                        ret, err = job.result()
                        if err is not None:
                            self._note_revert(err, kind, user, debts, cols, d_asset, d_bal, c_asset, fee)
                            continue
                        hit = True
                        profit = decode(["uint256"], ret)[0]
                        usd = profit * d_px / 10 ** d_dec / 1e8
                        if fee.startswith("hop"):
                            self.s["sim_ok_hop"] = self.s.get("sim_ok_hop", 0) + 1
                        if best is None or usd > best["profit_usd"]:
                            best = {"collateral": c_asset, "debt": d_asset, "amount": amount, "fee": fee, "path": path.hex(), "profit": profit,
                                    "profit_usd": round(usd, 6), "debt_price": d_px, "debt_dec": d_dec}
                    if hit and self.worth(best["profit_usd"]):
                        break      # 直のプールで通っていれば 2 段は試さない。12-27：通っても利益がガス代に届かないときは、2 段の道も試す（前はそこでやめて見送っていた）
                if best is not None and MODE == "send":
                    return best
            if best is not None:
                break              # 前の担保で通った組み合わせがあれば次の担保は試さない
        if best is None and debts[0][4] >= 2000 and self.lend_cash(d_asset) < d_bal // 2:
            # 12-25：借りる元（同じ Pool）の在庫が半分より少ないと、全額も半分も借りられない。在庫の範囲で一部だけ返す
            self.big.add(user)
            return self.simulate_partial(user, debts, cols)
        return best

    def worth(self, usd):
        """試算の利益が、送る時に数えるガス代の見込みを超えているか。ガス代がまだ読めないときは True（道を増やさない）。"""
        q = self._quotes
        try:
            base, tip = int(q["blk"].result()["baseFeePerGas"], 16), q["tip"].result()
            return usd > WORTH_GAS * (base * 2 + tip) / 1e18 * q["native"].result() + self.c["l1_fee_usd"] + SAFETY_USD
        except Exception:  # noqa: BLE001
            return True

    def lend_cash(self, asset):
        """Pool に残っている在庫（フラッシュローンで借りられる量）。読めなければ上限なし（今までの動き）とみなす。"""
        try:
            return decode(["uint256"], call(self.n, asset, S_BAL + encode(["address"], [self.reserves[asset.lower()][1]])))[0]
        except Exception:  # noqa: BLE001
            return 1 << 255

    def simulate_partial(self, user, debts, cols):
        """借金が大きい借り手：小さい額（PROBE_USD）で全部の道を試し、通った道の良い順に、額を増やして試す。いちばん利益の大きい組を返す。
        小さい額で 1 本も通らない担保は、額を増やしても値が滑るだけなので試さない（前は全額と半分で最大 32 回試していた）。
        一部だけ返すので、残る借入は必ず 1,000 ドルを超える（MustNotLeaveDust にならない）。損の上限は前と同じ（取り消し＝ガス代だけ）。"""
        cash = CASH_TOKENS.get(self.n.split("@")[0], set())
        d_asset, d_bal, d_dec, d_px, d_usd = next((d for d in debts if d[0].lower() in cash and d[4] >= PARTIAL_MIN_USD), debts[0])
        override = dry_override(self.c) if MODE != "send" else None
        self.s["partial_users"] = self.s.get("partial_users", 0) + 1

        def run(c_asset, jobs):
            """[(種類, 額, 手数料の名前, 経路)] を並べて試す → 通ったもの"""
            sent, ok = [(j, submit(self._try, liq_data(c_asset, d_asset, user, j[1], j[3], 0), override)) for j in jobs], []
            for (kind, amount, fee, path), job in sent:
                ret, err = job.result()
                if err is not None:
                    self._note_revert(err, kind, user, debts, cols, d_asset, d_bal, c_asset, fee)
                    continue
                profit = decode(["uint256"], ret)[0]
                ok.append({"collateral": c_asset, "debt": d_asset, "amount": amount, "fee": fee, "path": path.hex(), "profit": profit,
                           "profit_usd": round(profit * d_px / 10 ** d_dec / 1e8, 6), "debt_price": d_px, "debt_dec": d_dec, "size": kind})
            return sorted(ok, key=lambda x: -x["profit"])

        def part(usd):
            return int(d_bal * usd / d_usd)
        opts = [c for c in cols[:3] if c[4] >= PROBE_USD * 1.2]
        if not opts:
            self.s["skipped"] += 1
            self.s["skip_no_coll"] = self.s.get("skip_no_coll", 0) + 1
            return None
        cash_job = submit(self.lend_cash, d_asset)      # 道の試算と同時に読む（待ちを足さない）
        for c_asset, _, _, _, c_usd in opts:
            rs = routes(c_asset, d_asset, self.c, self.n) + weth_routes(c_asset, d_asset, self.n) + usdt_routes(c_asset, d_asset, self.n)
            if getattr(self, "dodo", False) is True:      # 12-23 16:00：もう割れている大口も DODO で売る（道は follow.py と同じ表）
                import follow
                p = follow.dodo_path(c_asset, d_asset)
                rs += [("dodo", p)] if p else []
            ok = run(c_asset, [("part", part(PROBE_USD), fee, path) for fee, path in rs])
            cash_left = cash_job.result() * 99 // 100      # 在庫が半分より少ないとき、在庫いっぱいの額も試す
            if not ok and part(DEBT_MIN) <= cash_left < part(PROBE_USD):      # 12-27：在庫が最初の試し（1,000 ドル）より少ないと、借りられずに全部落ちる。在庫の範囲で試し直す
                ok = run(c_asset, [("part", cash_left, fee, path) for fee, path in rs])
                if ok:
                    self.s["partial_ok"] = self.s.get("partial_ok", 0) + 1
                    return ok[0]
            if not ok:
                continue
            sizes = [("part", part(u)) for u in PARTIAL_USD if u <= d_usd / 2 and c_usd >= u * 1.2]
            if part(PROBE_USD) < cash_left < d_bal // 2 and c_usd >= cash_left / d_bal * d_usd * 1.2:
                sizes.append(("part", cash_left))
            if c_usd >= d_usd * 0.5 * 1.05:
                sizes.append(("half", d_bal // 2))
            if c_usd >= d_usd * 1.05:
                sizes.append(("full", d_bal + d_bal // 1000 + 1))
            more = run(c_asset, [(k, a, x["fee"], bytes.fromhex(x["path"])) for i, x in enumerate(ok) if i < PROBE_KEEP or x["fee"] == "dodo" for k, a in sizes])
            self.s["partial_ok"] = self.s.get("partial_ok", 0) + 1
            return max(ok + more, key=lambda x: x["profit"])
        return None

    def _try(self, data, override):
        """試算 1 回。(戻り値, 失敗の理由) を返す。取引の失敗ではない例外（時間切れなど）はそのまま上げる。"""
        try:
            return call(self.n, self.contract, data, frm=OWNER, override=override, gas=GAS_LIMIT_MAX), None      # 送れる枠より重い道は「成功」にしない（12-23）
        except RuntimeError as e:
            return None, e

    def _note_revert(self, e, kind, user, debts, cols, d_asset, d_bal, c_asset, fee):
        self.s["sim_revert"] += 1
        self.s["last_revert"] = str(e)[:200]
        # P36（12-15 07:20 Opus）：どの試し方で何のエラーかを数える（送信には影響しない）
        m = re.search(r"0x[0-9a-fA-F]{8}", str(e).split("data", 1)[-1])
        sel = m.group(0).lower() if m else "nodata"
        key = f"{kind}:{REVERT_NAMES.get(sel, sel)}"
        rs = self.s.setdefault("revert_by_kind", {})
        rs[key] = rs.get(key, 0) + 1
        # P36（12-15 09:20 Opus）：InvalidBurnAmount が full・half で同数＝額によらない。どの借り手・資産かの見本を残す（送信には影響しない）
        sm = self.s.setdefault("revert_samples", {}).setdefault(key, [])
        if len(sm) < 3 and all(x["user"] != user for x in sm):
            sm.append({"user": user, "debt": d_asset, "debt_bal": str(d_bal), "debt_usd": round(debts[0][4], 2),
                       "coll": c_asset, "coll_usd": round(cols[0][4], 2), "n_debts": len(debts), "n_cols": len(cols),
                       "fee": fee})

    def ask_quotes(self, head):
        """native の値段・ガス・優先手数料を裏で読み始める（12-22：試算と同時に始め、試算が通ったときには揃っているように）。
        12-20（要因 1）：同じブロックの中では使い回す。12-30：get_ready が前のブロックのうちに聞いたものがあれば、それを使う。"""
        with self._qlock:      # 数人を同時に試すとき、同じものを何度も聞かない
            q = self._quotes
            if q.get("head") == head or (q.get("ahead") and time.time() - q["ahead"] < QUOTE_AGE_SEC and not bad_quotes(q)):
                return
            self._quotes = self.new_quotes(head)

    def ask(self, key, fn, *a):
        """裏で聞き始める。読めた値は、使われなくても was に残す（次に口が固まったとき answer が使う）。"""
        at, job = time.time(), submit(fn, *a)

        def keep(j):
            if j.exception() is None and j.result() is not None and at >= self.was.get(key, (0.0, None))[0]:
                self.was[key] = (at, j.result())
        job.add_done_callback(keep)
        return job

    def answer(self, q, key, limit=None):
        """先に聞いた答え。聞いた時から QUOTE_WAIT_SEC 待っても返らない・読めないときは、前に読めた値で進む。前の値が無い・古いときだけ、返るまで（limit 秒まで）待つ。
        12-30：1 つの口が固まると、同時に割れた全員の送信が 2〜8 秒止まっていた（どれも 1 ブロック前の値で足りる）。"""
        at, old = self.was.get(key, (0.0, None))
        if self.batch is None or old is None or time.time() - at > QUOTE_OLD_SEC[key]:
            return q[key].result(limit)
        try:
            got = q[key].result(max(0.0, q.get("t_" + key, 0.0) + QUOTE_WAIT_SEC - time.time()))
        except Exception:  # noqa: BLE001
            got = None
        if got is None:
            self.s["quote_late"] = self.s.get("quote_late", 0) + 1
        return old if got is None else got

    def newest(self, key):
        """聞いてある答えのうち、いま読めているいちばん新しい値（待たない）。古すぎれば None。"""
        at, x = self.was.get(key, (0.0, None))
        return x if time.time() - at < QUOTE_OLD_SEC[key] else None

    def new_quotes(self, head, old=None):
        """値段・番号を聞き始める。old：前に聞いたもの（ゆっくり動くものだけ使い回す）。"""
        now, q = time.time(), {"head": head}
        for k, fn in (("native", self.native_usd), ("tip", self.tip_quote)):
            t = (old or {}).get("t_" + k, 0.0)
            keep = now - t < SLOW_QUOTE_SEC and not bad_quotes({k: old[k]})
            q[k], q["t_" + k] = (old[k], t) if keep else (self.ask(k, fn), now)
        q["blk"], q["t_blk"] = self.ask("blk", rpc, self.n, "eth_getBlockByNumber", ["latest", False]), now
        if self.batch is None or now - self._bal[0] > BAL_AGE_SEC:
            q["bal"], q["t_bal"] = self.ask("bal", self.balance_quote), now
        if MODE == "send" and self.batch is not None:      # 番号も先に聞いておく（前は送る直前に、番号の鍵の中で聞いていた）
            q["nonce"], q["t_nonce"] = self.ask("nonce", rpc, self.n, "eth_getTransactionCount", [OWNER, "pending"]), now
        return q

    def prepare(self, near, tag):
        """割れそうな人・割れた人の量を読み、割れそうな人を先に試す。"""
        TAG.v, now = tag, time.time()
        try:
            self.read_held([u for u in near if now - self._held.get(u, (0.0,))[0] > HELD_SEC])
            self.batch.rehearse([u for u in near if self.hf.get(u, 9.0) >= 1 and u not in self.inflight])
        except Exception as e:  # noqa: BLE001  先に読めなくても、割れた人を見つけたときに読む
            self._error(e)

    def get_ready(self, head):
        """まとめて試算できるチェーンで、割れそうな人・割れた人がいる間だけ：次のブロックで使うもの（値段・番号・量・試算）を、次が来る前の空き時間に用意する。
        前は割れた人を見つけてから、値段・残高・番号・持ち高で 7 回、試算で 2〜3 回聞いていた（中継の速い口は 1 秒 約 12 回）。"""
        near = self.near()
        if self.shelf():
            self.shelf().tend(near)
        if not near:
            return
        with self._qlock:
            self._quotes = {**self.new_quotes(head, self._quotes), "ahead": time.time()}
        if self._readying is None:
            self._readying = ThreadPoolExecutor(3)
        job, at = self._prep
        if job is None or job.done() or time.time() - at > self.c["block_sec"]:      # 見張りは待たせない（12-30：読む口が 8 秒固まると、割れた人に気づくのが 7 秒遅れた）。前の準備は 1 ブロックまで待つ
            self._prep = self._readying.submit(self.prepare, near, getattr(TAG, "v", "latest")), time.time()

    def near(self):
        """見張りの中で、HF が 1 に近い順に READY_MAX 人（HF が READY_HF 未満の人だけ）。"""
        hf = self.hf      # 全員の見直し（別のスレッド）が、途中で入れ替えることがある
        return sorted((u for u in self.watch if hf.get(u, 9.0) < READY_HF), key=lambda u: abs(hf[u] - 1))[:READY_MAX]

    def gas_price_usd(self):
        """1 ガスの見込みの費用（USD。基本料金の 1.125 倍＋標準のチップ）。道を比べるためだけに使う。まだ読めていなければ 0（利益だけで比べる）。"""
        q = self._quotes
        try:
            base, tip = int(self.answer(q, "blk", 0.5)["baseFeePerGas"], 16), self.answer(q, "tip", 0.5)
            return (base * 1.125 + tip) / 1e18 * self.answer(q, "native", 0.5)
        except Exception:  # noqa: BLE001
            return 0.0

    def quotes(self, head):
        self.ask_quotes(head)
        q = self._quotes
        try:
            base, tip = int(self.answer(q, "blk")["baseFeePerGas"], 16), max(self.answer(q, "tip"), self.mid())
            return self.answer(q, "native"), (base, base * 2 + tip, tip)
        except Exception:
            self._quotes = {}      # 読めなかった値は使い回さない
            raise

    def balance(self, q):
        """残高（wei。読めなければ None）。見張りと同じ 1 回で読んだものが新しければ、それを使う。"""
        t, wei = self._bal
        if wei is not None and time.time() - t < BAL_AGE_SEC:
            return wei
        return self.answer(q, "bal") if "bal" in q else self.balance_quote() if self.batch is not None else None

    def balance_quote(self):
        try:
            return int(rpc(self.n, "eth_getBalance", [OWNER, "latest"]), 16)
        except Exception:  # noqa: BLE001
            return None      # 読めなければチップを上げない（標準で送る）

    def tip_quote(self):
        try:
            return int(rpc(self.n, "eth_maxPriorityFeePerGas", []), 16)
        except RuntimeError:
            return 0

    def mid_tip(self):
        """直前のブロックの混み具合：（次のブロックに入れるチップの目安＝下から 30% の線（ガスで数える）の 1.5 倍, 下から 10% の線）。読めなければ (0, 0)＝標準のチップだけで決める。新しいブロックが見えるたびに聞く（tick）。
        12-30：12-03〜05 に清算があったブロックの 74% は満杯で、標準のチップで次のブロックに入れたのは 65%。この値なら 97〜98%。入れない 1 本があると、番号が後の取引も全部止まる。
        前は直前 2 ブロックの真ん中のチップ（96〜97%）で、値段は 2〜9% 高かった。"""
        try:
            for wait_sec in (BEHIND_WAIT[1], None):
                r = rpc(self.n, "eth_feeHistory", ["0x1", "latest", [10, 30]])
                if wait_sec is None or int(r.get("oldestBlock") or "0x7fffffff", 16) >= self.head_no:      # 1 つ前のブロックまでの答えなら、1 回だけ聞き直す
                    lo, x = (int(z, 16) for z in r["reward"][-1])
                    return x * 3 // 2, lo
                time.sleep(wait_sec)
        except Exception:  # noqa: BLE001
            return 0, 0

    def ask_mid(self):
        """混み具合をまだ聞いていなければ、いま聞き始める（tick が聞くのは、割れそうな人が前から見えているときだけ。いきなり割れたとき・動き始めは空）。
        12-30：空のまま標準のチップで出し、12-03 の再現で見込み 2,435 ドルの 1 本が 18 ブロック入れず、後ろの 4 本も止まった。"""
        if not self.mids:
            self.mids, self.mids_at = [submit(self.mid_tip)], time.time()

    def mid(self, i=0, sec=MID_WAIT_SEC):
        """mid_tip の答え（i＝0：目安のチップ、1：10% の線）。いまのブロックで聞いた分を、聞いた時から MID_WAIT_SEC まで待つ。返らなければ・読めなければ、1 つ前で聞いた分（1 つの口が固まっただけで、全員の送信を何秒も止めない）。"""
        jobs = list(self.mids)
        if jobs:
            wait(jobs[:1], timeout=max(0.0, self.mids_at + sec - time.time()))
        return next((x for x in (j.result()[i] for j in jobs if j.done()) if x), 0)

    def is_fresh(self, user):
        """割れてから FRESH_SEC 以内か（12-05 の急落では、割れた後に売り場の値段が追いついて黒字になるまで数ブロックかかった）。
        まとめて試算できるチェーンだけ：1 本ずつ聞くチェーンで毎ブロック試すと、1 人 20〜40 回で中継の枠を使い切る。
        割れたまま誰かが一部を清算したら、そこから数え直す（tick）：12-03〜05 は 3 人が、割れたまま毎ブロックのように計 188 回取られていた。"""
        return self.batch is not None and time.time() - self.fell.get(user, 0.0) < FRESH_SEC

    def wait_of(self, user):
        n = self.wait.get(user, PARTIAL_WAIT if user in self.big else 30)
        return min(n, self.c["block_sec"] * 0.5) if self.is_fresh(user) else n

    def note_lost(self, user, lost):
        """続けて 3 回取り消された人から 2 → 4 → 8 …秒空ける（まとめて試算できるチェーンだけ。ほかは back_off が空ける）。取れたら忘れる。
        12-30：1 回目から 2 秒空けていた間に、12-05 の急落の再現で、次のブロックの 1,248 ドルの清算を逃した。取り消しの費用は 1 回 0.1 ドル未満。"""
        if self.batch is None or not lost:
            self.lost.pop(user, None)
            return
        n = self.lost.get(user, (0, 0.0))[0] + 1
        self.lost[user] = (n, time.time() + min(LOST_MAX_SEC, 2.0 ** (n - 2)) if n > 2 else 0.0)

    def back_off(self, user):
        if self.is_fresh(user):      # 待ちを伸ばすのは、割れてしばらくたってから
            return
        self.wait[user] = min(self.wait_of(user) * 2, 3600 if user not in self.big else PARTIAL_WAIT_MAX if self.batch is None else PARTIAL_WAIT_MANY)

    def handle(self, user, head, **kw):
        """1 人を試す。一部だけ返す借り手は、取れたらすぐ次の分へ進み、取れなければ（見送り・取り消し・届いたか不明）待ちを倍にする。"""
        before = self.wait.get(user)
        self._cur = cur = {"before": before, "sent": False, "many": "asked" in kw}
        try:
            self._handle(user, head, **kw)
        finally:
            if not cur["sent"]:      # 送ったときの続きは、裏で結果を待つ _finish がする
                self._after(user, False, before)

    def _after(self, user, landed, before):
        if user in self.big and user not in self.wait:
            if landed:
                self.tried.pop(user, None)
            else:
                if before is not None:
                    self.wait[user] = before
                self.back_off(user)

    def for_tip(self, bal_wei, profit_usd):
        """チップに使ってよい残高（配る所 shares を通れなかったときだけ使う）。残高を分け合うチェーンの小口（BIG_USD 未満）は 0＝目安の値段のまま出し、次の大きい清算の分を減らさない。
        12-31：前は「8 POL を残す（毎朝の RAIN の分を含む）」。RAIN は 12-24 にやめた。"""
        return 0 if bal_wei is not None and self.n in SHARED and profit_usd < BIG_USD else bal_wei

    def keep(self, profit_usd, price, native, big=0):
        """この人を出すとき、次の大きい人のために残しておく残高（wei）。price：入れる値段（wei）。big：大きい人のときに残すガスの量（見張りの側は 0、follow.py は KEEP_GAS[0]）。"""
        if self.n not in SHARED:
            return 0
        return min(SPARE_WEI, (big if profit_usd >= BIG_USD else KEEP_GAS[not self.fills or profit_usd < FILL_POL * native]) * int(price))

    def caps(self, profit_usd):
        """見込み profit_usd の清算に使う上限の表：ガス価格の上限（BIG_USD 以上は big_caps）と、1 日の損の上限のうち使ってよい分（day_caps）。"""
        return day_caps(big_caps(self.limits, self.n) if profit_usd >= BIG_USD else self.limits, profit_usd)

    def cap_wei(self, big=False):
        return int((big_caps(self.limits, self.n) if big else self.limits).get("max_gas_gwei", {}).get(self.n.split("@")[0], NO_CAP_GWEI) * 1e9)

    def odds(self, price, base, lo=None):
        """この値段（wei）が次のブロックに入る割合。混み具合が読めていなければ 1（目安を信じる）。"""
        lo = self.mid(1) if lo is None else lo
        return enter_odds((price - base * 21 // 20) / lo) if lo else 1.0      # 21/20：満杯のブロックの後、基本料金は 1〜5% 上がる

    def entry(self, big, base, native, free, old=(), most=None):
        """大口に払う値段（wei）と、その値段で出す人の範囲。big：[(見込みの USD, 押さえる枠)]（大きい順）。free：使ってよい残高（wei）。old：置き換える番号が押さえている分（loosened）。most：1 本に使ってよい額（枠 × 値段。wei）。決められなければ (0, 0, 0)＝目安のまま。
        「入る割合（ENTER）× 配れる人の見込みの合計 − ガス代」がいちばん大きい人数と値段を選ぶ。上限（max_gas_gwei）は超えない。
        12-30：前は全員に目安の値段を配り、残りは次の人のために取っておいた。急落のブロックでは、その値段で入れたのは 90% で、入れない 1 本の後ろが全部止まった。目安が上限を超えるときは 1 本も出していなかった。"""
        lo, cap, best = self.mid(1), self.cap_wei(True), (0.0, 0, 0, 0)
        low = base + base // 8 + MIN_TIP
        for i in range(len(big) if lo else 0):      # いちばん大きい人が、どの値段でも残高に入りきらないこともある
            usd = gas = 0
            for k, (p, g) in enumerate(big[i:], i + 1):
                usd, gas = usd + p, gas + g
                top = min(cap, top_price(free, [g for _, g in big[i:k]], [w for _, w in old[:k - i]]), *([most // max(g for _, g in big[i:k])] if most else ()))
                for price in {top, *(max(low, min(top, base * 21 // 20 + int(r * lo))) for r, _ in ENTER)} if top >= low else ():
                    odds = self.odds(price, base, lo)
                    if odds >= ENTER_MIN:
                        best = max(best, (odds * (usd - gas * 0.7 * price / 1e18 * native), price, i, k))      # 0.7：枠のうち、実際に使う分
        return best[1:]

    def loosened(self):
        """次の取引が使う番号の順に → [(その番号で出すのに要る値段, 前の取引が押さえている残高)]（wei）。送れずに空いた番号は (0, 0)。"""
        box = outbox(self.n)
        with box.lock:
            return [(r["fee"] * 11 // 10 + 1, r["wei"]) if r else (0, 0) for _, r in box.turns()]

    def swap(self, box, max_fee, tip, base, pending=0):
        """次に使う番号に、入れないままの自分の取引が残っていて、この取引で置き換えられるか → (控え か None, チップ)。box.lock の中で呼ぶ。
        ノードは、値段（maxFeePerGas）もチップも 1 割以上高くないと、置き換えを受け付けない。送れずに空いた、もっと小さい番号があれば、そちらが先（claim が使う）。"""
        for _, r in box.turns(pending)[:1]:
            more = max(tip, r["tip"] * 11 // 10 + 1) if r else 0
            if r and max_fee * 10 > r["fee"] * 11 and more <= max_fee - base:
                return r, more
        return None, tip

    def shares(self, rows, head):
        """rows [(借り手, 組 か None)] に残高を配る → [(借り手, 組, この人に使ってよい wei)]。None：分けない（表に無いチェーン・残高が読めない）。
        返す並び＝番号の順＝見込みの大きい順で、値段は後ろほど安いか同じ：取引は番号の順にしか入らないので、安い 1 本が先にあると後の人も入れない。
        送らない人：0＝残高が、入れる値段に届かない・次の大きい人の分（KEEP_GAS）に食い込む小口。-1＝利益が、その値段のガス代に足りない（小口は、ほぼ必ず入る値段＝ RAISE 倍で数える）。"""
        good, none = sorted((x for x in rows if x[1]), key=lambda x: -x[1]["profit_usd"]), [(u, None, None) for u, b in rows if not b]
        bal = None
        if good and self.n in SHARED:
            try:
                native, (base, _, tip) = self.quotes(head)
            except Exception:  # noqa: BLE001  ここで止まると全員を出せない：1 回だけ聞き直す
                native, (base, _, tip) = self.quotes(head)
            bal = self.balance(self._quotes)
        if bal is None or native <= 0:
            return [(u, b, None) for u, b in good] + none
        free, cap, cap_big, most = max(0, bal - outbox(self.n).wei), self.cap_wei(), self.cap_wei(True), None
        if cap_big > cap:      # 値段の上限が高い（crash_max_gwei）：1 回・1 日の上限（ドル）に先に当たるので、配るときから数えておく（後で値段を下げられると、入れない 1 本になる）
            usd = lambda x: int(max(0.0, x) * 0.99 / native * 1e18)  # noqa: E731
            most = usd(self.limits.get("x_per_tx_usd", 0) - self.c["l1_fee_usd"]) * 107 // 100
            free = min(free, usd(self.limits.get("n_daily_loss_usd", 0) - (self.ledger.loss_today() if self.ledger else 0.0)))
        need = lambda b: (gas_room(b, self.fills and bal < FILL_BELOW_WEI) if b.get("gas_used") else GAS_LIMIT_MAX) * 107 // 100      # 107：bid が残高の 95% までしか使わない分  # noqa: E731
        floor = base + base // 8 + tip
        sure, old = int(min(cap, floor * RAISE)), self.loosened()
        plan, small, poor, short, rest = [], [], [], [], []

        def put(u, b, gas, price, top, cap=cap):
            """番号を 1 つ配る。後ろの人ほど安いか同じ値段にする。入れないまま残っている番号があれば、先に置き換える：値段は前の 1.1 倍から、前の取引が押さえていた分も、その番号の人だけが使える。"""
            nonlocal free
            least, wei = next(iter(old[len(plan):]), (0, 0))
            price = max(price, least)
            if price > min(cap, plan[-1][3] if plan else cap) or gas * price > min(free + wei, most or free + wei):
                return False
            free -= max(0, gas * price - wei)
            plan.append([u, b, gas, price, max(price, min(top, most // gas) if most else top)])
            return True
        big = [(u, b, need(b)) for u, b in good if b["profit_usd"] >= BIG_USD]
        pay, i, k = self.entry([(b["profit_usd"], g) for _, b, g in big], base, native, free, old, most)
        for n, (u, b, gas) in enumerate(big):
            top = max(floor, min(cap_big, floor + b["profit_usd"] * RAISE_PART / (gas / 1e18 * native)))
            if b["profit_usd"] * 0.8 - SAFETY_USD < gas * (pay or floor) / 1e18 * native:
                poor.append((u, b, -1))
            elif pay and not i <= n < k or not put(u, b, gas, pay or floor, top, cap_big):
                rest.append((u, b, gas, top))
        for u, b, gas, top in rest:      # 残りの残高で払える、もっと安い値段でも入れそうなら続けて出す
            price = min(plan[-1][3] if plan else cap_big, (free + next((w for _, w in old[len(plan):]), 0)) // gas, *([most // gas] if most else ()))
            if not pay or price < base + base // 8 + MIN_TIP or self.odds(price, base) < ENTER_OK or not put(u, b, gas, price, price, cap_big):
                short.append((u, b, 0))
        for u, b in good:
            if b["profit_usd"] >= BIG_USD:
                continue
            gas = need(b)
            if b["profit_usd"] * 0.8 - SAFETY_USD < gas * sure / 1e18 * native:
                poor.append((u, b, -1))
            else:
                small.append((u, b, gas, max(sure, min(cap, floor + b["profit_usd"] * RAISE_PART / (gas / 1e18 * native)))))

        def lift(to, stay):
            """stay（wei）を残せる範囲で、大きい人から値段 to まで上げる。"""
            nonlocal free
            left, last = max(0, free - stay), cap_big
            for x in plan:
                more = min(left, x[2] * max(0, int(min(to, x[4], last)) - x[3]))
                x[3] += more // x[2]
                left, free, last = left - more, free - more, x[3]
        lift(int(min(cap_big, floor * RAISE)), min(SPARE_WEI, KEEP_GAS[0] * floor))      # 入れるだけの値段だと、同じブロックの相手の後ろに並ぶ：次の人の分を残せるなら、大きい人から RAISE 倍まで上げる
        for u, b, gas, top in small:
            price = min(sure, plan[-1][3]) if plan else sure
            if price < floor * RAISE and self.odds(price, base) < ENTER_OK or price < floor and not self.mid(1) or gas * price > free + next((w for _, w in old[len(plan):]), 0) - self.keep(b["profit_usd"], floor, native) or not put(u, b, gas, price, top):
                short.append((u, b, 0))
        lift(cap_big, max(SPARE_WEI, bal // 2))
        return [(u, {**b, "pay_in": price} if price < floor else b, gas * price) for u, b, gas, price, _ in plan] + poor + short + none

    def _handle(self, user, head, best=None, asked=False, share=None, t_detect=None):
        """1 人を試して送る。asked：もう試算してある（best がその答え）。share：この人に使ってよい残高（wei。shares が決めた分）。"""
        t_detect = t_detect or time.time()
        self.s["candidates"] += 1
        if self.reserves is None:
            self.load_reserves()
        self.ask_quotes(head)
        best = best if asked else self.simulate(user)
        if best is None:
            self.back_off(user)
            self.s["backoff_users"] = sum(1 for v in self.wait.values() if v > 30)
            return
        self.wait.pop(user, None)
        self.s["sim_ok"] += 1
        if share is None:
            _, best, share = self.shares([(user, best)], head)[0]
        native, (base, _, tip_std) = self.quotes(head)
        if "pay_in" in best:      # 配る所が、目安より安い値段を選んだ（残高が足りない・上限を超える）
            tip_std = max(0, min(tip_std, best["pay_in"] - base - base // 8))
        q = self._quotes      # 別の人を試しているスレッドが入れ替えても、同じものを見る
        bal_wei = bal_all = self.balance(q)
        if bal_wei is not None:
            bal_wei = max(0, bal_wei - outbox(self.n).wei + next((w for _, w in self.loosened()), 0))      # 結果を待っている取引が使いうる分は残す（この取引が置き換える分は使える）
        cap_gas = 1_200_000 if self.n != "arbitrum" else 2_500_000  # Arbitrum は L1 分もガスに含まれる
        # 12-23 16:00：2 段の道と DODO は 120 万では足りない（12-05 の Polygon の 6 件は 131〜205 万。見積もりなしで送るとガス切れで必ず取り消しになる）
        # 一部だけ返す大きい借金（size が付く）は、直の道でも値が大きく動いてガスが増えるので同じ扱い
        two_step = str(best.get("fee", "")).startswith(("hop", "dodo")) or bool(best.get("size"))
        if self.n == "polygon":
            cap_gas = GAS_LIMIT_MAX      # POL は安い（300 万ガスを 500 gwei で 0.11 ドル）
        elif two_step and self.n.split("@")[0] != "ethereum":
            cap_gas = 2_500_000
        if best.get("gas_used"):      # 12-30：まとめた試算は実際に使うガスも分かる。枠が小さいほど、同じ残高で高い値段を出せる（前の Polygon は 300 万で固定）
            cap_gas = gas_room(best, self.fills and bal_all is not None and bal_all < FILL_BELOW_WEI)
        floor, lim = base + base // 8 + tip_std, self.caps(best["profit_usd"])
        max_fee, tip = bid(self.n, best["profit_usd"], base, tip_std, cap_gas, native, self.c["l1_fee_usd"], lim,
                           self.ledger.loss_today() if self.ledger else 0.0,
                           None if bal_wei is None else self.for_tip(bal_wei, best["profit_usd"]) if share is None else min(share, bal_wei), None if share is None else 1)      # 1：配られた分は使い切ってよい（配る所が決めている）
        if best.get("gas_used") and share is not None and cap_gas * max_fee > share:
            max_fee = fit_fee(max_fee, floor, cap_gas, native, 1e9, share)      # 使うガスは分かっているので、見積もり直さず（1 往復）値段を合わせる
        if share and share > 0 and best["profit_usd"] >= BIG_USD:
            tip = max(tip, max_fee - base)      # 大口は、配られた値段を全部使う（基本料金が上がったときの余裕を残すと、その分だけ入りにくくなる）
        cost_cap = cap_gas * max_fee / 1e18 * native + self.c["l1_fee_usd"]
        net = best["profit_usd"] - cost_cap
        ev = {"chain": self.n, "block": head, "user": user, "t": time.time(), "mode": MODE, **best,
              "gas_cost_cap_usd": round(cost_cap, 6), "net_usd_worst": round(net, 6), "cap_gas": cap_gas, "balance_wei": bal_wei,
              "base_gwei": base / 1e9, "tip_gwei": tip / 1e9, "tip_std_gwei": tip_std / 1e9, "max_fee_gwei": max_fee / 1e9,
              "tag": getattr(TAG, "v", "latest"), "t_detect": t_detect, "balance_all": bal_all}
        if two_step and cap_gas < 2_500_000 and not best.get("gas_used"):      # Ethereum はガスが高く、枠を広げるとチップが下がるので、送る前に実際のガスを見積もる
            ev["need_estimate"] = True
        if net > 0:
            self.s["sim_positive"] += 1
            if self.s["sim_best_net_usd"] is None or net > self.s["sim_best_net_usd"]:
                self.s["sim_best_net_usd"] = round(net, 6)
        if MODE != "send":
            log_event({"event": "dryrun", **ev})
            return
        if share in (0, -1):      # 残高が届かない・ガス代に合わない（shares）：番号を使わない（入れない 1 本があると、後の人も止まるため）
            if share == 0 and floor > self.cap_wei(best["profit_usd"] >= BIG_USD):      # 目安が上限を超えていて、上限ちょうどでも入れそうにない
                self.s["skipped"] += 1
                log_event({"event": "skip_gas_price_over_cap", **ev, "gas": cap_gas})
            elif share == 0:
                self.skip_balance(ev, cap_gas)
            else:
                self.s["skipped"] += 1
                log_event({"event": "skip_unprofitable", **ev, "gas": cap_gas})
            return
        # 12-15 19:34：見送りの判断は、上限の見積もり（ガス 120 万）ではなく、実際の取引の eth_estimateGas で行う（send の中）。
        # 上限の見積もりは小口の利益を消してしまい、拾える清算を逃していた
        why = preflight(0.0, lim, self.ledger, self.n, max_fee, base)
        if why:
            self.s["skipped"] += 1
            log_event({"event": "skip_" + why, **ev})
            return
        self.send(best, ev, max_fee, tip, native)

    def send(self, best, ev, max_fee, tip, native, cur=None, limits=None, private=False):
        if quiet(self.n):
            self.s["skipped"] += 1
            self.s["skip_quiet"] = self.s.get("skip_quiet", 0) + 1
            log_event({"event": "skip_quiet", **ev})
            return
        if best["debt"].lower() not in CASH_TOKENS.get(self.n.split("@")[0], set()):
            self.s["skipped"] += 1
            self.s["skip_not_cash"] = self.s.get("skip_not_cash", 0) + 1
            log_event({"event": "skip_not_cash", **ev})   # 利益が換金できないトークンで残る恐れ
            return
        # 12-23：上限のガス（cap_gas）で数えた費用が 1 回の上限を超えるときは、必ず見送りになるので、実際の見積もりで数え直す
        # （Arbitrum の cap_gas は 250 万。12-05 の基本料金 0.37 gwei でも 約 1.4 ドルになり、利益が何百ドルでも 1 ドルの上限で止まっていた）
        # 12-23 16:30：残高で払えない枠のときも見積もる（ガスの枠を 250 万に広げたので、残高の少ない Base などで送信そのものが断られる）
        gas_max = best.get("gas_max") or GAS_LIMIT_MAX      # 分けて売る組だけ 600 万（follow.py と同じ）
        lim = limits or self.caps(best["profit_usd"])      # limits：利息の清算だけのガス価格の上限
        short = ev.get("balance_wei") is not None and ev["cap_gas"] * max_fee > ev["balance_wei"]
        if short and best.get("gas_used"):      # 一番安い値段でも残高が足りない（まとめた試算でガスは分かっているので、見積もっても同じ）
            self.skip_balance(ev, ev["cap_gas"])
            return
        if best.get("gas_used") or not short and not ev.get("need_estimate") and ev["net_usd_worst"] >= SAFETY_USD and ev["gas_cost_cap_usd"] <= lim.get("x_per_tx_usd", 0):
            # 12-20（要因 1）：ガスの上限（cap_gas）で払っても黒字なら、見積もり（eth_estimateGas）を待たずに上限で送る。
            # 払うのは実際に使ったガスだけ（上限ではない）。損の上限は cap_gas × max_fee で、送る前の判断に入っている
            gas = min(ev["cap_gas"], gas_max)
            cost = ev["gas_cost_cap_usd"]
            self.s["sent_without_estimate"] = self.s.get("sent_without_estimate", 0) + 1
        else:
            data0 = liq_data(best["collateral"], best["debt"], ev["user"], best["amount"], bytes.fromhex(best["path"]), 0)
            est = int(rpc(self.n, "eth_estimateGas", [{"from": OWNER, "to": self.contract, "data": "0x" + data0.hex()}]), 16)
            if est > gas_max:      # 12-27：足りないガスで送れば必ず取り消しになり、ガス代だけを失う
                self.s["skipped"] += 1
                self.s["skip_gas_over"] = self.s.get("skip_gas_over", 0) + 1
                log_event({"event": "skip_gas_over", **ev, "est": est})
                return
            gas = min(int(est * 1.3), gas_max)
            room = min(lim.get("x_per_tx_usd", 0), lim.get("n_daily_loss_usd", 0) - self.ledger.loss_today()) * 0.999 - self.c["l1_fee_usd"]
            if limits is None and ev.get("base_gwei") and (short or ev.get("need_estimate")):      # チップも実際のガスで決め直す（枠で決めた値だと 1 回の上限に当たる）
                max_fee, tip = bid(self.n, best["profit_usd"], int(ev["base_gwei"] * 1e9), int(ev["tip_std_gwei"] * 1e9), gas, native, self.c["l1_fee_usd"],
                                   lim, self.ledger.loss_today(), self.for_tip(ev.get("balance_wei"), best["profit_usd"]))
            if ev.get("base_gwei"):
                max_fee = fit_fee(max_fee, int(ev["base_gwei"] * 1.125e9) + tip, gas, native, room, ev.get("balance_wei"))
            cost = gas * max_fee / 1e18 * native + self.c["l1_fee_usd"]
        if best["profit_usd"] - cost < SAFETY_USD:
            self.s["skipped"] += 1
            log_event({"event": "skip_unprofitable", **ev, "gas": gas, "gas_cost_usd": round(cost, 6)})
            return
        self.s["sim_positive_send"] = self.s.get("sim_positive_send", 0) + 1
        # 最低利益は「試算の 8 割（KEEP_TENTHS の表にあるチェーンはその割合）」と「実際のガスの上限＋余裕」の大きい方（滑りやガスの急変でも赤字にしない）
        need = int((cost + SAFETY_USD) * 1e8 * 10 ** best["debt_dec"] / best["debt_price"]) + 1
        min_profit = min(best["profit"], max(best["profit"] * KEEP_TENTHS.get(self.n, 8) // 10, need))      # 端数の切り上げで、試算の利益を 1 単位超えることがある（必ず取り消しになる）
        data = liq_data(best["collateral"], best["debt"], ev["user"], best["amount"], bytes.fromhex(best["path"]), min_profit)
        why = preflight(cost, lim, self.ledger, self.n, max_fee, 0)
        if why:
            self.s["skipped"] += 1
            log_event({"event": "skip_" + why, **ev, "gas": gas})
            return
        cur = self._cur if cur is None else cur      # interest.py は別のスレッドから呼ぶので、見張りの記録と混ぜない
        box, wei = outbox(self.n), 0 if private else gas * max_fee      # private：同じ番号の取引は 1 本しか入らないので、残高を二重に押さえない
        with box.lock:       # 番号と残高はここで押さえる（同じ番号を使わない）。12-30：署名と送信（約 0.2 秒）は鍵の外で同時にする（前は 1 本ずつで、4 本目が 0.5 秒遅れた）
            pending = self._pending_nonce()
            old, tip = (None, tip) if private else self.swap(box, max_fee, tip, int((ev.get("base_gwei") or 0) * 1e9), pending)
            free = None if ev.get("balance_all") is None else ev["balance_all"] - box.wei + (old["wei"] if old else 0)
            # 12-30：同時に試している別の人が先に送っていれば、その分を引いた残高に合わせる（前は 1 人ずつだったので起きなかった）
            if not private and free is not None and wei > free:
                fee = fit_fee(max_fee, int(ev["base_gwei"] * 1.125e9) + min(tip, int(ev["tip_std_gwei"] * 1e9)), gas, native, 1e9, max(0, free))
                if gas * fee > free or old and fee * 10 <= old["fee"] * 11:
                    self.skip_balance(ev, gas)
                    return
                max_fee, tip, wei = fee, min(tip, fee - int(ev["base_gwei"] * 1e9)), gas * fee
                if old and tip * 10 <= old["tip"] * 11:
                    self.skip_balance(ev, gas)
                    return
            held = cost
            if old:      # 入るのは、同じ番号のどちらか 1 本だけ：損の枠は、大きい方の分だけ押さえる
                held, cost = max(0.0, cost - old["cost"]), max(cost, old["cost"])
            if not self.ledger.hold(held, lim.get("n_daily_loss_usd", 0)):
                self.s["skipped"] += 1
                log_event({"event": "skip_daily_loss_limit", **ev, "gas": gas})
                return
            nonce = old["nonce"] if old else box.next_nonce(pending) if private else box.claim(pending)
            if old:
                box.take(old, wei)
            else:
                box.wei += wei
        tx = {"chainId": self.c["chain_id"], "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee,
              "gas": gas, "to": self.contract, "value": 0, "data": "0x" + data.hex()}
        self.inflight[ev["user"]], self.live[ev["user"]], cur["sent"] = cur["before"], ev, True
        if not private:
            self.sent_calls[ev["user"]] = {"from": OWNER, "to": self.contract, "data": tx["data"], "gas": hex(gas)}
        self.s["inflight_max"] = max(self.s.get("inflight_max", 0), len(self.inflight))
        args = (tx, ev, cost, wei, max_fee, native, min_profit, cur["before"], getattr(TAG, "v", "latest"), private, old, held)
        if self.batch is not None and self._hands is not None and cur.get("many"):      # 何人も続けて送るとき：署名を待たずに次の人へ
            self._hands.submit(self._fire_quiet, *args)
            return None
        return self._fire(*args)

    def fan(self):
        """続けて送るときの、中継への合図：この 1 秒に送っていれば、出す口を FAN か所に絞る。1 本ごとに全部の口へ出すと、中継の 1 秒の枠が送信だけで埋まり、
        次の確認が 1 秒待たされる（12-30：12 人が同時に割れた場面で、後半の人への送信が 0.6 秒遅れた）。"""
        if self.batch is None:
            return {}
        now, self.fired = time.time(), [t for t in getattr(self, "fired", []) if time.time() - t < 1.0]
        self.fired.append(now)
        return {"fan": FAN} if len(self.fired) > 1 else {}

    def _fire_quiet(self, *args):
        try:
            self._fire(*args)
        except Exception as e:  # noqa: BLE001
            self._error(e)

    def _fire(self, tx, ev, cost, wei, max_fee, native, min_profit, before, tag, private=False, old=None, held=None):
        """署名して送り、結果を待つスレッドを始める。送れなければ、押さえた番号・残高・損の枠・借り手を戻す。
        old：同じ番号でこの取引が置き換える、前の取引の控え。held：この取引のために新しく押さえた損の枠（前の取引の分は、受け付けられたら引き継ぐ）"""
        held = cost if held is None else held
        TAG.v, box, raw, user, again = tag, outbox(self.n), None, ev["user"], False
        try:
            try:
                raw = sign_tx(tx, self.signer)
            except Exception:  # noqa: BLE001  番号はもう押さえてある。空くと後の取引が止まるので、1 回だけやり直す
                self.s["sign_again"] = self.s.get("sign_again", 0) + 1
                raw = sign_tx(tx, self.signer)
            h = rpc(self.n, "qd_sendPrivate" if private else "eth_sendRawTransaction", [raw], **self.fan())      # private：取り消しになる取引はブロックに入らない口
        except Exception as e:  # noqa: BLE001
            if raw is None or not maybe_sent(e):        # 署名できない・断られた：出ていない
                with box.lock:
                    if old:                      # 置き換えられなかった：前の取引が、まだその番号で残っている
                        box.untake(old, wei)
                    else:
                        box.wei = max(0, box.wei - wei)
                        if not private:
                            box.settle(tx["nonce"], False, str(e))
                    if raw is not None and not private and used_up(str(e)):      # もう入っていた：後の人が、この番号と、それより前の番号を使わないように
                        box.mined(tx["nonce"])
                self.ledger.release(held)
                self._done(ev, lambda: self._after(user, False, before))
                raise
            # 返事が来ない・もう受け取っている：届いたかもしれないので、番号と損の枠を押さえたまま、出し直して、ハッシュで結果を見る
            self.s["send_unknown"], again = self.s.get("send_unknown", 0) + 1, not private
            self._error(e)
            h = "0x" + kec(bytes.fromhex(raw.removeprefix("0x"))).hex()
        now = None
        if not private:                  # 非公開の口では入らないことがある：番号を使ったことにしない（次の送信が同じ番号で置き換える）
            now = {"nonce": tx["nonce"], "h": h, "fee": max_fee, "tip": tx["maxPriorityFeePerGas"], "wei": wei, "cost": held, "t": time.time(), "ev": ev, "chain": self,
                   "loose": 0, "taken": False, "dead": 0.0, "over": False, "raw": raw, "old": old, "held": held}
            with box.lock:
                if old:
                    box.took(old, wei)
                    old["old"], box.out[tx["nonce"]], old["dead"] = None, (raw, time.time()), time.time()
                    now["cost"], old["cost"] = held + old["cost"], 0.0      # 前の取引がもう終わっていれば 0（自分で返した）
                    self.s["swapped"] = self.s.get("swapped", 0) + 1
                else:
                    box.settle(tx["nonce"], True, raw=raw)
                box.recs[tx["nonce"]] = now
        self.s["cleared" if ev.get("clear") else "sent"] = self.s.get("cleared" if ev.get("clear") else "sent", 0) + 1
        lat = round((time.time() - ev["t_detect"]) * 1000)
        self.s["lat_ms_recent"] = (self.s.get("lat_ms_recent") or [])[-19:] + [lat]   # 気づいてから送るまで（ミリ秒）
        t = threading.Thread(target=self._finish, args=(h, ev, cost, wei, max_fee, native, tag, private, raw, tx["nonce"], again, now), daemon=True)
        try:
            log_event({"event": "clear" if ev.get("clear") else "sent", **ev, "tx": h, "gas": tx["gas"], "min_profit": min_profit, "lat_ms": lat, "nonce": tx["nonce"], **({"instead_of": old["h"]} if old else {})})
        finally:
            t.start()
        return t

    def skip_balance(self, ev, gas):
        self.s["skipped"] += 1
        self.s["skip_balance"] = self.s.get("skip_balance", 0) + 1
        log_event({"event": "skip_balance", **ev, "gas": gas})

    def _pending_nonce(self):
        """提供元が数えた次の番号。このブロックで先に聞いたものが NONCE_AGE_SEC 以内ならそれを使う（それより後に自分やほかのプログラムが出した分は、
        next_nonce が手元の続きと共有の記録（nonce_shared）で足す）。"""
        q = self._quotes
        if "nonce" in q and time.time() - q["t_nonce"] < NONCE_AGE_SEC:
            try:
                return int(self.answer(q, "nonce", 1), 16)
            except Exception:  # noqa: BLE001  聞き直す
                pass
        return int(rpc(self.n, "eth_getTransactionCount", [OWNER, "pending"]), 16)

    def receipt_gaps(self, private=False):
        """受領書を聞く間隔（秒）。12-30：前は送った直後から 0.2 秒おきで、4 本待つと 1 秒 20 回になり、試算の分の口を使い切っていた（Polygon は 1 秒 約 12 回）。
        次のブロックより前には出ないので、最初はブロック 0.6 個分待ち、あとは 0.4 個分おき。まとめて試算できるチェーンは nap が新しいブロックで起こすので、最初は長く。"""
        b = self.c["block_sec"]
        fast = [0.2] * 15 if b < 1 else [b * (0.6 if self.batch is None else 1.2)] + [b * 0.4] * 8
        return fast + [1] * 57 + ([5] * 54 if private else [2] * 270 if self.batch is not None else [])      # 非公開の口は 25 ブロック（約 5 分）試して捨てる。まとめて試算できるチェーンは、番号が入るまで 10 分待つ（_finish）

    def nap(self, sec, seen):
        """sec 秒待つ。まとめて試算できるチェーンは、新しいブロックが見えたらそこで起きる（受領書はブロックと同時に出る）。seen：前に見たブロックの数（None なら起こさない）"""
        if self.batch is None or seen is None:
            return time.sleep(sec)
        end = time.time() + sec
        while (left := end - time.time()) > 0 and self.s["blocks"] == seen:
            time.sleep(min(0.02, left))
        return None

    def is_in(self, nonce):
        """この番号の取引が、もうブロックに入ったか。もう入った番号の数を 1 ブロックに 1 回だけ聞き、待っている全員で使う。読めなければ True（受領書を聞いて確かめる）。
        12-30：前は待っている全員が、新しいブロックのたびに受領書を聞いていた。6〜10 本が入れないまま待つと、いちばん急ぐ見張りの読み取りが遅い口に回り、0.2〜0.4 秒遅れた。"""
        try:
            return nonce <= outbox(self.n).done or self.counted().result() > nonce
        except Exception:  # noqa: BLE001
            return True

    def receipt(self, h, *lane):
        """受領書。まだ無いなら None、読めなければ False。"""
        try:
            return rpc(self.n, "eth_getTransactionReceipt", [h], *lane)
        except Exception:  # noqa: BLE001
            return False

    def in_front(self, nonce):
        """待っている番号の、小さい方から FRONT 番目までか。"""
        box = outbox(self.n)
        with box.lock:
            return nonce in sorted(box.recs)[:FRONT]

    def counted(self):
        """もう入った番号の数を聞く仕事（1 ブロックに 1 つ）。"""
        n = self.s["blocks"]
        with self._mlock:
            if self._mined[0] != n:
                self._mined = (n, submit(self.mined_count))
            return self._mined[1]

    def mined_count(self):
        """もう入った番号の数。1 つ前のブロックの状態の答えかもしれないので、待っている番号が 1 つも入っていなければ、少し待ってもう 1 回だけ聞く。
        12-30：入った番号の控えはここで消す。前は受領書が読めるまで残っていて、混み具合が上がると、もう入った番号を次の人が置き換えようとして断られ続けた。"""
        box = outbox(self.n)
        for wait_sec in (BEHIND_WAIT[1], None):
            n = int(rpc(self.n, "eth_getTransactionCount", [OWNER, "latest"]), 16)
            with box.lock:
                if wait_sec is None or n > min(box.recs, default=0):
                    box.mined(n - 1)
                    return n
            time.sleep(wait_sec)

    def await_receipts(self):
        """出してある取引の受領書を、このブロックの分まで聞き終わるのを少しだけ待つ：着いた人・取り消された人も、同じブロックのうちにもう一度試せる。
        12-30：前は次のブロックまで気づかず、同じ人を 2 ブロックに 1 回しか取れなかった（12-03〜05 の勝者の手取りで数えると、2 ブロックおき 14,210 ドル、毎ブロック 18,126 ドル）。"""
        end = time.time() + RECEIPT_WAIT_SEC
        while time.time() < end and any(n < self.s["blocks"] for n in list(self.asked.values())):
            time.sleep(0.01)

    def push_stuck(self, head):
        """出してから 2 ブロックたっても入っていない取引を、番号の小さい方から STUCK_MAX 本、同じ署名のまま裏で出し直す（毎ブロック 1 回。二重にはならない）。follow.py の分も。
        12-30：待っている 12 本を同時に全部の口へ出し直すと、中継の 1 秒の枠を使い切り、そのブロックの試算の答えが 0.12 → 1.13 秒に遅れていた。先頭だけを全部の口に、残りは FAN か所に出す。"""
        box, old = outbox(self.n), time.time() - STUCK * self.c["block_sec"]
        with box.lock:
            if box.pushed == head:
                return
            box.pushed, late = head, sorted(n for n, (_, t) in box.out.items() if t < old and not (n in box.recs and box.recs[n]["loose"]))[:STUCK_MAX]      # 値段が足りないと分かっている分は、出し直しても入らない
        for i, n in enumerate(late):
            submit(self._push, n, FAN if i else 0)

    def _push(self, nonce, fan):
        """入っていない 1 本を、もう一度出す。「もうある」の断りは気にしない。"""
        box = outbox(self.n)
        raw = box.out.get(nonce, (None,))[0]
        if raw is None or KILL.exists():
            return
        self.s["resent"] = self.s.get("resent", 0) + 1
        try:
            rpc(self.n, "eth_sendRawTransaction", [raw], fan=fan)
        except Exception as e:  # noqa: BLE001
            if used_up(str(e)):      # もう入っている
                with box.lock:
                    box.mined(nonce)

    def _done(self, ev, fn):
        """この取引の分だけ、借り手をもう一度試せるように戻す。同じ借り手を別の取引で出し直していれば、そちらの印には触らない。"""
        user = ev["user"]
        if self.live.get(user) is not ev:
            return
        fn()
        for d in (self.sent_calls, self.inflight, self.live):
            d.pop(user, None)

    def ask_soon(self, head):
        time.sleep(ASK_SOON)
        self.ask_quotes(head)

    def loosen(self, head):
        """前のブロックに入れず、いまの混み具合では次にも入れそうにない自分の取引：借り手をもう一度試せるように戻し、番号は、1 割以上高い次の取引で置き換えてよいことにする（swap）。
        取引は番号の順にしか入らないので、1 本が残ると後ろが全部止まる。前は、同じ値段のまま出し直すだけだった（ガス代の高い日の再現で、5〜10 本・見込み 1,100〜2,900 ドルが止まったままになった）。"""
        box, limit = outbox(self.n), self.head_at - LATE_SEC
        if self.n not in SHARED or self.batch is None:
            return
        late = lambda r: r["chain"] is self and not r["loose"] and not r["taken"] and r["t"] < limit  # noqa: E731
        with box.lock:
            if not any(late(r) for r in box.recs.values()):
                return
        self.ask_quotes(head)
        q, left = self._quotes, lambda: max(0.0, self.head_at + LOOK_SEC - time.time())      # 見張りの本体なので、長くは待たない
        wait([q["blk"], q["tip"], *self.mids[:1]], timeout=left())
        blk, tip = self.newest("blk"), self.newest("tip")
        if blk is None or tip is None:      # 値段が分からない：次のブロックで
            return
        base, tip, lo = int(blk["baseFeePerGas"], 16), max(tip, self.mid(0, LOOK_SEC)), self.mid(1, LOOK_SEC)
        weak = lambda fee: fee * 100 < (base + base // 8 + tip) * 97 or self.odds(fee, base, lo) < ENTER_OK  # noqa: E731
        pick = lambda: [r for r in box.recs.values() if late(r) and weak(r["fee"]) and r["fee"] * 11 // 10 < self.cap_wei(True)]  # noqa: E731
        with box.lock:
            free = pick()
        if free:                 # もう入った番号かもしれない（受領書がまだ読めていないだけ）：入った番号の数を先に確かめる（mined_count が控えを消す）
            wait([self.counted()], timeout=left())
        with box.lock:
            free = pick()
            for r in free:
                r["loose"] = self.s["blocks"]
        for r in free:
            self.asked.pop(r["h"], None)      # 見張りは、この取引の受領書を毎ブロック待たない
            self._done(r["ev"], lambda: self.tried.pop(r["ev"]["user"], None))  # noqa: B023
        self.s["loosened"] = self.s.get("loosened", 0) + len(free)

    def clear_way(self, wave):
        """入れない値段のまま残った番号・送れずに空いた番号の後ろに、入れる値段の取引がある（follow.py の分も）：自分あての 0 円（21,000 ガス）を上限の値段で出して、後ろを通す。
        wave：これから試す人がいる（先にその人たちが使う）。そのときは、前のブロックから残っている番号だけを空ける（空いた番号は、試した後の 2 回目で）。"""
        box = outbox(self.n)
        if self.n not in SHARED or self.batch is None:
            return
        with box.lock:
            last = max([n for n, r in box.recs.items() if not r["loose"]] + [n for n in box.out if n not in box.recs] + list(box.claimed), default=-1)
            jobs = [(n, r) for n, r in box.turns() if n < last and (r["chain"] is self and (not wave or r["loose"] < self.s["blocks"]) if r else not wave)]
            for n, r in jobs:
                if r:
                    r["taken"] = True
                else:
                    box.holes.remove(n)
                    box.claimed.add(n)
        for n, r in jobs:
            submit(self._clear, n, r)

    def _clear(self, nonce, old=None):
        """番号を 1 つ空ける。送れなければ、前の取引の印（無ければ、空いた番号）を戻す。"""
        box, wei, sent = outbox(self.n), 0, False
        try:
            native, (base, _, tip_std) = self.quotes(self.head_no)
            was, cap, lo = old or {"fee": 0, "tip": 0, "cost": 0.0}, self.cap_wei(), self.mid(1)
            fee = min(self.cap_wei(True), max(cap, was["fee"] * 11 // 10 + 1, base * 21 // 20 + 4 * lo if lo else 0))      # ふつうの上限。crash_max_gwei があるときだけ、入れる値段（ENTER の 4 倍＝97%）まで上げる
            wei, usd = CLEAR_GAS * fee, CLEAR_GAS * fee / 1e18 * native
            if fee * 10 <= was["fee"] * 11 or (fee - base) * 10 <= was["tip"] * 11:      # 上限の値段でも、ノードが置き換えを受け付けない：基本料金が下がるのを待つ
                return
            held, cost = max(0.0, usd - was["cost"]), max(usd, was["cost"])
            if native <= 0 or preflight(usd, big_caps(self.limits, self.n), self.ledger, self.n, fee, base) or not self.ledger.hold(held, self.limits.get("n_daily_loss_usd", 0)):
                return
            tx = {"chainId": self.c["chain_id"], "nonce": nonce, "maxPriorityFeePerGas": fee - base, "maxFeePerGas": fee, "gas": CLEAR_GAS, "to": OWNER, "value": 0, "data": "0x"}
            ev = {"chain": self.n, "block": self.head_no, "user": "", "clear": True, "t": time.time(), "t_detect": time.time(), "mode": MODE, "profit_usd": 0.0,
                  "max_fee_gwei": fee / 1e9, "base_gwei": base / 1e9, "tip_std_gwei": tip_std / 1e9}
            with box.lock:
                if old:
                    box.take(old, wei)
                else:
                    box.wei += wei
            sent = True                          # ここから先の後始末は _fire がする
            self._fire(tx, ev, cost, wei, fee, native, 0, None, getattr(TAG, "v", "latest"), False, old, held)
        except Exception as e:  # noqa: BLE001
            self._error(e)
        finally:
            if not sent:
                with box.lock:
                    if old:
                        box.untake(old, 0)
                    else:
                        box.settle(nonce, False)

    def _finish(self, h, ev, cost, wei, max_fee, native, tag, private=False, raw=None, nonce=None, again=False, now=None):
        """裏で受領書を待ち、損益を帳簿に書き、押さえた枠を返す。何が起きても、枠と借り手は必ず戻す。again：送ったときに返事が無かった（返事が来るまで出し直す）。now：この取引の控え（_fire）"""
        TAG.v = tag
        user, landed, booked, rec, said, box = ev["user"], False, False, None, [], outbox(self.n)
        try:
            if again:      # 受領書を聞くのは待たせない（返事だけが無く、もうブロックに入っていることもある）
                threading.Thread(target=lambda: said.append(send_again(self.n, raw, nonce)), daemon=True).start()
            null_at, seen, tries = 0.0, self.s["blocks"], 0
            quick = now is not None and self.batch is not None      # 新しいブロックで起こされるチェーンだけ。ほかは、試算の間は見張りのブロックの数が進まないので、前と同じく毎回受領書を聞く
            if self.batch is not None and not private:
                self.asked[h] = seen
            for i, gap in enumerate(self.receipt_gaps(private)):
                self.nap(gap, seen if i < 9 else None)
                seen = self.s["blocks"]
                if now and box.by.get(nonce, h) != h:      # 同じ番号の別の取引が入った：これは入らないので、費用は 0
                    booked = True
                    log_event({"event": "replaced", "tx": h, "loss_usd": 0.0})
                    return
                if said and isinstance(said[0], str):      # 出し直したら、どの口にも断られた：出ていない
                    booked = True
                    log_event({"event": "send_refused", "tx": h, "why": said[0][:160], "loss_usd": 0.0})
                    return
                small = quick and ev["profit_usd"] < BIG_USD      # 小口は急がない列で聞く（見張りには待たせない）。読めなければ、すぐ本番の列で聞き直す
                front = quick and not small and self.in_front(nonce)      # 次に入る大口：番号の数の答えを待たずに受領書を聞く（着いた人を、同じブロックのうちにもう一度試せるように）
                if front:
                    self.counted()
                    rec = self.receipt(h)
                told = not quick or i % 8 == 7 or not rec and self.is_in(nonce)      # まだ入っていなければ聞かない（8 回に 1 回は、数を信じずに受領書を聞く）
                if small and told and h in self.asked:
                    self.asked[h] = seen
                if told and not rec:
                    rec = small and self.receipt(h, 2, True) or self.receipt(h)
                    null_at = time.time() if rec is None else null_at
                if rec:
                    break
                tries += quick and told
                if tries > GIVE_UP:              # 番号は入ったのに、受領書がずっと読めない
                    break
                if i >= 9:
                    self.asked.pop(h, None)      # ここからは 1 秒おき：見張りは、この取引の答えを毎ブロック待たない
                elif h in self.asked:
                    self.asked[h] = seen
            # 12-27：非公開の口で「入らなかった」と言えるのは、終わりの 1 分に「受領書は無い」と答えがあったときだけ。読めなかっただけなら、下で最悪の額を損に数える
            if not rec and private and time.time() - null_at < 60:      # 入らなかった：ガス代はかからない
                booked = True
                self.s["private_dropped"] = self.s.get("private_dropped", 0) + 1
                log_event({"event": "private_dropped", "tx": h, "loss_usd": 0.0})
                return
            if not rec and now and now["dead"]:      # 置き換えた：最悪の額は、後の取引の方が数える
                booked = True
                log_event({"event": "replaced", "tx": h, "loss_usd": 0.0})
                return
            if not rec:
                # 届いたか分からない：最悪の場合（ガス上限すべて）を損失として数える
                booked = True
                self.ledger.add(loss_usd=cost)
                log_event({"event": "no_receipt", "tx": h, "loss_assumed_usd": cost})
                return
            fee_usd = fee_usd_of(self.n, rec, max_fee, native, self.c["l1_fee_usd"])
            landed = rec["status"] == "0x1"
            if ev.get("clear"):      # 番号を空けただけ
                booked = True
                self.ledger.add(loss_usd=fee_usd)
                log_event({"event": "cleared", "tx": h, "fee_usd": fee_usd})
            elif landed:
                got = received(rec, ev["debt"], OWNER)
                more = gas_added(rec, self.contract)      # 利益のうち、ガス（native）で受け取った分
                self.s["gas_added"] = round(self.s.get("gas_added", 0) + more / 1e18, 3)
                usd = None if got is None else got * ev["debt_price"] / 10 ** ev["debt_dec"] / 1e8 + more / 1e18 * native
                booked = True
                self.s["landed"] += 1
                if usd is None:      # 受け取った額が読めない：見込みを利益に足さない（件数と見込みを別に残す）
                    self.s["unpriced"] = self.s.get("unpriced", 0) + 1
                    self.s["profit_est_usd"] = round(self.s.get("profit_est_usd", 0.0) + ev["profit_usd"] - fee_usd, 6)
                net = -fee_usd if usd is None else usd - fee_usd
                self.ledger.add(loss_usd=max(-net, 0.0), profit_usd=max(net, 0.0), landed=1)      # 12-27：受領書の実際の受け取り（前は送る前の試算の額）
                log_event({"event": "landed", "tx": h, "fee_usd": fee_usd, "profit_usd_est": ev["profit_usd"], "received_usd": usd})
            else:
                booked = True
                self.s["reverted"] += 1
                self.ledger.add(loss_usd=fee_usd, reverted=1)
                log_event({"event": "reverted", "tx": h, "fee_usd": fee_usd})
        except Exception as e:  # noqa: BLE001
            self._error(e)
            if not booked:
                self.ledger.add(loss_usd=cost)
        finally:
            with box.lock:
                if now:                          # 置き換えられた取引：残高と損の枠は、もう次の取引に引き継いである
                    cost, now["cost"], now["over"] = now["cost"], 0.0, True
                    if box.recs.get(nonce) is now:
                        del box.recs[nonce]
                box.wei = max(0, box.wei - (0 if now and now["taken"] else wei))
                if rec and nonce is not None:
                    box.by[nonce] = h
                    box.mined(nonce)
                elif not private:
                    box.drop(nonce, raw)
            self.ledger.release(cost)

            def back():
                if rec or not now and not (said and isinstance(said[0], str)):      # 入らなかった・置き換えた取引は、続けて取り消された回数を変えない
                    self.note_lost(user, booked and not landed and not private)
                self._after(user, landed, self.inflight.get(user))
            self._done(ev, back)
            self.asked.pop(h, None)              # 最後：これを見て、見張りがこの人をもう一度試す

    def check_contract(self):
        """本番：デプロイ済みの契約がこの bot の版（FlashLiquidator.json）と同じか。違えば試算が全部落ちるので stats に出す。"""
        if MODE != "send" or not self.contract:
            return
        try:
            code = rpc(self.n, "eth_getCode", [self.contract, "latest"]).lower()
            if len(code) <= 2:      # 遅れている提供元は空を返すことがある：読めるまで確かめ直す
                raise RuntimeError("empty code")
            self.wide = same_code(code, ART_WIDE)
            self.fills = self.wide or same_code(code, ART_GAS)
            self.dodo = self.fills or same_code(code, ART_DODO)      # 入れ替えるまでは前の版のまま動く（足さないだけ）
            self.split = self.dodo or same_code(code, ART_SPLIT)
            self.s["contract_dodo"], self.s["contract_wide"] = self.dodo, self.wide
            self.s["contract_split"], self.s["contract_outdated"] = self.split, not same_code(code, art_of(self.c))
            self.s.pop("contract_check_error", None)
        except Exception as e:  # noqa: BLE001
            self.s["contract_check_error"] = str(e)[:120]

    def _timing(self, buf, v, key, n=300):
        """直近 n 回の値の p50・p90 を stats に書く（数えるだけ。損の上限・送る前の守りには関わらない）"""
        buf.append(v)
        if len(buf) > n:
            del buf[0]
        xs = sorted(buf)
        self.s[key] = {"p50": round(xs[len(xs) // 2], 1), "p90": round(xs[min(len(xs) - 1, int(len(xs) * 0.9))], 1),
                       "n": len(xs)}

    def scan(self, head):
        """借り手の集め直しと全体の見直し。12-22：7〜53 秒かかり、その間 見張りが止まっていたので別のスレッドで動かす。"""
        TAG.v = "latest"      # 「pending」の窓口は見張りと試算に残す
        t0 = time.time()
        try:
            if self.reserves is None:
                self.load_reserves()      # 見つけたときに読むと送るまでが遅れる
            if MODE == "send" and not self.watch:
                # 12-23：再起動の直後は、ログの取り込み（Polygon で 4 分以上）が終わるまで見張りが 0 人だった。手元の一覧で先に始める
                self.seed()
                if self.users:
                    self.full_scan()
                    self.s["first_watch_sec"] = round(time.time() - t0, 1)
            try:
                self.collect_borrowers(head)
            except Exception as e:  # noqa: BLE001
                # 12-18 16:00：前はここでさかのぼりを捨てていた（self.back = self.fwd）。容量切れなど一時の失敗が多いので、
                # 位置はそのまま残し、次の回（10 分後）に同じ所から続ける
                self.s["backfill_error"] = str(e)[:160]
            if self.users:
                self.full_scan()
                if MODE == "dryrun":
                    try:
                        self.due_by_interest()
                    except Exception as e:  # noqa: BLE001  数えられなくても本体は止めない
                        self.s["interest_error"] = str(e)[:160]
        except Exception as e:  # noqa: BLE001
            self._error(e)
        self._timing(self.t_scan, time.time() - t0, "scan_sec", n=50)

    def _error(self, e):
        self.s["errors"] += 1
        self.s["last_error"] = str(e)[:200]
        self.s["last_error_at"] = int(time.time())

    def read_watch(self, watch):
        """見張りの全員の HF。まとめて試算できるチェーンは、同じ 1 回で残高・資産の値段・借りられる在庫も読む（割れていたら、すぐ試算に入れる）。"""
        t = time.time()
        calls = [(self.c["pool"], S_UAD + encode(["address"], [u])) for u in watch]
        more = [(MULTICALL3, S_ETHBAL + encode(["address"], [OWNER]))] + self.px_calls() if self.batch is not None and self.reserves is not None and self._held else []
        res = self.many(calls + more)
        self._timing(self.t_mc, (time.time() - t) * 1000, "watch_mc_ms")
        if more:
            ok, b = res[len(calls)]
            if ok and len(b) >= 32:
                self._bal = self.was["bal"] = (time.time(), int.from_bytes(b[:32], "big"))
            self.take_px(res[len(calls) + 1:])
        return res[:len(calls)]

    def work(self, users, head):
        """割れた人を大きい順に 1 人ずつ試す。次のブロックが来るころには見張りに戻る（残りの人は新しい状態で選び直す）。"""
        if self.batch is not None:
            return self.work_many(users, head)
        until = time.time() + max(0.2, self.c["block_sec"] - 0.8)
        self.ask_quotes(head)      # ガス価格・残高は、持ち高を読む間に聞いておく
        if self._hands is None:
            self._hands = ThreadPoolExecutor(1)
        for u in users:
            while self.busy or len(self.inflight) >= MAX_INFLIGHT:
                left = until - time.time()
                self._jobs = {j for j in self._jobs if not j.done()}      # 前の周からまだ試している分も待つ
                if left <= 0 or not self._jobs:      # 時間切れか、結果を待っている取引でいっぱい
                    return None
                wait(self._jobs, timeout=left, return_when=FIRST_COMPLETED)
            self.tried[u] = time.time()
            self.busy.add(u)
            self._jobs.add(self._hands.submit(self._handle_one, u, head, getattr(TAG, "v", "latest")))
        wait(self._jobs, timeout=max(0.0, until - time.time()))
        return None

    def work_many(self, users, head):
        """まとめて試算できるチェーン：割れた人を全員まとめて試し、決まった人から残高を分けて続けて送る。
        12-30：4 人ずつ試していた間は、12-05 の急落で 12 人が同時に割れたとき、9 人が 1 ブロック遅れて相手に取られた。終わらない分は裏で続け、見張りに戻る。"""
        self.ask_quotes(head)
        self.ask_mid()
        users = users[:max(0, WAVE_MAX - len(self.inflight) - len(self.busy))]
        if not users:
            return
        for u in users:
            self.tried[u] = time.time()
            self.busy.add(u)
        if self._hands is None:
            self._hands = ThreadPoolExecutor(2 * WAVE_MAX)
        self._jobs = {j for j in self._jobs if not j.done()} | {self._hands.submit(self._many, list(users), head, getattr(TAG, "v", "latest"))}
        wait(self._jobs, timeout=max(0.2, (self.head_at or time.time()) + self.c["block_sec"] - 0.4 - time.time()))

    def reread(self, users):
        """量が分からない・変わった人の持ち高を読み直す。読めなければ、試すときに 1 人ずつ読む。"""
        need = [u for u in users if self.held(u) is None]
        if not need or self.reserves is None:
            return
        try:
            self.read_held(need)
            if any(self.held(u) is None for u in need):      # 値段も古いか、別の提供元の 1 つ前のブロックだった
                self.take_px(self.many(self.px_calls()))
                for u in need:                               # いま両方読んだので、合計が合わなくてもこれを使う
                    self.uad.pop(u, None)
        except Exception as e:  # noqa: BLE001
            self._error(e)

    def _many(self, users, head, tag, cold=False, book=True):
        """users をまとめて試し、決まった人から送る。売り場の帳面が使えれば（book）、だれのどれだけをどこで売るかを手元で決め、全員を続けて入れたとして 1 回で確かめてすぐ送る。
        帳面で決められない人は、前の試算（割れる前に試しておいた分）を同じように確かめる。それも無い人・駄目だった人（cold）は、道と額を探す段から。"""
        TAG.v, t0, left, deaf = tag, time.time(), set(users), set()      # deaf：聞けなかった人。取れる形が無いとは言えないので、待ちを伸ばさずに次のブロックで試す

        def send(rows):
            for u, b, wei in self.shares(rows, head):
                left.discard(u)
                self._handle_one(u, head, tag, best=b, asked=True, t_detect=t0, share=wei)

        def fire(out, waiting):
            good, alone = sorted(((u, b) for u, ok, b in out if ok and b), key=lambda x: -x[1]["profit_usd"]), 0
            for u in sorted((u for u, ok, _ in out if not ok), key=lambda u: -self.uad.get(u, 0.0)):      # 聞けなかった：前のやり方で 1 人ずつ。多いと口の枠を使い切るので ALONE_MAX 人まで
                if alone < ALONE_MAX:
                    alone += 1
                    left.discard(u)
                    self._hands.submit(self._handle_one, u, head, tag)
            if len(good) > 1:                         # 同じ回に何人も決まった：続けて入れたとして確かめてから
                good = [(u, None) for u in chained([u for u, _ in good]) if u not in deaf]
            send(good + [(u, None) for u, ok, b in out if ok and not b])      # None：いま取れる形が無い

        def chained(us, rows=None):
            """us を続けて入れたとして確かめ、決まった人から送る。→ 送れなかった人"""
            rows = [x for x in map(self.batch.ready, us) if x] if rows is None else rows
            lost = [u for u in us if u not in {x[1] for x in rows}]
            for _ in range(3):
                if not rows:
                    break
                good, again, none, unheard = self.batch.chain(rows)
                lost += none + unheard
                deaf.update(unheard)
                send(good)
                rows = [x for x in map(self.batch.ready, again) if x]
                lost += [u for u in again if u not in {x[1] for x in rows}]
            return lost + [x[1] for x in rows]
        try:
            rows, none = self.booked(users) if book and self.shelf() else ([], [])
            if none:                                  # 帳面で、いま取れる形が無いと分かった人
                send([(u, None) for u in none])
                users = [u for u in users if u not in none]
            warm = [x[1] for x in rows] or ([] if cold else [u for u in users if self.batch.ready(u)])
            rest = [u for u in users if u not in warm]
            if warm:
                if rest:
                    left -= set(rest)
                    self._hands.submit(self._many, rest, head, tag, not rows, False)      # 帳面で決めた人のほかは、前のやり方で
                rest = chained(warm, rows or None)
                if time.time() - self.head_at > COLD_UNTIL * self.c["block_sec"]:      # 道と額を探し直しても次のブロックに間に合わない：新しいブロックの状態で入り直す
                    send([(u, None) for u in rest if u not in deaf])
                    rest = []
            if rest:
                self.reread(rest)
                self.batch.wave(rest, fire)
        except Exception as e:  # noqa: BLE001
            self._error(e)
        finally:
            for u in left:
                self.busy.discard(u)

    def gas_free(self):
        """いまの残高で払えるガスの合計（次のブロックに入れる値段で）。まだ分からなければ None。"""
        q = self._quotes
        try:
            floor = min(self.cap_wei(True), int(self.answer(q, "blk", 0.3)["baseFeePerGas"], 16) * 9 // 8 + max(self.answer(q, "tip", 0.3), self.mid()))
            bal = self.balance(q)
            return None if bal is None or floor <= 0 else max(0, bal - outbox(self.n).wei + sum(w for _, w in self.loosened())) * 100 // (floor * 107)
        except Exception:  # noqa: BLE001
            return None

    def booked(self, users):
        """売り場の帳面で決める（book.Shelf.rows）。決められなければ空＝前のやり方で試す。"""
        try:
            self.batch.book.begin()      # 売り場の値段は、持ち高を読み直す間に読む
            self.reread(users)
            return self.batch.book.rows(users, self.gas_free())
        except Exception as e:  # noqa: BLE001
            self._error(e)
            return [], []

    def _handle_one(self, user, head, tag, **kw):
        TAG.v = tag
        try:
            self.handle(user, head, **kw)
        except Exception as e:  # noqa: BLE001
            self._error(e)
        finally:
            self.busy.discard(user)

    def tick(self, last):
        """1 周：ブロック番号と見張りの借り手の HF を読み、清算できる借り手を試す。見たブロック番号を返す。"""
        now = time.time()
        # 12-22 オーナー指示「本番と重複している paper を減らす」：本番が同じ市場を見ている間、試し打ちは見張りも試算もしない。
        # 本番に渡す借り手の一覧（watch_*.json）と、他人に取られた清算の数え（count_lost）だけを、10 分ごとの見直しで続ける
        twin = live_twin(self.n)
        self.s["twin"] = twin
        watch = [] if twin else self.watch
        fast = self.c["block_sec"] <= FAST_BLOCK_SEC or TAG.v == "pending"
        # 12-22：速いチェーンは番号を待たずに借り手も同時に読む（往復 1 回ぶん早い）。遅いチェーンは新しいブロックのときだけ読む
        hj = submit(head_of, self.n) if fast and watch else None
        res = None
        try:
            if hj is not None:
                res = self.read_watch(watch)
        finally:
            head = hj.result() if hj is not None else head_of(self.n)
        new_head = last is None or head > last
        if new_head:
            if last is not None:
                self._timing(self.t_gap, head - last, "head_gap")
            self.s["blocks"] += 1
            last, self.head_at, self.head_no = head, time.time(), head
            if self.batch is not None:      # 混み具合は 1 ブロックで何倍にもなるので、前のブロックのうちに聞いたものでは足りない
                self.mids, self.mids_at = [submit(self.mid_tip)] + self.mids[:1] if watch and self.near() or outbox(self.n).recs else [], time.time()
            if self.batch is not None and outbox(self.n).recs:      # 前のブロックに入れなかった取引を見直すのに使う（loosen）。見張りの読み取りに、速い口を先に使わせる
                submit(self.ask_soon, head)
        if TAG.v == "pending":
            self.s["pending_checks"] = self.s.get("pending_checks", 0) + 1
        shelf = self.shelf()
        if new_head and shelf and watch and shelf.hot():      # 割れそうな人がいる：売り場の値段も同時に読み始める
            shelf.fetch()
        if new_head:
            self.rereads = 2
        old = STILL.pop(self.n, 0) >= last and self.rereads > 0      # 前の周の読み取りが、聞き直しても 1 つ前のブロックの状態だった（割れた人に気づけていないかもしれない）
        if res is None and watch and (new_head or old):
            self.rereads -= not new_head
            res = self.read_watch(watch)
        if new_head and res is not None and self.asked:
            self.await_receipts()
        if new_head and outbox(self.n).recs:
            try:
                self.loosen(head)
            except Exception as e:  # noqa: BLE001  値段が読めなければ、前と同じ（そのまま待つ）
                self._error(e)
        if new_head and self.batch is not None and outbox(self.n).out:      # 見張りの読み取りの後：前は先に出し直していて、その分、読み取りが遅い口に回っていた
            self.push_stuck(head)
        due = []
        for u, (ok, b) in zip(watch, res or []):
            if not ok:
                continue
            w = decode(["uint256"] * 6, b[:192])
            self.hf[u] = w[5] / 1e18
            if w[5] >= 10 ** 18:
                self.fell.pop(u, None)
                self.uad.pop(u, None)
                n, until = self.lost.get(u, (1, 0.0))
                if n or now >= until:      # 回数 0 は follow.py の印（出した直後は 2 本目を出さない）：更新が入る前の HF（1 以上）を読んでも、期限まで消さない
                    self.lost.pop(u, None)
                continue
            self.fell.setdefault(u, now)
            if w[1] / 1e8 < 0.998 * self.uad.get(u, 0.0):      # 誰か（自分を含む）が一部を清算した：残りも続けて取られる
                self.fell[u] = now
                self.wait.pop(u, None)
            self.uad[u] = w[1] / 1e8
            if u not in self.inflight and u not in self.busy and now - self.tried.get(u, 0) > self.wait_of(u) and now >= self.lost.get(u, (0, 0.0))[1]:
                again = self.tried.get(u, 0) >= self.fell[u]
                due.append((again, self.tried[u] if again and self.batch is not None else 0, -w[1], u))      # まだ試していない人が先（借金の大きい順）、試した人は前に試したのが古い順
        if new_head:
            self.clear_way(bool(due))
        if due:
            self.s["due_max"] = max(self.s.get("due_max", 0), len(due))
            self.work([u for *_, u in sorted(due)][:TRY_MAX if self.batch is None else WAVE_MAX], head)
            if new_head and self.batch is not None and not self.busy:      # 試し終わっても使われなかった番号が、後ろを止めたままなら空ける
                self.clear_way(False)
        if new_head and self.batch is not None and self.reserves is not None and not twin:
            try:
                self.get_ready(head)
            except Exception as e:  # noqa: BLE001  先に聞けなくても、割れた人を見つけたときに聞く
                self._error(e)
        scanning = self._scan and self._scan.is_alive()
        if self.warm and not twin and not scanning and now - self.warm_at > self.warm_gap and not (self._warm and self._warm.is_alive()):
            self.warm_at = now
            self._warm = threading.Thread(target=self.read_warm, daemon=True)
            self._warm.start()
        if now - self.last_full > FULL_SCAN_SEC and not (self._scan and self._scan.is_alive()):
            self.last_full = now
            self._scan = threading.Thread(target=self.scan, args=(head,), daemon=True)
            self._scan.start()
        return last

    def load_batch(self):
        """まとめた試算（batch.py）を使えるチェーンなら作る。作れなくても、前のやり方で動く。"""
        try:
            import batch
            import follow
            if self.n.split("@")[0] in batch.CHAINS:
                self.batch = batch.Batch(self, sys.modules[__name__], follow)
        except Exception as e:  # noqa: BLE001
            self.s["batch_error"] = f"{type(e).__name__}: {e}"[:200]
        try:                              # 売り場の帳面（book.py）。作れなくても、まとめた試算は使う
            if self.batch is not None:
                import book
                self.batch.book = book.shelf_of(self.batch)
        except Exception as e:  # noqa: BLE001
            self.s["book_error"] = f"{type(e).__name__}: {e}"[:200]

    def shelf(self):
        """売り場の帳面。契約が売り場を増やした版でなければ使わない（None）。"""
        return getattr(self.batch, "book", None) if self.batch is not None and self.wide else None

    def poll_sec(self):
        if live_twin(self.n):
            return TWIN_POLL_SEC
        if not self.watch:
            return IDLE_POLL_SEC
        c = self.n.split("@")[0]
        if c in HEAD_SOON and TAG.v != "pending":      # 次が来るころまで休み、来るころだけ細かく
            now = time.monotonic()
            left = _HEAD_NEW.get(c, -1e9) + HEAD_QUIET_SEC.get(c, 0.0) - now
            return left if left > 0 else HEAD_SOON[c][1] if soon(c, now) else SLOW_POLL_SEC
        return PENDING_POLL_SEC if TAG.v == "pending" or self.c["block_sec"] <= FAST_BLOCK_SEC else SLOW_POLL_SEC

    def run(self):
        TAG.v = "pending" if self.n.split("@")[0] in PENDING_CHAINS else "latest"
        self.s["tag"] = TAG.v
        self.check_contract()
        self.load_batch()
        last = None
        while True:
            now = time.time()
            try:
                last = self.tick(last)
            except Exception as e:  # noqa: BLE001
                self._error(e)
                if TAG.v == "pending" and pending_unsupported(e):
                    TAG.v = "latest"   # pending を読めない提供元しか無い：前の動きに戻す（理由を残す）
                    self.s["tag"] = "latest"
                    self.s["pending_off"] = str(e)[:160]
                time.sleep(2)
            self._timing(self.t_loop, (time.time() - now) * 1000, "loop_ms")
            time.sleep(self.poll_sec())


def load_targets(path=HERE / "targets.json"):
    """12-16 06:30 Opus（bot 作りの再設計「0 から作らない」）：新しい Aave 系の市場は、新しい bot ではなくこのファイルに 1 行足す。
    作り手（Codex・無料 AI）は agents/cardfill.py で機会カードから 1 行を作り、オンチェーンで確かめてから足す。
    キーは中継のチェーン名（同じチェーンの 2 つ目の市場は「base@zerolend」）。既にある CHAINS は上書きしない。"""
    try:
        t = json.loads(Path(path).read_text())
    except Exception:  # noqa: BLE001
        return {}
    need = ("chain_id", "pool", "router", "wnative", "block_sec", "log_chunk")
    return {k: {"l1_fee_usd": 0.0, "graph_id": "", **v} for k, v in t.items()
            if k not in CHAINS and isinstance(v, dict) and all(x in v for x in need)}


def resting(path=HERE / "rest_chains.json", part="rest"):
    """いま休ませる市場の表（12-30。市場 → 理由・測った額・日付）。書いていない市場は動く。表が読めなければ起動しない。
    送ってよいチェーンの制限ではない：見張りは 1 市場で 1 秒に何回も聞くので、測って取れる額が見えない市場に、1 台のサーバーと無料の口を使わないため。
    行を消すのは、live/prospects/<市場>.json の見込みの票が tools/prospect.py を通ってから。part="rest_interest"：市場は見張るが、時刻に合わせて送る部品（interest.py）だけ休ませる市場。"""
    return set(json.loads(Path(path).read_text(encoding="utf-8"))[part])


def main():
    limits = load_limits()
    ledger = Ledger(HERE / "ledger.json")
    ledger.others = [HERE.parents[1] / "ai_ledger.json", HERE.parent / "liq_morpho_base" / "ledger.json", HERE.parent / "arb_cycle_polygon" / "ledger.json", HERE.parent / "morpho_hold_base" / "ledger.json"]
    signer = None
    rest = resting()
    chains = {n: c for n, c in {**CHAINS, **load_targets()}.items() if n not in rest}      # 試し打ちも同じ表で休ませる（12-30。本番に渡す借り手の一覧を作るのは、動かす市場だけでよい）
    if MODE == "send":
        # 本番：gate.py（ExecStartPre）を通ったうえで、契約のアドレスと KMS の鍵が揃っているチェーンだけ動かす
        lost = ledger.recover()
        if lost:
            log_event({"event": "recovered_held", "loss_assumed_usd": lost})
        signer = KmsSigner(os.environ["KMS_KEY_ID"], OWNER)
        threading.Thread(target=signer.keep_warm, daemon=True).start()
        chains = {n: c for n, c in chains.items() if os.environ.get(f"CONTRACT_{n.upper().replace('@', '_')}")
                  and limits.get("max_gas_gwei", {}).get(n.split("@")[0], NO_CAP_GWEI) > 0}
        if not chains:
            raise SystemExit("CONTRACT_<CHAIN> が 1 つも無い（オーナーがデプロイして環境ファイルに書く）")
    try:
        stats = json.loads((HERE / f"stats_{MODE}.json").read_text())
    except Exception:  # noqa: BLE001
        stats = {}
    threads = [Chain(n, c, stats, limits, ledger, signer) for n, c in chains.items()]
    for t in threads:
        t.start()
    # 12-22（1 日 5〜30 ドルの目標）：値段の更新のすぐ後ろに並ぶ清算（follow.py）。読めなくても、今までの動きは止めない
    try:
        import follow
        for t in threads:
            if t.n in follow.CHAINS:
                follow.Follow(t, sys.modules[__name__]).start()
    except Exception as e:  # noqa: BLE001
        stats["follow_error"] = f"{type(e).__name__}: {e}"[:200]
    # 12-23 オーナー許可「はい、お願いします」：同じ形を Polygon の Aave v2 に広げる。計測だけで送らない（follow_v2.py）
    # 12-30：計測は済んだ（12-23〜26 で機会 1 件・相手に負け 1 件）。同じ口の枠を本番の清算に回すため、ふだんは始めない（FOLLOW_V2=1 で戻る）
    try:
        import follow_v2
        for t in threads:
            if t.n == "polygon" and os.environ.get("FOLLOW_V2") == "1":
                follow_v2.FollowV2(t, sys.modules[__name__]).start()
    except Exception as e:  # noqa: BLE001
        stats["follow_v2_error"] = f"{type(e).__name__}: {e}"[:200]
    # 12-23 オーナー許可：利息だけで割れる清算を、割れる最初のブロックに合わせて送る（interest.py）
    if MODE == "send":
        try:
            import interest
            still = resting(part="rest_interest")
            for t in threads:
                if t.n not in still:
                    interest.Interest(t, sys.modules[__name__]).start()
        except Exception as e:  # noqa: BLE001
            stats["interest_error"] = f"{type(e).__name__}: {e}"[:200]
    while True:
        time.sleep(30)
        stats["updated"] = int(time.time())
        stats["mode"] = MODE
        stats["loss_today_usd"] = ledger.own_today()
        try:
            (HERE / f"stats_{MODE}.json").write_text(json.dumps(stats, indent=1))
        except RuntimeError:     # 書いている途中で別のスレッドが項目を足した：次の 30 秒で書く（bot は止めない）
            pass


if __name__ == "__main__":
    main()
