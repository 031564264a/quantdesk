"""liq_paper_morpho：Morpho Blue 清算の paper 運用（全チェーン）。

実資金は使わない。Morpho 公式 API（GraphQL）から、全チェーンの「ヘルスファクター < 1 の借り手」を取得し、
「撃っていたら」の模擬送信を記録する。その後、消えたポジションを照会して結末を判定する（API に清算取引の一覧が無いため）。
  - lost      : 他の清算者が先に取った（担保と借入が減って一覧から消えた。何秒以内か）
  - open      : 10 分たっても誰も取らず HF < 1 のまま → 競争の少ない機会の候補
  - recovered : 誰も清算せず HF が 1 以上に戻った
推定純益 = 返済額 × (LIF − 1) − ガス代（チェーンごとの目安）。LIF = min(1.15, 1 / (1 − 0.3 × (1 − LLTV)))。
起動直後の1回目の一覧は「基準（baseline）」として別に数え、模擬送信にしない（以前から HF<1 のまま放置された
不良債権が多く、機会と取り違えるため）。2回目以降に新しく HF<1 になったものだけを shot とする。
担保が借入より小さいもの（清算しても返済をまかなえない不良債権）は bad_debt として shot と分けて数える。

注意：API は Morpho の公開 API（api.morpho.org、IP ごとに毎分 750 回まで）。1 サイクル 2〜3 回しか呼ばない。
GraphQL API は 2027-01-31 に終了予定（Read API へ移行が必要。期限前に改善ループが移行する）。
自己完結（共通ライブラリを import しない）。
環境変数: POLL_SEC（既定 60）, MIN_DEBT_USD（既定 20）, MORPHO_API（既定 https://api.morpho.org/graphql）
"""
import json
import os
import time
from pathlib import Path

import requests

API = os.environ.get("MORPHO_API", "https://api.morpho.org/graphql")
POLL_SEC = int(os.environ.get("POLL_SEC", "60"))
MIN_DEBT_USD = float(os.environ.get("MIN_DEBT_USD", "20"))
OPEN_AFTER_SEC = 600
HERE = Path(__file__).resolve().parent
# 清算1回のガス代の目安（USD）。Ethereum 以外はおおむね数セント。改善ループが実測で直す。
GAS_USD = {1: 3.0}
GAS_USD_DEFAULT = 0.10

Q_POS = """query($skip:Int!){ marketPositions(first:1000, skip:$skip, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:1.0}) { items {
    healthFactor user{address} market{marketId lltv morphoBlue{chain{id network}}
      loanAsset{symbol} collateralAsset{symbol}}
    state{borrowAssetsUsd collateralUsd} } } }"""
Q_USER = """query($users:[String!],$chains:[Int!]){ marketPositions(first:1000,
  where:{userAddress_in:$users, chainId_in:$chains}) { items {
    user{address} market{marketId} state{borrowAssetsUsd collateralUsd} } } }"""
Q_WATCH = """{ marketPositions(first:1000, where:{healthFactor_lte:1.05, healthFactor_gte:1.0}) {
  items { market{morphoBlue{chain{id network}}} state{borrowAssetsUsd} } } }"""


def gql(q, variables=None):
    for i in range(4):
        try:
            r = requests.post(API, json={"query": q, "variables": variables or {}}, timeout=60)
            if r.status_code == 429:
                time.sleep(min(600, int(r.headers.get("Retry-After", "60"))))
                continue
            j = r.json()
            if j.get("errors"):
                raise RuntimeError(str(j["errors"])[:300])
            return j["data"]
        except (requests.RequestException, ValueError) as e:
            if i == 3:
                raise RuntimeError(str(e)[:200])
            time.sleep(5 * (i + 1))


def lif(lltv):
    return min(1.15, 1 / (1 - 0.3 * (1 - lltv)))


def load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return default


def log_event(ev):
    with open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


SCHEMA = 2  # 2: 基準（起動時に既にあった HF<1）と新規を分ける


def new_chain_stats(cid):
    return {"chain_id": cid, "baseline": 0, "baseline_bad_debt": 0, "baseline_positive": 0,
            "shots": 0, "shots_bad_debt": 0, "shots_positive": 0, "lost": 0, "open": 0, "recovered": 0,
            "positive_open": 0, "est_net_open_usd": 0.0, "est_net_lost_usd": 0.0, "dust": 0, "winners": {},
            "lost_lag_sec": [], "near_hf_1_05": 0}


def main():
    state = load(HERE / "state.json", {"open": {}})
    stats = load(HERE / "stats.json", {"chains": {}, "errors": 0})
    if stats.get("v") != SCHEMA:
        # 旧形式の集計は基準と新規が混ざっているので捨てて数え直す（paper.jsonl は残す）
        log_event({"t": int(time.time()), "event": "reset", "reason": f"schema {stats.get('v')} -> {SCHEMA}"})
        state = {"open": {}, "baseline": {}, "baseline_done": False}
        stats = {"v": SCHEMA, "chains": {}, "errors": 0}
    state.setdefault("baseline", {})
    print(json.dumps({"event": "start", "mode": "paper", "source": API}), flush=True)
    while True:
        now = time.time()
        try:
            # 1) HF < 1 の借り手 → 模擬送信
            items, skip = [], 0
            while True:
                page = gql(Q_POS, {"skip": skip})["marketPositions"]["items"]
                items += page
                if len(page) < 1000 or skip >= 4000:
                    break
                skip += 1000
            seen = set()
            first = not state.get("baseline_done")
            for p in items:
                st = p.get("state") or {}
                debt = float(st.get("borrowAssetsUsd") or 0)
                coll = float(st.get("collateralUsd") or 0)
                m = p["market"]
                chain = m["morphoBlue"]["chain"]
                key = f'{chain["id"]}:{m["marketId"]}:{p["user"]["address"].lower()}'
                seen.add(key)
                cs = stats["chains"].setdefault(chain["network"], new_chain_stats(chain["id"]))
                if debt < MIN_DEBT_USD:
                    continue
                if key in state["baseline"]:
                    continue
                if key in state["open"]:
                    sh = state["open"][key]
                    if now - sh["t"] >= OPEN_AFTER_SEC and not sh.get("counted"):
                        sh["counted"] = True
                        cs["open"] += 1
                        cs["est_net_open_usd"] = round(cs["est_net_open_usd"] + sh["est_net"], 2)
                        cs["positive_open"] += sh["est_net"] > 0
                        log_event({"t": int(now), "chain": chain["network"], "event": "open", "key": key,
                                   "est_net": sh["est_net"]})
                    continue
                lltv = int(m["lltv"]) / 1e18
                f = lif(lltv)
                repay = min(debt, coll / f) if coll > 0 else 0.0
                net = round(repay * (f - 1) - GAS_USD.get(chain["id"], GAS_USD_DEFAULT), 2)
                bad = coll < debt
                if first:
                    state["baseline"][key] = 1
                    cs["baseline"] += 1
                    cs["baseline_bad_debt"] += bad
                    cs["baseline_positive"] += net > 0
                    continue
                cs["shots_bad_debt"] += bad
                cs["shots_positive"] += net > 0
                state["open"][key] = {"t": now, "est_net": net, "chain": chain["network"], "coll": round(coll, 2),
                                      "debt": round(debt, 2)}
                cs["shots"] += 1
                log_event({"t": int(now), "chain": chain["network"], "event": "shot", "key": key, "bad_debt": bad,
                           "hf": p.get("healthFactor"), "debt_usd": round(debt, 2), "coll_usd": round(coll, 2),
                           "lltv": lltv, "lif": round(f, 4), "repay_usd": round(repay, 2), "est_net": net,
                           "pair": f'{(m.get("collateralAsset") or {}).get("symbol")}/{(m.get("loanAsset") or {}).get("symbol")}'})
            if first:
                state["baseline_done"] = True
                log_event({"t": int(now), "event": "baseline", "n": len(state["baseline"]),
                           "by_chain": {n: c["baseline"] for n, c in stats["chains"].items() if c.get("baseline")}})
            # 基準のうち一覧から消えたものは外す（後で再び HF<1 になれば新規として数える）
            for k in [k for k in state["baseline"] if k not in seen]:
                state["baseline"].pop(k)
            # 2) 一覧から消えた模擬送信の結末：API に清算取引の照会が無いので、ポジションを照会して判定する。
            #    担保が大きく減っていれば「他者が清算した（lost）」、担保がほぼ残っていれば「回復（recovered）」。
            gone = [k for k in state["open"] if k not in seen and now - state["open"][k]["t"] > 120]
            by_chain = {}
            for k in gone:
                cid, mkt, user = k.split(":")
                by_chain.setdefault(int(cid), []).append((k, mkt, user))
            for cid, lst in by_chain.items():
                users = list({u for _, _, u in lst})[:500]
                now_pos = {}
                for p in gql(Q_USER, {"users": users, "chains": [cid]})["marketPositions"]["items"]:
                    kk = f'{cid}:{p["market"]["marketId"]}:{p["user"]["address"].lower()}'
                    now_pos[kk] = p
                for k, mkt, user in lst:
                    sh = state["open"].pop(k)
                    cs = stats["chains"].get(sh["chain"])
                    st2 = (now_pos.get(k) or {}).get("state") or {}
                    coll_now = float(st2.get("collateralUsd") or 0)
                    debt_now = float(st2.get("borrowAssetsUsd") or 0)
                    liquidated = coll_now < sh.get("coll", 0) * 0.9 and debt_now < sh.get("debt", 0) * 0.95
                    ev = "lost" if liquidated else "recovered"
                    if cs:
                        cs[ev] += 1
                        if liquidated:
                            cs["est_net_lost_usd"] = round(cs["est_net_lost_usd"] + sh["est_net"], 2)
                            cs["lost_lag_sec"] = (cs["lost_lag_sec"] + [int(now - sh["t"])])[-200:]
                    log_event({"t": int(now), "chain": sh["chain"], "event": ev, "key": k, "est_net": sh["est_net"],
                               "coll_before": sh.get("coll"), "coll_now": round(coll_now, 2),
                               "debt_before": sh.get("debt"), "debt_now": round(debt_now, 2),
                               "within_sec": int(now - sh["t"])})
            # 4) 清算間近（1.00〜1.05）の借り手数（チェーン別）
            if now - state.get("last_watch", 0) > 900:
                state["last_watch"] = now
                cnt = {}
                for p in gql(Q_WATCH)["marketPositions"]["items"]:
                    if float((p.get("state") or {}).get("borrowAssetsUsd") or 0) >= MIN_DEBT_USD:
                        n = p["market"]["morphoBlue"]["chain"]["network"]
                        cnt[n] = cnt.get(n, 0) + 1
                for n, cs in stats["chains"].items():
                    cs["near_hf_1_05"] = cnt.get(n, 0)
            stats["updated"] = int(now)
            stats["open_now"] = len(state["open"])
            stats["baseline_now"] = len(state["baseline"])
            stats.pop("last_error", None)
        except Exception as e:  # noqa: BLE001
            stats["errors"] = stats.get("errors", 0) + 1
            stats["last_error"] = str(e)[:300]
        (HERE / "state.json").write_text(json.dumps(state))
        (HERE / "stats.json").write_text(json.dumps(stats, indent=1))
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
