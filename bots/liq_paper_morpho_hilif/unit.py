"""liq_paper_morpho_hilif（runner の単位）：Morpho Blue の「清算ボーナスの大きい市場（LLTV が低い＝LIF が大きい）」を
清算者の少ないチェーンに絞って paper で撃つ。稼いでいる主体の手口をまねる単位。

まねる相手（notes/earners/robinhood-0x3586aa1d.md、Dune 公開クエリ 4216704 の保存済み結果 2026-09-12〜11-12）：
  Robinhood チェーンの Morpho wsNET/USDG（LLTV 62.5%、LIF 12.7%）で 0x3586aa1d… が 13 日で 106 回、計約 2.4 万ドル。
  同じ市場の清算 289 回は 62 者に分散し、同じ分に 2 者以上が清算したのは 190 分中 15 分だけ＝速さの一騎打ちではない。
  ただし 10/11 以降は 1 日 0〜2 回に減った（急落の日にまとまる）。
既存の liq_paper_morpho（全チェーン・ボーナスは式だけ）との違い：
  1) 対象を LIF の大きい市場（LLTV ≤ 0.80）と清算者の少ないチェーンに絞る。
  2) 担保が実際に売れるかを確かめる：Robinhood では Uniswap V3 QuoterV2 で「受け取る担保 → 借入トークン」を見積もり、
     verified_net = 売却額 − 返済額 − ガス代 を出す（式だけの est_net と分けて数える）。プールが無ければ no_liquidity。
  3) 誰が取ったか：Morpho Blue の Liquidate ログ（中継の eth_getLogs）を読み、清算者ごとの回数・粗利と、
     自分が見つけてから他者が取るまでの秒数（lag）を記録する。lag が数分以上なら速さ勝負ではない。
     （2026-12-14：Morpho API の transactions が無くなり毎回エラーだったので、API をやめてオンチェーンに変えた）
損失の保証者（本番化するなら）：flashloan_revert（Morpho の flashLoan → liquidate → 担保売却 → 返済を1取引、利益が出なければ revert）。
自己完結。RPC は中継（paper/<chain>）だけ。Morpho API は公開（IP ごとに毎分 750 回まで、この単位は 1 周回 3〜5 回）。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
API = "https://api.morpho.org/graphql"
RELAY = "http://127.0.0.1:8545/paper/"
HERE = Path(__file__).resolve().parent
MAX_LLTV = 0.80
MIN_DEBT_USD = 5.0
# chain_id: (中継のチェーン名, 1回の清算のガス代の目安 USD, QuoterV2 or None)
CHAINS = {
    4663: ("robinhood", 0.05, "0x33e885ed0ec9bf04ecfb19341582aadcb4c8a9e7"),  # Uniswap sdk-core addresses.ts（ROBINHOOD）
    8453: ("base", 0.03, "0x3d4e44eb1374240ce5f1b871ab261cd16335b76a"),  # Uniswap 公式 docs の Base deployments（QuoterV2）。
    # Base の cb*（cbXRP・cbDOGE 等）は Aerodrome が主な売り場の可能性 → Uniswap に無ければ no_liquidity が過小評価になる
    14: ("flare", 0.05, None),       # DEX の Quoter は未確認 → model_only
    999: ("hyperevm", 0.05, None),
}
V3_FEES = [100, 500, 3000, 10000]

Q_POS = """query($chains:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:1.03, chainId_in:$chains}) { items {
    healthFactor user{address}
    market{marketId lltv morphoBlue{chain{id network}}
      loanAsset{address symbol decimals} collateralAsset{address symbol decimals}}
    state{borrowAssets borrowAssetsUsd collateral collateralUsd} } } }"""
Q_BLUE = """query($chains:[Int!]){ morphoBlues(where:{chainId_in:$chains}) { items { address chain{id} } } }"""
# Morpho Blue の本体（Base は Ethereum と同じアドレス。docs.morpho.org の addresses）。他のチェーンは API の morphoBlues から取る
MORPHO_FALLBACK = {8453: "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"}
LOG_CHUNK = 2000          # 1 回の eth_getLogs のブロック数（範囲の制限に当たれば半分に割る）
LOG_MAX_BLOCKS = 20000    # 1 周回で読む最大ブロック数（遅れたら古い分は飛ばす）


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")


def lif(lltv):
    """Morpho Blue の清算インセンティブ係数（β = 0.3、上限 1.15）。"""
    return min(1.15, 1 / (1 - 0.3 * (1 - lltv)))


def gql(q, variables):
    r = requests.post(API, json={"query": q, "variables": variables}, timeout=60)
    j = r.json()
    if j.get("errors"):
        raise RuntimeError(str(j["errors"])[:300])
    return j["data"]


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=30).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


_HAS_CODE = {}


def best_quote(chain, quoter, t_in, t_out, amount_in):
    """QuoterV2 の 4 手数料帯で一番多く受け取れる量（プールが無ければ 0）。
    Quoter にコードが無い（アドレス違い）なら例外にする（no_liquidity と取り違えないため）。"""
    if quoter not in _HAS_CODE:
        _HAS_CODE[quoter] = rpc(chain, "eth_getCode", [quoter, "latest"]) not in ("0x", "0x0", None)
    if not _HAS_CODE[quoter]:
        raise RuntimeError(f"quoter {quoter} has no code on {chain}")
    best = 0
    for fee in V3_FEES:
        data = QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(t_in, t_out, amount_in, fee, 0)])
        try:
            ret = rpc(chain, "eth_call", [{"to": quoter, "data": "0x" + data.hex()}, "latest"])
            out = decode(["uint256"], bytes.fromhex(ret[2:])[:32])[0]
        except Exception:  # noqa: BLE001  プールが無い手数料帯は revert する
            continue
        best = max(best, out)
    return best


def plan(p, gas_usd):
    """1 つの HF<1 ポジションの「撃っていたら」：返済額・受け取る担保（量と USD）・式だけの純益。"""
    m, st = p["market"], p.get("state") or {}
    lltv = int(m["lltv"]) / 1e18
    f = lif(lltv)
    debt_usd = float(st.get("borrowAssetsUsd") or 0)
    coll_usd = float(st.get("collateralUsd") or 0)
    coll_raw = int(st.get("collateral") or 0)
    debt_raw = int(st.get("borrowAssets") or 0)
    repay_usd = min(debt_usd, coll_usd / f) if coll_usd > 0 else 0.0
    seize_usd = repay_usd * f
    seize_raw = int(coll_raw * (seize_usd / coll_usd)) if coll_usd > 0 else 0
    return {"lltv": lltv, "lif": round(f, 4), "debt_usd": round(debt_usd, 2), "coll_usd": round(coll_usd, 2),
            "repay_usd": round(repay_usd, 2), "seize_usd": round(seize_usd, 2), "seize_raw": seize_raw,
            "loan_usd_per_raw": (debt_usd / debt_raw) if debt_raw else 0.0,
            "est_net": round(seize_usd - repay_usd - gas_usd, 2), "bad_debt": coll_usd < debt_usd}


T_LIQUIDATE = "0x" + keccak.new(digest_bits=256, data=b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hexdigest()


def decode_liquidate(lg):
    """Morpho Blue の Liquidate ログ → id・清算者（caller）・借り手・返済・受け取り・不良債権（すべて生の量）。"""
    t = lg["topics"]
    repaid, _, seized, bad, _ = decode(["uint256"] * 5, bytes.fromhex(lg["data"][2:])[:160])
    return {"id": t[1].lower(), "caller": "0x" + t[2][-40:].lower(), "borrower": "0x" + t[3][-40:].lower(),
            "repaid": repaid, "seized": seized, "bad_debt": bad, "block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"]}


def get_logs(chain, addr, frm, to, depth=0):
    try:
        return rpc(chain, "eth_getLogs", [{"address": addr, "topics": [T_LIQUIDATE], "fromBlock": hex(frm), "toBlock": hex(to)}])
    except RuntimeError as e:
        if to - frm >= 50 and depth < 6 and any(w in str(e).lower() for w in ("range", "limit", "too many", "block")):
            mid = (frm + to) // 2
            return get_logs(chain, addr, frm, mid, depth + 1) + get_logs(chain, addr, mid + 1, to, depth + 1)
        raise


def market_lltv(chain, morpho, mid, cache):
    """idToMarketParams(id) の lltv（市場ごとにキャッシュ）。"""
    if mid not in cache:
        ret = rpc(chain, "eth_call", [{"to": morpho, "data": "0x" + (sel("idToMarketParams(bytes32)") + bytes.fromhex(mid[2:])).hex()}, "latest"])
        cache[mid] = decode(["address", "address", "address", "address", "uint256"], bytes.fromhex(ret[2:])[:160])[4] / 1e18
    return cache[mid]


def new_chain():
    return {"baseline": 0, "shots": 0, "shots_est_pos": 0, "verified": 0, "verified_pos": 0, "verified_net_sum": 0.0,
            "verified_max": 0.0, "no_liquidity": 0, "model_only": 0, "near_1_03": 0, "liqs_seen": 0,
            "liqs_hilif": 0, "liq_bonus_usd": 0.0, "winners": {}, "lag_sec": [], "matched": 0}


def step(state):
    st = state.setdefault("u", {"baseline_done": False, "seen": {}, "since": 0})  # runner が state.json に保存する
    stats = state.setdefault("stats", {"chains": {}})
    stats.pop("last_error", None)
    now = int(time.time())
    errors, opps, est_sum, positive = 0, 0, 0.0, 0
    cids = list(CHAINS)
    # 1) HF ≤ 1.03 のポジション（LIF の大きい市場だけ）
    # チェーンごとに聞く：Morpho API は対応外のチェーン（Flare 14）が 1 つでも混ざると全体を BAD_USER_INPUT で断り、
    # 2026-12-14 まで Robinhood・Base・HyperEVM の一覧も毎回 0 件だった。対応外のチェーンは api_unsupported にして飛ばす。
    pos_ok = True
    items = []
    unsup = st.setdefault("api_unsupported", {})
    for cid in cids:
        cs0 = stats["chains"].setdefault(CHAINS[cid][0], new_chain())
        if unsup.get(str(cid)) and now - unsup[str(cid)] < 86400:   # 1 日に 1 回だけ聞き直す
            cs0["api"] = "unsupported"
            continue
        try:
            items += gql(Q_POS, {"chains": [cid]})["marketPositions"]["items"]
            cs0["api"] = "ok"
            unsup.pop(str(cid), None)
        except Exception as e:  # noqa: BLE001
            if "unsupported chainid" in str(e).lower():
                unsup[str(cid)] = now
                cs0["api"] = "unsupported"
                continue
            errors, pos_ok = errors + 1, False
            stats["last_error"] = f"positions {CHAINS[cid][0]}: " + str(e)[:200]
    first = not st["baseline_done"]
    near = {}
    for p in items:
        m = p["market"]
        cid = int(m["morphoBlue"]["chain"]["id"])
        if cid not in CHAINS or int(m["lltv"]) / 1e18 > MAX_LLTV:
            continue
        name, gas_usd, quoter = CHAINS[cid]
        cs = stats["chains"].setdefault(name, new_chain())
        hf = float(p.get("healthFactor") or 9)
        pl = plan(p, gas_usd)
        if pl["debt_usd"] < MIN_DEBT_USD:
            continue
        if hf >= 1.0:
            near[name] = near.get(name, 0) + 1
            continue
        key = f'{cid}:{m["marketId"]}:{p["user"]["address"].lower()}'
        if key in st["seen"]:
            continue
        st["seen"][key] = {"t": now, "first": first}
        if first:
            cs["baseline"] += 1
            continue
        cs["shots"] += 1
        cs["shots_est_pos"] += pl["est_net"] > 0
        opps += 1
        ev = {"t": now, "event": "shot", "chain": name, "key": key, "hf": hf,
              "pair": f'{m["collateralAsset"]["symbol"]}/{m["loanAsset"]["symbol"]}',
              **{k: v for k, v in pl.items() if k not in ("seize_raw", "loan_usd_per_raw")}}
        if quoter and pl["seize_raw"] > 0 and not pl["bad_debt"]:
            try:
                out = best_quote(name, quoter, m["collateralAsset"]["address"], m["loanAsset"]["address"], pl["seize_raw"])
            except Exception as e:  # noqa: BLE001
                out, errors = None, errors + 1
                stats["last_error"] = "quote: " + str(e)[:200]
            if out == 0:
                cs["no_liquidity"] += 1
                ev["verified"] = "no_liquidity"
            elif out:
                vnet = round(out * pl["loan_usd_per_raw"] - pl["repay_usd"] - gas_usd, 2)
                cs["verified"] += 1
                cs["verified_pos"] += vnet > 0
                cs["verified_max"] = max(cs["verified_max"], vnet)
                if vnet > 0:
                    cs["verified_net_sum"] = round(cs["verified_net_sum"] + vnet, 2)
                    est_sum += vnet
                    positive += 1
                ev["verified_net"] = vnet
        else:
            cs["model_only"] += 1
        with open(HERE / "paper.jsonl", "a") as f:
            f.write(json.dumps(ev) + "\n")
    for name in {v[0] for v in CHAINS.values()}:
        stats["chains"].setdefault(name, new_chain())["near_1_03"] = near.get(name, 0)
    if first and pos_ok:
        st["baseline_done"] = True
    # 2) 誰が取ったか（Morpho Blue の Liquidate ログ。中継の eth_getLogs）
    mk = st.setdefault("mk", {})          # marketId -> 借入トークン 1 単位の USD（HF≤1.03 の一覧から）
    for p in items:
        pl_m = p["market"]
        stt = p.get("state") or {}
        if int(stt.get("borrowAssets") or 0) > 0:
            mk[pl_m["marketId"].lower()] = float(stt.get("borrowAssetsUsd") or 0) / int(stt["borrowAssets"])
    blues = st.setdefault("blue", {str(k): v for k, v in MORPHO_FALLBACK.items()})
    if now - st.get("blue_tried_at", 0) > 6 * 3600:   # 本体のアドレスが無いチェーンだけ、6 時間ごとにチェーン別に聞く
        stats.pop("blue_error", None)
        for cid in cids:
            if str(cid) in blues or unsup.get(str(cid)):
                continue
            try:
                for it in gql(Q_BLUE, {"chains": [cid]})["morphoBlues"]["items"]:
                    blues[str(int(it["chain"]["id"]))] = it["address"].lower()
            except Exception as e:  # noqa: BLE001
                stats["blue_error"] = f"{CHAINS[cid][0]}: " + str(e)[:200]
        st["blue_tried_at"] = now
    lltvs = st.setdefault("lltv", {})
    for cid in cids:
        name = CHAINS[cid][0]
        cs = stats["chains"].setdefault(name, new_chain())
        morpho = blues.get(str(cid))
        if not morpho:
            cs["liq_source"] = "api_unsupported" if unsup.get(str(cid)) else "no_morpho_address"
            continue
        try:
            head = int(rpc(name, "eth_blockNumber", []), 16)
            cur = st.setdefault("cursor", {}).get(name) or head - 100
            frm = max(cur + 1, head - LOG_MAX_BLOCKS)
            logs = []
            for a in range(frm, head + 1, LOG_CHUNK):
                logs += get_logs(name, morpho, a, min(head, a + LOG_CHUNK - 1))
            st["cursor"][name] = head
            cs["liq_source"] = "onchain"
            for lg in logs:
                d = decode_liquidate(lg)
                cs["liqs_seen"] += 1
                if market_lltv(name, morpho, d["id"], lltvs) > MAX_LLTV:
                    continue
                cs["liqs_hilif"] += 1
                cs["winners"][d["caller"]] = cs["winners"].get(d["caller"], 0) + 1
                key = f'{cid}:{d["id"]}:{d["borrower"]}'
                seen = st["seen"].get(key)
                if seen and not seen["first"]:
                    cs["matched"] += 1
                    cs["lag_sec"] = (cs["lag_sec"] + [now - seen["t"]])[-100:]   # 周回の粒度（最大 INTERVAL_SEC の誤差）
                usd = mk.get(d["id"])
                if usd:   # 理論ボーナス ≒ 返済 × (LIF − 1)（借入トークンの USD は HF≤1.03 一覧の値）
                    cs["liq_bonus_usd"] = round(cs["liq_bonus_usd"] + d["repaid"] * usd * (lif(lltvs[d["id"]]) - 1), 2)
                else:
                    cs["liq_unpriced"] = cs.get("liq_unpriced", 0) + 1
        except Exception as e:  # noqa: BLE001
            errors += 1
            stats["last_error"] = f"liquidations {name}: " + str(e)[:200]
    # 古い記録の掃除（1 日）
    st["seen"] = {k: v for k, v in st["seen"].items() if now - v["t"] < 86400}
    for cs in stats["chains"].values():
        cs["winners"] = dict(sorted(cs["winners"].items(), key=lambda x: -x[1])[:10])
    stats["updated"] = now
    (HERE / "stats.json").write_text(json.dumps(stats, indent=1))
    return {"opportunities": opps, "positive": positive, "est_net_usd": round(est_sum, 2), "errors": errors,
            "shots": sum(c["shots"] for c in stats["chains"].values()),
            "verified_pos": sum(c["verified_pos"] for c in stats["chains"].values()),
            "liqs_hilif": {n: c["liqs_hilif"] for n, c in stats["chains"].items()},
            "last_error": stats.get("last_error")}
