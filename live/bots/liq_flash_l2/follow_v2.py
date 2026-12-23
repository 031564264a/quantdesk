"""値段の更新のすぐ後ろに並ぶ清算（Polygon の Aave v2）。follow.py（Aave v3）の見張り方をそのまま使い、市場の違いだけを書く。

まねた相手（notes/2026-12-23-1235-aave2-follow-and-weights.md。直近 10 日の 49 件を受領書で読んだ）：
  0xf18401443033029c04b9f30979f9f422d973a5c2（262.8・229.8・143.2 ドルの返済など）、0x3f4a1a5a1a5ca6bc35aeef99112056182c36945b（1,586.8 ドル）。
  どれも Chainlink の更新（forward）と同じガス価格で 1〜2 個後ろ。払ったガス代は 1 回 0.02〜0.05 ドル。

**計測だけ。送らない**（MODE = "measure"。follow.py は MODE が "send" のときだけ送る）。準備できた時刻と勝者の取引が見えた時刻を比べ、
won_race / lost_race を stats の polygon.v2.follow に出す。送るようにするのは、勝てると分かってオーナーが決めてから。

v3 との違い：契約は AaveForkLiquidator（bots/fb_liq_aave2_poly_3f4a/live/Contract.sol と同じ中身。元手は Morpho か Balancer から）、
値段は ETH 建て、1 回に返せるのは借入の半分まで、口座の読みが重いのでまとめ読みは 25 件ずつ。
"""
import json
import time
from pathlib import Path

from eth_abi import decode, encode

import follow

HERE = Path(__file__).resolve().parent
RUNTIME = json.loads((HERE / "AaveForkLiquidator.json").read_text())["deployedBytecode"]
POOL = "0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf"
MORPHO, VAULT = "0x1bF0c2541F820E775182832f06c0B7Fc27A25f67", "0xBA12222222228d8Ba445958a75a0704d566BF2C8"
FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"        # Uniswap v3（follow.py の見積もりの契約と同じ工場）
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"          # ETH 建ての値段をドルに直す基準
DRY_ADDR = "0x00000000000000000000000000000000000f2a54"
UNIT = "fb_liq_aave2_poly_3f4a"                               # 借り手の一覧をくれる paper の単位（成績表の latest.watch）
BOARDS = [HERE.parents[2] / "runner" / f for f in ("scoreboard_fast.json", "scoreboard_ds.json")]
MC_CHUNK, MC_GAS_ERR = 25, "out of gas"
WATCH_SEC, WATCH_MAX = 60, 120


class Api:
    """bot.py をそのまま使い、契約の呼び方・まとめ読みの大きさ・記録の名前だけを替える。"""
    MODE = "measure"

    def __init__(self, bot):
        self.bot = bot
        self.s_liq = bot.sel("liquidate(uint8,address,address,address,uint256,(address,uint8,address)[],uint256)")

    def __getattr__(self, k):
        return getattr(self.bot, k)

    def liq_data(self, collateral, debt, user, amount, path, min_profit):
        src, hops = path
        return self.s_liq + encode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"],
                                   [src, collateral, debt, user, amount, hops, min_profit])

    def dry_override(self, c):
        word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
        return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + i.to_bytes(32, "big").hex(): word(a) for i, a in
                                                          enumerate((self.bot.OWNER, c["pool"], MORPHO, VAULT))}}}

    def multicall(self, chain, calls, par=False):
        """準備の読みは本番の枠を使わない（bulk）。"""
        out = []
        for i in range(0, len(calls), MC_CHUNK):
            out += self._mc(chain, calls[i:i + MC_CHUNK])
        return out

    def _mc(self, chain, part):
        b = self.bot
        data = "0x" + (b.S_TRY + encode(["bool", "(address,bytes)[]"], [False, part])).hex()
        try:
            r = b.rpc(chain, "eth_call", [{"to": b.MULTICALL3, "data": data}, "latest"], 15, bulk=True)
        except RuntimeError as e:
            if MC_GAS_ERR in str(e).lower() and len(part) > 1:
                h = len(part) // 2
                return self._mc(chain, part[:h]) + self._mc(chain, part[h:])
            raise
        return decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]

    def log_event(self, ev):
        self.bot.log_event({**ev, "market": "aave2"})


class PoolV2:
    """follow.py が使う分だけの市場（bot.py の Chain の代わり）。残高・上限・台帳は同じチェーンの本体のものを読む。"""
    split = False
    signer = None

    def __init__(self, main, api):
        self.main, self.api, self.n = main, api, main.n
        self.c = {**main.c, "pool": POOL}
        self.contract, self.reserves, self.oracle = DRY_ADDR, None, None
        self.s = main.s.setdefault("v2", {})
        self.limits, self.ledger = main.limits, main.ledger
        self._watch, self._watch_at = [], 0

    def one(self, to, data):
        return self.api.multicall(self.n, [(to, data)])[0][1]

    def load_reserves(self):
        a = self.api
        assets = decode(["address[]"], self.one(POOL, a.S_RESERVES))[0]
        res = a.multicall(self.n, [(POOL, a.S_RDATA + encode(["address"], [x])) for x in assets] + [(x, a.S_DEC) for x in assets])
        info = {}
        for i, x in enumerate(assets):
            (ok, b), (okd, bd) = res[i], res[len(assets) + i]
            if ok and okd and len(b) >= 384:
                w = decode(["uint256"] * 12, b[:384])
                adr = lambda v: "0x" + v.to_bytes(32, "big")[-20:].hex()  # noqa: E731
                info[x.lower()] = (w[11] & 0xFF, adr(w[7]), adr(w[8]), adr(w[9]), int.from_bytes(bd[:32], "big"))   # 番号・預かり証・固定の借入・変動の借入・桁
        prov = decode(["address"], self.one(POOL, a.sel("getAddressesProvider()")))[0]
        self.oracle = decode(["address"], self.one(prov, a.S_ORACLE))[0]
        self.reserves = info

    def positions(self, user):
        """(借入, 担保) を大きい順に。値段は follow.py に合わせてドルの 8 桁。"""
        a, who = self.api, encode(["address"], [user])
        cfg = int.from_bytes(self.one(POOL, a.S_UCONF + who)[:32], "big")
        rows = [(x, k, dec, toks) for x, (rid, atok, sd, vd, dec) in self.reserves.items()
                for k, bit, toks in (("d", 2 * rid, (sd, vd)), ("c", 2 * rid + 1, (atok,))) if cfg >> bit & 1]
        calls = [(USDC_Q := self.oracle, a.S_PRICE + encode(["address"], [USDCE]))]
        for x, _, _, toks in rows:
            calls += [(USDC_Q, a.S_PRICE + encode(["address"], [x]))] + [(t, a.S_BAL + who) for t in toks]
        it = iter([int.from_bytes(b[:32], "big") if ok else 0 for ok, b in a.multicall(self.n, calls)])
        usdc, out = next(it), {"d": [], "c": []}
        for x, k, dec, toks in rows:
            px = next(it) * 10 ** 8 // usdc if usdc else next(it) * 0
            bal = sum(next(it) for _ in toks)
            out[k].append((x, bal, dec, px, bal * px / 10 ** dec / 1e8))
        return tuple(sorted(out[k], key=lambda r: -r[4]) for k in "dc")

    @property
    def watch(self):
        """paper の単位が毎回読んでいる「健全度 1.05 以下・借入 5 ドル以上」の借り手。"""
        if time.time() - self._watch_at > WATCH_SEC:
            self._watch_at = time.time()
            for p in BOARDS:
                try:
                    j = json.loads(p.read_text())
                    w = (((j.get("board") or j).get(UNIT) or {}).get("latest") or {}).get("watch")
                except Exception as e:  # noqa: BLE001
                    self.s["watch_error"] = f"{p.name}: {type(e).__name__}"
                    continue
                if w:
                    self._watch = [u for u in w if isinstance(u, str) and len(u) == 42][:WATCH_MAX]
                    self.s.pop("watch_error", None)
                    break
            self.s["watching"] = len(self._watch)
        return self._watch

    def balance_quote(self):
        return self.main.balance_quote()

    def native_usd(self):
        return self.main.native_usd()


class FollowV2(follow.Follow):
    # 「Capped USDC / USD / ETH」型の出どころ（USDC.e・USDT・DAI）が ETH/USD の値段を指す関数。名前は公開されていない（ブロック 99490645 で
    # 0xeaa310d6… → 0xf9680d99… → 更新の宛先 0x63db7e86… を確かめた）。これが無いと 12 件中 4 件の更新を見落とした
    MORE_GETS = (bytes.fromhex("6753b8c4"),)

    def __init__(self, main, bot):
        api = Api(bot)
        super().__init__(PoolV2(main, api), api)
        self.s["send"] = False
        self.pools = {}

    @staticmethod
    def plan_amounts(amts, *_):
        """Aave v2 には「端数を残さない」決まり（v3.3 の MustNotLeaveDust）が無い：額は外さず足さない。"""
        return [(a, a) for a in amts]

    @staticmethod
    def amounts(debt_bal, debt_usd, total_debt_usd):
        """v2 は 1 回に半分まで。少し多めに渡し（プールが半分に切り詰める）、余りはそのまま返す。"""
        half = debt_bal // 2
        return [half + half // 1000 + 1]

    def make_plan(self, user):
        """道の選び方は v3 と同じ（Uniswap の見積もり）。契約に渡す形（元手の出どころ, プールの並び）に直す。"""
        out = []
        for p in super().make_plan(user):
            src, hops = self.source(p["debt"], p["amount"]), self.hops(p)
            if src is None or hops is None:
                self.s["no_route"] = self.s.get("no_route", 0) + 1
                continue
            out.append({**p, "path": (src, hops)})
        return out

    def source(self, debt, amount):
        a = self.api
        res = a.multicall(self.n, [(debt, a.S_BAL + encode(["address"], [x])) for x in (MORPHO, VAULT)])
        return next((i for i, (ok, b) in enumerate(res) if ok and int.from_bytes(b[:32], "big") >= amount), None)

    def hops(self, p):
        """経路（通貨 20 バイト・手数料 3 バイトの並び）→ [(プール, 0, 出てくる通貨)]。プールが無ければ None。"""
        if p["collateral"].lower() == p["debt"].lower():
            return []
        b, out = p["path"], []
        for i in range(0, len(b) - 20, 23):
            t0, fee, t1 = "0x" + b[i:i + 20].hex(), int.from_bytes(b[i + 20:i + 23], "big"), "0x" + b[i + 23:i + 43].hex()
            k = (min(t0, t1), max(t0, t1), fee)
            if k not in self.pools:
                r = self.ch.one(FACTORY, self.api.sel("getPool(address,address,uint24)") + encode(["address", "address", "uint24"], [t0, t1, fee]))
                self.pools[k] = "0x" + r[12:32].hex()
            if int(self.pools[k], 16) == 0:
                return None
            out.append((self.pools[k], 0, t1))
        return out
