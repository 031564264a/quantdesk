"""liq_paper_euler（runner の単位）：Euler v2（EVK）の清算を L2 で paper で撃つ。稼いでいる主体の手口をまねる単位。

まねる相手（notes/earners/base-0x3675abef.md ほか。Dune 公開クエリ 8860226・9244874 の保存済み結果）：
  Base の Euler v2 で 0x3675abef… が 2026-05〜09 に 18 日に分けて 27 回（cbBTC/USDC・AERO/USDC など）、粗利 計約 300 ドル、
  1 回のガス代 約 0.09 ドル。Base 全体は 9/4〜12/3 に 114 回・送信者 33・1 位の取り分 48%（一騎打ちではない）。
  BNB は 28 回・約 3,500 ドル、HyperEVM 51 回・約 400 ドル（同期間）。
手口（Euler 公式の清算 bot と同じ。docs.euler.finance/developers/evk/liquidationBot）：
  EVC の ControllerStatus で借り手を集め、controller（借入 vault）の accountLiquidity(account, true) で
  健全度を見る。HF<1 なら担保ごとに checkLiquidation(liquidator, violator, collateral) → (maxRepay, maxYield)。
  受け取るのは担保 vault の持分なので、convertToAssets で中身に直し、担保 vault の cash（引き出せる現金）が足りるか、
  Uniswap V3 QuoterV2 で借入トークンに売れるかを確かめる（verified_net = 売却額 − 返済額 − ガス代）。
  Euler の割引は「HF が下がるほど大きくなる」逆ダッチ型＝先着の速さより、どこまで待つかの計算が効く。
集計の分け方（liq_paper_morpho への DeepSeek の指摘に合わせる）：
  初めて見た時点で既に HF<1 の口座は baseline（放置された不良債権など）として shot に数えない。
  一度 HF≥1 で見た口座が HF<1 になったときだけ shot。
損失の保証者（本番化するなら）：atomic_revert（EVC の batch で liquidate → 担保引き出し → 売却 → 返済を 1 取引、
  最後の口座状態チェックか利益チェックに失敗すれば revert。失うのはガス代だけ、ガス上限を付ける）。
自己完結。RPC は中継（paper/<chain>）だけ。アドレスは euler-xyz/euler-interfaces の addresses/<chainId>/*.json。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/"
HERE = Path(__file__).resolve().parent
PRICE_API = "https://coins.llama.fi/prices/current/"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
USD = "0x0000000000000000000000000000000000000348"   # Euler の unit of account「USD」（ISO 4217 の 840）
LIQUIDATOR = "0x000000000000000000000000000000000000dEaD"  # checkLiquidation 用の仮の清算者（view で読むだけ）
MIN_DEBT_USD = 1.0
TIME_BUDGET_SEC = 60          # runner は単位を順番に回すので、1 周回の時間を抑える
BACKFILL_DAYS = 120           # 借り手の洗い出しで遡る日数
BACKFILL_CALLS = 30           # 1 周回あたりの遡り eth_getLogs の回数（無料枠）
MAX_ACCOUNTS = 6000
# 中継のチェーン名: (chain_id, EVC, Uniswap V3 QuoterV2 or None, 1 回の清算のガス代 USD, ブロック秒, getLogs の幅, llama のチェーン名)
# EVC は euler-interfaces addresses/<id>/CoreAddresses.json。QuoterV2 は Uniswap 公式 docs の deployments（コードが無ければエラー）。
CHAINS = {
    "base": (8453, "0x5301c7dD20bD945D2013b48ed0DEE3A284ca8989", "0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a", 0.10, 2.0, 2000, "base"),
    "bsc": (56, "0xb2E5a73CeE08593d1a076a2AE7A6e02925a640ea", "0x78D78E420Da98ad378D7799bE8f4AF69033EB077", 0.10, 0.75, 5000, "bsc"),
    "arbitrum": (42161, "0x6302ef0F34100CDDFb5489fbcB6eE1AA95CD1066", "0x61fFE014bA17989E743c5F6cB21bF9697530B21e", 0.08, 0.25, 5000, "arbitrum"),
    "avalanche": (43114, "0xddcbe30A761Edd2e19bba930A977475265F36Fa1", "0xbe0F5544EC67e9B3b2D979aaA43f18Fd87E6257F", 0.08, 2.0, 2000, "avax"),
    "hyperliquid": (999, "0xceAA7cdCD7dDBee8601127a9Abb17A974d613db4", None, 0.08, 1.0, 1000, "hyperliquid"),
}
V3_FEES = [100, 500, 3000, 10000]
# 追加の売り場（QuoterV2 と同じ quoteExactInputSingle）。BNB の Euler で稼いでいる清算は USDT/ASTER 市場が中心
# （notes/earners/bnb-0xc0ca50b7.md）で、ASTER の板は PancakeSwap v3 が主。Uniswap だけだと no_liquidity と過小評価になる。
# PancakeSwap v3 QuoterV2（developer.pancakeswap.finance の v3 addresses、BSC）。コードが無ければ黙って飛ばす。
EXTRA_QUOTERS = {"bsc": [("0xB048Bbc1Ee6b733FFfCFb9e9CeF7375518e25997", [100, 500, 2500, 10000])]}


def keccak_bytes(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return keccak_bytes(sig)[:4]


S = {n: sel(n) for n in [
    "tryAggregate(bool,(address,bytes)[])", "accountLiquidity(address,bool)", "checkLiquidation(address,address,address)",
    "getCollaterals(address)", "oracle()", "unitOfAccount()", "asset()", "decimals()", "getQuote(uint256,address,address)",
    "convertToAssets(uint256)", "cash()", "quoteExactInputSingle((address,address,uint256,uint24,uint160))"]}
assert S["tryAggregate(bool,(address,bytes)[])"].hex() == "bce38bd7", "selector self-check failed"
# EVC のイベント名は ControllerStatus（Events.sol。Dune の euler_v2_base.ethereumvaultconnector_evt_controllerstatus と同じ）。
# 2026-12-14 まで ControllerStatusChanged と誤っていて、全チェーンで 0 件（n_accounts 0）だった。
T_CONTROLLER = "0x" + keccak_bytes("ControllerStatus(address,address,bool)").hex()
STATE_V = 2               # T_CONTROLLER を直した版。古い版の走査位置（0 件のまま進んだ fwd/back）は捨てて最初から
OLD_BLOCK_ERRS = ("older than", "keyless", "archive", "pruned", "missing trie", "not available")
T_LIQUIDATE = "0x" + keccak_bytes("Liquidate(address,address,address,uint256,uint256)").hex()


def rpc(chain, method, params):
    for i in range(3):
        try:
            j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              timeout=45).json()
        except Exception as e:  # noqa: BLE001
            j = {"error": str(e)}
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < 2:
            time.sleep(3 * (i + 1))
            continue
        raise RuntimeError(str(j["error"])[:200])


def multicall(chain, calls, batch=80):
    out = []
    for i in range(0, len(calls), batch):
        data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + batch]])
        ret = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]
    return out


def call(chain, to, data):
    ret = rpc(chain, "eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"])
    return bytes.fromhex(ret[2:])


def addr_topic(a):
    return "0x" + "0" * 24 + a.lower()[2:]


def get_logs(chain, q, depth=0):
    """範囲の制限に当たったら半分に割って取り直す（最小 50 ブロック）。"""
    try:
        return rpc(chain, "eth_getLogs", [q])
    except RuntimeError as e:
        msg = str(e).lower()
        frm, to = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        if ("range" in msg or "limit" in msg or "too many" in msg or "exceed" in msg) and to - frm >= 50 and depth < 6:
            mid = (frm + to) // 2
            return get_logs(chain, dict(q, toBlock=hex(mid)), depth + 1) + get_logs(chain, dict(q, fromBlock=hex(mid + 1)), depth + 1)
        raise


def apply_controller_logs(cs, logs):
    """ControllerStatus(account, controller, enabled) から「口座 → 借入 vault」を作る。"""
    for lg in logs:
        t = lg.get("topics") or []
        if len(t) < 3 or t[0].lower() != T_CONTROLLER:
            continue
        acct, ctrl = "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower()
        enabled = int(lg.get("data", "0x0") or "0x0", 16) != 0
        key = f"{acct}:{ctrl}"
        if enabled:
            cs["accounts"].setdefault(key, {"hf": None})
        else:
            cs["accounts"].pop(key, None)


def hf_of(coll_value, liab_value):
    return 9.0 if liab_value == 0 else coll_value / liab_value


def plan(repay_usd, yield_usd, sale_usd, gas_usd):
    """1 件の「撃っていたら」：式だけの純益（担保の評価額）と、売却で確かめた純益。"""
    est = round(yield_usd - repay_usd - gas_usd, 4)
    ver = None if sale_usd is None else round(sale_usd - repay_usd - gas_usd, 4)
    return est, ver


def new_chain():
    return {"v": STATE_V, "accounts": {}, "fwd": 0, "back": 0, "back_floor": 0, "ctrl_meta": {}, "open": {},
            "n_accounts": 0, "n_borrowing": 0, "near_1_05": 0, "baseline": 0, "shots": 0, "shots_est_pos": 0,
            "verified": 0, "verified_pos": 0, "verified_net_sum": 0.0, "verified_max": None, "no_liquidity": 0,
            "collateral_locked": 0, "model_only": 0, "liqs_seen": 0, "winners": {}, "matched": 0, "lag_sec": [],
            "backfill_days_done": 0.0, "backfill_old_errs": 0, "backfill_stopped": None, "last_error": None}


def llama_prices(keys):
    try:
        r = requests.get(PRICE_API + ",".join(keys), timeout=30).json()["coins"]
        return {k.lower(): v["price"] for k, v in r.items()}
    except Exception:  # noqa: BLE001
        return {}


def ctrl_meta(chain, cs, ctrl, llama_chain):
    """借入 vault の oracle・unit of account・asset と、unit 1 単位の USD（USD なら 1）。"""
    m = cs["ctrl_meta"].get(ctrl)
    if m:
        return m
    oracle = "0x" + call(chain, ctrl, S["oracle()"])[-20:].hex()
    unit = "0x" + call(chain, ctrl, S["unitOfAccount()"])[-20:].hex()
    asset = "0x" + call(chain, ctrl, S["asset()"])[-20:].hex()
    if unit.lower() == USD:
        unit_usd, unit_dec = 1.0, 18
    else:
        unit_dec = decode(["uint8"], call(chain, unit, S["decimals()"])[:32])[0]
        unit_usd = llama_prices([f"{llama_chain}:{unit}"]).get(f"{llama_chain}:{unit}".lower())
    m = {"oracle": oracle, "unit": unit, "asset": asset, "unit_usd": unit_usd, "unit_dec": unit_dec}
    cs["ctrl_meta"][ctrl] = m
    return m


def quote_usd(chain, m, amount, base):
    v = decode(["uint256"], call(chain, m["oracle"], S["getQuote(uint256,address,address)"] +
                                 encode(["uint256", "address", "address"], [amount, base, m["unit"]]))[:32])[0]
    return v / 10 ** m["unit_dec"] * m["unit_usd"]


_HAS_CODE = {}


def has_code(chain, addr):
    if addr not in _HAS_CODE:
        _HAS_CODE[addr] = rpc(chain, "eth_getCode", [addr, "latest"]) not in ("0x", "0x0", None)
    return _HAS_CODE[addr]


def best_quote(chain, quoter, t_in, t_out, amount_in):
    if t_in.lower() == t_out.lower():
        return amount_in
    if not has_code(chain, quoter):
        raise RuntimeError(f"quoter {quoter} has no code on {chain}")
    best = quote_one(chain, quoter, V3_FEES, t_in, t_out, amount_in)
    for q, fees in EXTRA_QUOTERS.get(chain, []):
        try:
            if has_code(chain, q):
                best = max(best, quote_one(chain, q, fees, t_in, t_out, amount_in))
        except Exception:  # noqa: BLE001  追加の売り場の失敗で本来の見積もりを捨てない
            continue
    return best


def quote_one(chain, quoter, fees, t_in, t_out, amount_in):
    best = 0
    for fee in fees:
        data = S["quoteExactInputSingle((address,address,uint256,uint24,uint160))"] + encode(
            ["(address,address,uint256,uint24,uint160)"], [(t_in, t_out, amount_in, fee, 0)])
        try:
            best = max(best, decode(["uint256"], call(chain, quoter, data)[:32])[0])
        except Exception:  # noqa: BLE001  プールの無い手数料帯は revert する
            continue
    return best


def scan_logs(chain, cs, cfg, now, deadline):
    """借り手の洗い出し：先に新しい区間（前回の続き〜head）、残り時間で過去へ遡る。"""
    _, evc, _, _, block_sec, width, _ = cfg
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    if not cs["fwd"]:
        cs["fwd"] = cs["back"] = head
        cs["back_floor"] = max(0, head - int(BACKFILL_DAYS * 86400 / block_sec))
    frm = cs["fwd"] + 1
    while frm <= head and time.time() < deadline:
        to = min(head, frm + width - 1)
        apply_controller_logs(cs, get_logs(chain, {"address": evc, "topics": [T_CONTROLLER],
                                                   "fromBlock": hex(frm), "toBlock": hex(to)}))
        cs["fwd"] = to
        frm = to + 1
    fwd_from = frm
    calls = 0
    try:   # 遡りの失敗は新しい区間と健全度の確認を止めない（Base の keyless 提供元は直近 1 万ブロックしか返さない）
        while cs["back"] > cs["back_floor"] and calls < BACKFILL_CALLS and time.time() < deadline:
            lo = max(cs["back_floor"], cs["back"] - width)
            apply_controller_logs(cs, get_logs(chain, {"address": evc, "topics": [T_CONTROLLER],
                                                       "fromBlock": hex(lo), "toBlock": hex(cs["back"] - 1)}))
            cs["back"] = lo
            calls += 1
            cs["backfill_old_errs"] = 0
    except RuntimeError as e:
        msg = str(e)
        cs["backfill_error"] = msg[:160]
        if any(w in msg.lower() for w in OLD_BLOCK_ERRS):
            cs["backfill_old_errs"] = cs.get("backfill_old_errs", 0) + 1
            if cs["backfill_old_errs"] >= 3:   # 3 周回続けて古いブロックを断られたら、そこで遡りを打ち切る
                cs["back_floor"] = cs["back"]
                cs["backfill_stopped"] = msg[:120]
    cs["backfill_days_done"] = round((head - cs["back"]) * block_sec / 86400, 1)
    if len(cs["accounts"]) > MAX_ACCOUNTS:  # 古い（健全度不明・借入 0）ものから捨てる
        for k in [k for k, v in cs["accounts"].items() if not v.get("hf")][: len(cs["accounts"]) - MAX_ACCOUNTS]:
            cs["accounts"].pop(k)
    return head, fwd_from


def track_liquidations(chain, cs, frm, to, now):
    """撃った口座の借入 vault の Liquidate ログ：誰が・何秒後に取ったか。"""
    ctrls = sorted({k.split(":")[1] for k in cs["open"]})
    for i in range(0, len(ctrls), 10):
        logs = get_logs(chain, {"address": ctrls[i:i + 10], "topics": [T_LIQUIDATE],
                                "fromBlock": hex(max(0, frm - 300)), "toBlock": hex(to)})
        for lg in logs:
            t = lg["topics"]
            liq, vio = "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower()
            key = f'{vio}:{lg["address"].lower()}'
            o = cs["open"].pop(key, None)
            if o is None:
                continue
            cs["liqs_seen"] += 1
            cs["winners"][liq] = cs["winners"].get(liq, 0) + 1
            cs["matched"] += 1
            cs["lag_sec"] = (cs["lag_sec"] + [now - o["t"]])[-100:]
    cs["open"] = {k: v for k, v in cs["open"].items() if now - v["t"] < 3 * 86400}


def score(ev):
    return ev["est_net"] if ev["verified_net"] is None else ev["verified_net"]


def evaluate_violator(chain, cs, cfg, key, m, coll_vaults):
    """HF<1 の口座 1 件：担保ごとに checkLiquidation → 返済・受け取り・売却の USD。一番良い担保を返す。"""
    _, _, quoter, gas_usd, _, _, _ = cfg
    acct, ctrl = key.split(":")
    best = None
    for c in coll_vaults:
        r = call(chain, ctrl, S["checkLiquidation(address,address,address)"] + encode(
            ["address", "address", "address"], [LIQUIDATOR, acct, c]))
        max_repay, max_yield = decode(["uint256", "uint256"], r[:64])
        if max_repay == 0 or max_yield == 0:
            continue
        repay_usd = quote_usd(chain, m, max_repay, m["asset"])
        yield_usd = quote_usd(chain, m, max_yield, c)       # EVK の oracle は担保 vault の持分を直接評価できる
        assets = decode(["uint256"], call(chain, c, S["convertToAssets(uint256)"] + encode(["uint256"], [max_yield]))[:32])[0]
        under = "0x" + call(chain, c, S["asset()"])[-20:].hex()
        ev = {"collateral": c, "repay_usd": round(repay_usd, 4), "yield_usd": round(yield_usd, 4),
              "bonus_pct": round(yield_usd / repay_usd - 1, 4) if repay_usd else None}
        try:
            cash = decode(["uint256"], call(chain, c, S["cash()"])[:32])[0]
        except Exception:  # noqa: BLE001  EVK 以外の担保 vault（escrow 等）は cash が無いことがある
            cash = None
        sale_usd = None
        if cash is not None and cash < assets:
            ev["verified"] = "collateral_locked"   # 担保 vault に現金が無く、引き出して売れない
        elif quoter:
            out = best_quote(chain, quoter, under, m["asset"], assets)
            if out == 0:
                ev["verified"] = "no_liquidity"
            else:
                sale_usd = out / max_repay * repay_usd
        else:
            ev["verified"] = "model_only"
        ev["est_net"], ev["verified_net"] = plan(repay_usd, yield_usd, sale_usd, gas_usd)
        if best is None or score(ev) > score(best):
            best = ev
    return best


def step(state):
    stats = state.setdefault("stats", {})
    now = int(time.time())
    deadline = time.time() + TIME_BUDGET_SEC
    opps, positive, est_sum, errors = 0, 0, 0.0, 0
    for chain, cfg in CHAINS.items():
        if time.time() > deadline:
            break
        cs = stats.setdefault(chain, new_chain())
        if cs.get("v") != STATE_V:      # 旧版（誤ったイベント名）で進めた走査位置を捨てる
            cs = stats[chain] = new_chain()
        cs["last_error"] = None
        try:
            head, fwd_from = scan_logs(chain, cs, cfg, now, min(deadline, time.time() + TIME_BUDGET_SEC / len(CHAINS)))
            keys = list(cs["accounts"])
            res = multicall(chain, [(k.split(":")[1], S["accountLiquidity(address,bool)"] + encode(
                ["address", "bool"], [k.split(":")[0], True])) for k in keys])
            borrowing, near, below = 0, 0, []
            for k, (ok, ret) in zip(keys, res):
                a = cs["accounts"][k]
                if not ok or len(ret) < 64:
                    a["hf"] = None
                    continue
                cv, lv = decode(["uint256", "uint256"], ret[:64])
                if lv == 0:
                    a["hf"] = None
                    continue
                borrowing += 1
                hf = hf_of(cv, lv)
                prev = a.get("hf")
                a["hf"] = round(hf, 5)
                if hf < 1.05:
                    near += 1
                if hf < 1.0:
                    if prev is None and not a.get("ok_seen"):
                        if not a.get("baseline"):
                            a["baseline"] = True
                            cs["baseline"] += 1
                    elif k not in cs["open"]:
                        below.append(k)
                else:
                    a["ok_seen"] = True
            cs["n_accounts"], cs["n_borrowing"], cs["near_1_05"] = len(keys), borrowing, near
            for k in below:
                acct, ctrl = k.split(":")
                try:
                    m = ctrl_meta(chain, cs, ctrl, cfg[6])
                    if m["unit_usd"] is None:
                        continue
                    cols = decode(["address[]"], call(chain, cfg[1], S["getCollaterals(address)"] + encode(["address"], [acct])))[0]
                    ev = evaluate_violator(chain, cs, cfg, k, m, [c.lower() for c in cols])
                except Exception as e:  # noqa: BLE001  1 件の失敗で他の口座を止めない
                    errors += 1
                    cs["last_error"] = f"violator {k}: {str(e)[:150]}"
                    continue
                if not ev or ev["repay_usd"] < MIN_DEBT_USD:
                    continue
                cs["open"][k] = {"t": now}
                cs["shots"] += 1
                cs["shots_est_pos"] += ev["est_net"] > 0
                opps += 1
                v = ev.get("verified")
                if v in ("no_liquidity", "collateral_locked", "model_only"):
                    cs[v] += 1
                elif ev["verified_net"] is not None:
                    cs["verified"] += 1
                    cs["verified_max"] = ev["verified_net"] if cs["verified_max"] is None else max(cs["verified_max"], ev["verified_net"])
                    if ev["verified_net"] > 0:
                        cs["verified_pos"] += 1
                        cs["verified_net_sum"] = round(cs["verified_net_sum"] + ev["verified_net"], 4)
                        positive += 1
                        est_sum += ev["verified_net"]
                with open(HERE / "paper.jsonl", "a") as f:
                    f.write(json.dumps({"t": now, "event": "shot", "chain": chain, "key": k, "hf": cs["accounts"][k]["hf"], **ev}) + "\n")
            if cs["open"]:
                track_liquidations(chain, cs, fwd_from, head, now)
        except Exception as e:  # noqa: BLE001
            errors += 1
            cs["last_error"] = str(e)[:200]
        cs["winners"] = dict(sorted(cs["winners"].items(), key=lambda x: -x[1])[:10])
    summary = {c: {k: v for k, v in s.items() if k not in ("accounts", "ctrl_meta", "open")} for c, s in stats.items()}
    (HERE / "stats.json").write_text(json.dumps({"updated": now, "chains": summary}, indent=1))
    return {"opportunities": opps, "positive": positive, "est_net_usd": round(est_sum, 2), "errors": errors,
            "borrowing": {c: s["n_borrowing"] for c, s in stats.items()},
            "backfill_days": {c: s["backfill_days_done"] for c, s in stats.items()},
            "shots": sum(s["shots"] for s in stats.values()),
            "verified_pos": sum(s["verified_pos"] for s in stats.values()),
            "last_error": next((f"{c}: {s['last_error']}" for c, s in stats.items() if s["last_error"]), None)}
