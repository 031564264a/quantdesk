"""値段の更新が来る時刻に合わせて、「更新を反映 → 清算」の取引を続けて送る（ai_live.py の一部。単位は FEED_BURST に書いたものだけ）。

オーナー許可（12-23 07:1x、会話）：「Celo の Moola の清算を、値段の更新時刻に合わせて、清算できると確かめる前に送ってよいですか」→「きょかします」。
  許可はこの 1 単位だけ。ほかの単位・チェーンには広げない。
まねた相手：Moola の大口の勝者 4 人（例 0xd66b0b8eb56d7cdd7a87adf218bb690e01b2c413、証拠 0x2ce406fd7207ac903e0eea73441dfa9c65c83a6e067e7d167699af09a3ed37cb）。
  4 人とも更新の前から何本か出し、1 つの取引の中で relay()（誰でも呼べる）→ 清算 → 換金をしている（notes/2026-12-22-2235-celo-same-block.md）。
割り込みではない：ほかの人の取引を見て前に入ることはしない。本物の Chainlink の値を、来るはずの時刻のすぐ後に反映するだけ。
早すぎた分は契約の先頭（NotUpdatedYet）で、割れなかった分・先を越された分は清算の失敗で取り消され、失うのはガス代だけ。

送る前の守り（1 つでも外れたら送らない）：
  - 別の役が契約を確かめて live/ai_reviewed.json に載せた単位だけ
  - 依頼の中身の番地（Chainlink の口・中継）が表のとおりで、「まだ来ていない更新」だけを待つ中身になっている
  - 値段が 1.5% 下がったと仮に置いた試算が通り、残るのが換金できるお金だけで、受け取りが MIN_USD 以上（閉じ込めの確認）
  - この単位の 1 日の損 DAY_USD・1 回の上限 x_per_tx_usd・全体の 1 日の上限 n_daily_loss_usd・ガス価格の上限・残高・停止スイッチ
"""
import copy
import json
import threading
import time

FEED_BURST = {"fb_liq_moola_celo": {
    "chain": "celo", "feed": "0x0568fd19986748ceff3301e55c0eb1e729e0ab7e", "agg": "0x5fb8bfaebe2dd6db2af308d293ea25e607d3a922",
    "relayer": "0xf2de36f13159b24f71b017ffdbbe2707e9276eec", "period": 270,
    # 更新は 270 秒後のブロックに入る（12.2 日・3,981 回の 95% が 270±1 秒）。ブロックは 1 秒おき。前・その時・後の 3 つを狙う（最初の値。送った結果で直す）
    "offsets": (-1.6, -0.6, 0.4),
    # 更新の取引のチップは 2〜5 gwei（12-23 の 4 件）。高いと更新より前に並んで外れるので、いちばん低い値に合わせる
    "tip_gwei": 2.0}}
DROP = 0.985                 # 試算で仮に置く値段：今の 98.5%
MIN_USD = 5.0                # 仮の試算の受け取りがこれ未満なら送らない（外れのガス代に見合わない）
TX_USD = 2.0                 # 3 本の合計の上限。全体の 1 回の上限を 5 ドルに上げても、許可をもらったときの 2 ドルのまま（12-23）
DAY_USD = 3.0                # この単位の 1 日（UTC）の損の上限。オーナーに示した見込み（1 日 約 2.9 ドル）に合わせた
MAX_GAS = 3_000_000
ARM_MIN, ARM_MAX = 8, 300    # 予定の何秒前の依頼を受けるか
SIG = "liquidateAfterRelay((address,uint256,address),uint8,address,address,address,uint256,((address,uint8,address)[],(address,uint8,address)[],uint16),uint256)"
_ARMED = {}


def feed_stub(answer, at):
    """Chainlink の口の中身を「更新後の値段」に置き換えるコード（試算の中だけ）。どの関数にも（8, 値段, 時刻, 時刻, 8）を返す。"""
    c = b"".join(b"\x7f" + int(v).to_bytes(32, "big") + b"\x60" + bytes([32 * i]) + b"\x52" for i, v in enumerate((8, answer, at, at, 8)))
    return "0x" + (c + b"\x60\xa0\x60\x00\xf3").hex()


def read_feed(api, c):
    """→ (今の値段, 最後の更新の時刻)"""
    r = api.rpc(c["chain"], "eth_call", [{"to": c["feed"], "data": "0xfeaf968c"}, "latest"], timeout=4)
    w = [int(r[2 + 64 * i:66 + 64 * i], 16) for i in range(5)]
    if not 0 < w[1] < 2 ** 200 or not w[3]:
        raise RuntimeError("値段が読めない")
    return w[1], w[3]


def check_data(api, c, data, updated_at):
    """依頼の中身が、表の番地で「次の更新だけを待つ」形か。違えば例外。"""
    from eth_abi import decode
    raw = bytes.fromhex(data[2:])
    if raw[:4] != api.kec(SIG.encode())[:4]:
        raise RuntimeError("関数が違う")
    (feed, need, relayer), *_rest, min_profit = decode([x for x in ("(address,uint256,address)", "uint8", "address", "address", "address", "uint256",
                                                                     "((address,uint8,address)[],(address,uint8,address)[],uint16)", "uint256")], raw[4:])
    if (feed.lower(), relayer.lower()) != (c["feed"], c["relayer"]):
        raise RuntimeError("値段の口か中継の番地が表と違う")
    if need != updated_at + 1:
        raise RuntimeError("次の更新を待つ中身でない（もう新しい更新が来た）")
    if min_profit <= 0:
        raise RuntimeError("最低利益が無い")


def simulate(api, c, to, data, answer, at):
    """値段と時刻だけを仮に進めて、本番と同じ取引を試す。→ (ログ, ガス)。取り消し・試せないときは例外（送らない）。"""
    r = api.rpc(c["chain"], "eth_simulateV1", [{"blockStateCalls": [{
        "blockOverrides": {"time": hex(at)}, "stateOverrides": {c["agg"]: {"code": feed_stub(answer, at)}},
        "calls": [{"from": api.OWNER, "to": to, "data": data, "gas": hex(MAX_GAS)}]}], "traceTransfers": True}, "latest"], timeout=6)
    x = r[0]["calls"][0]
    if x.get("status") != "0x1":
        raise RuntimeError(f"値段を下げた試算で取り消し：{str(x.get('error'))[:160]}")
    return x.get("logs") or [], int(x["gasUsed"], 16)


def day_loss(today, unit):
    return float((today.get("feed_loss_usd") or {}).get(unit, 0.0))


def plan(api, unit, to, data, at, limits):
    """送る前の確認。→ dict(gas, top, tip, worst, usd, npx)。だめなら例外（送らない）。"""
    c = FEED_BURST[unit]
    chain, n = c["chain"], len(c["offsets"])
    answer, updated = read_feed(api, c)
    if at != updated + c["period"]:
        raise RuntimeError("予定の時刻が、最後の更新と合わない")
    check_data(api, c, data, updated)
    logs, used = simulate(api, c, to, data, int(answer * DROP), at)
    ok, why, usd = api.cash_delta(chain, to, logs, api.CASH.get(chain) or {})
    if not ok:
        raise RuntimeError(why)
    npx, cap = api.native_usd(chain) or 0, api.chain_cap(limits, chain)
    if not npx or not cap:                                    # 上限の無いチェーンでは使わない（0 も出さない）
        raise RuntimeError("ガスの上限・価格")
    base = int(api.rpc(chain, "eth_getBlockByNumber", ["latest", False], timeout=4)["baseFeePerGas"], 16)
    tip = int(c["tip_gwei"] * 1e9)
    top, gas = base * 9 // 8 + tip, min(MAX_GAS, int(used * 1.2))
    if top > int(cap * 1e9):
        raise RuntimeError(f"ガス価格が上限を超える（{top / 1e9:.0f} > {cap:.0f} gwei）")
    worst = gas * top / 1e18 * npx                            # 1 本の最悪
    if usd < max(MIN_USD, 3 * worst * n):
        raise RuntimeError(f"受け取りの見込みが小さい（{usd:.2f} ドル）")
    if worst * n > min(limits.get("x_per_tx_usd", 0), TX_USD):
        raise RuntimeError("1 回の上限")
    bal = int(api.rpc(chain, "eth_getBalance", [api.OWNER, "latest"], timeout=4), 16)
    if bal < gas * top * n:
        raise RuntimeError(f"残高不足（要る {gas * top * n / 1e18:.2f}、ある {bal / 1e18:.2f}）")
    today = api.ledger()[1]
    if day_loss(today, unit) + worst * n > DAY_USD:
        raise RuntimeError(f"この単位の 1 日の損の上限（{day_loss(today, unit):.2f} ドル使った）")
    if api.others_loss() + today["loss_usd"] - today.get("deploy_usd", 0.0) + worst * n > limits.get("n_daily_loss_usd", 0):
        raise RuntimeError("1 日の損失の上限")
    return {"gas": gas, "top": top, "tip": tip, "worst": worst, "usd": usd, "npx": npx}


def settle(api, unit, to, row, jobs, p):
    """結果を受領書で確かめて帳簿に書く。受領書が無い分は最悪の額を損に数える。"""
    chain, tot = FEED_BURST[unit]["chain"], 0.0
    out, gap = [], False
    for t, j in jobs:
        used, won = p["worst"], 0.0
        try:
            t["tx"] = j.result(15)
            if "nonce" in t and not gap:      # 12-29：前の番号が断られていたら、後ろの番号は覚えない（覚えると、いつもの送信が抜けた番号を飛ばして詰まる）
                getattr(api, "nonce_note", lambda c, n: None)(chain, t["nonce"])      # 12-24：番号は送る係の中の 1 か所で数える
            rec = api.wait_receipt(chain, t["tx"], 12)
            if rec:
                used = int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice", "0x0"), 16) / 1e18 * p["npx"]
                t.update(status=rec["status"], block=int(rec["blockNumber"], 16), index=int(rec["transactionIndex"], 16), gas_used=int(rec["gasUsed"], 16))
                if rec["status"] == "0x1":
                    read, _, got = api.cash_delta(chain, to, rec["logs"], api.CASH.get(chain) or {})
                    t["received_usd"], won = (round(got, 4), max(got, 0.0)) if read else (None, 0.0)
        except Exception as e:  # noqa: BLE001
            t["error"] = str(e)[:200]
            gap = gap or "tx" not in t
            if "tx" not in t and "insufficient funds" in t["error"].lower():
                used = 0.0                                    # 受け付けられていない
        t["gas_usd"] = round(used, 6)
        tot += used
        out.append((used, won, "landed" if t.get("status") == "0x1" else "reverted" if t.get("status") else "unknown"))      # 受領書が無い＝結果不明（12-27。前は取り消しに数えていた）
    led, today = api.ledger()
    before = copy.deepcopy(led)
    for used, won, k in out:
        today["loss_usd"] = round(today["loss_usd"] + used, 6)
        today["profit_usd"] = round(today.get("profit_usd", 0.0) + won, 6)
        today["sent"] += 1
        today[k] = today.get(k, 0) + 1
    f = today.setdefault("feed_loss_usd", {})
    f[unit] = round(f.get(unit, 0.0) + tot, 6)      # ガス代だけを足す（取れた額で枠は増やさない）
    api.save_ledger(led, before)
    row["day_loss_usd"] = f[unit]


def fire(api, unit, to, data, at, signer, limits):
    """予定の時刻まで待ち、確かめてから続けて送る。1 回の更新に 1 度だけ。"""
    c = FEED_BURST[unit]
    chain, row = c["chain"], {"unit": unit, "at": api.jst(), "due": at, "txs": []}
    try:
        time.sleep(max(0.0, at - 7 - time.time()))
        p = plan(api, unit, to, data, at, limits)
        row.update(expected_usd=round(p["usd"], 2), gwei=round(p["top"] / 1e9, 1), gas=p["gas"], worst_usd=round(p["worst"] * len(c["offsets"]), 4))
        nonce = getattr(api, "nonce_pick", lambda c, n: n)(chain, int(api.rpc(chain, "eth_getTransactionCount", [api.OWNER, "pending"], timeout=3), 16))
        cid = int(api.rpc(chain, "eth_chainId", [], timeout=3), 16)
        raws = list(api.BURST_POOL.map(lambda i: api.raw_tx(cid, nonce + i, signer, to, data, p["gas"], p["top"], p["tip"]), range(len(c["offsets"]))))
        if time.time() > at + c["offsets"][0] + 0.5:
            raise RuntimeError("間に合わない")
        jobs = []
        for i, (off, raw) in enumerate(zip(c["offsets"], raws)):
            time.sleep(max(0.0, at + off - time.time()))
            if api.KILL.exists() or not api.SWITCH.exists():
                break
            t = {"offset": off, "sent": round(time.time() - at, 3), "nonce": nonce + i}
            row["txs"].append(t)
            jobs.append((t, api.BURST_POOL.submit(api.rpc, chain, "eth_sendRawTransaction", [raw])))
        if jobs:
            settle(api, unit, to, row, jobs, p)
        try:
            row["feed_came_at"] = read_feed(api, c)[1] - at      # 更新が予定から何秒ずれたか（0 が当たり）
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        row["skipped"] = str(e)[:260]
    try:
        f = api.OUT.with_name("ai_live_feed.json")
        old = api.jload(f, {}) or {}
        api.jsave(f, {"updated": api.jst(), "rows": ((old.get("rows") or []) + [row])[-120:]})
    except Exception:  # noqa: BLE001
        pass
    print("feed_burst", json.dumps(row, ensure_ascii=False)[:700], flush=True)
    return row


def arm(api, unit, to, it, signer_fn, limits, now, reviewed):
    """依頼を見たら、その更新の 1 度だけ別スレッドで待つ。返り値は状態の文。"""
    c, at = FEED_BURST[unit], it.get("opens_at")
    if unit not in reviewed:
        return "更新に合わせて送る：契約がまだ審査されていない"
    if it.get("chain") != c["chain"] or not isinstance(at, int):
        return "更新に合わせて送る：許していないチェーン・時刻"
    if not ARM_MIN <= at - now <= ARM_MAX:
        return "更新に合わせて送る：時刻の前でない"
    for k in [k for k in _ARMED if k[1] < now - 600]:
        _ARMED.pop(k)
    if any(k[0] == unit and th.is_alive() for k, th in _ARMED.items()) or (unit, at) in _ARMED:
        return "更新に合わせて送る：時刻を待っている"
    th = _ARMED[(unit, at)] = threading.Thread(target=lambda: fire(api, unit, to, it["data"], at, signer_fn(), limits), daemon=True)
    th.start()
    return "更新に合わせて送る：時刻を待っている"
