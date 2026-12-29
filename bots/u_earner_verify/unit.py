"""u_earner_verify（runner の単位）：notes/earners の「稼いでいる相手」の数字を、実際の取引記録（receipt）で確かめ直す。

なぜ（notes/2026-12-14-1230-why-profit-zero.md の D）：
  scout が自動で書いた推定利益の合計 14.6 万ドルのうち 11.9 万ドルが Optimism の 1 件（24時間に 3 回）で、
  借りた額や中継の残高移動を利益に数えている疑いがある。まねる相手の根拠が間違っていると、0→1 禁止の原則が空回りする。
やり方：推定利益の大きい順に最大 10 件、証拠の取引を最大 3 件ずつ読み、
  - 相手のアドレスと、取引の呼び出し先（tx.to）を「相手の財布」とみなし、その出入りの ERC20 Transfer を差し引きする
  - 価格は DeFiLlama の現在値、ガス代は receipt（gasUsed × effectiveGasPrice ＋ OP Stack の l1Fee）
  - 1 取引の実際の純益 × 24時間の回数 と、ノートの推定を比べる
  ネイティブ通貨（ETH）そのものの出入り（内部送金）は receipt に出ないので数えない（下限の値になる）。
自己完結。読むだけで、取引は送らない。中継の research レーンと DeFiLlama の価格 API だけを使う。
"""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from eth_abi import decode

INTERVAL_SEC = 120   # 12-16 14:05 オーナー指示「全部確かめる」：残り約 1,900 件を数時間で終える（下の STEP_BUDGET_SEC で 1 回 50 秒まで）    # 1 時間に 1 回（12-14 14:30 Opus：6時間・毎回同じ上位10件だと新しい候補が確かめられない。P9）
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_earner_verify"}
EARNERS = Path(__file__).resolve().parents[2] / "notes" / "earners"
TOP_N = 400   # 12-16 14:05：全部確かめる。1 回の上限は時間（STEP_BUDGET_SEC）で切る
STEP_BUDGET_SEC = 50
# 12-23 meta（P140）：推定額は 24 時間の移動合計で、流し見のたびに変わる。変わるたびに読み直していたので、同じ上位の約 500 人を何度も確かめ、残りが減らなかった
#   （1 時間に入る分 約 840 件 ＞ 新しい相手 約 60 件）。確かめてからこの時間がたつまでは、推定額が変わっただけでは読み直さない
RECHECK_PLAUSIBLE_SEC = 86400
RECHECK_OTHER_SEC = 6 * 3600   # プラスでなかった相手は、新しい証拠の取引で変わりうるので短め
WORKERS = 6   # 12-18 18:00 meta：稼ぎ手を 6 人ずつ並べて読む（前：直列で 1 回 6〜7 人、残り 54→150）
_OLD_TOP_N = 30   # 15:45：検証が詰まり（1時間10件）。流し見の候補が増えたので 1 時間 30 件に
METHOD = 6   # 12-22：ほどいた WETH（Withdrawal）を数えておらず、ETH で払った購入が丸ごと利益に見えていた（0xa1313eb9 の 6 件は +0.07〜0.85 WETH に見えて
#   本当の残りはほぼ 0）。ほどいた分を出金に数えるとプラスでなくなるものは native_unseen に分ける。やり直すのは plausible だけ（ほかの判定はプラスが増えない）
_M5 = 5   # 12-16 14:20：証拠の取引のイベントの種類（method）も記録するため、もう一度全部読み直す
_M4 = 4   # 12-16 14:05 オーナー指示：「証拠の取引がプラスなら稼いでいる。件数が少ない・たまたまでもよい。ノートの額と比べる決まり（10 分の 1〜10 倍）はノートに無い」。
#   → 読めた取引のうち 1 件でもガス代を引いてプラス（片側の入金でない）なら plausible。thin（1 件だけ）・dust（0.05 ドル未満）・
#     overstated/understated（ノートの額との比較）で落とさない（比較は参考の値として残す）。推定がマイナスで今まで読まなかったノートも読む。
_OLD_METHOD = 3   # 12-14 18:20 Opus：小口の片側入金（0.12 ドル受取・支払い 0 等）が plausible に入り 2→23 に膨らんだ。100 ドル未満も one_sided、1 件 0.05 ドル未満は dust、確かめられた取引 2 件未満は thin。plausible・understated だけやり直す
# 旧: METHOD = 2   # 12-14 15:20 Opus：tx.value を出金に数え、片側だけの入金（引き出し・借入・ブリッジ受取・ETH 払いの購入）を one_sided に。古い判定はやり直す
TX_PER_EARNER = 3
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WRAPS = {"0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65": -1,      # Withdrawal(address,uint256)：ほどく
         "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c": 1}       # Deposit(address,uint256)：包む


def _k(sig):
    from Crypto.Hash import keccak
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return "0x" + h.hexdigest()


# 12-16 14:20 オーナー指示「プロトコルのイベントから始める。イベント自体が手口の証明」：証拠の取引にどのイベントがあるかで分ける
EVENTS = {
    "liquidation": ["LiquidationCall(address,address,address,uint256,uint256,address,bool)",                 # Aave 系
                    "Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)",           # Morpho
                    "LiquidateBorrow(address,address,uint256,address,uint256)",                             # Compound v2 系
                    "Liquidate(address,address,address,uint256,uint256)",                                   # Euler v2
                    "AbsorbCollateral(address,address,address,uint256,uint256)", "BuyCollateral(address,address,uint256,uint256)",  # Compound v3
                    "Liquidation(uint256,uint256,uint256,uint256)"],                                        # Liquity v1
    "auction": ["Take(uint256,uint256,uint256,uint256,uint256,uint256,address)",                            # Maker/Sky の Clipper
                "Kick(uint256,uint256,uint256,uint256,address,address,uint256)"],
    "harvest": ["StratHarvest(address,uint256,uint256)", "Harvested(uint256,uint256,uint256,uint256)", "Harvest(address,uint256)",
                "Compound(address,uint256)", "Reinvest(address,uint256,uint256)"],
    "redemption": ["Redemption(uint256,uint256,uint256,uint256)"],
    "flashloan": ["FlashLoan(address,address,address,uint256,uint8,uint256,uint16)", "FlashLoan(address,address,uint256,uint256)",
                  "FlashLoan(address,address,uint256)", "Flash(address,address,uint256,uint256,uint256,uint256)"],
    "swap": ["Swap(address,address,int256,int256,uint160,uint128,int24)", "Swap(address,address,int256,int256,uint160,uint128,int24,uint128,uint128)",
             "Swap(address,uint256,uint256,uint256,uint256,address)", "Swap(address,address,uint256,uint256,uint256,uint256)",
             "Swap(bytes32,address,address,uint256,uint256)", "TokenExchange(address,int128,uint256,int128,uint256)",
             "Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)"],
}
TOPIC_KIND = {_k(sig): kind for kind, sigs in EVENTS.items() for sig in sigs}


def event_kinds(receipt):
    """受領書のイベントの種類（liquidation・auction・harvest・redemption・flashloan・swap）。どれも無ければ空。"""
    return sorted({TOPIC_KIND[lg["topics"][0]] for lg in receipt.get("logs", []) if lg.get("topics") and lg["topics"][0] in TOPIC_KIND})


def method_of(kinds):
    """手口の名前：プロトコルのイベント（清算・オークション・harvest・償還）が最優先。スワップだけなら arb_or_trade（裁定か売買）。"""
    for k in ("liquidation", "auction", "harvest", "redemption"):
        if k in kinds:
            return k
    if "swap" in kinds:
        return "arb_or_trade"
    return "no_protocol_event"
NATIVE = {"polygon": "coingecko:polygon-ecosystem-token", "bsc": "coingecko:binancecoin", "avalanche": "coingecko:avalanche-2",
          "gnosis": "coingecko:xdai", "celo": "coingecko:celo", "mantle": "coingecko:mantle", "sonic": "coingecko:sonic-3",
          # 12-24（稼ぎ手 earner-fable-pc）：表に無いチェーンはガス代を ETH の値段で数えていた（Arc の 0.985 USDC のガスが約 1,500 ドルに見える）。
          # 名前は live/ai_live.py の NATIVE_CG と同じ（写し。import はしない）。arc はガスの通貨が USDC。
          "arc": "coingecko:usd-coin", "hyperevm": "coingecko:hyperliquid", "sei": "coingecko:sei-network", "kaia-mainnet": "coingecko:kaia",
          "berachain": "coingecko:berachain-bera", "flr": "coingecko:flare-networks", "plume-mainnet": "coingecko:plume", "okb": "coingecko:okb",
          "metis": "coingecko:metis-token", "moonbeam": "coingecko:moonbeam", "cronos": "coingecko:crypto-com-chain", "cro": "coingecko:crypto-com-chain",
          "monad": "coingecko:monad", "fantom": "coingecko:fantom", "opbnb": "coingecko:binancecoin", "fraxtal": "coingecko:frax-share",
          "frax": "coingecko:frax-share", "apechain": "coingecko:apecoin"}
# ガスの通貨の動きを、ERC20 のログとは別の番地の Transfer にも写すチェーン（同じお金を 2 回・値段なしで数えないよう外す）。
# Arc：USDC（0x3600…、6 桁）が動くたびに 0xffff…fffe の Transfer（18 桁）が付く（12-24 に受領書 0xa6094d43… の 5 組で確かめた）。
NATIVE_MIRROR = {"arc": "0xfffffffffffffffffffffffffffffffffffffffe"}
LLAMA_CHAIN = {"bnb": "bsc", "avalanche": "avax", "zksync": "era"}


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=30).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def prices(keys, cache):
    need = [k for k in keys if k not in cache]
    for i in range(0, len(need), 40):
        j = requests.get(LLAMA + ",".join(need[i:i + 40]), timeout=30).json().get("coins", {})
        for k in need[i:i + 40]:
            v = j.get(k) or j.get(k.lower()) or {}
            cache[k] = (v.get("price"), v.get("decimals"))
    return {k: cache[k] for k in keys}


_NOTE_CACHE = {}   # 12-22：約 8,500 件のノートを 2 分ごとに 2 回ずつ読み直していた。変わっていないファイルは前に読んだ結果を使う


def _note(f):
    st = f.stat()
    key = (st.st_mtime_ns, st.st_size)
    hit = _NOTE_CACHE.get(f.name)
    if not hit or hit[0] != key:
        hit = _NOTE_CACHE[f.name] = (key, _parse_note(f.name, f.read_text(encoding="utf-8", errors="replace")))
    return dict(hit[1], txs=list(hit[1]["txs"])) if hit[1] else None


def _parse_note(name, t):
    m = re.search(r"推定利益 (-?[0-9.]+(?:e-?[0-9]+)?) ドル", t)   # 14:05：マイナス・指数表記の推定も読む（954 件が読まれていなかった）
    head = re.match(r"# (\S+) (0x[0-9a-fA-F]{40})", t)
    if not head:
        return None
    cnt = re.search(r"直近24時間：([0-9]+) 回", t)
    txs = re.findall(r"0x[0-9a-fA-F]{64}", t.split("証拠の取引：", 1)[-1])
    return {"note": name, "chain": head.group(1).lower(), "addr": head.group(2).lower(),
            "claim_24h": float(m.group(1)) if m else None, "count_24h": int(cnt.group(1)) if cnt else None, "txs": txs[:TX_PER_EARNER]}


def read_notes(done=None, n=-1):
    done = done or {}
    out = []
    for f in EARNERS.glob("*.md"):
        x = _note(f)
        if x:
            out.append(x)
    # 12-14 14:30：確かめ済み（同じ推定額）は飛ばし、まだのものを推定の大きい順に。unverified は 24 時間後にやり直す
    now = time.time()
    def fresh(x):
        d = done.get(x["note"])
        if not d:
            return True
        if d.get("claim") != x["claim_24h"] and now - d.get("t", 0) > (RECHECK_PLAUSIBLE_SEC if d.get("verdict") == "plausible" else RECHECK_OTHER_SEC):
            return True
        if d.get("m") == _M5 and d.get("verdict") != "plausible":
            return d.get("verdict") in ("unverified", "thin") and now - d.get("t", 0) > (3600 if d.get("conn_err") else 86400)
        if d.get("m") != METHOD:   # 14:05：METHOD 4 で全部やり直す（取引の読み直しはキャッシュが無いので読み直す）
            return True
        # 17:20 Opus：中継が落ちていて取れなかった unverified（conn_err）は 1 時間後にやり直す（16:28 の回は 30 件すべて接続失敗）
        wait = 3600 if d.get("conn_err") else 86400
        return d.get("verdict") in ("unverified", "thin") and now - d.get("t", 0) > wait
    # 一度も確かめていない相手を先に。その中と残りは推定の大きい順
    return sorted([x for x in out if fresh(x)], key=lambda x: (x["note"] in done, -(x["claim_24h"] if x["claim_24h"] is not None else -1e18)))[:(TOP_N if n == -1 else n)]


def wrap_net(logs, wallet):
    """財布がほどいた（−）・包んだ（＋）ラップ native の量 {トークン: 量}。発行・焼却の Transfer も出すトークンは二重になるので数えない。"""
    dup, out = set(), {}
    for lg in logs:
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0] == T_TRANSFER and len(lg.get("data", "")) >= 66 and 0 in (int(tp[1], 16), int(tp[2], 16)):
            s = 1 if int(tp[1], 16) == 0 else -1
            dup.add((lg["address"].lower(), (tp[2] if s == 1 else tp[1])[-40:].lower(), s, int(lg["data"][:66], 16)))
    for lg in logs:
        tp = lg.get("topics") or []
        s = WRAPS.get(tp[0]) if len(tp) == 2 else None
        if not s or len(lg.get("data", "")) != 66 or "0x" + tp[1][-40:].lower() not in wallet:
            continue
        tok, amt = lg["address"].lower(), int(lg["data"], 16)
        if (tok, tp[1][-40:].lower(), s, amt) not in dup:
            out[tok] = out.get(tok, 0) + s * amt
    return out


def tx_net(chain, tx, addr, pcache):
    r = rpc(chain, "eth_getTransactionReceipt", [tx])
    t = rpc(chain, "eth_getTransactionByHash", [tx])
    wallet = {addr, (t.get("to") or "").lower(), (r.get("from") or "").lower()}
    wallet.discard("")
    flows = {}
    for lg in r.get("logs", []):
        tp = lg.get("topics") or []
        if len(tp) != 3 or tp[0] != T_TRANSFER or len(lg.get("data", "")) < 66:
            continue
        frm, to = "0x" + tp[1][-40:], "0x" + tp[2][-40:]
        amt = decode(["uint256"], bytes.fromhex(lg["data"][2:66]))[0]
        tok = lg["address"].lower()
        if tok == NATIVE_MIRROR.get(chain):
            continue
        if to in wallet and frm not in wallet:
            flows[tok] = flows.get(tok, 0) + amt
        elif frm in wallet and to not in wallet:
            flows[tok] = flows.get(tok, 0) - amt
    lc = LLAMA_CHAIN.get(chain, chain)
    wraps = wrap_net(r.get("logs", []), wallet)
    keys = [f"{lc}:{tok}" for tok in {**flows, **wraps}]
    nat_key = NATIVE.get(chain, "coingecko:ethereum")
    px = prices(keys + [nat_key], pcache)
    usd, unpriced, in_usd, out_usd = 0.0, 0, 0.0, 0.0
    unpriced_out = not px[nat_key][0]     # 12-27：払った分・ガス代がドルにできない取引は、黒字の裏付けにしない
    for tok, amt in flows.items():
        p, dec = px.get(f"{lc}:{tok}", (None, None))
        if p is None or dec is None:
            unpriced += 1
            unpriced_out = unpriced_out or amt < 0
            continue
        v = amt / 10 ** dec * p
        usd += v
        in_usd, out_usd = in_usd + max(v, 0), out_usd + max(-v, 0)
    # 送った ETH（tx.value）は出金（15:20 まで数えておらず、ETH 払いの購入が丸ごと利益に見えていた）
    sent = int(t.get("value") or "0x0", 16) / 1e18 * (px[nat_key][0] or 0)
    usd -= sent
    out_usd += sent
    wei = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16) + int(r.get("l1Fee") or "0x0", 16)
    gas = wei / 1e18 * (px[nat_key][0] or 0)
    # ほどいた分から包んだ分を引いた額。0 より大きければ、その ETH の行き先（支払いか、利益の引き出しか）は受領書では見えない
    unwrapped = 0.0
    for tok, amt in wraps.items():
        p, dec = px.get(f"{lc}:{tok}", (None, None))
        if p is not None and dec is not None:
            unwrapped -= amt / 10 ** dec * p
    # 裁定・清算なら入りと出が近い額になる。出が入りの半分未満で入りが 100 ドル超＝自分の資金の引き出し等（利益ではない）
    # 18:20 Opus：100 ドル未満の片側入金（ほこり・エアドロップ・受取だけ）も one_sided。値段の付かないトークンがあれば片側か分からないので付けない
    one_sided = in_usd > 0 and out_usd < 0.5 * in_usd and unpriced == 0
    return {"tx": tx, "net_usd": round(usd - gas, 4), "gas_usd": round(gas, 4), "tokens": len(flows), "unpriced": unpriced, "unpriced_out": bool(unpriced_out),
            "in_usd": round(in_usd, 2), "out_usd": round(out_usd, 2), "value_usd": round(sent, 2), "one_sided": one_sided,
            "unwrapped_usd": round(unwrapped, 4), "native_unseen": usd - gas > 0 and usd - gas - max(unwrapped, 0) <= 0,
            "status": int(r.get("status", "0x1"), 16), "to": (t.get("to") or "").lower(), "events": event_kinds(r)}


# 19:50 Opus（オーナーの PolygonScan のスクリーンショット）：0x25a4b842… は預け入れ型の契約（Proxy、操作は Claim と Unstake Principal だけ、
# 6,300 万件、保有 5.8 万ドル）。selector 0xd9f0f7f5 は「自分の預け入れの報酬の受け取り」で、取引の利益ではなく、他人はまねられない。
# この契約を呼ぶ稼ぎ手は own_funds（自分のお金の引き出し）として除く。
OWN_FUNDS_CONTRACTS = {"0x25a4b842cb200e9148ff5a11babf80488c8d8b07"}


def own_funds(note_name):
    try:
        text = (EARNERS / note_name).read_text().lower()
    except Exception:  # noqa: BLE001
        return False
    return any(c in text for c in OWN_FUNDS_CONTRACTS)


def step(state):
    pcache = {}
    results, errors = [], 0
    done = state.setdefault("done", {})
    t0 = time.time()
    # 12-18 18:00 meta：1 回 50 秒で直列に 6〜7 人しか確かめられず、残り（remaining）が 54→150 に増えた（earn/harvest が 1 時間に数百本足す）。
    # 稼ぎ手を WORKERS 人ずつ並べて読む（1 人の中の 3 取引は今までどおり順に）。判定のやり方は変えない。
    def read_txs(e):
        out, err = [], 0
        for tx in e["txs"]:
            try:
                out.append(tx_net(e["chain"], tx, e["addr"], pcache))
            except Exception as ex:  # noqa: BLE001
                err += 1
                out.append({"tx": tx, "error": str(ex)[:120]})
        return out, err

    todo = read_notes(done)
    pairs = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for i in range(0, len(todo), WORKERS):
            if time.time() - t0 > STEP_BUDGET_SEC:
                break
            batch = todo[i:i + WORKERS]
            pairs.extend(zip(batch, ex.map(read_txs, batch)))
    for e, (checked, err) in pairs:
        errors += err
        ok = [c for c in checked if "net_usd" in c]
        per_tx = sum(c["net_usd"] for c in ok) / len(ok) if ok else None
        est = per_tx * e["count_24h"] if per_tx is not None and e["count_24h"] else None
        pos = [c for c in ok if c["net_usd"] > 0 and not c.get("one_sided") and not c.get("native_unseen") and not c.get("unpriced_out")]
        kinds = sorted({k for c in ok for k in c.get("events", [])})
        method = method_of({k for c in (pos or ok) for k in c.get("events", [])})   # 12-27：黒字の取引があれば、そのイベントだけで手口を決める
        if own_funds(e["note"]):
            verdict = "own_funds"          # 自分の預け入れの報酬の受け取り（他人はまねられない）
        elif not ok:
            verdict = "unverified"         # 取引が読めなかった（中継の失敗など）。後でやり直す
        elif pos:
            verdict = "plausible"          # 14:05：1 件でもプラスなら稼いでいる（オーナー指示）
        elif any(c["net_usd"] > 0 and c.get("unpriced_out") for c in ok):
            verdict = "unverified"         # 12-27：値段の無い支払いがあるので保留（後でやり直す）
        elif any(c["net_usd"] > 0 and c.get("native_unseen") for c in ok):
            verdict = "native_unseen"      # ほどいた ETH で払ったか、ETH で利益を抜いたかが受領書では分からない。まねる前に取引の中身を見る
        elif any(c["net_usd"] > 0 and c.get("one_sided") for c in ok):
            verdict = "one_sided"          # お金が入っただけ（引き出し・借入・ブリッジの受け取り）。取引の利益ではない
        else:
            verdict = "no_profit"          # 読めた取引がすべてガス代を引いてマイナス
        results.append({"note": e["note"], "chain": e["chain"], "claim_24h": e["claim_24h"], "count_24h": e["count_24h"],
                        "verified_per_tx_usd": None if per_tx is None else round(per_tx, 4),
                        "verified_24h_usd": None if est is None else round(est, 2), "verdict": verdict,
                        "n_tx": len(ok), "n_pos": len(pos), "events": kinds, "method": method, "best_net_usd": round(max((c["net_usd"] for c in ok), default=0), 4),
                        "claim_ratio": (round(e["claim_24h"] / est, 2) if est and e["claim_24h"] is not None else None),   # 参考（判定には使わない）
                        "txs": checked})
    state["last"] = int(time.time())
    for k in list(done):   # 19:50：前に plausible と判定した own_funds の稼ぎ手も取り消す
        if done[k].get("verdict") != "own_funds" and own_funds(k):
            done[k]["verdict"] = "own_funds"
    for r in results:
        done[r["note"]] = {"claim": r["claim_24h"], "verdict": r["verdict"], "t": state["last"], "best_net_usd": r["best_net_usd"],
                           "method": r["method"], "events": r["events"],
                           "verified_24h_usd": r["verified_24h_usd"], "chain": r["chain"], "m": METHOD,
                           "conn_err": r["verdict"] == "unverified" and all(
                               ("Connection" in c.get("error", "") or "Max retries" in c.get("error", "")) for c in r["txs"])}
    plausible = [r for r in results if r["verdict"] == "plausible"]
    allv, by_method = {}, {}
    for d in done.values():
        allv[d["verdict"]] = allv.get(d["verdict"], 0) + 1
        if d["verdict"] == "plausible":
            by_method[d.get("method") or "unknown"] = by_method.get(d.get("method") or "unknown", 0) + 1
    return {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": errors, "checked": len(results),
            "plausible": len(plausible), "overstated": sum(1 for r in results if r["verdict"] == "overstated"),
            "claim_sum_usd": round(sum(r["claim_24h"] or 0 for r in results), 2),
            "remaining": len(read_notes(done, None)),
            "verified_sum_usd": round(sum(r["verified_24h_usd"] or 0 for r in results), 2), "earners": results,
            "cumulative": {"checked": len(done), "by_verdict": allv,
                           # 12-16 14:20：イベントで裏付けのある稼ぎ手（プロトコルの清算・オークション・harvest・償還）と、スワップだけのもの
                           "plausible_by_method": by_method,
                           "plausible_evented": sorted([k for k, d in done.items() if d["verdict"] == "plausible"
                                                        and d.get("method") in ("liquidation", "auction", "harvest", "redemption")]),
                           "plausible": sorted([k for k, d in done.items() if d["verdict"] == "plausible"]),
                           "verdicts": {k: d["verdict"] for k, d in done.items()}},   # 17:20 Opus：u_earner_follow が全判定を見られるように
            "note": "verified_*＝receipt の ERC20 出入り（相手のアドレス・tx.to・送信者）の差し引き − ガス代。tx.value は出金に数える。ETH の内部受取は数えない。one_sided＝出が入りの半分未満（引き出し・借入・ブリッジ受取の疑い、利益ではない）。"}
