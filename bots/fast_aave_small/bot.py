"""fast_aave_small：Aave v3 の「小口」の清算を、新しいブロックから 0.5 秒以内に判断する paper bot（4 チェーン）。

なぜ（オーナー指示 2026-12-14 12:56「数分おきの見回りで残りものしか見えない。これも改善、記事通りに」）：
  - 見回り型（liq_paper_aave、1〜5 分おき）は、取れる清算を他者に数秒で取られ、不良債権や凍結市場の残りものしか見えなかった。
  - 記事（notes/sources/aikawa-hibiki.md）：大口の清算はインフラと原資で勝てない → 小口の一時的なエッジを広く拾う。
    大手の清算 bot が採算の合わない小口（借入 20〜5,000 ドル）でも、L2 のガス代（数セント）ならプラスになりうる。
仕組み（チェーンごとに 1 本のスレッド）：
  1. 借り手の一覧：Borrow ログを新しい方から遡って集める（1 日分まで）。10 分ごとに全員の getUserAccountData を Multicall3 で読み、
     HF ≤ 1.05 かつ借入 20〜5,000 ドルの人を見張りリストにする。
  2. 0.5 秒ごとに eth_blockNumber。新しいブロックが出たら見張りリスト全員を Multicall3 の 1 回で読み、HF<1 なら shot（模擬送信）。
  3. 反応時間（proc_ms・since_block_ms）と、LiquidationCall ログとの比較（won/tie/lost/missed）を stats.json に出す。
推定純益は目安（返済 = 借入の 50%、ボーナス 5%、ガスはチェーンごとの目安）。本番の条件 1A には、同じ取引の eth_call での試算が別に要る。
実資金・送信・鍵は使わない。RPC は中継（paper レーン、X-QD-Fresh でキャッシュなし）だけ。自己完結。
"""
import json
import threading
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RELAY = "http://127.0.0.1:8545/paper/"
HDR = {"X-QD-Caller": "fast_aave_small", "X-QD-Fresh": "1"}
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
HERE = Path(__file__).resolve().parent
HEAD_POLL_SEC = 0.5
FULL_SCAN_SEC = 600
WATCH_HF = 1.05
# 12-18 18:20：上限 5,000 → 5,000 万ドル（実質なし）。24 時間の清算の純益 745 ドルのうち 401 ドルは Mantle の 1 件で、小口だけの見張りでは測れない。
# 先に見られたか（won/tie/lost/missed）を大口も含めて測る。見張りは HF の低い順に WATCH_MAX 人まで
DEBT_MIN, DEBT_MAX = 20.0, 50_000_000.0
WATCH_MAX = 200
CHUNK = 150
# プールのアドレスは bots/liq_paper_aave/markets.json で確かめ済み。gas_usd は清算1回の目安。
CHAINS = {
    "base": {"pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5", "block_sec": 2.0, "log_chunk": 2000, "gas_usd": 0.03},
    "arbitrum": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 0.25, "log_chunk": 10000, "gas_usd": 0.05},
    "optimism": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 2.0, "log_chunk": 500, "gas_usd": 0.03},
    "polygon": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 2.0, "log_chunk": 2000, "gas_usd": 0.03},
    # 15:50（オーナー「市場が少なすぎる。あいかわさんと比べて」）：4 → 14 チェーン。増やした分は中継の負荷を抑えるため 1 秒ごと
    "avalanche": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "block_sec": 2.0, "log_chunk": 2000, "gas_usd": 0.03, "poll": 1.0},
    "bsc": {"pool": "0x6807dc923806fE8Fd134338EABCA509979a7e0cB", "block_sec": 0.75, "log_chunk": 5000, "gas_usd": 0.03, "poll": 1.0},
    "gnosis": {"pool": "0xb50201558B00496A145fE76f7424749556E326D8", "block_sec": 5.0, "log_chunk": 2000, "gas_usd": 0.01, "poll": 1.0},
    "scroll": {"pool": "0x11fCfe756c05AD438e312a7fd934381537D3cFfe", "block_sec": 1.0, "log_chunk": 2000, "gas_usd": 0.03, "poll": 1.0},
    "linea": {"pool": "0xc47b8C00b0f69a36fa203Ffeac0334874574a8Ac", "block_sec": 2.0, "log_chunk": 2000, "gas_usd": 0.03, "poll": 1.0},
    "sonic": {"pool": "0x5362dBb1e601abF3a4c14c22ffEdA64042E5eAA3", "block_sec": 1.0, "log_chunk": 2000, "gas_usd": 0.01, "poll": 1.0},
    "celo": {"pool": "0x3E59A31363E2ad014dcbc521c4a0d5757d9f3402", "block_sec": 1.0, "log_chunk": 2000, "gas_usd": 0.01, "poll": 1.0},
    "mantle": {"pool": "0x458F293454fE0d67EC0655f3672301301DD51422", "block_sec": 2.0, "log_chunk": 2000, "gas_usd": 0.03, "poll": 1.0},
    "soneium": {"pool": "0xDd3d7A7d03D9fD9ef45f3E587287922eF65CA38B", "block_sec": 2.0, "log_chunk": 2000, "gas_usd": 0.01, "poll": 1.0},
    "ink": {"pool": "0x2816cf15F6d2A220E789aA011D5EE4eB6c47FEbA", "block_sec": 1.0, "log_chunk": 2000, "gas_usd": 0.01, "poll": 1.0},
}
BACKFILL_SEC = 30 * 86400   # 13:30：1 日分では借り手が 23〜122 人しか集まらず見張りが 0 → 30 日分を少しずつ遡る
CLOSE_FACTOR, BONUS = 0.5, 0.05


def kec(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


T_BORROW = "0x" + kec("Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_REPAY = "0x" + kec("Repay(address,address,address,uint256,bool)").hex()
T_LIQ = "0x" + kec("LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
S_UAD, S_TS = sel("getUserAccountData(address)"), sel("getCurrentBlockTimestamp()")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")


def rpc(chain, method, params, timeout=8):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def multicall(chain, calls):
    out = []
    for i in range(0, len(calls), CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + CHUNK]])
        ret = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"], 15)
        out += decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]
    return out


def get_logs(chain, addr, topic, frm, to, depth=0):
    try:
        return rpc(chain, "eth_getLogs", [{"address": addr, "topics": [topic], "fromBlock": hex(frm), "toBlock": hex(to)}], 20)
    except RuntimeError as e:
        if to - frm >= 20 and depth < 7 and any(w in str(e).lower() for w in ("range", "limit", "too many", "block", "large")):
            mid = (frm + to) // 2
            return get_logs(chain, addr, topic, frm, mid, depth + 1) + get_logs(chain, addr, topic, mid + 1, to, depth + 1)
        raise


def pct(xs, q):
    if not xs:
        return None
    s = sorted(xs)
    return round(s[min(len(s) - 1, int(q * len(s)))])


LOCK = threading.Lock()


def log_event(ev):
    with LOCK, open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


class Chain(threading.Thread):
    def __init__(self, name, cfg, stats):
        super().__init__(daemon=True)
        self.n, self.c = name, cfg
        self.s = stats.setdefault(name, {})
        for k in ("blocks", "shots", "won", "tie", "lost", "missed", "liqs_seen", "errors", "eval_errors", "head_gaps", "borrowers"):
            self.s.setdefault(k, 0)
        self.s.setdefault("est_net_won_usd", 0.0)
        self.users, self.watch, self.open = set(), [], {}
        self.proc, self.since = [], []
        self.back = self.fwd = None
        self.last_full = self.last_logs = 0
        self.liq_from = None

    def collect_borrowers(self, head):
        """借り手を集める：新しい分を毎回、古い分は 30 日前まで少しずつ遡る。
        12-18 18:20 Opus（オーナー指示「Mantle を毎ブロック見る」）：Mantle は借り手 14・見張り 0 で、24 時間の清算 8/8 を見ていなかった（1 件は純益 400 ドル）。
          - Borrow に加えて Repay（user＝topics[2]）・LiquidationCall（user＝topics[3]）の相手も借り手にする。
          - 遡りが失敗しても諦めない（前は 1 回の失敗で遡りを捨てていた。中継の再起動でも止まる）。位置を残して次の回（10 分後）に続ける。
          - 借り手と位置をファイルに残し、再起動しても続きから。"""
        self.load_saved()

        def add(lo, hi):
            for topic, idx in ((T_BORROW, 2), (T_REPAY, 2), (T_LIQ, 3)):
                for lg in get_logs(self.n, self.c["pool"], topic, lo, hi):
                    tp = lg.get("topics") or []
                    if len(tp) > idx:
                        self.users.add("0x" + tp[idx][-40:].lower())
        if self.fwd is None:
            self.fwd = self.back = head
        if head > self.fwd:
            if head - self.fwd > 20 * self.c["log_chunk"]:      # 長く止まっていた後は、新しい 20 区間分だけ読む
                self.fwd = head - 20 * self.c["log_chunk"]
            add(self.fwd + 1, head)
            self.fwd = head
        floor = head - int(BACKFILL_SEC / self.c["block_sec"])
        self.s.pop("backfill_stopped", None)
        for _ in range(20):  # 1 回で最大 20 区間
            if self.back <= floor:
                break
            lo = max(floor, self.back - self.c["log_chunk"])
            try:
                add(lo, self.back - 1)
            except Exception as e:  # noqa: BLE001
                self.s["backfill_error"] = str(e)[:120]
                self.s["backfill_fails"] = self.s.get("backfill_fails", 0) + 1
                break
            self.back = lo
        self.s["borrowers"] = len(self.users)
        self.s["backfill_hours"] = round((head - self.back) * self.c["block_sec"] / 3600, 1)
        self.save()

    def _saved_path(self):
        return HERE / f"users_{self.n}.json"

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
            self._saved_path().write_text(json.dumps({"t": time.time(), "back": self.back, "fwd": self.fwd, "users": sorted(self.users)[:100000]}))
        except OSError:
            pass

    def full_scan(self):
        users = list(self.users)
        res = multicall(self.n, [(self.c["pool"], S_UAD + encode(["address"], [u])) for u in users])
        w = []
        for u, (ok, b) in zip(users, res):
            if not ok:
                continue
            coll, debt, _, _, _, hf = decode(["uint256"] * 6, b[:192])
            debt_usd = debt / 1e8
            if debt_usd == 0:
                self.users.discard(u)
                continue
            if hf / 1e18 <= WATCH_HF and DEBT_MIN <= debt_usd <= DEBT_MAX:
                w.append((u, debt_usd, coll / 1e8, hf / 1e18))
        w.sort(key=lambda x: x[3])
        self.watch = w[:WATCH_MAX]
        self.s["watching"] = len(self.watch)

    def evaluate(self, head, t_seen):
        calls = [(MULTICALL3, S_TS)] + [(self.c["pool"], S_UAD + encode(["address"], [u])) for u, *_ in self.watch]
        res = multicall(self.n, calls)
        t_done = time.time()
        ts = decode(["uint256"], res[0][1])[0] if res[0][0] else None
        for (u, *_), (ok, b) in zip(self.watch, res[1:]):
            if not ok:
                continue
            coll, debt, _, _, _, hf = decode(["uint256"] * 6, b[:192])
            if hf < 10 ** 18 and debt > 0 and u not in self.open:
                debt_usd, coll_usd = debt / 1e8, coll / 1e8
                repay = min(debt_usd * CLOSE_FACTOR, coll_usd / (1 + BONUS))
                est = repay * BONUS - self.c["gas_usd"]
                shot = {"chain": self.n, "t": t_done, "block": head, "user": u, "debt_usd": round(debt_usd, 2),
                        "hf": round(hf / 1e18, 4), "est_net": round(est, 3), "proc_ms": round((t_done - t_seen) * 1000),
                        "since_block_ms": None if ts is None else round((t_done - ts) * 1000)}
                self.open[u] = shot
                self.s["shots"] += 1
                log_event({"event": "shot", **shot})
        self.proc = (self.proc + [(t_done - t_seen) * 1000])[-2000:]
        if ts is not None:
            self.since = (self.since + [(t_done - ts) * 1000])[-2000:]

    def check_liqs(self, head):
        if self.liq_from is None:
            self.liq_from = head
            return
        if head < self.liq_from:
            return
        logs = get_logs(self.n, self.c["pool"], T_LIQ, self.liq_from, head)
        self.liq_from = head + 1
        for lg in logs:
            self.s["liqs_seen"] += 1
            user = "0x" + lg["topics"][3][-40:].lower()
            b = int(lg["blockNumber"], 16)
            shot = self.open.pop(user, None)
            if shot is None:
                self.s["missed"] += 1
                continue
            d = b - shot["block"]
            r = "won" if d >= 2 else ("tie" if d == 1 else "lost")
            self.s[r] += 1
            if r == "won":
                self.s["est_net_won_usd"] = round(self.s["est_net_won_usd"] + shot["est_net"], 3)
            log_event({"event": r, "block_diff": d, **shot, "tx": lg["transactionHash"]})

    def summarize(self):
        s = self.s
        s["proc_ms_p50"], s["proc_ms_p95"] = pct(self.proc, 0.5), pct(self.proc, 0.95)
        s["since_block_ms_p50"], s["since_block_ms_p95"] = pct(self.since, 0.5), pct(self.since, 0.95)
        s["within_500ms_share"] = round(sum(1 for x in self.since if x <= 500) / len(self.since), 3) if self.since else None
        if self.c["block_sec"] < 1:   # Arbitrum はブロックの時刻が秒単位なので since_block は平均 0.5 秒ほど大きく出る（proc_ms を見る）
            s["since_block_note"] = "timestamp は秒単位。since_block は最大 1 秒多く出る"
        s["open_shots"] = len(self.open)

    def run(self):
        last = None
        while True:
            now = time.time()
            try:
                head = int(rpc(self.n, "eth_blockNumber", []), 16)
                t_seen = time.time()
                if last is None or head > last:
                    if last is not None and head > last + max(1, int(HEAD_POLL_SEC / self.c["block_sec"])) + 1:
                        self.s["head_gaps"] += 1
                    last = head
                    self.s["blocks"] += 1
                    if self.watch:
                        try:
                            self.evaluate(head, t_seen)
                        except Exception as e:  # noqa: BLE001
                            self.s["eval_errors"] += 1
                            self.s["last_error"] = str(e)[:160]
                if now - self.last_full > FULL_SCAN_SEC:
                    self.last_full = now   # 13:30：失敗しても 0.5 秒ごとに繰り返さない（Optimism で 306 回連続エラー）
                    try:
                        self.collect_borrowers(head)
                    except Exception as e:  # noqa: BLE001  遡りの失敗（archive を断る提供元）は見張りを止めない
                        self.s["backfill_error"] = str(e)[:160]
                        self.back = self.fwd   # 古い区間はあきらめ、新しい分だけ集める
                    if self.users:
                        self.full_scan()
                if now - self.last_logs > 30:
                    self.check_liqs(head)
                    self.last_logs = now
                    for u, sh in list(self.open.items()):
                        if now - sh["t"] > 3600:
                            log_event({"event": "open_1h", **sh})
                            self.open.pop(u)
            except Exception as e:  # noqa: BLE001
                self.s["errors"] += 1
                self.s["last_error"] = str(e)[:160]
                time.sleep(2)
            time.sleep(self.c.get("poll", HEAD_POLL_SEC))


# 12-22 オーナー指示「本番と重複している paper を減らす」：本番の liq_flash_l2 が同じプールを見ているので、ここでは動かさない
LIVE_COVERED = {"base", "arbitrum", "optimism", "polygon", "avalanche", "bsc", "scroll", "ink"}


def main():
    try:
        stats = json.loads((HERE / "stats.json").read_text())
    except Exception:  # noqa: BLE001
        stats = {}
    for n in LIVE_COVERED:
        stats.pop(n, None)          # 止めた市場の古い数字を成績に残さない
    threads = [Chain(n, c, stats) for n, c in CHAINS.items() if n not in LIVE_COVERED]
    for t in threads:
        t.start()
    while True:
        time.sleep(30)
        for t in threads:
            t.summarize()
        stats["updated"] = int(time.time())
        (HERE / "stats.json").write_text(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
