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
from concurrent.futures import ThreadPoolExecutor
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


def art_of(c):
    """その市場に置く契約。CHAINS の split が True なら分けて売る版。"""
    return ART_DODO if c.get("dodo") else ART_SPLIT if c.get("split") else ART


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
HEAD_QUIET_SEC = {"polygon": 0.9}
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
TIP_KEEP_WEI, TIP_KEEP_UNDER_USD = {"polygon": 8 * 10 ** 18}, 20.0      # 12-23：ガス価格の上限を 3000 gwei に上げたので、小さい利益で POL を減らさない
SAFETY_USD = 0.01  # 12-15 19:34 オーナー指示「小さくても利益が出るなら拾う」：0.02→0.01

# プール：bots/liq_paper_aave/markets.json で確かめ済み。ルーター：Uniswap の公式の配置一覧（SwapRouter02）。
CHAINS = {
    "polygon": {"chain_id": 137, "pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
                "router": "0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45", "split": True, "dodo": True,
                "wnative": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270", "block_sec": 2.0, "log_chunk": 2000, "l1_fee_usd": 0.0, "graph_id": "Co2URyXjnxaw8WqxKyVHdirq9Ahhm5vcTs4dMedAq211"},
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
S_UAD = sel("getUserAccountData(address)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_RDATA = sel("getReserveData(address)")
S_UCONF = sel("getUserConfiguration(address)")
S_BAL = sel("balanceOf(address)")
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

    def add(self, loss_usd=0.0, profit_usd=0.0):
        with self.lock:
            day = self.d.setdefault(self.today(), {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})
            day["loss_usd"] = round(day["loss_usd"] + loss_usd, 6)
            day["profit_usd"] = round(day["profit_usd"] + profit_usd, 6)
            day["sent"] += 1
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

# 12-23（notes/fb/2026-12-23-0334-flashl2-async-receipt.md）：送った後の受領書を裏で待つ。前は最大 60 秒、同じチェーンのほかの借り手を試せなかった
MAX_INFLIGHT = 4          # 1 つの市場で、結果を待ちながら出しておく取引の数
NONCE_KEEP_SEC = 10       # 送った直後は、別の提供元の pending にまだ出ていないことがある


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
    """同じチェーンの市場どうしで、番号（nonce）と、待っている取引が使いうる残高（wei）を共有する。"""
    def __init__(self, chain=""):
        self.lock, self.last, self.at, self.wei, self.chain = threading.Lock(), -1, 0.0, 0, chain

    def next_nonce(self, pending):
        own = self.last if time.time() - self.at < NONCE_KEEP_SEC else -1
        return max(pending, own + 1, (nonce_shared(self.chain) if self.chain else -1) + 1)

    def note(self, nonce):
        """出した番号を覚え、ほかのプログラムにも見えるように書く。"""
        self.last, self.at = nonce, time.time()
        if self.chain:
            nonce_share(self.chain, nonce)


_OUT, _OUT_LOCK = {}, threading.Lock()


def outbox(chain):
    with _OUT_LOCK:
        return _OUT.setdefault(chain.split("@")[0], Outbox(chain.split("@")[0]))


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
        if h is None or now - t > HEAD_SHARE_SEC and now - _HEAD_NEW.get(c, -1e9) >= HEAD_QUIET_SEC.get(c, 0.0):
            old, h = h, int(rpc(c, "eth_blockNumber", []), 16)
            _HEADS[c] = (time.monotonic(), h)
            if old is not None and h == old + 1:      # 2 つ以上進んだとき（遅れているとき）は休まない
                _HEAD_NEW[c] = time.monotonic()
        return h


def rpc(chain, method, params, timeout=8, bulk=False):
    # 12-16 06:30：targets.json の「base@zerolend」のような名前は、中継のチェーン名（@ の前）で呼ぶ
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    url = (BULK_RELAY if bulk else RELAY) + chain.split("@")[0]
    try:
        j = _session().post(url, json=body, headers=HDR, timeout=timeout).json()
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


def _mc(chain, part):
    try:
        ret = call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        return decode(["(bool,bytes)[]"], ret)[0]
    except (RuntimeError, requests.exceptions.Timeout) as e:
        # 12-17 08:50：公開ノードのガス上限で 150 件まとめた呼び出しが「out of gas」になり、全体の見直し（full_scan）が毎回止まって
        # Polygon の見張りの一覧が 02:31 から更新されていなかった → 半分に分けて読み直す（10 件まで）
        # 12-20 live-ops：同じことが読み取りのタイムアウト（15 秒）でも起きていた（試し打ちの polygon の watch が 222 分更新なし、
        # last_error は Read timed out、1 時間でブロック 61 件しか進まず）→ タイムアウトも半分に分けて読み直す
        if ("out of gas" in str(e).lower() or isinstance(e, requests.exceptions.Timeout)) and len(part) > 10:
            h = len(part) // 2
            return _mc(chain, part[:h]) + _mc(chain, part[h:])
        raise


def multicall(chain, calls, par=False):
    """par=True は CHUNK 件ずつを並べて読む（見張りだけ。全体の見直しは枠を取り合わないよう順に読む）"""
    parts = [calls[i:i + CHUNK] for i in range(0, len(calls), CHUNK)]
    if par and len(parts) > 1:
        jobs = [submit(_mc, chain, p) for p in parts]
        return [x for j in jobs for x in j.result()]
    return [x for p in parts for x in _mc(chain, p)]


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


# ガス代のほかに、受領書の l1Fee が別に引かれるチェーン（OP Stack と Scroll。live/ai_live.py の L1FEE と同じ）
L1FEE = frozenset({"base", "optimism", "ink", "unichain", "soneium", "worldchain", "mode", "zora", "lisk", "bob", "swellchain", "blast", "scroll"})
# 断りの文でも、取引はもう届いている・届いたか分からない（no_answer は中継が「どの提供元からも返事が無い」と返す印）。12-27：前はどれも「出ていない」として枠を返していた
SENT_ANYWAY = ("already known", "known transaction", "alreadyknown", "no_answer")


def maybe_sent(e):
    """送信の失敗が、取引が届いたかもしれない失敗か。はっきり断られた（RuntimeError で、上の文を含まない）ときだけ False。"""
    return not isinstance(e, RuntimeError) or any(x in str(e).lower() for x in SENT_ANYWAY)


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
        self.inflight = {}    # 結果を待っている借り手 → 送る前の待ち
        self._cur = {"before": None, "sent": False}      # いま試している借り手（handle はこのチェーンのスレッドだけが呼ぶ）
        self._quotes = {}
        self.back = self.fwd = None
        self.graph_state, self.graph_last = "", ""
        self.last_full = 0
        self._scan = None     # 全体の見直しのスレッド
        self.warm, self.warm_mid, self.warm_gap, self.warm_at, self._warm = [], None, WARM_SEC, 0.0, None
        self.hf = {}          # 見張りの借り手 → 最後に読んだ HF（予備と入れ替える時に比べる）
        self.reserves = None  # asset -> (id, aToken, vDebt, decimals)
        self.old_pool = False  # v3.3 より古い Pool か（load_reserves が読む）
        self.oracle = None
        # 12-20 live-ops（提案 2026-12-20-flashl2-loop-cadence の案 1、数えるだけ）：1 周の時間・head の飛び・全体の見直しの秒
        self.t_loop, self.t_mc, self.t_gap, self.t_scan = [], [], [], []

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

    def positions(self, user):
        """借り手の借入と担保を資産ごとに（USD）。最大の借入資産と最大の担保資産を選ぶ。"""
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
        12-20（要因 1）：同じブロックの中では使い回す。"""
        if self._quotes.get("head") != head:
            self._quotes = {"head": head, "native": submit(self.native_usd), "tip": submit(self.tip_quote),
                            "blk": submit(rpc, self.n, "eth_getBlockByNumber", ["latest", False]), "bal": submit(self.balance_quote)}

    def quotes(self, head):
        self.ask_quotes(head)
        q = self._quotes
        try:
            base, tip = int(q["blk"].result()["baseFeePerGas"], 16), q["tip"].result()
            return q["native"].result(), (base, base * 2 + tip, tip)
        except Exception:
            self._quotes = {}      # 読めなかった値は使い回さない
            raise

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

    def wait_of(self, user):
        return self.wait.get(user, PARTIAL_WAIT if user in self.big else 30)

    def back_off(self, user):
        self.wait[user] = min(self.wait_of(user) * 2, PARTIAL_WAIT_MAX if user in self.big else 3600)

    def handle(self, user, head):
        """1 人を試す。一部だけ返す借り手は、取れたらすぐ次の分へ進み、取れなければ（見送り・取り消し・届いたか不明）待ちを倍にする。"""
        before = self.wait.get(user)
        self._cur = cur = {"before": before, "sent": False}
        try:
            self._handle(user, head)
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
        """チップに使ってよい残高。Polygon は利益が小さい清算で POL を使い切らない（毎朝の RAIN と、値段の更新の後ろに並ぶ清算の分を残す）。"""
        keep = TIP_KEEP_WEI.get(self.n, 0) if profit_usd < TIP_KEEP_UNDER_USD else 0
        return bal_wei if bal_wei is None or not keep else max(0, bal_wei - keep)

    def _handle(self, user, head):
        t_detect = time.time()
        self.s["candidates"] += 1
        if self.reserves is None:
            self.load_reserves()
        self.ask_quotes(head)
        best = self.simulate(user)
        if best is None:
            self.back_off(user)
            self.s["backoff_users"] = sum(1 for v in self.wait.values() if v > 30)
            return
        self.wait.pop(user, None)
        self.s["sim_ok"] += 1
        native, (base, _, tip_std) = self.quotes(head)
        bal_wei = self._quotes["bal"].result() if "bal" in self._quotes else None
        if bal_wei is not None:
            bal_wei = max(0, bal_wei - outbox(self.n).wei)      # 結果を待っている取引が使いうる分は残す
        cap_gas = 1_200_000 if self.n != "arbitrum" else 2_500_000  # Arbitrum は L1 分もガスに含まれる
        # 12-23 16:00：2 段の道と DODO は 120 万では足りない（12-05 の Polygon の 6 件は 131〜205 万。見積もりなしで送るとガス切れで必ず取り消しになる）
        # 一部だけ返す大きい借金（size が付く）は、直の道でも値が大きく動いてガスが増えるので同じ扱い
        two_step = str(best.get("fee", "")).startswith(("hop", "dodo")) or bool(best.get("size"))
        if self.n == "polygon":
            cap_gas = GAS_LIMIT_MAX      # POL は安い（300 万ガスを 500 gwei で 0.11 ドル）
        elif two_step and self.n.split("@")[0] != "ethereum":
            cap_gas = 2_500_000
        max_fee, tip = bid(self.n, best["profit_usd"], base, tip_std, cap_gas, native, self.c["l1_fee_usd"], self.limits,
                           self.ledger.loss_today() if self.ledger else 0.0,
                           self.for_tip(bal_wei, best["profit_usd"]))
        cost_cap = cap_gas * max_fee / 1e18 * native + self.c["l1_fee_usd"]
        net = best["profit_usd"] - cost_cap
        ev = {"chain": self.n, "block": head, "user": user, "t": time.time(), "mode": MODE, **best,
              "gas_cost_cap_usd": round(cost_cap, 6), "net_usd_worst": round(net, 6), "cap_gas": cap_gas, "balance_wei": bal_wei,
              "base_gwei": base / 1e9, "tip_gwei": tip / 1e9, "tip_std_gwei": tip_std / 1e9, "max_fee_gwei": max_fee / 1e9,
              "tag": getattr(TAG, "v", "latest"), "t_detect": t_detect}
        if two_step and cap_gas < 2_500_000:      # Ethereum はガスが高く、枠を広げるとチップが下がるので、送る前に実際のガスを見積もる
            ev["need_estimate"] = True
        if net > 0:
            self.s["sim_positive"] += 1
            if self.s["sim_best_net_usd"] is None or net > self.s["sim_best_net_usd"]:
                self.s["sim_best_net_usd"] = round(net, 6)
        if MODE != "send":
            log_event({"event": "dryrun", **ev})
            return
        # 12-15 19:34：見送りの判断は、上限の見積もり（ガス 120 万）ではなく、実際の取引の eth_estimateGas で行う（send の中）。
        # 上限の見積もりは小口の利益を消してしまい、拾える清算を逃していた
        why = preflight(0.0, self.limits, self.ledger, self.n, max_fee, base)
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
        short = ev.get("balance_wei") is not None and ev["cap_gas"] * max_fee > ev["balance_wei"]
        if not short and not ev.get("need_estimate") and ev["net_usd_worst"] >= SAFETY_USD and ev["gas_cost_cap_usd"] <= (limits or self.limits).get("x_per_tx_usd", 0):
            # 12-20（要因 1）：ガスの上限（cap_gas）で払っても黒字なら、見積もり（eth_estimateGas）を待たずに上限で送る。
            # 払うのは実際に使ったガスだけ（上限ではない）。損の上限は cap_gas × max_fee で、送る前の判断に入っている
            gas = min(ev["cap_gas"], GAS_LIMIT_MAX)
            cost = ev["gas_cost_cap_usd"]
            self.s["sent_without_estimate"] = self.s.get("sent_without_estimate", 0) + 1
        else:
            data0 = liq_data(best["collateral"], best["debt"], ev["user"], best["amount"], bytes.fromhex(best["path"]), 0)
            est = int(rpc(self.n, "eth_estimateGas", [{"from": OWNER, "to": self.contract, "data": "0x" + data0.hex()}]), 16)
            if est > GAS_LIMIT_MAX:      # 12-27：足りないガスで送れば必ず取り消しになり、ガス代だけを失う
                self.s["skipped"] += 1
                self.s["skip_gas_over"] = self.s.get("skip_gas_over", 0) + 1
                log_event({"event": "skip_gas_over", **ev, "est": est})
                return
            gas = min(int(est * 1.3), GAS_LIMIT_MAX)
            room = min((limits or self.limits).get("x_per_tx_usd", 0), self.limits.get("n_daily_loss_usd", 0) - self.ledger.loss_today()) * 0.999 - self.c["l1_fee_usd"]
            if limits is None and ev.get("base_gwei") and (short or ev.get("need_estimate")):      # チップも実際のガスで決め直す（枠で決めた値だと 1 回の上限に当たる）
                max_fee, tip = bid(self.n, best["profit_usd"], int(ev["base_gwei"] * 1e9), int(ev["tip_std_gwei"] * 1e9), gas, native, self.c["l1_fee_usd"],
                                   self.limits, self.ledger.loss_today(), self.for_tip(ev.get("balance_wei"), best["profit_usd"]))
            if ev.get("base_gwei"):
                max_fee = fit_fee(max_fee, int(ev["base_gwei"] * 1.125e9) + tip, gas, native, room, ev.get("balance_wei"))
            cost = gas * max_fee / 1e18 * native + self.c["l1_fee_usd"]
        if best["profit_usd"] - cost < SAFETY_USD:
            self.s["skipped"] += 1
            log_event({"event": "skip_unprofitable", **ev, "gas": gas, "gas_cost_usd": round(cost, 6)})
            return
        self.s["sim_positive_send"] = self.s.get("sim_positive_send", 0) + 1
        # 最低利益は「試算の 8 割」と「実際のガスの上限＋余裕」の大きい方（滑りやガスの急変でも赤字にしない）
        need = int((cost + SAFETY_USD) * 1e8 * 10 ** best["debt_dec"] / best["debt_price"]) + 1
        min_profit = min(best["profit"], max(best["profit"] * 8 // 10, need))      # 端数の切り上げで、試算の利益を 1 単位超えることがある（必ず取り消しになる）
        data = liq_data(best["collateral"], best["debt"], ev["user"], best["amount"], bytes.fromhex(best["path"]), min_profit)
        why = preflight(cost, limits or self.limits, self.ledger, self.n, max_fee, 0)      # limits：利息の清算だけのガス価格の上限
        if why:
            self.s["skipped"] += 1
            log_event({"event": "skip_" + why, **ev, "gas": gas})
            return
        cur = self._cur if cur is None else cur      # interest.py は別のスレッドから呼ぶので、見張りの記録と混ぜない
        box, wei = outbox(self.n), 0 if private else gas * max_fee      # private：同じ番号の取引は 1 本しか入らないので、残高を二重に押さえない
        with box.lock:       # 番号を読んでから送り終わるまで、同じチェーンのほかの市場を待たせる（同じ番号を使わない）
            nonce = box.next_nonce(int(rpc(self.n, "eth_getTransactionCount", [OWNER, "pending"]), 16))
            tx = {"chainId": self.c["chain_id"], "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee,
                  "gas": gas, "to": self.contract, "value": 0, "data": "0x" + data.hex()}
            raw = sign_tx(tx, self.signer)
            if not self.ledger.hold(cost, self.limits.get("n_daily_loss_usd", 0)):
                self.s["skipped"] += 1
                log_event({"event": "skip_daily_loss_limit", **ev, "gas": gas})
                return
            try:
                h = rpc(self.n, "qd_sendPrivate" if private else "eth_sendRawTransaction", [raw])      # private：取り消しになる取引はブロックに入らない口
            except Exception as e:  # noqa: BLE001
                if not maybe_sent(e):        # 断られた：出ていない
                    self.ledger.release(cost)
                    raise
                # 返事が来ない・もう受け取っている：届いたかもしれないので、番号と損の枠を押さえたまま、ハッシュで結果を見る
                self.s["send_unknown"] = self.s.get("send_unknown", 0) + 1
                self._error(e)
                h = "0x" + kec(bytes.fromhex(raw.removeprefix("0x"))).hex()
            if not private:                  # 非公開の口では入らないことがある：番号を使ったことにしない（次の送信が同じ番号で置き換える）
                box.note(nonce)
            box.wei += wei
        self.s["sent"] += 1
        lat = round((time.time() - ev["t_detect"]) * 1000)
        self.s["lat_ms_recent"] = (self.s.get("lat_ms_recent") or [])[-19:] + [lat]   # 気づいてから送るまで（ミリ秒）
        self.inflight[ev["user"]] = cur["before"]
        cur["sent"] = True
        self.s["inflight_max"] = max(self.s.get("inflight_max", 0), len(self.inflight))
        t = threading.Thread(target=self._finish, args=(h, ev, cost, wei, max_fee, native, getattr(TAG, "v", "latest"), private), daemon=True)
        try:
            log_event({"event": "sent", **ev, "tx": h, "gas": gas, "min_profit": min_profit, "lat_ms": lat})
        finally:
            t.start()
        return t

    def _finish(self, h, ev, cost, wei, max_fee, native, tag, private=False):
        """裏で受領書を待ち、損益を帳簿に書き、押さえた枠を返す。何が起きても、枠と借り手は必ず戻す。"""
        TAG.v = tag
        user, landed, booked = ev["user"], False, False
        try:
            rec, null_at = None, 0.0
            for gap in [0.2] * 15 + [1] * 57 + ([5] * 54 if private else []):      # 非公開の口は 25 ブロック（約 5 分）試して捨てる
                time.sleep(gap)
                try:
                    rec = rpc(self.n, "eth_getTransactionReceipt", [h])
                    null_at = time.time()
                except Exception:  # noqa: BLE001
                    rec = None
                if rec:
                    break
            # 12-27：非公開の口で「入らなかった」と言えるのは、終わりの 1 分に「受領書は無い」と答えがあったときだけ。読めなかっただけなら、下で最悪の額を損に数える
            if not rec and private and time.time() - null_at < 60:      # 入らなかった：ガス代はかからない
                booked = True
                self.s["private_dropped"] = self.s.get("private_dropped", 0) + 1
                log_event({"event": "private_dropped", "tx": h, "loss_usd": 0.0})
                return
            if not rec:
                # 届いたか分からない：最悪の場合（ガス上限すべて）を損失として数える
                booked = True
                self.ledger.add(loss_usd=cost)
                log_event({"event": "no_receipt", "tx": h, "loss_assumed_usd": cost})
                return
            fee_usd = fee_usd_of(self.n, rec, max_fee, native, self.c["l1_fee_usd"])
            landed = rec["status"] == "0x1"
            if landed:
                got = received(rec, ev["debt"], OWNER)
                usd = None if got is None else got * ev["debt_price"] / 10 ** ev["debt_dec"] / 1e8
                booked = True
                self.s["landed"] += 1
                if usd is None:      # 受け取った額が読めない：見込みを利益に足さない（件数と見込みを別に残す）
                    self.s["unpriced"] = self.s.get("unpriced", 0) + 1
                    self.s["profit_est_usd"] = round(self.s.get("profit_est_usd", 0.0) + ev["profit_usd"] - fee_usd, 6)
                net = -fee_usd if usd is None else usd - fee_usd
                self.ledger.add(loss_usd=max(-net, 0.0), profit_usd=max(net, 0.0))      # 12-27：受領書の実際の受け取り（前は送る前の試算の額）
                log_event({"event": "landed", "tx": h, "fee_usd": fee_usd, "profit_usd_est": ev["profit_usd"], "received_usd": usd})
            else:
                booked = True
                self.s["reverted"] += 1
                self.ledger.add(loss_usd=fee_usd)
                log_event({"event": "reverted", "tx": h, "fee_usd": fee_usd})
        except Exception as e:  # noqa: BLE001
            self._error(e)
            if not booked:
                self.ledger.add(loss_usd=cost)
        finally:
            self.ledger.release(cost)
            box = outbox(self.n)
            with box.lock:
                box.wei = max(0, box.wei - wei)
            self._after(user, landed, self.inflight.get(user))
            self.inflight.pop(user, None)

    def check_contract(self):
        """本番：デプロイ済みの契約がこの bot の版（FlashLiquidator.json）と同じか。違えば試算が全部落ちるので stats に出す。"""
        if MODE != "send" or not self.contract:
            return
        try:
            code = rpc(self.n, "eth_getCode", [self.contract, "latest"]).lower()
            if len(code) <= 2:      # 遅れている提供元は空を返すことがある：読めるまで確かめ直す
                raise RuntimeError("empty code")
            self.dodo = same_code(code, ART_DODO)
            self.split = self.dodo or same_code(code, ART_SPLIT)
            self.s["contract_dodo"] = self.dodo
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
        t = time.time()
        res = multicall(self.n, [(self.c["pool"], S_UAD + encode(["address"], [u])) for u in watch], par=True)
        self._timing(self.t_mc, (time.time() - t) * 1000, "watch_mc_ms")
        return res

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
            last = head
        if TAG.v == "pending":
            self.s["pending_checks"] = self.s.get("pending_checks", 0) + 1
        if res is None and new_head and watch:
            res = self.read_watch(watch)
        for u, (ok, b) in zip(watch, res or []):
            if not ok:
                continue
            hf = decode(["uint256"] * 6, b[:192])[5]
            self.hf[u] = hf / 1e18
            if u in self.inflight or len(self.inflight) >= MAX_INFLIGHT:
                continue
            if hf < 10 ** 18 and now - self.tried.get(u, 0) > self.wait_of(u):
                self.tried[u] = now
                try:
                    self.handle(u, head)
                except Exception as e:  # noqa: BLE001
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

    def poll_sec(self):
        if live_twin(self.n):
            return TWIN_POLL_SEC
        if not self.watch:
            return IDLE_POLL_SEC
        return PENDING_POLL_SEC if TAG.v == "pending" or self.c["block_sec"] <= FAST_BLOCK_SEC else SLOW_POLL_SEC

    def run(self):
        TAG.v = "pending" if self.n.split("@")[0] in PENDING_CHAINS else "latest"
        self.s["tag"] = TAG.v
        self.check_contract()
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


def main():
    limits = load_limits()
    ledger = Ledger(HERE / "ledger.json")
    ledger.others = [HERE.parents[1] / "ai_ledger.json", HERE.parent / "liq_morpho_base" / "ledger.json", HERE.parent / "arb_cycle_polygon" / "ledger.json", HERE.parent / "morpho_hold_base" / "ledger.json"]
    signer = None
    chains = {**CHAINS, **load_targets()}
    if MODE == "send":
        # 本番：gate.py（ExecStartPre）を通ったうえで、契約のアドレスと KMS の鍵が揃っているチェーンだけ動かす
        lost = ledger.recover()
        if lost:
            log_event({"event": "recovered_held", "loss_assumed_usd": lost})
        signer = KmsSigner(os.environ["KMS_KEY_ID"], OWNER)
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
    try:
        import follow_v2
        for t in threads:
            if t.n == "polygon":
                follow_v2.FollowV2(t, sys.modules[__name__]).start()
    except Exception as e:  # noqa: BLE001
        stats["follow_v2_error"] = f"{type(e).__name__}: {e}"[:200]
    # 12-23 オーナー許可：利息だけで割れる清算を、割れる最初のブロックに合わせて送る（interest.py）
    if MODE == "send":
        try:
            import interest
            for t in threads:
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
