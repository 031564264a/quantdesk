"""fast_morpho_base：Morpho Blue（Base）の清算を「新しいブロックが出たら 0.5 秒以内に判断する」速さで見る paper bot。

なぜ（オーナー指示 2026-12-14 12:40「bot の反応速度を 0.5 秒以内に」、notes/problems.md の P1）：
  これまでの清算 bot は 1〜5 分おきに見回る作りで、取れる清算は他者が数秒以内に取っていく。
  Morpho Base は清算が一番多い市場（9〜12月に約2.7万件、notes/2026-12-13-2045-dune-liquidation-market-map.md）。
仕組み：
  1. 2 分ごとに Morpho API から Base の HF ≤ 1.08 の借り手を取り、見張りリストにする（借入の大きい順に最大 WATCH_MAX）。
  2. 0.25 秒ごとに eth_blockNumber を見て、新しいブロックが出たらすぐ、見張りリスト全員の
     position・market・oracle price を Multicall3 の 1 回の eth_call（大きければ並列に分割）で読み、HF<1 を判定する。
     同じ呼び出しで Multicall3.getCurrentBlockTimestamp() も読む。
  3. 反応時間を毎ブロック記録：
       proc_ms        … 新しいブロックに気づいてから判断が終わるまで
       since_block_ms … ブロックのタイムスタンプ（秒単位）から判断が終わるまで（気づくまでの遅れも含む）
  4. HF<1 を見つけたら shot（模擬送信）を記録。30 秒ごとに Liquidate ログを読み、誰かが清算したブロックと比べる：
       won  … 清算が shot のブロック +2 以降（こちらが次のブロックに出せていれば先に取れた）
       tie  … shot のブロック +1（同じブロックで順番争い）
       lost … shot のブロック以前（相手が先に気づいていた）
     見張りリストに無かった借り手の清算は missed_unwatched として数える。
実資金・送信・鍵は一切使わない。RPC は中継（paper レーン）だけ。自己完結。
限界：公開 RPC 経由なので、気づくまでの遅れ（since_block_ms）は提供元しだい。有料 RPC の WebSocket に替えると縮む。
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RELAY = "http://127.0.0.1:8545/paper/base"
API = "https://api.morpho.org/graphql"
HDR = {"X-QD-Caller": "fast_morpho_base", "X-QD-Fresh": "1"}   # 中継の 2 秒キャッシュを使わない
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"   # Base（bots/liq_paper_morpho_hilif の MORPHO_FALLBACK と同じ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
HEAD_POLL_SEC = float(os.environ.get("HEAD_POLL_SEC", "0.15"))   # 14:20：0.25→0.15（気づくまでの待ちを平均 125→75ms）
# 2026-12-18：見張りを広げる。前：HF≤1.08・最大250人で、見た清算 323 件のうち 322 件が見張りの外（missed_unwatched）。
# 急落では価格が 1 ブロックで動き HF 1.08 超→1 未満になる借り手が出る。毎ブロックの判定は oracle の価格だけ、
# 借り手の量は SNAP_SEC ごとなので、人数を増やしても反応時間はほぼ変わらない（変わったら下の値を戻す）。
WATCH_HF = float(os.environ.get("WATCH_HF", "1.20"))
WATCH_MAX = int(os.environ.get("WATCH_MAX", "800"))
MIN_DEBT_USD = 20.0
CHUNK = 120
SNAP_SEC = 20     # 借り手の量・市場の合計を読み直す間隔（利息は 20 秒ではほぼ変わらない）
GAS_USD = 0.03
HERE = Path(__file__).resolve().parent
Q = """query($c:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { healthFactor user{address}
  market{marketId lltv} state{borrowAssetsUsd collateralUsd} } } }""" % WATCH_HF


def kec(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


T_LIQ = "0x" + kec("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_PARAMS, S_TS = sel("idToMarketParams(bytes32)"), sel("getCurrentBlockTimestamp()")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
SESSION = requests.Session()


def rpc(method, params, timeout=3):
    j = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=HDR,
                     timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def multicall(calls):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])
    ret = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
    return decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]


def lif(lltv):
    return min(1.15, 1 / (1 - 0.3 * (1 - lltv)))


def load(p, default):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return default


def log_event(ev):
    with open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def pct(xs, q):
    if not xs:
        return None
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


class Bot:
    def __init__(self):
        self.stats = load(HERE / "stats.json", {})
        self.stats.setdefault("blocks", 0)
        for k in ("shots", "won", "tie", "lost", "missed_unwatched", "liqs_seen", "errors", "head_gaps", "eval_errors"):
            self.stats.setdefault(k, 0)
        self.stats.setdefault("est_net_won_usd", 0.0)
        self.proc_ms, self.since_ms = [], []
        self.watch = []          # [(market_id, user, lltv, debt_usd, coll_usd)]
        self.params = {}         # market_id -> oracle
        self.open = {}           # user:market -> shot
        self.last_watch = 0
        self.last_logs = 0
        self.log_from = None
        self.last_head = None
        self.pool = ThreadPoolExecutor(max_workers=4)
        # 2026-12-14 13:30：毎ブロック全員（223人・3チャンク）を読むと判断に p50 327ms かかり、since_block p50 514ms で 0.5 秒に届かなかった。
        # 健全度が変わるのはほぼ価格（oracle）だけなので、借り手の量と市場の合計は SNAP_SEC ごとに読み直して覚え、
        # 毎ブロックは timestamp と oracle の価格だけ（1 回の小さな eth_call）を読んで手元で計算する。
        self.snap = {}            # key -> (borrow_shares, collateral)
        self.mkt = {}             # market -> (totalBorrowAssets, totalBorrowShares)
        self.last_snap = 0

    # ---- 見張りリスト ----
    def refresh_watch(self):
        r = requests.post(API, json={"query": Q, "variables": {"c": [8453]}}, timeout=30).json()
        items = (r.get("data") or {}).get("marketPositions", {}).get("items", [])
        w = []
        for it in items:
            st = it.get("state") or {}
            debt = float(st.get("borrowAssetsUsd") or 0)
            if debt < MIN_DEBT_USD:
                continue
            w.append((it["market"]["marketId"].lower(), it["user"]["address"].lower(), int(it["market"]["lltv"]) / 1e18,
                      debt, float(st.get("collateralUsd") or 0)))
        w.sort(key=lambda x: -x[3])
        self.watch = w[:WATCH_MAX]
        for mid in {x[0] for x in self.watch} - set(self.params):
            res = rpc("eth_call", [{"to": MORPHO, "data": "0x" + (S_PARAMS + bytes.fromhex(mid[2:])).hex()}, "latest"], 10)
            self.params[mid] = "0x" + bytes.fromhex(res[2:])[64 + 12:96].hex()   # (loan, coll, oracle, irm, lltv) の oracle
        self.stats["watching"] = len(self.watch)
        self.stats["watch_hf_max"] = WATCH_HF

    # ---- 借り手の量と市場の合計（SNAP_SEC ごと） ----
    def snapshot(self):
        mids = sorted({x[0] for x in self.watch})
        calls = [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids]
        calls += [(MORPHO, S_POS + bytes.fromhex(m[2:]) + encode(["address"], [u])) for m, u, *_ in self.watch]
        chunks = [calls[i:i + CHUNK] for i in range(0, len(calls), CHUNK)]
        res = [x for p in self.pool.map(multicall, chunks) for x in p]
        mkt = {}
        for m, (ok, b) in zip(mids, res[:len(mids)]):
            if ok:
                v = decode(["uint128"] * 6, b[:192])
                mkt[m] = (v[2], v[3])
        snap = {}
        for (m, u, *_), (ok, b) in zip(self.watch, res[len(mids):]):
            if ok:
                _, bs, coll = decode(["uint256", "uint128", "uint128"], b[:96])
                snap[f"{u}:{m}"] = (bs, coll)
        self.mkt, self.snap = mkt, snap

    def evaluate_fast(self, head, t_seen):
        """毎ブロック：timestamp と oracle の価格だけを読み、覚えた量で健全度を計算する。"""
        mids = sorted(self.mkt)
        oracles = sorted({self.params[m] for m in mids if m in self.params})
        res = multicall([(MULTICALL3, S_TS)] + [(o, S_PRICE) for o in oracles])
        t_done = time.time()
        ts = decode(["uint256"], res[0][1])[0] if res[0][0] else None
        px = {o: decode(["uint256"], b[:32])[0] for o, (ok, b) in zip(oracles, res[1:]) if ok}
        for (m, u, lltv, debt_usd, coll_usd) in self.watch:
            key = f"{u}:{m}"
            if key not in self.snap or m not in self.mkt or self.params.get(m) not in px or key in self.open:
                continue
            bs, coll = self.snap[key]
            if bs == 0:
                continue
            tba, tbs = self.mkt[m]
            borrowed = (bs * (tba + 1) + (tbs + 10 ** 6) - 1) // (tbs + 10 ** 6)
            if borrowed > coll * px[self.params[m]] // 10 ** 36 * int(lltv * 1e18) // 10 ** 18:
                f = lif(lltv)
                repay = min(debt_usd, coll_usd / f) if coll_usd else 0.0
                shot = {"t": t_done, "block": head, "market": m, "user": u, "est_net": round(repay * (f - 1) - GAS_USD, 2),
                        "bad_debt": coll_usd < debt_usd, "proc_ms": round((t_done - t_seen) * 1000),
                        "since_block_ms": None if ts is None else round((t_done - ts) * 1000), "mode": "fast"}
                self.open[key] = shot
                self.stats["shots"] += 1
                log_event({"event": "shot", **shot})
        self.proc_ms = (self.proc_ms + [(t_done - t_seen) * 1000])[-2000:]
        if ts is not None:
            self.since_ms = (self.since_ms + [(t_done - ts) * 1000])[-2000:]

    # ---- 1 ブロックの判定（全員を読む。旧方式・比較用） ----
    def evaluate(self, head, t_seen):
        mids = sorted({x[0] for x in self.watch})
        oracles = sorted({self.params[m] for m in mids if m in self.params})
        calls = [(MULTICALL3, S_TS)]
        calls += [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids]
        calls += [(o, S_PRICE) for o in oracles]
        calls += [(MORPHO, S_POS + bytes.fromhex(m[2:]) + encode(["address"], [u])) for m, u, *_ in self.watch]
        chunks = [calls[i:i + CHUNK] for i in range(0, len(calls), CHUNK)]
        parts = list(self.pool.map(multicall, chunks))
        res = [x for p in parts for x in p]
        t_done = time.time()
        ts = decode(["uint256"], res[0][1])[0] if res[0][0] else None
        i = 1
        mkt = {}
        for m in mids:
            ok, b = res[i]
            i += 1
            if ok:
                v = decode(["uint128"] * 6, b[:192])
                mkt[m] = (v[2], v[3])
        px = {}
        for o in oracles:
            ok, b = res[i]
            i += 1
            if ok:
                px[o] = decode(["uint256"], b[:32])[0]
        for (m, u, lltv, debt_usd, coll_usd) in self.watch:
            ok, b = res[i]
            i += 1
            if not ok or m not in mkt or self.params.get(m) not in px:
                continue
            _, bs, coll = decode(["uint256", "uint128", "uint128"], b[:96])
            if bs == 0:
                continue
            tba, tbs = mkt[m]
            borrowed = (bs * (tba + 1) + (tbs + 10 ** 6) - 1) // (tbs + 10 ** 6)
            max_borrow = coll * px[self.params[m]] // 10 ** 36 * int(lltv * 1e18) // 10 ** 18
            key = f"{u}:{m}"
            if borrowed > max_borrow and key not in self.open:
                f = lif(lltv)
                repay = min(debt_usd, coll_usd / f) if coll_usd else 0.0
                est = repay * (f - 1) - GAS_USD
                shot = {"t": t_done, "block": head, "market": m, "user": u, "est_net": round(est, 2),
                        "bad_debt": coll_usd < debt_usd, "proc_ms": round((t_done - t_seen) * 1000),
                        "since_block_ms": None if ts is None else round((t_done - ts) * 1000)}
                self.open[key] = shot
                self.stats["shots"] += 1
                log_event({"event": "shot", **shot})
        self.proc_ms = (self.proc_ms + [(t_done - t_seen) * 1000])[-2000:]
        if ts is not None:
            self.since_ms = (self.since_ms + [(t_done - ts) * 1000])[-2000:]

    # ---- 誰が取ったか ----
    def check_logs(self, head):
        if self.log_from is None:
            self.log_from = head
            return
        if head < self.log_from:
            return
        logs = rpc("eth_getLogs", [{"address": MORPHO, "topics": [T_LIQ], "fromBlock": hex(self.log_from),
                                    "toBlock": hex(head)}], 15)
        self.log_from = head + 1
        for lg in logs:
            self.stats["liqs_seen"] += 1
            mid, borrower = lg["topics"][1].lower(), "0x" + lg["topics"][3][-40:].lower()
            b = int(lg["blockNumber"], 16)
            shot = self.open.pop(f"{borrower}:{mid}", None)
            if shot is None:
                self.stats["missed_unwatched"] += 1
                log_event({"event": "missed", "block": b, "market": mid, "user": borrower, "tx": lg["transactionHash"]})
                continue
            d = b - shot["block"]
            res = "won" if d >= 2 else ("tie" if d == 1 else "lost")
            self.stats[res] += 1
            if res == "won" and not shot["bad_debt"]:
                self.stats["est_net_won_usd"] = round(self.stats["est_net_won_usd"] + shot["est_net"], 2)
            log_event({"event": res, "block_diff": d, **shot, "tx": lg["transactionHash"]})

    def save(self):
        s = self.stats
        s["proc_ms_p50"], s["proc_ms_p95"] = pct(self.proc_ms, 0.5), pct(self.proc_ms, 0.95)
        s["since_block_ms_p50"], s["since_block_ms_p95"] = pct(self.since_ms, 0.5), pct(self.since_ms, 0.95)
        s["within_500ms_share"] = (round(sum(1 for x in self.since_ms if x <= 500) / len(self.since_ms), 3)
                                   if self.since_ms else None)
        s["open_shots"] = len(self.open)
        s["updated"] = int(time.time())
        (HERE / "stats.json").write_text(json.dumps(s, indent=1))

    def run(self):
        last_save = 0
        while True:
            now = time.time()
            try:
                if now - self.last_watch > 120:
                    self.refresh_watch()
                    self.last_watch = now
                    self.last_snap = 0
                if now - self.last_snap > SNAP_SEC and self.watch:
                    self.snapshot()
                    self.last_snap = now
                head = int(rpc("eth_blockNumber", []), 16)
                t_seen = time.time()
                if self.last_head is None or head > self.last_head:
                    if self.last_head is not None and head > self.last_head + 2:
                        self.stats["head_gaps"] += 1          # 1 ブロック以上見逃した（気づくのが遅い）
                    self.last_head = head
                    self.stats["blocks"] += 1
                    if self.watch and self.snap:
                        try:
                            self.evaluate_fast(head, t_seen)
                        except Exception as e:  # noqa: BLE001
                            self.stats["eval_errors"] += 1
                            self.stats["last_error"] = str(e)[:160]
                if now - self.last_logs > 30:
                    self.check_logs(head)
                    self.last_logs = now
                    for k, sh in list(self.open.items()):   # 1 時間誰も取らなければ放置（競争の無い機会の候補）
                        if now - sh["t"] > 3600:
                            log_event({"event": "open_1h", **sh})
                            self.open.pop(k)
            except Exception as e:  # noqa: BLE001
                self.stats["errors"] += 1
                self.stats["last_error"] = str(e)[:160]
                time.sleep(1)
            if now - last_save > 30:
                self.save()
                last_save = now
            time.sleep(HEAD_POLL_SEC)


if __name__ == "__main__":
    Bot().run()
