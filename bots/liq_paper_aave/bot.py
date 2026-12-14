"""liq_paper_aave：Aave v3（Ethereum ほか 9 チェーン）清算の paper 運用。

実資金は使わない。借り手のヘルスファクター（HF）が 1 を割った瞬間に「撃っていたら」の
模擬送信を記録し、その後の結末を判定する。
  - lost   : 他の清算者が先に取った（何ブロック後か、誰か）→ 速さ勝負の市場
  - open   : 10 分たっても誰も取らず HF < 1 のまま → 競争の少ない機会（ただし利益が小さすぎる可能性）
  - recovered : 誰も清算せず HF が 1 以上に戻った
推定純益 = 清算額 × ボーナス − フラッシュローン手数料 − スワップ費用 − ガス代（すべて USD）。

自己完結（共通ライブラリを import しない）。RPC は中継経由：読み取り = paper レーン、ログ = research レーン。
環境変数: RELAY（既定 http://127.0.0.1:8545）, POLL_SEC（既定 30）, FULL_SCAN_SEC（既定 600）,
          ETHERSCAN_KEY（あれば Etherscan V2 API で過去 ES_DAYS 日分の借り手を取り込む。無料枠が対応しないチェーンは飛ばす）
"""
import json
import os
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RELAY = os.environ.get("RELAY", "http://127.0.0.1:8545")
POLL_SEC = int(os.environ.get("POLL_SEC", "30"))
FULL_SCAN_SEC = int(os.environ.get("FULL_SCAN_SEC", "600"))
HERE = Path(__file__).resolve().parent
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

# 推定に使う前提（manifest にも記載）
BONUS = 0.05          # 主要資産の清算ボーナスはおおむね 4.5〜7.5%。保守的に 5%
FLASH_FEE = 0.0005    # Aave フラッシュローン手数料 0.05%
SWAP_COST = 0.001     # 担保→借入資産のスワップ費用 0.1%
GAS_UNITS = 900_000   # フラッシュローン＋清算＋スワップのガス量の目安
WATCH_HF = 1.10       # これ未満の借り手は毎回（POLL_SEC ごとに）見る
OPEN_AFTER_SEC = 600  # この時間 HF<1 のまま放置されたら open と判定
ETHERSCAN_KEY = os.environ.get("ETHERSCAN_KEY", "")
ES_DAYS = int(os.environ.get("ES_DAYS", "365"))
ES_CALLS_PER_CYCLE = 15
GRAPH_API_KEY = os.environ.get("GRAPH_API_KEY", "")
GRAPH_PAGES_PER_CYCLE = 10  # 1ページ = 1クエリ（無料枠は月10万クエリ）
MIN_DEBT_USD = float(os.environ.get("MIN_DEBT_USD", "20"))  # これ未満は「ほこり」：ガス代で必ず赤字なので模擬送信しない

# 監視する市場（Aave v3 と同じ ABI の貸付プール）。追加は markets.json に1行足すだけ。
# id = state/stats のキー、chain = 中継のチェーン名、chain_id = Etherscan V2 用、native = ガス代の通貨（oracle で USD 換算）
MARKETS = {m["id"]: m for m in json.loads((HERE / "markets.json").read_text())}


def k256(b: bytes) -> bytes:
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return k256(sig.encode())[:4]


T_BORROW = "0x" + k256(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_LIQ = "0x" + k256(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()


def rpc(lane, chain, method, params, tries=6):
    for i in range(tries):
        try:
            j = requests.post(f"{RELAY}/{lane}/{chain}", json={"jsonrpc": "2.0", "id": 1, "method": method,
                                                               "params": params}, timeout=60).json()
        except Exception as e:  # noqa: BLE001
            j = {"error": str(e)}
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < tries - 1:
            time.sleep(3 * (i + 1))
            continue
        raise RuntimeError(str(j["error"])[:200])


def call(chain, to, data):
    return bytes.fromhex(rpc("paper", chain, "eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"])[2:])


MC_SIZE = {}   # チェーンごとの1回のまとめ数（大きすぎて断られたら半分にして覚える）


def multicall(chain, calls):
    """Multicall3 でまとめて読む。2026-12-14：Arbitrum の公開ノードが 200 件まとめを 413 Payload Too Large で断り、
    251 回エラーになっていた（L2 最大の Aave 市場がほぼ見えていなかった）→ 断られたら半分にしてやり直す。"""
    out, i = [], 0
    while i < len(calls):
        n = MC_SIZE.get(chain, 200)
        data = sel("tryAggregate(bool,(address,bytes)[])") + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + n]])
        try:
            out += decode(["(bool,bytes)[]"], call(chain, MULTICALL3, data))[0]
            i += n
        except RuntimeError as e:
            msg = str(e).lower()
            # 12-14 13:20：「limit」は rate limit（混雑）にも当たり、混雑のたびに半分→最小 12 件まで縮んで
            # Arbitrum（7万人）の1周が終わらなくなっていた疑い。大きさが原因のエラーだけで縮める。
            if n > 10 and any(w in msg for w in ("413", "too large", "payload", "out of gas", "gas required", "size")) \
                    and "rate" not in msg:
                MC_SIZE[chain] = n // 2
                continue
            raise
    return out


def logs(chain, cfg, topic, frm, to):
    out, cur, step = [], frm, cfg["chunk"]
    while cur <= to:
        end = min(to, cur + step - 1)
        try:
            out += rpc("research", chain, "eth_getLogs", [{"address": cfg["pool"], "topics": [topic],
                                                           "fromBlock": hex(cur), "toBlock": hex(end)}])
            cur = end + 1
            time.sleep(0.2)
        except RuntimeError as e:
            if "Archive" in str(e):
                cur = end + 1
                continue
            if step <= 20:
                raise
            step //= 2
    return out


def es(chain, **params):
    """Etherscan V2（1つのキーで複数チェーン）。秒間の上限に合わせて間をあける。"""
    params.update(chainid=chain, apikey=ETHERSCAN_KEY)
    for i in range(4):
        j = requests.get("https://api.etherscan.io/v2/api", params=params, timeout=60).json()
        time.sleep(0.4)
        if str(j.get("status")) == "1" or j.get("message") == "No records found":
            return j.get("result") or []
        if "rate limit" in str(j.get("result", "")).lower() and i < 3:
            time.sleep(2)
            continue
        raise RuntimeError(f"etherscan: {j.get('message')} {str(j.get('result'))[:150]}")


def es_backfill(cfg, st):
    """過去の Borrow イベントを古い順に読み、借り手を集める。1サイクルに ES_CALLS_PER_CYCLE 回まで。"""
    if not ETHERSCAN_KEY or st.get("es_state") in ("done", "unsupported"):
        return
    try:
        if st.get("es_cur") is None:
            st["es_cur"] = int(es(cfg["chain_id"], module="block", action="getblocknobytime",
                                  timestamp=int(time.time() - ES_DAYS * 86400), closest="after"))
        for _ in range(ES_CALLS_PER_CYCLE):
            res = es(cfg["chain_id"], module="logs", action="getLogs", address=cfg["pool"], topic0=T_BORROW,
                     fromBlock=st["es_cur"], toBlock=st["cursor"], page=1, offset=1000)
            for lg in res:
                st["users"].setdefault("0x" + lg["topics"][2][-40:], 0.0)
            if len(res) < 1000:
                st["es_state"] = "done"
                return
            last = int(res[-1]["blockNumber"], 16)
            st["es_cur"] = last if last > st["es_cur"] else last + 1
    except RuntimeError as e:
        msg = str(e).lower()
        if "supported" in msg or "free" in msg or "upgrade" in msg or "invalid chain" in msg:
            st["es_state"] = "unsupported"
        st["es_error"] = str(e)[:200]


def graph_backfill(cfg, st):
    """The Graph（Aave 公式サブグラフ）から借入残高のある借り手を一括で取り込む。Etherscan の無料枠が
    対応しないチェーン向け。1回取り切ったら終了（月の無料枠を使い切らないため）。"""
    if not GRAPH_API_KEY or not cfg.get("graph_id") or st.get("graph_state") == "done":
        return
    url = f"https://gateway.thegraph.com/api/{GRAPH_API_KEY}/subgraphs/id/{cfg['graph_id']}"
    q = "query($last:String!){users(first:1000,orderBy:id,where:{id_gt:$last,borrowedReservesCount_gt:0}){id}}"
    try:
        for _ in range(GRAPH_PAGES_PER_CYCLE):
            j = requests.post(url, json={"query": q, "variables": {"last": st.get("graph_last", "")}}, timeout=60).json()
            if "errors" in j or "data" not in j:
                raise RuntimeError(str(j.get("errors") or j)[:200])
            users = j["data"]["users"]
            for u in users:
                st["users"].setdefault(u["id"].lower(), 0.0)
            if len(users) < 1000:
                st["graph_state"] = "done"
                return
            st["graph_last"] = users[-1]["id"]
            time.sleep(0.5)
    except Exception as e:  # noqa: BLE001
        st["graph_error"] = str(e).replace(GRAPH_API_KEY, "***")[:200]


def load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return default


def log_event(ev):
    with open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


ETH_USD = {"v": 0.0}


def native_usd(chain, cfg):
    """ガス代の通貨の USD 価格。その市場の oracle に無ければ WETH の価格、さらに無ければ直近の ETH 価格で代用する。"""
    for asset in ([cfg["native"]] if cfg.get("native") else []) + [cfg["weth"]]:
        try:
            v = _price(chain, cfg, asset)
            if asset == cfg["weth"]:
                ETH_USD["v"] = v
            return v
        except Exception:  # noqa: BLE001
            continue
    return ETH_USD["v"]


def _price(chain, cfg, asset):
    if "oracle" not in cfg:
        prov = decode(["address"], call(chain, cfg["pool"], sel("ADDRESSES_PROVIDER()")))[0]
        cfg["oracle"] = decode(["address"], call(chain, prov, sel("getPriceOracle()")))[0]
    p = decode(["uint256"], call(chain, cfg["oracle"], sel("getAssetPrice(address)") + encode(["address"], [asset])))[0]
    return p / 1e8


def estimate(coll_usd, debt_usd, hf, gas_usd):
    close = 1.0 if hf < 0.95 else 0.5
    repay = min(debt_usd * close, coll_usd / (1 + BONUS))
    gross = repay * BONUS
    net = gross - repay * (FLASH_FEE + SWAP_COST) - gas_usd
    return round(repay, 2), round(net, 2)


def plan_from_assets(assets, hf, gas_usd):
    """資産ごとの値から清算の推定を出す（純粋な計算。テストあり）。
    assets: [{"asset", "coll_usd", "debt_usd", "collateral_enabled", "lt", "bonus", "paused"}]
    取れる担保 = 担保として有効・清算しきい値 > 0・停止されていない・ボーナス > 0。
    1回の清算は「借入資産1つ × 担保資産1つ」なので、いちばん大きい借入と、いちばん大きい取れる担保の組で見る。"""
    seizable = [a for a in assets if a["collateral_enabled"] and a["lt"] > 0 and not a["paused"]
                and a["bonus"] > 0 and a["coll_usd"] > 0]
    unseizable_usd = round(sum(a["coll_usd"] for a in assets if a not in seizable), 2)
    debts = [a for a in assets if a["debt_usd"] > 0 and not a["paused"]]
    out = {"est_kind": "asset", "unseizable_usd": unseizable_usd, "seizable_usd": round(sum(a["coll_usd"] for a in seizable), 2)}
    if not seizable or not debts or hf >= 1.0:
        out.update(repay=0.0, net=round(-gas_usd, 2), reason="no_seizable_collateral" if not seizable else "no_debt")
        return out
    best = max(seizable, key=lambda a: a["coll_usd"])
    debt = max(debts, key=lambda a: a["debt_usd"])
    close = 1.0 if hf < 0.95 else 0.5
    repay = min(debt["debt_usd"] * close, best["coll_usd"] / (1 + best["bonus"]))
    gross = repay * best["bonus"]
    net = gross - repay * (FLASH_FEE + SWAP_COST) - gas_usd
    out.update(repay=round(repay, 2), net=round(net, 2), coll_asset=best["asset"], debt_asset=debt["asset"],
               bonus=round(best["bonus"], 4))
    return out


def _reserves(chain, cfg):
    """準備金ごとの設定（1時間キャッシュ）。getReserveData の並び（configuration, …, aToken[8], vDebt[10]）は v3.0〜v3.3 で同じ。"""
    now = time.time()
    if now - cfg.get("_res_t", 0) < 3600 and cfg.get("_res"):
        return cfg["_res"]
    reserves = decode(["address[]"], call(chain, cfg["pool"], sel("getReservesList()")))[0]
    res = multicall(chain, [(cfg["pool"], sel("getReserveData(address)") + encode(["address"], [a])) for a in reserves])
    info = []
    for a, (ok, ret) in zip(reserves, res):
        if not ok or len(ret) < 352:
            info.append(None)
            continue
        w = decode(["uint256"] * 11, ret[:352])
        c = w[0]
        lb = (c >> 32) & 0xFFFF
        info.append({"asset": a, "dec": (c >> 48) & 0xFF, "lt": ((c >> 16) & 0xFFFF) / 1e4,
                     "bonus": max(lb / 1e4 - 1, 0) if lb else 0.0, "paused": bool((c >> 60) & 1),
                     "atoken": "0x" + w[8].to_bytes(32, "big")[-20:].hex(), "vdebt": "0x" + w[10].to_bytes(32, "big")[-20:].hex()})
    cfg["_res"], cfg["_res_t"] = info, now
    return info


def asset_estimate(chain, cfg, u, hf, gas_usd):
    """撃つ時だけ、借り手の担保・借入を資産ごとに読んで推定する（2026-12-13 DeepSeek fix への対応）。
    固定 5% の推定では「担保に使えない資産」「停止中の資産」「資産ごとのボーナス」が反映されず、
    Arbitrum・Polygon で推定 +23〜29 ドルのまま何時間も誰も取らない shot が open として数えられていた。"""
    info = _reserves(chain, cfg)
    ub = encode(["address"], [u])
    bits = decode(["uint256"], call(chain, cfg["pool"], sel("getUserConfiguration(address)") + ub))[0]
    if "oracle" not in cfg:
        prov = decode(["address"], call(chain, cfg["pool"], sel("ADDRESSES_PROVIDER()")))[0]
        cfg["oracle"] = decode(["address"], call(chain, prov, sel("getPriceOracle()")))[0]
    used = [(i, r) for i, r in enumerate(info) if r and ((bits >> (2 * i)) & 3)]
    calls = []
    for _, r in used:
        calls += [(r["atoken"], sel("balanceOf(address)") + ub), (r["vdebt"], sel("balanceOf(address)") + ub),
                  (cfg["oracle"], sel("getAssetPrice(address)") + encode(["address"], [r["asset"]]))]
    res = multicall(chain, calls) if calls else []
    assets = []
    for k, (i, r) in enumerate(used):
        (ok1, a), (ok2, d), (ok3, p) = res[3 * k:3 * k + 3]
        if not (ok1 and ok2 and ok3):
            continue
        px = decode(["uint256"], p)[0] / 1e8
        scale = 10 ** r["dec"]
        assets.append({"asset": r["asset"], "collateral_enabled": bool((bits >> (2 * i + 1)) & 1),
                       "coll_usd": decode(["uint256"], a)[0] / scale * px if (bits >> (2 * i + 1)) & 1 else 0.0,
                       "debt_usd": decode(["uint256"], d)[0] / scale * px, "lt": r["lt"], "bonus": r["bonus"],
                       "paused": r["paused"]})
    out = plan_from_assets(assets, hf, gas_usd)
    try:
        out["emode"] = decode(["uint256"], call(chain, cfg["pool"], sel("getUserEMode(address)") + ub))[0]
    except Exception:  # noqa: BLE001
        pass
    return out


def main():
    state = load(HERE / "state.json", {})
    for c in MARKETS:
        state.setdefault(c, {"users": {}, "cursor": None, "back": None, "back_done": False, "open": {}, "last_full": 0})
    stats = load(HERE / "stats.json", {})
    print(json.dumps({"event": "start", "mode": "paper", "markets": list(MARKETS)}), flush=True)
    while True:
        for mid, cfg in MARKETS.items():
            chain = cfg["chain"]
            st = state[mid]
            s = stats.setdefault(mid, {"shots": 0, "lost": 0, "open": 0, "recovered": 0, "est_net_open_usd": 0.0,
                                         "est_net_lost_usd": 0.0, "positive_open": 0, "lost_block_lag": [],
                                         "winners": {}, "users": 0, "errors": 0, "dust": 0})
            try:
                head = int(rpc("paper", chain, "eth_blockNumber", []), 16)
                if st["cursor"] is None:
                    st["cursor"] = head - cfg["chunk"]
                    st["back"] = st["cursor"]
                # 新しいブロックの借入・清算ログ
                frm, to = st["cursor"] + 1, head
                liqs = []
                if to >= frm:
                    for lg in logs(chain, cfg, T_BORROW, frm, to):
                        st["users"].setdefault("0x" + lg["topics"][2][-40:], 0.0)
                    liqs = logs(chain, cfg, T_LIQ, frm, to)
                    st["cursor"] = to
                # 過去の借り手を少しずつ遡って集める（読めなくなったら終了）
                if not st["back_done"] and st["back"] > head - cfg["lookback"]:
                    b_to, b_frm = st["back"], max(head - cfg["lookback"], st["back"] - cfg["chunk"] * 4)
                    try:
                        for lg in logs(chain, cfg, T_BORROW, b_frm, b_to):
                            st["users"].setdefault("0x" + lg["topics"][2][-40:], 0.0)
                        st["back"] = b_frm - 1
                    except RuntimeError:
                        st["back_done"] = True
                elif not st["back_done"]:
                    st["back_done"] = True
                es_backfill(cfg, st)
                graph_backfill(cfg, st)
                # 他者の清算 → 開いている模擬送信の結末
                for lg in liqs:
                    u = "0x" + lg["topics"][3][-40:]
                    if u in st["open"]:
                        shot = st["open"].pop(u)
                        who = "0x" + lg["data"][2 + 128 + 24:2 + 192]
                        lag = int(lg["blockNumber"], 16) - shot["block"]
                        s["lost"] += 1
                        s["est_net_lost_usd"] = round(s["est_net_lost_usd"] + shot["est_net"], 2)
                        s["lost_block_lag"] = (s["lost_block_lag"] + [lag])[-200:]
                        s["winners"][who] = s["winners"].get(who, 0) + 1
                        log_event({"t": int(time.time()), "chain": mid, "event": "lost", "user": u, "winner": who,
                                   "block_lag": lag, "est_net": shot["est_net"]})
                # HF を読む：全員は FULL_SCAN_SEC ごと、HF<WATCH_HF の借り手は毎回
                now = time.time()
                full = now - st["last_full"] >= FULL_SCAN_SEC
                ulist = list(st["users"]) if full else [u for u, h in st["users"].items() if h < WATCH_HF] + list(st["open"])
                ulist = list(dict.fromkeys(ulist))
                if full:
                    st["last_full"] = now
                if ulist:
                    gas_usd = int(rpc("paper", chain, "eth_gasPrice", []), 16) * GAS_UNITS / 1e18 * native_usd(chain, cfg)
                    res = multicall(chain, [(cfg["pool"], sel("getUserAccountData(address)") + encode(["address"], [u]))
                                            for u in ulist])
                    for u, (ok, ret) in zip(ulist, res):
                        if not ok:
                            continue
                        coll, debt, _, _, _, hfw = decode(["uint256"] * 6, ret)
                        if debt == 0:
                            st["users"].pop(u, None)
                            st["open"].pop(u, None)
                            continue
                        hf = hfw / 1e18
                        st["users"][u] = round(min(hf, 99.0), 4)
                        coll_usd, debt_usd = coll / 1e8, debt / 1e8
                        if hf < 1.0 and debt_usd < MIN_DEBT_USD:
                            if u not in st.setdefault("dust", []):
                                st["dust"].append(u)
                                s["dust"] = len(st["dust"])
                            continue
                        if hf < 1.0 and u not in st["open"]:
                            try:
                                detail = asset_estimate(chain, cfg, u, hf, gas_usd)
                                repay, net = detail.pop("repay"), detail.pop("net")
                            except Exception as e:  # noqa: BLE001
                                repay, net = estimate(coll_usd, debt_usd, hf, gas_usd)
                                detail = {"est_kind": "fixed5", "asset_error": str(e)[:120]}
                            st["open"][u] = {"t": now, "block": head, "est_net": net, "kind": detail["est_kind"]}
                            s["shots"] += 1
                            s[f"shots_{detail['est_kind']}"] = s.get(f"shots_{detail['est_kind']}", 0) + 1
                            if detail.get("reason") == "no_seizable_collateral":
                                s["no_seizable"] = s.get("no_seizable", 0) + 1
                            log_event({"t": int(now), "chain": mid, "event": "shot", "user": u, "hf": round(hf, 4),
                                       "coll_usd": round(coll_usd, 2), "debt_usd": round(debt_usd, 2), "repay_usd": repay,
                                       "gas_usd": round(gas_usd, 3), "est_net": net, **detail})
                        elif u in st["open"]:
                            shot = st["open"][u]
                            if "kind" not in shot:   # 固定 5% で推定した古い shot を資産ごとの値で一度だけ見直す
                                try:
                                    d = asset_estimate(chain, cfg, u, hf, gas_usd)
                                    new_net = d.pop("net")
                                    d.pop("repay", None)
                                    if shot.get("counted"):
                                        s["est_net_open_usd"] = round(s["est_net_open_usd"] - shot["est_net"] + new_net, 2)
                                        s["positive_open"] += (new_net > 0) - (shot["est_net"] > 0)
                                    log_event({"t": int(now), "chain": mid, "event": "reestimate", "user": u,
                                               "old_est_net": shot["est_net"], "est_net": new_net, **d})
                                    shot["est_net"], shot["kind"] = new_net, d["est_kind"]
                                except Exception as e:  # noqa: BLE001
                                    shot["kind"] = "fixed5"
                                    log_event({"t": int(now), "chain": mid, "event": "reestimate_error", "user": u,
                                               "msg": str(e)[:120]})
                            if hf >= 1.0:
                                st["open"].pop(u)
                                s["recovered"] += 1
                                log_event({"t": int(now), "chain": mid, "event": "recovered", "user": u})
                            elif now - shot["t"] >= OPEN_AFTER_SEC and not shot.get("counted"):
                                shot["counted"] = True
                                s["open"] += 1
                                s["est_net_open_usd"] = round(s["est_net_open_usd"] + shot["est_net"], 2)
                                if shot["est_net"] > 0:
                                    s["positive_open"] += 1
                                log_event({"t": int(now), "chain": mid, "event": "open", "user": u,
                                           "est_net": shot["est_net"]})
                s["users"] = len(st["users"])
                s["back_done"] = st["back_done"]
                s["etherscan"] = st.get("es_state") or ("running" if ETHERSCAN_KEY else "no_key")
                s["graph"] = st.get("graph_state") or ("running" if GRAPH_API_KEY else "no_key")
                if st.get("graph_error"):
                    s["graph_error"] = st["graph_error"]
                if st.get("es_error"):
                    s["etherscan_error"] = st["es_error"]
                s["updated"] = int(now)
            except Exception as e:  # noqa: BLE001
                s["errors"] += 1
                s["last_error"] = str(e)[:200]
        (HERE / "state.json").write_text(json.dumps(state))
        (HERE / "stats.json").write_text(json.dumps(stats, indent=1))
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
