"""利息だけで割れる清算を、割れる最初のブロックに合わせて送る（12-23 オーナー許可「1も2もおねがいします」）。liq_flash_l2 の一部。

まねた相手：0x36f611e6…（Polygon 99494292、担保と借入が同じ DAI の清算。notes/fb/2026-12-23-0357-interest-due.md）。
担保と借入が同じ 1 つの通貨の人は値段では割れず、利息の差だけで割れるので、割れる時刻を前もって計算できる。

流れ：
  1. 試し打ち（paper）が 10 分ごとに出す interest_due（誰が・いつ割れるか）を読む
  2. その時刻が近い人だけ、「次のブロックの時刻」に進めた本番と同じ清算の試算をくり返す（通らなければ何もしない）
  3. 通って、ガス代の上限を引いて黒字なら、すぐ 1 本だけ送る。1 人に 1 本（外れたら、いつもの見張りに任せる）
割り込みではない：ほかの人の取引を見て前に入ることはしない。時刻で開く清算に、開く時刻に合わせて出すだけ。
損の上限：早すぎた・先を越されたら取り消しになり、失うのはガス代だけ。その額が limits.yaml の interest_max_usd（書いていなければ EARLY_USD＝2 ドル。12-23 オーナー許可「2ドルに上げてください」）を超えないようにチップを抑え、超えるときは送らない。
送る前の守り（換金できる通貨だけ・1 回と 1 日の上限・停止スイッチ・RAIN の時間・最低利益）は bot.py の send をそのまま通る。
"""
import json
import threading
import time

ARM_SEC, KEEP_SEC = 600, 900      # 割れる見込みの何秒前から、何秒後まで見るか
FIRE_GAP_SEC = 3600               # 同じ人にもう 1 本出すまで（実際には 1 人 1 本）
PROBE_SEC, PROBE_MAX = 1800, 3    # 30 分ごとに、近い 3 人の「割れた後の時刻」の試算が本番の道で通るかを stats に残す（送らない）
LEAD_SEC = 0.2                    # 1 秒より短いブロックのチェーン：署名と送信にかかる分だけ早く始める
SIGN_SEC = 0.15                   # 番号の読み取りと署名の分だけ早く始める
LAND_SEC = {"polygon": 0.3}       # 作り始めから何秒後に出すと先頭に入るか（12-23 サーバーの測定：+0.25〜+0.45 秒に見えた取引。早いと 1 つ前のブロックに入る）
GAS = 700_000                     # ガスの上限。成功に使うのは約 41 万（12-23 の試し実行：Arbitrum 40.1 万・Polygon 41.1 万・Base 41.3 万）。ただし途中で要る量は多い（12-23 10:50：Polygon で 63.6 万を下回ると失敗）ので、これより下げない
GAS_OF = {"ethereum": 500_000}    # 12-23 16:50：Ethereum の契約は 48 万で通る（40 万は失敗。過去の 2 件で確認）。枠が小さいほど、同じ残高で高い値段を出せる
# 12-23 16:50：この清算を非公開の口（中継の qd_sendPrivate）だけに出すチェーン。取り消しになる取引はブロックに入らないので、負けても損は 0。公開の口には出さない
PRIVATE = {"ethereum"}
# チップに回す割合。12-23 の 7 回の勝者が作り手に渡した額（ガスのチップ＋直接払い）は利益の 26・29・40・51・94・98・103%。51% までに勝つ値段にする
# （枠 50 万のうち実際に使うのは約 41 万なので、0.66 で利益の約 54%）。取り消しが損にならない口だけ
PRIVATE_SHARE = 0.66
# 12-23 16:50：できたばかりの借り手をログから拾うチェーン。本番になってからの Aave v3 の清算（6 チェーン、上乗せ 83 ドル）のほぼ全部が、
# 割れる直前の形を作って約 25 ブロック（5 分）で割れる 1 人（0xea80638d…）の 7 回分で、10 分おきの一覧では 1 回しか間に合わなかった
FRESH = {"ethereum"}
# FRESH のチェーンだけ、担保と借入が別の通貨の人も見る（wstETH と WETH のように、時刻を進めるだけで割れる人だけが残る）。担保を売る分のガスを足す
PAIR_GAS, PAIR_FEES = 300_000, (100, 500, 3000)
FRESH_BACK, FRESH_MAX = 50, 30    # 始めにさかのぼるブロック数、1 回に調べる人数
FAIL_GAS = 420_000                # 早すぎて取り消しになったときのガス（12-23 10:55 の試算：担保を分けて売る版の Polygon の契約で 40.8 万。前の版は 38.3 万・Base 27.8 万・Arbitrum 28.4 万）
EARLY_USD = 2.0        # 12-23 オーナー許可「2ドルに上げてください」（前は 0.05・0.10）。標準のチップでも超えるなら送らない


def next_times(stamps):
    """ブロックの時刻（秒、古い順）→ (次の時刻, その次の時刻, その次のブロックを作り始める時刻)。
    Polygon は 1 秒と 2 秒が交互（1.5 秒おき）なので、直前の間隔から次を決める。同じ間隔で並ぶチェーンはその間隔。"""
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    if gaps and set(gaps[-6:]) == {1, 2} and all(a != b for a, b in zip(gaps[-6:], gaps[-5:])):
        g = 3 - gaps[-1]
        t1 = stamps[-1] + g
        t2 = t1 + 3 - g
        return t1, t2, t2 + (0.5 if 3 - g == 1 else 0.0) - 1.5      # 秒未満は切り捨てられている：1 秒の間隔の後は .5
    g = max(1, round(sum(gaps[-6:]) / len(gaps[-6:]))) if gaps else 2
    return stamps[-1] + g, stamps[-1] + 2 * g, float(stamps[-1] + g)


def limit_fee(max_fee, tip, base, tip_std, native, early_usd=EARLY_USD):
    """早すぎたときの損が early_usd に収まるまでチップを下げる（標準のチップより下げない）。(maxFeePerGas, チップ, 早すぎたときの損 USD)"""
    floor = base + base // 8
    top = int(early_usd / native * 1e18 / FAIL_GAS)
    max_fee = min(max_fee, max(top, floor + tip_std))
    tip = max(min(tip, max_fee - floor), min(tip_std, max_fee))
    return max_fee, tip, FAIL_GAS * min(max_fee, base + tip) / 1e18 * native


class Interest(threading.Thread):
    def __init__(self, ch, api):
        super().__init__(daemon=True)
        self.ch, self.api, self.n = ch, api, ch.n
        self.s = ch.s["interest_live"] = {"armed": 0, "sims": 0, "sim_ok": 0, "sent": 0, "errors": 0, "skipped": {}, "probe": []}
        self.fast = ch.c["block_sec"] <= 1 or self.n.split("@")[0] == "base"      # Base は 0.2 秒おき（12-23 実測）
        self.fired, self.pos, self.q, self.l1 = {}, {}, (0.0, None), (0.0, 2_500_000)
        self.stamps, self.last, self._rows, self.probe_at = [], None, (0.0, []), 0.0
        self.fresh, self.seen, self.fresh_at = {}, None, 0.0      # {借り手: 割れる見込み}、読み終えたブロック

    # ---- 読み取り ----
    def rows(self):
        if time.time() - self._rows[0] > 30:
            try:
                j = json.loads((self.api.HERE / "stats_dryrun.json").read_text())
                got = (j.get(self.n) or {}).get("interest_due") or [] if time.time() - float(j.get("updated") or 0) < 3600 else []
            except (OSError, ValueError):
                got = self._rows[1]           # 書いている途中：前の一覧を使う
            self._rows = (time.time(), got)
        if not self.fresh:
            return self._rows[1]
        self.fresh = {u: r for u, r in self.fresh.items() if time.time() - r["due_at"] < KEEP_SEC}
        return [r for r in self._rows[1] if r["user"] not in self.fresh] + list(self.fresh.values())

    def scan_fresh(self):
        """新しいブロックの借入・引き出しから、もうすぐ利息だけで割れる人を拾う（送らない。送るのは step の試算が通ったときだけ）。"""
        a = self.api
        head = int(a.head_of(self.n))
        lo = max(head - FRESH_BACK, self.seen + 1 if self.seen is not None else 0)
        if lo > head:
            return
        logs = a.rpc(self.n, "eth_getLogs", [{"address": self.ch.c["pool"], "fromBlock": hex(lo), "toBlock": hex(head),
                                             "topics": [[a.T_BORROW, "0x" + a.kec(b"Withdraw(address,address,address,uint256)").hex()]]}])
        users = list(dict.fromkeys("0x" + lg["topics"][2][-40:].lower() for lg in logs if len(lg.get("topics") or []) > 2))
        users, now = users[-FRESH_MAX:], int(time.time())
        got = [[], []]
        if users:                             # 今と 1 日後の健全度を、全員まとめて 2 回の読み取りで
            tx = {"to": a.MULTICALL3, "data": "0x" + (a.S_TRY + a.encode(["bool", "(address,bytes)[]"], [False, [(self.ch.c["pool"], a.S_UAD + a.encode(["address"], [u])) for u in users]])).hex()}
            got = [a.decode(["(bool,bytes)[]"], bytes.fromhex(a.rpc(self.n, "eth_call", [tx, "latest", *more])[2:]))[0] for more in ((), ({}, {"time": hex(now + 86400)}))]
        for u, (ok0, b0), (ok1, b1) in zip(users, *got):
            self.pos.pop(u, None)             # 形が変わったので読み直す
            self.fresh.pop(u, None)
            h0, h1 = (int.from_bytes(b[160:192], "big") / 1e18 for b in (b0, b1)) if ok0 and ok1 else (0, 0)
            if not h1 < h0 or h0 < 1:         # 割れない・もう割れている（いつもの見張りが取る）
                continue
            due = int(now + (h0 - 1) / (h0 - h1) * 86400)
            if due - now > ARM_SEC * 2:       # 遠い人は 10 分おきの一覧に任せる
                continue
            p = self.position(u)
            if not p:
                continue
            self.fresh[u] = {"user": u, "asset": p[0], "debt_usd": round(p[4], 2), "hf": round(h0, 10), "due_at": due}
            if self.n in PRIVATE:
                self.fired.pop(u, None)       # 形を作り直した＝新しい清算。負けても損 0 の口なので、前の回の 1 時間の待ちを引き継がない
            self.s["fresh_found"] = self.s.get("fresh_found", 0) + 1
            self.s["fresh_last"] = {"user": u, "due_at": due, "debt_usd": round(p[4], 2), "seen_at": now}
        self.seen = head                      # 途中で失敗したら進めない（次の回に同じ所から）

    def position(self, user):
        """担保と借入が 1 つずつか。(借入の資産, 量, 小数, 値段, 借入 USD, 担保の資産) か None。担保と借入が違う人は FRESH のチェーンだけ。1 分使い回す。"""
        t, p = self.pos.get(user, (0.0, None))
        if time.time() - t > 60:
            if self.ch.reserves is None:
                self.ch.load_reserves()
            debts, cols = self.ch.positions(user)
            debts, cols = [d for d in debts if d[1]], [c for c in cols if c[1]]
            p = (*debts[0], cols[0][0]) if len(debts) == len(cols) == 1 and (debts[0][0] == cols[0][0] or self.n in FRESH) else None
            self.pos[user] = (time.time(), p)
        return p

    def quote(self):
        """native の値段・基本料金・標準のチップ・残高。5 秒使い回す（割れる前に読んでおく）。"""
        if time.time() - self.q[0] > 5:
            ch, sub = self.ch, self.api.submit
            jobs = [sub(ch.native_usd), sub(self.api.rpc, self.n, "eth_getBlockByNumber", ["latest", False]), sub(ch.tip_quote), sub(ch.balance_quote)]
            native, blk, tip, bal = [j.result() for j in jobs]
            self.q = (time.time(), (native, int(blk["baseFeePerGas"], 16), tip, bal))
        return self.q[1]

    # ---- 試算 ----
    def sim(self, user, p, at, extra=1000):
        """時刻を at に進めた、本番と同じ清算の試算。いちばん利益の大きい額の dict か None。extra：返す額の余り（1/extra）。"""
        a = self.api
        asset, bal, dec, px, usd, coll = p
        full, best = bal + bal // extra + 1, None
        for amount, fee in [(x, f) for x in ([full] if usd < 2000 else [bal // 2, full]) for f in ((500,) if coll == asset else PAIR_FEES)]:
            path = a.v3_path([coll, asset], [fee])
            self.s["sims"] += 1
            tx = {"from": a.OWNER, "to": self.ch.contract, "data": "0x" + a.liq_data(coll, asset, user, amount, path, 0).hex()}
            try:
                profit = int(a.rpc(self.n, "eth_call", [tx, "latest", {}, {"time": hex(int(at))}], 2), 16)
            except RuntimeError as e:         # 取り消し（まだ割れていない・一部しか返せない）は当たり前。それ以外は数える
                if "revert" not in str(e).lower():
                    self._err(e)
                continue
            if best is None or profit > best["profit"]:
                best = {"collateral": coll, "debt": asset, "amount": amount, "fee": "same" if coll == asset else fee, "path": path.hex(), "profit": profit,
                        "profit_usd": round(profit * px / 10 ** dec / 1e8, 6), "debt_price": px, "debt_dec": dec}
        return best

    # ---- 送信 ----
    def gas_limit(self):
        """ガスの上限。小さいほど、同じ金額と残高で高い値段を出せる。Arbitrum は Ethereum に書く分（L1）を聞いて足し、聞けなければ前と同じ 250 万。"""
        if self.n != "arbitrum":
            return GAS_OF.get(self.n, GAS)
        if time.time() - self.l1[0] > 60:
            a, gas = self.api, 2_500_000
            try:
                d = a.kec(b"gasEstimateL1Component(address,bool,bytes)")[:4] + a.encode(["address", "bool", "bytes"], [self.ch.contract, False, bytes(range(1, 256)) * 3])
                r = a.rpc(self.n, "eth_call", [{"to": "0x00000000000000000000000000000000000000C8", "data": "0x" + d.hex()}, "latest"], 2)
                gas = min(gas, GAS + 2 * int(r[2:66], 16))
            except Exception:  # noqa: BLE001
                pass
            self.l1 = (time.time(), gas)
        return self.l1[1]

    def limits(self):
        lim, up = self.ch.limits, (self.ch.limits.get("interest_max_gwei") or {}).get(self.n.split("@")[0])
        cap = lim.get("max_gas_gwei") or {}
        if cap.get(self.n.split("@")[0]) == 0:      # 0 と書いたチェーンは出さない
            return lim
        lim = {**lim, "x_per_tx_usd": lim.get("interest_max_usd", min(EARLY_USD, lim.get("x_per_tx_usd", 0)))}      # 12-23：この清算だけの 1 回の上限
        if up is None:
            return lim
        return {**lim, "max_gas_gwei": {**cap, self.n.split("@")[0]: up}}

    def skip(self, why):
        self.s["skipped"][why] = self.s["skipped"].get(why, 0) + 1

    def fire(self, user, best, at, head=None):
        a, ch = self.api, self.ch
        if user in ch.inflight or time.time() - self.fired.get(user, -1e9) < FIRE_GAP_SEC:
            return None
        native, base, tip_std, bal = self.quote()
        if bal is not None:
            bal = max(0, bal - a.outbox(self.n).wei)
        gas, l1, lim = self.gas_limit() + (PAIR_GAS if best["collateral"] != best["debt"] else 0), ch.c["l1_fee_usd"], self.limits()
        max_fee, tip = a.bid(self.n, best["profit_usd"], base, tip_std, gas, native, l1, lim, ch.ledger.loss_today(), bal,
                             **({"share": PRIVATE_SHARE} if self.n in PRIVATE else {}))
        max_fee, tip, early = limit_fee(max_fee, tip, base, tip_std, native, lim.get("x_per_tx_usd", 0))
        cost = gas * max_fee / 1e18 * native + l1
        ev = {"chain": self.n, "block": head, "user": user, "t": time.time(), "mode": a.MODE, **best, "interest": True, "at": int(at),
              "gas_cost_cap_usd": round(cost, 6), "net_usd_worst": round(best["profit_usd"] - cost, 6), "cap_gas": gas, "balance_wei": bal,
              "early_loss_usd": round(early + l1, 6), "base_gwei": base / 1e9, "tip_gwei": tip / 1e9, "max_fee_gwei": max_fee / 1e9, "t_detect": time.time()}
        why = None
        if early + l1 > lim.get("x_per_tx_usd", 0):
            why = "early_loss"
        elif ev["net_usd_worst"] < a.SAFETY_USD or cost > lim.get("x_per_tx_usd", 0):
            why = "cost"                      # send は見積もり（eth_estimateGas）に進むが、割れる前は必ず失敗する
        else:
            why = a.preflight(cost, lim, ch.ledger, self.n, max_fee, base)
        if why:
            self.skip(why)
            return None
        ch.inflight[user] = None              # いつもの見張りが同じ人に同時に出さないように、先に印を付ける
        t = None
        try:
            t = ch.send(best, ev, max_fee, tip, native, cur={"before": None, "sent": False}, limits=lim, **({"private": True} if self.n in PRIVATE else {}))
        finally:
            if t is None:
                ch.inflight.pop(user, None)
                self.fired[user] = time.time() - FIRE_GAP_SEC + 10      # 断られた・見送った：10 秒は試さない
        if t is not None:
            self.fired[user] = time.time()
            self.s["sent"] += 1
        return t

    # ---- 見張り ----
    def try_all(self, due, at, head=None):
        """at の時刻で通る人に出す。通った人の一覧を返す。"""
        hit = self.find(due, at)
        for u, b in hit:
            self.fire(u, b, at, head)
        return hit

    def find(self, due, at):
        jobs = [(r["user"], self.api.submit(self.sim, r["user"], p, at)) for r in due if (p := self.position(r["user"]))]
        hit = [(u, b) for u, j in jobs if (b := j.result())]
        self.s["sim_ok"] += len(hit)
        return hit

    def step(self, due):
        self.quote()
        self.gas_limit()                      # 割れる前に聞いておく（送るときに待たない）
        if self.fast:
            at = int(time.time() + LEAD_SEC)
            if at == self.last:
                return time.sleep(0.03)
            self.last = at
            self.try_all(due, at)
            return None
        blk = self.api.rpc(self.n, "eth_getBlockByNumber", ["latest", False], 3)
        h, ts = int(blk["number"], 16), int(blk["timestamp"], 16)
        if self.last is not None and h <= self.last:
            return time.sleep(0.15)
        if self.last is None or h != self.last + 1:         # 飛んだ：間の時刻を読み直す
            self.stamps = [int(self.api.rpc(self.n, "eth_getBlockByNumber", [hex(i), False], 3)["timestamp"], 16) for i in range(h - 7, h)]
        self.last = h
        self.stamps = self.stamps[-9:] + [ts]
        t1, t2, start = next_times(self.stamps)
        if self.try_all(due, t1, h):
            return None
        later = self.find(due, t2)
        if later:                             # 次の次のブロックで割れる：作り始める時刻に着くように待って出す
            wait = start + LAND_SEC.get(self.n, 0.0) - SIGN_SEC - time.time()
            if wait > 3:
                return None
            time.sleep(max(0.0, wait))
            for u, b in later:
                self.fire(u, b, t2, h)
        return None

    def probe(self):
        """近い人の「割れる見込みの 1 日後」の試算。本番の道で時刻を進めた試算が通ることを、割れる前に確かめておく（送らない）。"""
        out = []
        for r in self.rows()[:PROBE_MAX]:
            p = self.position(r["user"])
            b = self.sim(r["user"], p, r["due_at"] + 86400, extra=20) if p else None      # 先の利息の分だけ多めに返す
            out.append({"user": r["user"], "due_at": r["due_at"], "debt_usd": r.get("debt_usd"), "ok": bool(b), "profit_usd": b and b["profit_usd"]})
        self.s["probe"], self.s["probe_at"] = out, int(time.time())

    def once(self):
        now = time.time()
        if self.n in FRESH and now - self.fresh_at >= 5:
            self.fresh_at = now
            try:
                self.scan_fresh()
            except Exception as e:  # noqa: BLE001  拾えなくても、一覧からの送信は止めない
                self._err(e)
        due = [r for r in self.rows() if -KEEP_SEC < r["due_at"] - now < ARM_SEC and now - self.fired.get(r["user"], -1e9) > FIRE_GAP_SEC
               and r["user"] not in self.ch.inflight]
        self.s["armed"] = len(due)
        if due:
            return self.step(due)
        self.last = None
        if now - self.probe_at > PROBE_SEC and self.rows():
            self.probe_at = now
            self.probe()
        return time.sleep(5)

    def _err(self, e):
        self.s["errors"] += 1
        self.s["last_error"] = f"{type(e).__name__}: {e}"[:200]

    def run(self):
        while True:
            try:
                self.once()
            except Exception as e:  # noqa: BLE001
                self._err(e)
                time.sleep(1)
