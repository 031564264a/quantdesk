"""liq_window_gold（runner の単位）：ゴールド（PAXG・XAUT）担保の Morpho 清算を「時刻が決まった窓」で見る paper。

仮説（objective.md の重点方針 1）：金の現物市場は週末に休み、日曜 22〜23 時 UTC に再開する。PAXG・XAUT の価格は
24 時間動くが、金の参照価格（オラクル）が再開時にまとめて動くと、金担保の借り手がまとめて清算ラインを割る。
窓の時刻が前もって分かるので、速さではなく「その時刻に用意しておく」ことで取れる可能性がある。
この単位は撃たずに測る：
  1) Morpho 公式 API から HF ≤ 1.10 のポジションを取り、担保が金（PAXG・XAUt・XAUT0 等）のものだけ残す
  2) 金が −1%・−2%・−3% 動いたら HF < 1 になる件数と借入額（HF は担保価格に比例）
  3) PAXG・XAUT の価格（DefiLlama）を記録し、金曜終値からの週末の乖離を見る
  4) 窓（日 21:00〜月 03:00 UTC）の間は 5 分ごと、それ以外は 30 分ごとに見る。新しく HF<1 になったものを shot、
     次の回に消えていれば taken（他の清算者が取った。何秒か）、残っていれば still_open として数える
既に HF<1 のまま放置されたもの（不良債権）は初回に baseline として分け、shot にしない（liq_paper_morpho と同じ考え方）。
稼いでいる主体：Dune の清算市場の地図（notes/2026-12-13-2045-dune-liquidation-market-map.md）で Morpho の清算者を確認済み。
金担保に絞った清算者は次の段階で、Morpho の Liquidate イベントを中継の research レーンで数えて確かめる。
自己完結。API は api.morpho.org（1 回 1〜2 リクエスト）と coins.llama.fi だけ。署名鍵を持たず取引は送らない。
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

INTERVAL_SEC = 300
ENABLED = True
API = "https://api.morpho.org/graphql"
PRICE_API = "https://coins.llama.fi/prices/current/"
HERE = Path(__file__).resolve().parent
GOLD_WORDS = ("PAXG", "XAUT", "XAU", "GOLD")
SHOCKS = (0.01, 0.02, 0.03)
OFF_WINDOW_SEC = 1800
MIN_DEBT_USD = 20
Q = """query($skip:Int!){ marketPositions(first:1000, skip:$skip, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:1.10, healthFactor_gte:0.90}) { items {
    healthFactor user{address} market{marketId lltv morphoBlue{chain{id network}}
      loanAsset{symbol} collateralAsset{symbol}}
    state{borrowAssetsUsd collateralUsd} } } }"""


def in_window(ts):
    d = datetime.fromtimestamp(ts, timezone.utc)
    wd, h = d.weekday(), d.hour        # 月=0 … 日=6
    return (wd == 6 and h >= 21) or (wd == 0 and h < 3)


def is_gold(sym):
    s = (sym or "").upper()
    return any(w in s for w in GOLD_WORDS)


def gql(q, variables):
    r = requests.post(API, json={"query": q, "variables": variables}, timeout=60)
    j = r.json()
    if j.get("errors"):
        raise RuntimeError(str(j["errors"])[:200])
    return j["data"]


def gold_positions():
    out = []
    for skip in (0, 1000, 2000):
        items = gql(Q, {"skip": skip})["marketPositions"]["items"]
        for p in items:
            m = p.get("market") or {}
            if not is_gold((m.get("collateralAsset") or {}).get("symbol")):
                continue
            st = p.get("state") or {}
            if (st.get("borrowAssetsUsd") or 0) < MIN_DEBT_USD or p.get("healthFactor") is None:
                continue
            out.append({"key": f"{m['morphoBlue']['chain']['id']}:{m['marketId']}:{p['user']['address'].lower()}",
                        "chain": m["morphoBlue"]["chain"]["network"], "hf": float(p["healthFactor"]),
                        "debt": st.get("borrowAssetsUsd") or 0, "coll": st.get("collateralUsd") or 0,
                        "pair": f"{m['collateralAsset']['symbol']}/{(m.get('loanAsset') or {}).get('symbol')}",
                        "lltv": int(m.get("lltv") or 0) / 1e18})
        if len(items) < 1000:
            break
    return out


def stress(pos):
    """金が x 下がった時に HF<1 になる件数と借入額（HF は担保価格に比例する）。不良債権（担保<借入）は除く。"""
    res = {}
    for x in SHOCKS:
        hit = [p for p in pos if p["hf"] >= 1 and p["hf"] * (1 - x) < 1 and p["coll"] >= p["debt"]]
        res[f"-{int(x * 100)}%"] = {"n": len(hit), "debt_usd": round(sum(p["debt"] for p in hit), 0)}
    return res


def step(state, now=None):
    now = now or time.time()
    out = {"opportunities": 0, "positive": 0, "est_net_usd": 0.0, "errors": 0}
    win = in_window(now)
    if not win and now - state.get("last_run", 0) < OFF_WINDOW_SEC:
        return {"window": False, "skipped": True}
    state["last_run"] = now
    try:
        pos = gold_positions()
    except Exception as e:  # noqa: BLE001
        state["last_error"] = str(e)[:200]
        out["errors"] = 1
        return out
    state.pop("last_error", None)
    st = state.setdefault("stats", {"cycles": 0, "baseline": None, "shots": 0, "taken": 0, "still_open": 0,
                                    "recovered": 0, "taken_lag_sec": [], "shots_in_window": 0})
    st["cycles"] += 1
    under = {p["key"]: p for p in pos if p["hf"] < 1 and p["coll"] >= p["debt"]}
    open_ = state.setdefault("open", {})
    if st["baseline"] is None:                       # 初回：以前から HF<1 のものは機会と数えない
        st["baseline"] = len(under)
        state["seen"] = list(under)
    seen = set(state.get("seen", []))
    for k, p in under.items():
        if k in seen or k in open_:
            continue
        bonus = min(1.15, 1 / (1 - 0.3 * (1 - p["lltv"]))) - 1 if p["lltv"] else 0
        est = round(p["debt"] * bonus, 2)
        open_[k] = {"t": now, "debt": p["debt"], "est": est, "window": win, "pair": p["pair"], "chain": p["chain"]}
        st["shots"] += 1
        st["shots_in_window"] += int(win)
        out["opportunities"] += 1
        out["positive"] += int(est > 0)
        out["est_net_usd"] += est
        with open(HERE / "paper.jsonl", "a") as f:
            f.write(json.dumps({"t": int(now), "event": "shot", "key": k, **open_[k]}) + "\n")
    still = {p["key"] for p in pos}
    for k in list(open_):
        o = open_[k]
        if k not in still:                            # 一覧から消えた＝清算された（または返済）
            st["taken"] += 1
            st["taken_lag_sec"] = (st["taken_lag_sec"] + [int(now - o["t"])])[-50:]
            open_.pop(k)
        elif k not in under:
            st["recovered"] += 1
            open_.pop(k)
    st["still_open"] = len(open_)
    state["seen"] = list(seen | set(under))[-5000:]
    px = {}
    try:
        r = requests.get(PRICE_API + "coingecko:pax-gold,coingecko:tether-gold", timeout=30).json()["coins"]
        px = {k.split(":")[1]: v["price"] for k, v in r.items()}
    except Exception:  # noqa: BLE001
        pass
    d = datetime.fromtimestamp(now, timezone.utc)
    if d.weekday() == 4 and d.hour >= 20 and px:     # 金曜の終値（週末の乖離の基準）
        state["fri_close"] = px
    drift = {k: round(v / state["fri_close"][k] - 1, 4) for k, v in px.items() if state.get("fri_close", {}).get(k)}
    summary = {"window": win, "gold_positions": len(pos), "near_1_05": sum(1 for p in pos if 1 <= p["hf"] <= 1.05),
               "under_1": len(under), "stress": stress(pos), "px": px, "weekend_drift": drift,
               "chains": sorted({p["chain"] for p in pos}), **st}
    (HERE / "stats.json").write_text(json.dumps(summary, indent=1))
    out["est_net_usd"] = round(out["est_net_usd"], 2)
    out.update({k: summary[k] for k in ("window", "gold_positions", "near_1_05", "stress", "weekend_drift")})
    return out
