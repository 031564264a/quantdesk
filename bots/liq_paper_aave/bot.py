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
CHAIN_IDS = {"ethereum": 1, "arbitrum": 42161, "base": 8453, "optimism": 10, "polygon": 137, "avalanche": 43114,
             "bsc": 56, "gnosis": 100, "scroll": 534352}

CHAINS = {
    "ethereum": {"pool": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2",
                 "weth": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", "chunk": 1000, "lookback": 6000},
    "arbitrum": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
                 "weth": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", "chunk": 5000, "lookback": 40000},
    "base": {"pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5",
             "weth": "0x4200000000000000000000000000000000000006", "chunk": 2000, "lookback": 40000},
    # 競争の少ない L2・別チェーン（2026-12-13 オーナー指示で追加）。native = ガス代の通貨（oracle で USD 換算）
    "optimism": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
                 "weth": "0x4200000000000000000000000000000000000006", "chunk": 2000, "lookback": 40000},
    "polygon": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "weth": "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619",
                "native": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270", "chunk": 2000, "lookback": 40000},
    "avalanche": {"pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "weth": "0x49D5c2BdFfac6CE2BFdB6640F4F80f226bc10bAB",
                  "native": "0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7", "chunk": 2000, "lookback": 40000},
    "bsc": {"pool": "0x6807dc923806fE8Fd134338EABCA509979a7e0cB", "weth": "0x2170Ed0880ac9A755fd29B2688956BD959F933F8",
            "native": "0xbb4CdB9CBd36B01bD8cBaEBF2De08d9173bc095c", "chunk": 2000, "lookback": 40000},
    "gnosis": {"pool": "0xb50201558B00496A145fE76f7424749556E326D8", "weth": "0x6A023CCd1ff6F2045C3309768eAd9E68F978f6e1",
               "native": "0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d", "chunk": 2000, "lookback": 40000},
    "scroll": {"pool": "0x11fCfe756c05AD438e312a7fd934381537D3cFfe",
               "weth": "0x5300000000000000000000000000000000000004", "chunk": 2000, "lookback": 40000},
}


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


def multicall(chain, calls):
    out = []
    for i in range(0, len(calls), 200):
        data = sel("tryAggregate(bool,(address,bytes)[])") + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + 200]])
        out += decode(["(bool,bytes)[]"], call(chain, MULTICALL3, data))[0]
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
    params.update(chainid=CHAIN_IDS[chain], apikey=ETHERSCAN_KEY)
    for i in range(4):
        j = requests.get("https://api.etherscan.io/v2/api", params=params, timeout=60).json()
        time.sleep(0.4)
        if str(j.get("status")) == "1" or j.get("message") == "No records found":
            return j.get("result") or []
        if "rate limit" in str(j.get("result", "")).lower() and i < 3:
            time.sleep(2)
            continue
        raise RuntimeError(f"etherscan: {j.get('message')} {str(j.get('result'))[:150]}")


def es_backfill(chain, cfg, st):
    """過去の Borrow イベントを古い順に読み、借り手を集める。1サイクルに ES_CALLS_PER_CYCLE 回まで。"""
    if not ETHERSCAN_KEY or st.get("es_state") in ("done", "unsupported"):
        return
    try:
        if st.get("es_cur") is None:
            st["es_cur"] = int(es(chain, module="block", action="getblocknobytime",
                                  timestamp=int(time.time() - ES_DAYS * 86400), closest="after"))
        for _ in range(ES_CALLS_PER_CYCLE):
            res = es(chain, module="logs", action="getLogs", address=cfg["pool"], topic0=T_BORROW,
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
        if "not supported" in msg or "free" in msg or "upgrade" in msg or "invalid chain" in msg:
            st["es_state"] = "unsupported"
        st["es_error"] = str(e)[:200]


def load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return default


def log_event(ev):
    with open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def native_usd(chain, cfg):
    if "oracle" not in cfg:
        prov = decode(["address"], call(chain, cfg["pool"], sel("ADDRESSES_PROVIDER()")))[0]
        cfg["oracle"] = decode(["address"], call(chain, prov, sel("getPriceOracle()")))[0]
    p = decode(["uint256"], call(chain, cfg["oracle"], sel("getAssetPrice(address)") + encode(["address"], [cfg.get("native", cfg["weth"])])))[0]
    return p / 1e8


def estimate(coll_usd, debt_usd, hf, gas_usd):
    close = 1.0 if hf < 0.95 else 0.5
    repay = min(debt_usd * close, coll_usd / (1 + BONUS))
    gross = repay * BONUS
    net = gross - repay * (FLASH_FEE + SWAP_COST) - gas_usd
    return round(repay, 2), round(net, 2)


def main():
    state = load(HERE / "state.json", {})
    for c in CHAINS:
        state.setdefault(c, {"users": {}, "cursor": None, "back": None, "back_done": False, "open": {}, "last_full": 0})
    stats = load(HERE / "stats.json", {})
    print(json.dumps({"event": "start", "mode": "paper", "chains": list(CHAINS)}), flush=True)
    while True:
        for chain, cfg in CHAINS.items():
            st = state[chain]
            s = stats.setdefault(chain, {"shots": 0, "lost": 0, "open": 0, "recovered": 0, "est_net_open_usd": 0.0,
                                         "est_net_lost_usd": 0.0, "positive_open": 0, "lost_block_lag": [],
                                         "winners": {}, "users": 0, "errors": 0})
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
                es_backfill(chain, cfg, st)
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
                        log_event({"t": int(time.time()), "chain": chain, "event": "lost", "user": u, "winner": who,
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
                        if hf < 1.0 and u not in st["open"]:
                            repay, net = estimate(coll_usd, debt_usd, hf, gas_usd)
                            st["open"][u] = {"t": now, "block": head, "est_net": net}
                            s["shots"] += 1
                            log_event({"t": int(now), "chain": chain, "event": "shot", "user": u, "hf": round(hf, 4),
                                       "coll_usd": round(coll_usd, 2), "debt_usd": round(debt_usd, 2), "repay_usd": repay,
                                       "gas_usd": round(gas_usd, 3), "est_net": net})
                        elif u in st["open"]:
                            shot = st["open"][u]
                            if hf >= 1.0:
                                st["open"].pop(u)
                                s["recovered"] += 1
                                log_event({"t": int(now), "chain": chain, "event": "recovered", "user": u})
                            elif now - shot["t"] >= OPEN_AFTER_SEC and not shot.get("counted"):
                                shot["counted"] = True
                                s["open"] += 1
                                s["est_net_open_usd"] = round(s["est_net_open_usd"] + shot["est_net"], 2)
                                if shot["est_net"] > 0:
                                    s["positive_open"] += 1
                                log_event({"t": int(now), "chain": chain, "event": "open", "user": u,
                                           "est_net": shot["est_net"]})
                s["users"] = len(st["users"])
                s["back_done"] = st["back_done"]
                s["etherscan"] = st.get("es_state") or ("running" if ETHERSCAN_KEY else "no_key")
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
