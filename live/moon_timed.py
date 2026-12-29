"""Moonwell（Base）で、値段の更新が入る直前から、安い取引を続けて送る（ai_live.py の一部）。

オーナー許可（12-29、会話）：「Moonwell の bot が、値段の更新と運営の変更の直前から取引を送れるように変えて、別の役の審査に通ったら本番に出してよいですか？
  （損の上限は 1 回の場面で 1 ドル、1 日 3 ドル）」→「はい」。許可は Moonwell のこの場面だけ。ほかの単位・チェーンには広げない。
  運営の変更の場面は入れていない：1 ドルの上限では、12-28 23:15 の実例を 1 件も取れなかった（notes/2026-12-29-2000-moonwell-ahead-of-update.md）
まねた相手（notes/2026-12-29-1530-moonwell-two-moments.md）：
  0x86bb8786c438e1641725ed9cfff8d5da39a6fe7b（契約 0x70bc0b56…、0x0d1c692760…）。30 秒ごとの刻みの前から、1 ブロックに 1 本ずつ送る
割り込みではない：見るのは、ブロックに入った更新の時刻と、公開の取引所の値段だけ。待っている取引は見ない。値段は動かさない。
早すぎた分・割れなかった分・先を越された分は、契約の中で全部取り消され、失うのはガス代だけ。

送る前の守り（1 つでも外れたら送らない）：
  - 契約が live/ai_reviewed.json に載っている単位だけ。関数は live.yaml の entry だけ（呼ぶ側の execute が見る）
  - 起きた後の状態を仮に置いた試算が通り、残るのが換金できるお金だけ（閉じ込めの確認）
  - 期待純利益がプラス：受け取り × 起きる見込み × 先に取れる見込み が、全部空振りした時のガス代より大きい
  - 送る前に最悪の額を帳簿に書く（書けなければ送らない）。結果が出たら差額だけ戻す。途中で止まっても、損は多めのまま残る
  - 続けて送る途中で 1 本でも断られたら、残りを出さない。通算の赤字が STOP_USD になったら、もう送らない
  - 1 回の場面 SCENE_USD・この送り方の 1 日 DAY_USD・1 回 x_per_tx_usd・全体の 1 日 n_daily_loss_usd・ガス価格の上限・残高・停止スイッチ・AUTO_RELEASE
"""
import copy
import hashlib
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

MOON_TIMED = {"fb_liq_moonwell_early_base": {"chain": "base", "kind": "tick"}}
SCENE_USD, DAY_USD = 1.0, 3.0      # 許可をもらった額。limits.yaml を上げても、ここは変えない
DAY_KEY = "moonwell_timed_loss_usd"      # 帳簿の 1 日の行の中で、この送り方の損を数える項目
STOP_USD = 3.0                     # 通算（ガス代 − 受け取り）の赤字がこの額になったら止める。続けるかは人が決める
L1_USD = 0.001                     # 1 本ごとの L1 の費用の余裕（実測は約 0.000004 ドル）
BLOCK_SEC, LAND = 0.2, 2           # Base のブロックの間隔。ブロック h が見えた時に送ると h + LAND に入る（12-26〜12-29 の実測 約 0.4 秒）
WIN = 0.2                          # 先に取れる見込み（bots/fb_liq_moonwell_early_base の WIN_PRIOR と同じ）。この送り方では未測定：最初の数十場面で測り直す
MISS_GAS = 750_000                 # 空振り 1 本のガス（12-29 の試算 54.8 万〜73.2 万）
MAX_GAS = 4_000_000
T_LIQ = "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"      # Moonwell の LiquidateBorrow
# 値段の口（Chainlink の代理の番地 → 更新の線）。12-27〜12-29 の 2 日の更新 2,000 件の、変化の下から 5〜10% の値。表に無い口は送らない
FEEDS = {
    "0x4ec5970fc728c5f65ba413992cd5ff6fd70fcff0": 0.005,      # AERO
    "0x50015f8b17fb2c290dde41fdc246ed0dcee93a8b": 0.0015,      # WETH
    "0xc01502b887d09b0f329981764268fc32a94cb453": 0.001,      # cbBTC
    "0x281f1d237fa1382d96f7a4fd190500d182042e3b": 0.005,      # cbXRP
    "0xeaf310161c9ef7c813a14f8fef6fb271434019f7": 0.005,      # VIRTUAL
    "0xc15d9944daefe2db03e53bef8dda25a56832c5fe": 0.005,      # WELL
    "0xe95e258bb6615d47515fc849f8542da651f12bf6": 0.005,      # MORPHO
    "0xaabc55ca55d70b034e4daa2551a224239890282f": 0.005,      # VVV
    "0xef7541b388a77c1709a3d44bfbfc5c1ed3f0ac94": 0.005,      # MAMO
}
# 予想のブロックの前後に 1 ブロック 1 本。12-27〜12-29 の予想の誤差は、どの口も 9 割以上が ±3 以内
TICK = {"before": 3, "after": 3, "tip_gwei": 0.0012}      # 更新の取引のチップは 84 回の 9 割が 0.0014 gwei 以上。それより低くして、同じブロックで更新の後ろに並ぶ
_ARM = {"th": None, "quiet": {}, "done": {}}
_LOCK = threading.Lock()
VERSION = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def quiet(chain, now=None):
    """続けて送る間（約 2〜3 秒）、同じアドレスのほかの取引を止める。番号がずれると、残りが届かない。"""
    return (time.time() if now is None else now) < _ARM["quiet"].get(chain, 0.0)


def p_move(ratio):
    """値段のずれ ÷ 更新の線 → 次の刻みで更新が来る見込み。12-28〜12-29 の AERO と cbXRP の刻みを、3 秒前の取引所の値段と比べて数えた値
    （2 つの合計で 12/114・24/53・41/55。cbXRP だけなら 0/38・4/11・6/6 で、低い方は表より悪い）。"""
    return 0.0 if ratio < 0.9 else 0.1 if ratio < 1.0 else 0.4 if ratio < 1.1 else 0.7


def feed_stub(rid, answer, at, dec):
    """値段の口の中身を「更新の後」に置き換えるコード（試算の中だけ）。decimals() には桁を、ほかの読みには（番号, 値段, 時刻, 時刻, 番号）を返す。"""
    word = lambda v: b"\x7f" + int(v).to_bytes(32, "big")  # noqa: E731
    head = bytes.fromhex("60003560e01c63313ce5671461")            # 先頭 4 バイトが decimals() か
    body = b"".join(word(v) + b"\x60" + bytes([32 * i]) + b"\x52" for i, v in enumerate((rid, answer, at, at, rid))) + bytes.fromhex("60a06000f3")
    return "0x" + (head + (len(head) + 3 + len(body)).to_bytes(2, "big") + b"\x57" + body + b"\x5b" + word(dec) + bytes.fromhex("60005260206000f3")).hex()


def _words(r):
    return [int(r[i:i + 64], 16) for i in range(2, len(r) - 63, 64)]


def _call(api, chain, to, data):
    return api.rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"], timeout=3)


def ahead(api, chain, t):
    """更新の後の状態の置き方。→ (試算の 1 ブロックの中身, 更新が来る見込み)。表と合わなければ例外（送らない）。"""
    pf = str(t.get("proxy", "")).lower()
    line = FEEDS.get(pf)
    if not line:
        raise RuntimeError("表に無い値段の口")
    rid, now, _, _, _ = _words(_call(api, chain, pf, "0xfeaf968c"))[:5]
    agg = "0x" + _call(api, chain, pf, "0x245a7bfc")[-40:]
    dec = int(_call(api, chain, pf, "0x313ce567"), 16)
    new, rid = int(t["answer"]), rid & (2 ** 64 - 1)
    if rid != int(t["after_round"]):
        raise RuntimeError("もう新しい更新が来た")
    if not 0.9 * now < new < now:
        raise RuntimeError("予想の値段が、今より安くないか離れすぎている")
    return {"stateOverrides": {agg: {"code": feed_stub(rid + 1, new, int(time.time()), dec)}}}, p_move((1 - new / now) / line)


def simulate(api, chain, to, data, state):
    """更新の後の状態で、本番と同じ取引を試す。→ (ログ, ガス)。取り消し・試せないときは例外（送らない）。"""
    calls = [{"from": api.OWNER, "to": to, "data": data, "gas": hex(MAX_GAS)}]
    r = api.rpc(chain, "eth_simulateV1", [{"blockStateCalls": [{**state, "calls": calls}], "traceTransfers": True}, "latest"], timeout=4)[0]["calls"]
    if len(r) != len(calls) or any(x.get("status") != "0x1" for x in r):
        raise RuntimeError(f"起きた後の試算で取り消し：{str([x.get('error') for x in r])[:160]}")
    return r[-1].get("logs") or [], int(r[-1]["gasUsed"], 16)


def fees(base, gas, npx, cap_gwei, room):
    """→ (本数, 1 本の上限の価格, チップ)。全部の本数の最悪の額を room 以内に収める。収まらなければ例外。"""
    n, tip = TICK["before"] + TICK["after"] + 1, int(TICK["tip_gwei"] * 1e9)
    top = base * 3 // 2 + tip
    while n > 3 and (gas * top / 1e18 * npx + L1_USD) * n > room:      # 混んでいる時は、端から減らす
        n -= 2
    if top > int(cap_gwei * 1e9) or (gas * top / 1e18 * npx + L1_USD) * n > room:
        raise RuntimeError("1 回の場面の上限かガス価格の上限に収まらない")
    return n, top, tip


def plan(api, unit, to, t, data, limits):
    """送る前の確認。→ dict。だめなら例外（送らない）。"""
    chain = MOON_TIMED[unit]["chain"]
    state, p = ahead(api, chain, t)
    logs, used = simulate(api, chain, to, data, state)
    ok, why, usd = api.cash_delta(chain, to, logs, api.CASH.get(chain) or {})
    if not ok:
        raise RuntimeError(why)
    npx, cap = api.native_usd(chain) or 0, api.chain_cap(limits, chain)
    if not npx or not cap:
        raise RuntimeError("ガスの上限・価格")
    tot = api.jload_strict(report_path(api)).get("total") or {}
    if tot.get("gas_usd", 0.0) - tot.get("received_usd", 0.0) >= STOP_USD:
        raise RuntimeError(f"通算の赤字が {STOP_USD:.0f} ドルになったので止めている")
    today = api.ledger()[1]
    lost = float(today.get(DAY_KEY, 0.0))
    room = min(SCENE_USD, DAY_USD - lost, limits.get("x_per_tx_usd", 0),
               limits.get("n_daily_loss_usd", 0) - api.others_loss() - today["loss_usd"] + today.get("deploy_usd", 0.0)) * 0.999
    if room <= 0:
        raise RuntimeError(f"1 日の損の上限（この送り方で {lost:.2f} ドル使った）")
    base = int(api.rpc(chain, "eth_getBlockByNumber", ["latest", False], timeout=3)["baseFeePerGas"], 16)
    gas = min(MAX_GAS, int(used * 1.25))
    n, top, tip = fees(base, gas, npx, cap, room)
    miss = MISS_GAS * (base + tip) * n / 1e18 * npx
    if usd * p * WIN <= miss:
        raise RuntimeError(f"期待純利益がマイナス（受け取り {usd:.2f}・見込み {p * WIN:.2f}・空振り {miss:.3f} ドル）")
    if int(api.rpc(chain, "eth_getBalance", [api.OWNER, "latest"], timeout=3), 16) < gas * top * n:
        raise RuntimeError("残高不足")
    return {"n": n, "gas": gas, "top": top, "tip": tip, "npx": npx, "usd": usd, "p": p, "worst": gas * top / 1e18 * npx + L1_USD, "miss": miss}


def report_path(api):
    return api.OUT.with_name("ai_live_moon.json")


def book(api, day, add):
    """帳簿の day の行に足す（引く時は負の数）。書けなければ例外。→ その日の行"""
    led, _ = api.ledger()
    before = copy.deepcopy(led)
    row = led.setdefault(day, {"loss_usd": 0.0, "sent": 0, "deploys": 0})
    for k, v in add.items():
        row[k] = round(row.get(k, 0) + v, 6)
    api.save_ledger(led, before)
    return api.ledger()[0][day]      # 書いた後の値を読み直す（同時に書いたほかの分も入る）


def replies(api, chain, jobs):
    """送った返事を番号の順に集める。最初に断られた番号より後ろは覚えない（覚えると、いつもの送信が抜けた番号を飛ばして詰まる）。"""
    gap = False
    for x, j in jobs:
        try:
            x["tx"] = j.result(15)
        except Exception as e:  # noqa: BLE001
            x["error"], gap = str(e)[:200], True
        if not gap:
            api.nonce_note(chain, x["nonce"])


def settle(api, chain, to, row, p, day, held):
    """受領書で確かめて、押さえた額 held との差を帳簿に戻す。受領書が無い分・返事が無い分は最悪の額のまま。"""
    tot, won, n = 0.0, 0.0, {"landed": 0, "reverted": 0, "unknown": 0}
    for x in row["txs"]:
        used = p["worst"]
        try:
            if "tx" not in x:
                used = 0.0 if "insufficient funds" in x.get("error", "").lower() else used      # 受け付けられていない
            elif rec := api.wait_receipt(chain, x["tx"], 12):
                used = api.fee_paid_usd(chain, rec, p["npx"])
                x.update(status=rec["status"], block=int(rec["blockNumber"], 16), index=int(rec["transactionIndex"], 16), gas_used=int(rec["gasUsed"], 16))
                if rec["status"] == "0x1":
                    read, _, got = api.cash_delta(chain, to, rec["logs"], api.CASH.get(chain) or {})
                    x["received_usd"] = round(got, 4) if read else None
                    won += max(got, 0.0) if read else 0.0
        except Exception as e:  # noqa: BLE001
            x["error"] = str(e)[:200]
        x["gas_usd"] = round(used, 6)
        tot += used
        n["landed" if x.get("status") == "0x1" else "reverted" if x.get("status") else "unknown"] += 1
    r = book(api, day, {"loss_usd": tot - held, DAY_KEY: tot - held, "profit_usd": won, "sent": len(row["txs"]), **{k: v for k, v in n.items() if v}})
    row["day_loss_usd"] = r[DAY_KEY]


def outcome(api, chain, t, row):
    """計測だけ：更新は来たか・その人を誰がどのブロックで取ったか（見込み p と WIN を直すため）。失敗しても何も止めない。"""
    try:
        row["came"] = _words(_call(api, chain, t["proxy"], "0xfeaf968c"))[0] & (2 ** 64 - 1) > int(t["after_round"])
        if t.get("who") and t.get("market"):
            logs = api.rpc(chain, "eth_getLogs", [{"address": t["market"], "topics": [T_LIQ], "fromBlock": hex(row["block"] - 5), "toBlock": hex(row["block"] + 10)}], timeout=4)
            hit = [x for x in logs if x["data"][2 + 64 + 24:2 + 128].lower() == t["who"][2:].lower()]
            row["taken"] = [{"block": int(x["blockNumber"], 16), "index": int(x["transactionIndex"], 16), "tx": x["transactionHash"]} for x in hit[:3]]
    except Exception as e:  # noqa: BLE001
        row["outcome_error"] = str(e)[:120]


def clock(api, chain):
    """→ (ブロックの番号, そのブロックが届いた時刻)。中継の qd_newHead が、届いた時刻も返す（同じサーバーの時計）。知らせが切れて古ければ例外（送らない）。"""
    r = api.rpc(chain, "qd_newHead", [0, 0], timeout=1)
    age = float(r["now"]) - float(r["t"])
    if not r["n"] or not 0 <= age < 1.0:
        raise RuntimeError(f"新しいブロックの知らせが古い（{age:.1f} 秒前）")
    return int(r["n"]), time.time() - age


def targets(block, n):
    """n 本が狙うブロック（予想のブロックを真ん中に）。"""
    return [block - n // 2 + i for i in range(n)]


def fire(api, unit, to, it, signer, limits):
    """確かめて、狙うブロックごとに 1 本ずつ送る。1 つの場面に 1 度だけ。"""
    t, chain = it["timed"], MOON_TIMED[unit]["chain"]
    row = {"unit": unit, "kind": t["kind"], "at": api.jst(), "why": str(it.get("why", ""))[:120], "txs": []}
    t0 = time.time()
    try:
        p = plan(api, unit, to, t, it["data"], limits)
        row.update(expected_usd=round(p["usd"], 3), p=p["p"], n=p["n"], gwei=round(p["top"] / 1e9, 5), gas=p["gas"], worst_usd=round(p["worst"] * p["n"], 4), plan_ms=round((time.time() - t0) * 1000))
        head, seen = clock(api, chain)
        block = int(t["block"])
        due = [seen + (k - LAND - head) * BLOCK_SEC for k in targets(block, p["n"])]
        row.update(block=block, head=head)
        if due[-1] - seen > 8:
            raise RuntimeError("時刻が遠すぎる")
        _ARM["quiet"][chain] = due[-1] + 20      # 返事を集めて番号を覚えたら外す
        if api.chain_busy(chain):
            raise RuntimeError("いつもの送信の結果を待っている")
        nonce = api.nonce_pick(chain, int(api.rpc(chain, "eth_getTransactionCount", [api.OWNER, "pending"], timeout=3), 16))
        cid = int(api.rpc(chain, "eth_chainId", [], timeout=3), 16)
        raws = list(api.BURST_POOL.map(lambda i: api.raw_tx(cid, nonce + i, signer, to, it["data"], p["gas"], p["top"], p["tip"]), range(p["n"])))
        late = sum(1 for d in due if time.time() > d + BLOCK_SEC / 2)      # もう過ぎた分は出さない（番号は前から詰める）
        if p["n"] - late < 2:
            raise RuntimeError(f"間に合わない（{late} 本遅れ）")
        day, held = datetime.now(timezone.utc).strftime("%Y-%m-%d"), p["worst"] * (p["n"] - late)
        now = book(api, day, {"loss_usd": held, DAY_KEY: held})      # 送る前に最悪の額を数える。書けなければ、ここで止まる（送らない）
        row["held_usd"] = round(held, 6)
        if now[DAY_KEY] > DAY_USD or api.others_loss() + now["loss_usd"] - now.get("deploy_usd", 0.0) > limits.get("n_daily_loss_usd", 0) or api.chain_busy(chain):
            book(api, day, {"loss_usd": -held, DAY_KEY: -held})
            raise RuntimeError("1 日の損の上限か、いつもの送信と重なった")
        jobs = []
        for i, (d, raw) in enumerate(zip(due[late:], raws)):
            time.sleep(max(0.0, d - time.time()))
            if api.KILL.exists() or not api.SWITCH.exists():
                row["stopped"] = True
                break
            if any(j.done() and j.exception() for _, j in jobs):      # 1 本でも断られたら、残りは出さない（番号が抜けている）
                row["refused"] = True
                break
            x = {"offset": late + i - p["n"] // 2, "late_ms": round((time.time() - d) * 1000), "nonce": nonce + i}
            row["txs"].append(x)
            jobs.append((x, api.BURST_POOL.submit(api.rpc, chain, "eth_sendRawTransaction", [raw])))
        replies(api, chain, jobs)
        _ARM["quiet"].pop(chain, None)
        settle(api, chain, to, row, p, day, held)
        if jobs:
            outcome(api, chain, t, row)
    except Exception as e:  # noqa: BLE001
        row["skipped"] = str(e)[:260]
    finally:
        _ARM["quiet"].pop(chain, None)
    try:
        f = report_path(api)
        old = api.jload(f, {}) or {}
        tot = old.get("total") or {"scenes": 0, "sent": 0, "landed": 0, "gas_usd": 0.0, "received_usd": 0.0, "skipped": 0}
        tot["skipped" if "skipped" in row and not row["txs"] else "scenes"] += 1
        tot["sent"] += len(row["txs"])
        tot["landed"] += sum(1 for x in row["txs"] if x.get("status") == "0x1")
        tot["gas_usd"] = round(tot["gas_usd"] + sum(x.get("gas_usd", 0.0) for x in row["txs"]), 6)
        tot["received_usd"] = round(tot["received_usd"] + sum(x.get("received_usd") or 0.0 for x in row["txs"]), 4)
        api.jsave(f, {"updated": api.jst(), "total": tot, "rows": ((old.get("rows") or []) + [row])[-120:]})
    except Exception:  # noqa: BLE001
        pass
    print("moon_timed", json.dumps(row, ensure_ascii=False)[:900], flush=True)
    return row


def arm(api, unit, to, it, signer_fn, limits, now, reviewed):
    """依頼を見たら、その場面の 1 度だけ別スレッドで送る。返り値は状態の文。"""
    c, t = MOON_TIMED[unit], it.get("timed")
    if unit not in reviewed or "sha256:" + VERSION not in str(reviewed.get("_moon_timed", "")):      # この部品も、別の役が今の版を審査するまで動かない
        return "直前から送る：まだ審査されていない"
    if not isinstance(t, dict) or t.get("kind") != c["kind"] or it.get("chain") != c["chain"] or not to:
        return "直前から送る：許していない単位・チェーン・場面"
    try:
        key = (unit, str(t["proxy"]).lower(), int(t["block"]))
    except (KeyError, TypeError, ValueError):
        return "直前から送る：依頼の中身が足りない"
    with _LOCK:
        for k in [k for k, v in _ARM["done"].items() if v < now - 3600]:
            del _ARM["done"][k]
        if key in _ARM["done"]:
            return "直前から送る：この場面はもう受けた"
        if _ARM["th"] is not None and _ARM["th"].is_alive():
            return "直前から送る：前の場面の結果を待っている"
        _ARM["done"][key] = now
        th = _ARM["th"] = threading.Thread(target=lambda: fire(api, unit, to, it, signer_fn(), limits), daemon=True)
        th.start()
    return "直前から送る：受けた"
