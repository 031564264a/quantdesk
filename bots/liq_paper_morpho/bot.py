"""liq_paper_morpho：Morpho Blue 清算の paper 運用（全チェーン）。

実資金は使わない。Morpho 公式 API（GraphQL）から、全チェーンの「ヘルスファクター < 1 の借り手」を取得し、
「撃っていたら」の模擬送信を記録する。その後、同じ API の清算取引で結末を判定する。
  - lost      : 他の清算者が先に取った（何秒後か、誰か）
  - open      : 10 分たっても誰も取らず HF < 1 のまま → 競争の少ない機会の候補
  - recovered : 誰も清算せず HF が 1 以上に戻った
推定純益 = 返済額 × (LIF − 1) − ガス代（チェーンごとの目安）。LIF = min(1.15, 1 / (1 − 0.3 × (1 − LLTV)))。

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
    healthFactor user{address} market{uniqueKey lltv morphoBlue{chain{id network}}
      loanAsset{symbol} collateralAsset{symbol}}
    state{borrowAssetsUsd collateralUsd} } } }"""
Q_LIQ = """query($ts:Int!,$skip:Int!){ transactions(first:500, skip:$skip, orderBy: Timestamp, orderDirection: Desc,
  where:{type_in:[MarketLiquidation], timestamp_gte:$ts}) { items {
    hash timestamp chain{id network} user{address}
    data{ ... on MarketLiquidationTransactionData { liquidator repaidAssetsUsd seizedAssetsUsd badDebtAssetsUsd
      market{uniqueKey} } } } } }"""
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


def main():
    state = load(HERE / "state.json", {"open": {}, "last_liq_ts": int(time.time()) - 3600, "dust": 0})
    stats = load(HERE / "stats.json", {"chains": {}, "errors": 0})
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
            for p in items:
                st = p.get("state") or {}
                debt = float(st.get("borrowAssetsUsd") or 0)
                coll = float(st.get("collateralUsd") or 0)
                m = p["market"]
                chain = m["morphoBlue"]["chain"]
                key = f'{chain["id"]}:{m["uniqueKey"]}:{p["user"]["address"].lower()}'
                seen.add(key)
                cs = stats["chains"].setdefault(chain["network"], {"chain_id": chain["id"], "shots": 0, "lost": 0,
                                                                   "open": 0, "recovered": 0, "positive_open": 0,
                                                                   "est_net_open_usd": 0.0, "est_net_lost_usd": 0.0,
                                                                   "dust": 0, "winners": {}, "lost_lag_sec": [],
                                                                   "liquidations_seen": 0, "near_hf_1_05": 0})
                if debt < MIN_DEBT_USD:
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
                state["open"][key] = {"t": now, "est_net": net, "chain": chain["network"]}
                cs["shots"] += 1
                log_event({"t": int(now), "chain": chain["network"], "event": "shot", "key": key,
                           "hf": p.get("healthFactor"), "debt_usd": round(debt, 2), "coll_usd": round(coll, 2),
                           "lltv": lltv, "lif": round(f, 4), "repay_usd": round(repay, 2), "est_net": net,
                           "pair": f'{(m.get("collateralAsset") or {}).get("symbol")}/{(m.get("loanAsset") or {}).get("symbol")}'})
            # 2) 清算取引 → 結末（他者に先を越された）
            liqs, skip = [], 0
            ts0 = state["last_liq_ts"]
            while True:
                page = gql(Q_LIQ, {"ts": ts0, "skip": skip})["transactions"]["items"]
                liqs += page
                if len(page) < 500 or skip >= 2000:
                    break
                skip += 500
            for t in liqs:
                d = t.get("data") or {}
                if not d.get("market"):
                    continue
                key = f'{t["chain"]["id"]}:{d["market"]["uniqueKey"]}:{t["user"]["address"].lower()}'
                cs = stats["chains"].setdefault(t["chain"]["network"], {"chain_id": t["chain"]["id"], "shots": 0,
                    "lost": 0, "open": 0, "recovered": 0, "positive_open": 0, "est_net_open_usd": 0.0,
                    "est_net_lost_usd": 0.0, "dust": 0, "winners": {}, "lost_lag_sec": [], "liquidations_seen": 0,
                    "near_hf_1_05": 0})
                if t["hash"] in state.setdefault("seen_tx", []):
                    continue
                state["seen_tx"] = (state["seen_tx"] + [t["hash"]])[-3000:]
                cs["liquidations_seen"] += 1
                if key in state["open"]:
                    sh = state["open"].pop(key)
                    who = (d.get("liquidator") or "").lower()
                    cs["lost"] += 1
                    cs["est_net_lost_usd"] = round(cs["est_net_lost_usd"] + sh["est_net"], 2)
                    cs["winners"][who] = cs["winners"].get(who, 0) + 1
                    cs["lost_lag_sec"] = (cs["lost_lag_sec"] + [int(t["timestamp"] - sh["t"])])[-200:]
                    log_event({"t": int(now), "chain": t["chain"]["network"], "event": "lost", "key": key,
                               "winner": who, "lag_sec": int(t["timestamp"] - sh["t"]), "est_net": sh["est_net"],
                               "repaid_usd": d.get("repaidAssetsUsd"), "seized_usd": d.get("seizedAssetsUsd")})
                state["last_liq_ts"] = max(state["last_liq_ts"], int(t["timestamp"]) - 60)
            # 3) HF が 1 以上に戻った（API の一覧から消えた）開いている模擬送信
            for key in [k for k in state["open"] if k not in seen]:
                sh = state["open"][key]
                if now - sh["t"] > 300:  # 清算取引の反映待ちを 5 分見てから判定
                    state["open"].pop(key)
                    cs = stats["chains"].get(sh["chain"])
                    if cs:
                        cs["recovered"] += 1
                    log_event({"t": int(now), "chain": sh["chain"], "event": "recovered", "key": key})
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
            stats.pop("last_error", None)
        except Exception as e:  # noqa: BLE001
            stats["errors"] = stats.get("errors", 0) + 1
            stats["last_error"] = str(e)[:300]
        (HERE / "state.json").write_text(json.dumps(state))
        (HERE / "stats.json").write_text(json.dumps(stats, indent=1))
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
