"""清算の調査（要件 4・7）：一覧に頼らず、チェーンの上の清算イベントそのものから市場を見つけ、契約を読んで確かめる。

やること（接続テストを通った EVM のチェーンごと。読むだけ・送らない）:
 1. 発見：アドレスを指定しない eth_getLogs で、清算イベントのトピックを直近から 24 時間ぶんまでさかのぼって読む（接続先の制限に合わせて幅を縮める。
    読めた幅＝window_blocks・window_hours を必ず残す）。イベントを出した契約＝清算が実際に起きている市場。DefiLlama に無い市場もここで見つかる。
 2. 種類の確認（onchain_state）：契約の関数を実際に呼んで、どの系統か（Aave v2/v3・Compound v2・Comet・Morpho Blue・Euler v2）を決める。
    名前や一覧では決めない。呼べなければ unknown のまま＝未調査。
 3. 清算報酬・担保と借入の残高（onchain_state）：系統ごとの設定値（清算ボーナス・LIF・清算の割引）と、供給・借入の合計を読む。
    ドル換算はプロトコル自身のオラクル（Aave・Compound・Comet）。Morpho・Euler は DefiLlama の値段（price_source に書く）。
 4. 実行権限（simulation）：関係ない送り主から清算の関数を eth_call で試し、「健全なので清算できない」まで進むか（＝だれでも呼べる）、
    権限のエラーで止まるかを見る。実測のイベントの清算者の数も残す。
 5. 実測の収益（onchain_state）：読めた幅の中の清算 1 件ずつの「受け取った担保 − 返した借入」（Aave・Morpho は両方の量、他は返済額×報酬率）と、
    清算の取引の実際のガス代（受領書）。24 時間あたりに直した値も出すが、幅が短いチェーンは window_hours を見て読むこと。
判定：verified＝種類が確かめられ、清算が実際に起き、だれでも呼べることを試算で確かめた。権限が確かめられないものは unexplored。権限のエラーは infeasible。
"""
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from common import (Evm, Prices, RpcError, rank_urls_for_logs, addr_word, ev, load, now, pad_addr, pad_int, save, sel, slug, topic, try_call,
                    verdict, word, VERIFIED, UNEXPLORED, INFEASIBLE)

T = {
    "aave": topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)"),
    "comp2": topic("LiquidateBorrow(address,address,uint256,address,uint256)"),
    "morpho": topic("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)"),
    "comet": topic("AbsorbCollateral(address,address,address,uint256,uint256)"),
    "euler": topic("Liquidate(address,address,address,uint256,uint256)"),
    "silo": topic("Liquidate(address,address,uint256,uint256)"),
    "liquity": topic("TroveLiquidated(address,uint256,uint256,uint8)"),
    "gmx_v1": topic("LiquidatePosition(bytes32,address,address,address,bool,uint256,uint256,uint256,int256,uint256)"),
}
FAM = {v: k for k, v in T.items()}
SPEC = {   # 公式の仕様（清算の関数がだれでも呼べる設計か）。試算で確かめた結果と合わせて使う
    "aave": "https://aave.com/docs/developers/smart-contracts/pool#liquidationcall",
    "comp2": "https://docs.compound.finance/v2/ctokens/#liquidate-borrow",
    "comet": "https://docs.compound.finance/liquidation/",
    "morpho": "https://docs.morpho.org/learn/concepts/liquidation/",
    "euler": "https://docs.euler.finance/concepts/risk/liquidations/",
}
RANDOM = "0x00000000000000000000000000000000c0ffee01"   # 関係ない送り主（鍵は無い。eth_call の from に使うだけ）
MAX_Q = 90           # 1 チェーンの getLogs の回数
CHAIN_SEC = 150      # 1 チェーンの発見に使う秒
MAX_MARKETS = 12     # 1 チェーンで中身まで読む市場の数（イベントの多い順）
MAX_RESERVES = 40
HEALTHY = {sel("HealthFactorNotBelowThreshold()"): "aave_hf", sel("NotLiquidatable()"): "comet_not_liquidatable",
           sel("InsufficientShortfall()"): "comp_shortfall", sel("E_ExcessiveRepayAmount()"): "euler_excess",
           sel("E_NoLiability()"): "euler_no_liability", sel("E_NotController()"): "euler_not_controller",
           sel("E_CollateralDisabled()"): "euler_collateral_disabled",
           sel("CollateralCannotBeLiquidated()"): "aave_collateral_cannot_be_liquidated",
           sel("SpecifiedCurrencyNotBorrowedByUser()"): "aave_currency_not_borrowed", sel("InvalidBurnAmount()"): "aave_invalid_burn_amount",
           sel("MustNotLeaveDust()"): "aave_must_not_leave_dust"}
# Aave v3 の Errors.sol の番号のうち、権限ではなく「対象の状態」か「実行の中身」で止まるもの（＝送り主の確認は無く、そこまで進んだ）
AAVE_PAST_AUTH = {"45": "HEALTH_FACTOR_NOT_BELOW_THRESHOLD", "46": "COLLATERAL_CANNOT_BE_LIQUIDATED",
                  "47": "SPECIFIED_CURRENCY_NOT_BORROWED_BY_USER", "25": "INVALID_BURN_AMOUNT（1 wei では小さすぎる＝健全性の確認は通った）",
                  "26": "INVALID_AMOUNT"}
DENY_WORDS = ("unauthorized", "not authorized", "only", "whitelist", "forbidden", "access", "permission", "not allowed", "caller")
HEALTHY_WORDS = ("45", "42", "health", "healthy", "shortfall", "not liquidat", "solvent", "collateralized")


def revert_reason(msg):
    """取り消しの文から理由を取り出す：Error(string) は文字列、独自エラーは 4 バイト。"""
    m = msg
    i = m.find("0x08c379a0")
    if i >= 0:
        h = m[i + 10:]
        h = "".join(ch for ch in h if ch in "0123456789abcdefABCDEF")
        try:
            ln = int(h[64:128], 16)
            return bytes.fromhex(h[128:128 + 2 * ln]).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            pass
    for s, name in HEALTHY.items():
        if s[2:] in m:
            return name
    j = m.find('"data": "0x')
    if j >= 0 and len(m) > j + 19 and m[j + 11] != '"':
        return "custom:" + m[j + 9:j + 19]
    k = m.find("execution reverted: ")      # data を返さない接続先は、文の中の理由を読む
    if k >= 0:
        return m[k + 20:].split('"')[0].strip()
    return m[:160]


def classify_sim(ok, raw, family):
    """試算の結果 → open（だれでも呼べて、健全性の確認まで進んだ）／denied（権限で止まった）／unclear。"""
    if ok is None:
        return "unclear", "接続の失敗：" + str(raw)[:100]
    if ok is True:
        return "unclear", "取り消されずに返ったが、清算の中身を確かめられない（何を呼んでも成功を返す契約・空の返事がある）"
    r = revert_reason(raw)
    low = r.lower()
    if family == "aave" and r.strip() in AAVE_PAST_AUTH:
        return "open", f"対象の状態で取り消し（権限ではない）：{r.strip()} {AAVE_PAST_AUTH[r.strip()]}"
    if any(w in low for w in ("allowance", "transfer amount exceeds", "insufficient balance", "erc20:")):
        return "open", "トークンの受け渡しまで進んだ（権限の確認は無い。今も清算できる状態）：" + r[:60]
    if "whitelist" in low:          # 「not liquidation whitelist」は下の健全性の語（not liquidat）にも当たるので、先に見る
        return "denied", "権限で取り消し：" + r[:80]
    if r in HEALTHY.values() or any(w in low for w in ("health", "shortfall", "not liquidat", "healthy", "solvent")) \
            or low.strip() in ("45", "42") or "lpcm_health_factor" in low:
        return "open", "健全性の確認で取り消し：" + r[:80]
    if any(w in low for w in DENY_WORDS):
        return "denied", "権限で取り消し：" + r[:80]
    return "unclear", r[:120]


def arr_addrs(hexdata):
    n = word(hexdata, 1) or 0
    return [addr_word(hexdata, 2 + i) for i in range(min(n, 400))]


def scan_logs(evm, latest, block_sec, span0):
    """直近からさかのぼって清算イベントを集める。返り値 (logs, 読めたブロック数, 使った回数)。"""
    want = int(86400 / block_sec) if block_sec and block_sec > 0 else 50000
    span = max(span0, 10)
    for trial in (50000, 10000, 5000, 2000):   # 通る最大の幅を探す
        if trial <= span:
            break
        try:
            evm.call("eth_getLogs", [{"fromBlock": hex(max(0, latest - trial)), "toBlock": hex(latest), "topics": [list(T.values())]}], tries=1)
            span = trial
            break
        except RpcError:
            continue
    logs, hi, q, t0 = [], latest, 0, time.time()
    while hi > latest - want and hi > 0 and q < MAX_Q and time.time() - t0 < CHAIN_SEC:
        lo = max(0, hi - span + 1, latest - want)
        try:
            r = evm.call("eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": [list(T.values())]}], tries=2)
            logs += r
            hi = lo - 1
        except RpcError as e:
            if span <= 10:
                break
            span = max(10, span // 4)
        q += 1
    return logs, latest - hi, q


def decode_log(lg):
    fam = FAM.get(lg["topics"][0])
    d = lg["data"]
    tp = lg["topics"]
    o = {"family": fam, "addr": lg["address"].lower(), "tx": lg.get("transactionHash"), "block": int(lg["blockNumber"], 16)}
    try:
        if fam == "aave" and len(tp) == 4:
            o.update(collateral="0x" + tp[1][-40:], debt="0x" + tp[2][-40:], user="0x" + tp[3][-40:],
                     debt_amt=word(d, 0), coll_amt=word(d, 1), liquidator=addr_word(d, 2))
        elif fam == "comp2":
            o.update(liquidator=addr_word(d, 0), user=addr_word(d, 1), debt_amt=word(d, 2), ctoken_coll=addr_word(d, 3), seize=word(d, 4))
        elif fam == "morpho" and len(tp) == 4:
            o.update(market_id=tp[1], liquidator="0x" + tp[2][-40:], user="0x" + tp[3][-40:], debt_amt=word(d, 0), coll_amt=word(d, 2))
        elif fam == "comet" and len(tp) == 4:
            o.update(liquidator="0x" + tp[1][-40:], user="0x" + tp[2][-40:], collateral="0x" + tp[3][-40:], coll_amt=word(d, 0), usd_1e8=word(d, 1))
        elif fam == "euler" and len(tp) == 3:
            o.update(liquidator="0x" + tp[1][-40:], user="0x" + tp[2][-40:], collateral=addr_word(d, 0), debt_amt=word(d, 1), coll_amt=word(d, 2))
    except Exception:  # noqa: BLE001
        pass
    return o


def u(evm, to, sig, *args, block="latest", frm=None):
    data = sel(sig) + "".join(args)
    return try_call(evm, to, data, block, frm)


def char_aave(evm, pool, evs, m):
    ok, r = u(evm, pool, "ADDRESSES_PROVIDER()")
    v3 = ok is True and len(r) >= 66 and word(r, 0)
    if not v3:
        ok, r = u(evm, pool, "getAddressesProvider()")
        if not (ok is True and len(r) >= 66 and word(r, 0)):
            return False
    prov = addr_word(r, 0)
    ok, rl = u(evm, pool, "getReservesList()")
    if ok is not True or word(rl, 1) is None:
        return False
    reserves = arr_addrs(rl)
    m["family"] = "aave_v3" if v3 else "aave_v2"
    m["sub_markets"] = len(reserves)
    m["evidence"].append(ev("onchain_state", f"eth_call {pool} ADDRESSES_PROVIDER/getReservesList", {"provider": prov, "reserves": len(reserves)}))
    if v3:
        ok, fp = u(evm, pool, "FLASHLOAN_PREMIUM_TOTAL()")
        m["flash_premium_bps"] = word(fp, 0) if ok is True else None
    ok, o = u(evm, prov, "getPriceOracle()")
    oracle = addr_word(o, 0) if ok is True else None
    unit = None
    if oracle:
        ok, bu = u(evm, oracle, "BASE_CURRENCY_UNIT()")
        unit = word(bu, 0) if ok is True else None
    m["price_source"] = f"プロトコルのオラクル {oracle}（単位 {unit}）" if unit else "オラクルの単位が読めない（ドル換算なし）"
    info, sup, bor, bon = {}, 0.0, 0.0, []
    for a in reserves[:MAX_RESERVES]:
        ok, cfg = u(evm, pool, "getConfiguration(address)", pad_addr(a))
        if ok is not True:
            continue
        bits = word(cfg, 0) or 0
        dec, bonus = (bits >> 48) & 0xFF, (bits >> 32) & 0xFFFF
        active = bool((bits >> 56) & 1)
        ok, rd = u(evm, pool, "getReserveData(address)", pad_addr(a))
        at = vd = None
        if ok is True:
            at, vd = (addr_word(rd, 8), addr_word(rd, 10)) if v3 else (addr_word(rd, 7), addr_word(rd, 9))
        price = None
        if oracle and unit:
            ok, pr = u(evm, oracle, "getAssetPrice(address)", pad_addr(a))
            price = (word(pr, 0) or 0) / unit if ok is True else None
        s = b = None
        if at:
            ok, x = u(evm, at, "totalSupply()")
            s = (word(x, 0) or 0) / 10 ** dec if ok is True else None
        if vd:
            ok, x = u(evm, vd, "totalSupply()")
            b = (word(x, 0) or 0) / 10 ** dec if ok is True else None
        info[a.lower()] = {"dec": dec, "price": price, "bonus_bps": bonus - 10000 if bonus else None, "active": active}
        if price is not None:
            sup += (s or 0) * price
            bor += (b or 0) * price
        if bonus and active:
            bon.append(bonus - 10000)
    m["supply_usd"], m["borrow_usd"] = (round(sup), round(bor)) if unit else (None, None)
    m["bonus_bps"] = [min(bon), max(bon)] if bon else None
    gross = repaid = 0.0
    priced = 0
    for e in evs:
        c, d = info.get(e.get("collateral")), info.get(e.get("debt"))
        if c and d and c["price"] is not None and d["price"] is not None and e.get("coll_amt") is not None:
            cu = e["coll_amt"] / 10 ** c["dec"] * c["price"]
            du = e["debt_amt"] / 10 ** d["dec"] * d["price"]
            repaid += du
            gross += cu - du
            priced += 1
    m.update(repaid_usd=round(repaid, 2), gross_usd=round(gross, 2), events_priced=priced,
             gross_basis="受け取った担保 − 返した借入（今のオラクル価格）")
    e0 = evs[-1]
    ok, r = u(evm, pool, "liquidationCall(address,address,address,uint256,bool)", pad_addr(e0["collateral"]), pad_addr(e0["debt"]),
              pad_addr(e0["user"]), pad_int(1), pad_int(0), frm=RANDOM)
    m["permission"], m["sim"] = classify_sim(ok, r, "aave")
    m["template"] = "liq_aave_fork" if v3 else "liq_aave_v2"
    return True


def char_comp2(evm, ctoken, evs, m, llama_chain=None, prices=None):
    ok, r = u(evm, ctoken, "comptroller()")
    if ok is not True or not word(r, 0):
        return False
    comp = addr_word(r, 0)
    ok, li = u(evm, comp, "liquidationIncentiveMantissa()")
    ok2, am = u(evm, comp, "getAllMarkets()")
    if ok2 is not True or word(am, 1) is None:
        return False
    markets = arr_addrs(am)
    m["family"] = "compound_v2"
    m["contract"] = comp
    m["sub_markets"] = len(markets)
    inc = word(li, 0) / 1e18 if ok is True and word(li, 0) else None
    m["bonus_bps"] = [round((inc - 1) * 10000)] * 2 if inc else None
    m["evidence"].append(ev("onchain_state", f"eth_call {ctoken} comptroller() → {comp} getAllMarkets/liquidationIncentiveMantissa",
                            {"markets": len(markets), "incentive": inc}))
    ok, o = u(evm, comp, "oracle()")
    oracle = addr_word(o, 0) if ok is True else None
    m["price_source"] = f"プロトコルのオラクル {oracle}（Compound の仕様どおりドル・1e36 と読んだ）"
    sup = bor = 0.0
    price = {}
    for c in markets[:MAX_RESERVES]:
        ok, p = u(evm, oracle, "getUnderlyingPrice(address)", pad_addr(c)) if oracle else (None, None)
        pr = word(p, 0) if ok is True else None
        price[c.lower()] = pr
        ok, tb = u(evm, c, "totalBorrows()")
        ok2, ca = u(evm, c, "getCash()")
        if pr and ok is True and ok2 is True:
            bor += (word(tb, 0) or 0) * pr / 1e36
            sup += ((word(tb, 0) or 0) + (word(ca, 0) or 0)) * pr / 1e36
    m["supply_usd"], m["borrow_usd"] = round(sup), round(bor)
    repaid = 0.0
    priced = 0
    for e in evs:
        pr = price.get(e["addr"])
        if pr and e.get("debt_amt") is not None:
            repaid += e["debt_amt"] * pr / 1e36
            priced += 1
    # オラクルの単位（ドル・1e36）は仕様からの読みなので、借りた資産の値段を外の情報源（DefiLlama）と突き合わせて確かめる
    m["usd_check"] = "照合できず（オラクルの単位は Compound の仕様どおりと読んだだけ）"
    ok, un = u(evm, ctoken, "underlying()")
    if ok is True and word(un, 0) and llama_chain and prices and price.get(ctoken.lower()):
        k = f"{llama_chain}:{addr_word(un, 0)}"
        lp = (prices.get([k]) or {}).get(k)
        if lp:
            oracle_px = price[ctoken.lower()] / 1e36 * 10 ** lp["decimals"]
            ratio = oracle_px / lp["price"] if lp["price"] else 0
            if 0.8 <= ratio <= 1.25:
                m["usd_check"] = f"DefiLlama の値段と一致（オラクル ÷ 外の値段 ＝ {ratio:.3f}）"
            else:
                m["usd_check"] = f"不一致（オラクル ÷ 外の値段 ＝ {ratio:.3g}）。外の値段で計算し直した"
                repaid = sum((e.get("debt_amt") or 0) for e in evs) / 10 ** lp["decimals"] * lp["price"]
                m["supply_usd"] = m["borrow_usd"] = None
                m["price_source"] = "DefiLlama coins API（プロトコルのオラクルはドルの単位でなかった）"
    m.update(repaid_usd=round(repaid, 2), gross_usd=round(repaid * (inc - 1), 2) if inc else None, events_priced=priced,
             gross_basis="返済額 × 清算の報酬率（プロトコルの取り分は引いていない＝上限）")
    e0 = evs[-1]
    ok, r = u(evm, comp, "liquidateBorrowAllowed(address,address,address,address,uint256)", pad_addr(e0["addr"]),
              pad_addr(e0.get("ctoken_coll") or e0["addr"]), pad_addr(RANDOM), pad_addr(e0["user"]), pad_int(1), frm=e0["addr"])
    if ok is True and word(r, 0) is not None:
        code = word(r, 0)
        m["permission"], m["sim"] = {0: ("open", "許可（今も清算できる状態）"), 3: ("open", "INSUFFICIENT_SHORTFALL（健全性の確認まで進んだ）"),
                                     1: ("denied", "UNAUTHORIZED")}.get(code, ("unclear", f"コード {code}"))
    else:
        m["permission"], m["sim"] = classify_sim(ok, r, "comp2")
    m["template"] = "liq_comp2"
    return True


def char_morpho(evm, addr, evs, m, llama_chain, prices):
    ids = list(dict.fromkeys(e["market_id"] for e in evs if e.get("market_id")))
    if not ids:
        return False
    per, lifs, sup, bor, repaid, gross, priced = {}, [], 0.0, 0.0, 0.0, 0.0, 0
    for mid in ids[:20]:
        ok, mp = u(evm, addr, "idToMarketParams(bytes32)", mid[2:])
        ok2, mk = u(evm, addr, "market(bytes32)", mid[2:])
        if ok is not True or ok2 is not True or word(mp, 4) is None or not word(mp, 0):
            continue
        loan, coll, lltv = addr_word(mp, 0), addr_word(mp, 1), word(mp, 4) / 1e18
        lif = min(1.15, 1 / (1 - 0.3 * (1 - lltv)))
        per[mid] = {"loan": loan, "coll": coll, "lltv": lltv, "lif": lif, "supply": word(mk, 0), "borrow": word(mk, 2), "params": mp}
        lifs.append(round((lif - 1) * 10000))
    if not per:
        return False
    m["family"] = "morpho_blue"
    m["sub_markets"] = len(ids)
    m["bonus_bps"] = [min(lifs), max(lifs)]
    m["evidence"].append(ev("onchain_state", f"eth_call {addr} idToMarketParams/market（清算のあった市場 {len(per)} 件）"))
    m["evidence"].append(ev("official_spec", SPEC["morpho"], "LIF = min(1.15, 1/(1 − 0.3×(1 − LLTV)))"))
    toks = {x for p in per.values() for x in (p["loan"], p["coll"])}
    pm = prices.get([f"{llama_chain}:{t}" for t in toks]) if llama_chain else {}
    pr = {t.lower(): pm.get(f"{llama_chain}:{t}") for t in toks} if llama_chain else {}
    m["price_source"] = "DefiLlama coins API（外部）" if llama_chain else "値段なし（DefiLlama にチェーン名が無い）"
    for p in per.values():
        lp = pr.get(p["loan"].lower())
        if lp:
            sup += p["supply"] / 10 ** lp["decimals"] * lp["price"]
            bor += p["borrow"] / 10 ** lp["decimals"] * lp["price"]
    for e in evs:
        p = per.get(e.get("market_id"))
        if not p:
            continue
        lp, cp = pr.get(p["loan"].lower()), pr.get(p["coll"].lower())
        if lp and cp:
            du = e["debt_amt"] / 10 ** lp["decimals"] * lp["price"]
            cu = e["coll_amt"] / 10 ** cp["decimals"] * cp["price"]
            repaid += du
            gross += cu - du
            priced += 1
    m.update(supply_usd=round(sup) if pr else None, borrow_usd=round(bor) if pr else None, repaid_usd=round(repaid, 2),
             gross_usd=round(gross, 2), events_priced=priced, gross_basis="受け取った担保 − 返した借入（DefiLlama の今の値段）",
             supply_note="清算のあった市場だけの合計（全市場ではない）")
    e0 = next(e for e in reversed(evs) if e.get("market_id") in per)
    p = per[e0["market_id"]]
    data = sel("liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes)") + p["params"][2:2 + 320] + \
        pad_addr(e0["user"]) + pad_int(1) + pad_int(0) + pad_int(9 * 32) + pad_int(0)
    ok, r = try_call(evm, addr, data, frm=RANDOM)
    m["permission"], m["sim"] = classify_sim(ok, r, "morpho")
    m["template"] = "liq_morpho"
    return True


def char_comet(evm, addr, evs, m):
    ok, bt = u(evm, addr, "baseToken()")
    ok2, na = u(evm, addr, "numAssets()")
    if ok is not True or ok2 is not True or not word(bt, 0):
        return False
    n = word(na, 0)
    m["family"] = "compound_v3_comet"
    m["sub_markets"] = n
    ok, d = u(evm, addr, "decimals()")
    dec = word(d, 0) if ok is True else 18
    ok, f = u(evm, addr, "baseTokenPriceFeed()")
    bp = None
    if ok is True:
        ok, p = u(evm, addr, "getPrice(address)", pad_addr(addr_word(f, 0)))
        bp = word(p, 0) / 1e8 if ok is True and word(p, 0) else None
    ok, ts = u(evm, addr, "totalSupply()")
    ok2, tb = u(evm, addr, "totalBorrow()")
    if bp and ok is True and ok2 is True:
        m["supply_usd"], m["borrow_usd"] = round(word(ts, 0) / 10 ** dec * bp), round(word(tb, 0) / 10 ** dec * bp)
        m["supply_note"] = "基軸資産の供給と借入（担保は含まない）"
    ok, sf = u(evm, addr, "storeFrontPriceFactor()")
    sfp = word(sf, 0) / 1e18 if ok is True and word(sf, 0) is not None else None
    disc = []
    for i in range(min(n, 30)):
        ok, ai = u(evm, addr, "getAssetInfo(uint8)", pad_int(i))
        if ok is True and word(ai, 6) is not None and sfp is not None:
            disc.append(round(sfp * (1 - word(ai, 6) / 1e18) * 10000))
    m["bonus_bps"] = [min(disc), max(disc)] if disc else None
    m["bonus_note"] = "absorb した人への直接の報酬は無い。報酬は buyCollateral の割引（storeFrontPriceFactor ×（1 − liquidationFactor））"
    m["price_source"] = "プロトコルの価格フィード（AbsorbCollateral の usdValue）"
    m["evidence"].append(ev("onchain_state", f"eth_call {addr} baseToken/numAssets/getAssetInfo/storeFrontPriceFactor", {"assets": n}))
    m["evidence"].append(ev("official_spec", SPEC["comet"], "absorb はだれでも呼べる。担保は buyCollateral で割引で買える"))
    usd = sum((e.get("usd_1e8") or 0) / 1e8 for e in evs)
    avg = statistics.mean(disc) / 10000 if disc else None
    m.update(repaid_usd=round(usd, 2), gross_usd=round(usd * avg, 2) if avg else None, events_priced=len(evs),
             gross_basis="引き取られた担保のドル × 割引率（買い取りが全部できた場合の上限。実際の買い取りは別の取引）")
    e0 = evs[-1]
    data = sel("absorb(address,address[])") + pad_addr(RANDOM) + pad_int(64) + pad_int(1) + pad_addr(e0["user"])
    ok, r = try_call(evm, addr, data, frm=RANDOM)
    m["permission"], m["sim"] = classify_sim(ok, r, "comet")
    m["template"] = "liq_comet"
    return True


def char_euler(evm, addr, evs, m, llama_chain, prices):
    ok, a = u(evm, addr, "asset()")
    ok2, d = u(evm, addr, "maxLiquidationDiscount()")
    ok3, tb = u(evm, addr, "totalBorrows()")
    if ok is not True or ok2 is not True or ok3 is not True or not word(a, 0) or word(d, 0) is None:
        return False
    asset = addr_word(a, 0)
    m["family"] = "euler_v2"
    m["sub_markets"] = 1
    m["bonus_bps"] = [0, word(d, 0)]
    m["bonus_note"] = "割引は健全性が下がるほど大きくなる（上限が maxLiquidationDiscount）"
    m["evidence"].append(ev("onchain_state", f"eth_call {addr} asset/maxLiquidationDiscount/totalBorrows", {"asset": asset}))
    ok, ta = u(evm, addr, "totalAssets()")
    p = (prices.get([f"{llama_chain}:{asset}"]) or {}).get(f"{llama_chain}:{asset}") if llama_chain else None
    m["price_source"] = "DefiLlama coins API（外部）" if p else "値段なし"
    if p:
        m["supply_usd"] = round((word(ta, 0) or 0) / 10 ** p["decimals"] * p["price"]) if ok is True else None
        m["borrow_usd"] = round((word(tb, 0) or 0) / 10 ** p["decimals"] * p["price"])
        rep = sum((e.get("debt_amt") or 0) for e in evs) / 10 ** p["decimals"] * p["price"]
        m.update(repaid_usd=round(rep, 2), gross_usd=None, events_priced=len(evs), gross_basis="返済額だけ（担保の値段を付けていない）")
    e0 = evs[-1]
    ok, r = u(evm, addr, "checkLiquidation(address,address,address)", pad_addr(RANDOM), pad_addr(e0["user"]), pad_addr(e0["collateral"]))
    if ok is True:
        m["permission"], m["sim"] = "open", f"checkLiquidation が関係ない清算者で返った（maxRepay={word(r, 0)}）"
    else:
        m["permission"], m["sim"] = classify_sim(ok, r, "euler")
    m["template"] = "liq_euler"
    return True


def gas_sample(evm, evs, native_usd):
    out = []
    for tx in list(dict.fromkeys(e["tx"] for e in evs if e.get("tx")))[-3:]:
        try:
            r = evm.call("eth_getTransactionReceipt", [tx])
            g = int(r["gasUsed"], 16)
            p = int(r.get("effectiveGasPrice") or "0x0", 16)
            l1 = int(r.get("l1Fee") or "0x0", 16)
            fee = (g * p + l1) / 1e18
            out.append({"tx": tx, "gas": g, "fee_native": fee, "fee_usd": round(fee * native_usd, 4) if native_usd else None})
        except Exception:  # noqa: BLE001
            continue
    return out


def scan_chain(c, conn, prices):
    key = c["key"]
    res = {"key": key, "checked_at": now(), "markets": []}
    urls = [h["url"] for h in conn.get("http_ok", [])]
    cap = conn.get("cap", {})
    ranked = rank_urls_for_logs(urls, list(T.values()))
    if not ranked:
        res["state"] = "cannot_scan"
        res["reason"] = "アドレスなしの eth_getLogs が通る公開の接続先が無い（" + str(cap.get("getlogs_error", "接続先なし"))[:80] + "）"
        return res
    best = ranked[0][1]
    log_evm = Evm([x[0] for x in ranked if x[1] == best])        # ログは幅の広い接続先だけに聞く
    evm = Evm([x[0] for x in ranked] + [x for x in urls if x not in [y[0] for y in ranked]])
    res["getlogs_urls"] = len(ranked)
    try:
        latest = log_evm.block_number()
        logs, blocks, q = scan_logs(log_evm, latest, cap.get("block_sec"), best)
    except Exception as e:  # noqa: BLE001
        res["state"] = "scan_error"
        res["reason"] = str(e)[:160]
        return res
    bs = cap.get("block_sec") or 0
    if not bs:   # 接続テストでブロックの間隔が取れていないチェーンは、ここで 2 つのブロックの時刻から測る
        try:
            b1 = evm.call("eth_getBlockByNumber", [hex(latest), False])
            b0 = evm.call("eth_getBlockByNumber", [hex(max(1, latest - 2000)), False])
            bs = (int(b1["timestamp"], 16) - int(b0["timestamp"], 16)) / min(2000, latest - 1)
        except Exception:  # noqa: BLE001
            bs = 0
    hours = round(blocks * bs / 3600, 2) if bs else None
    res.update(state="scanned", latest=latest, window_blocks=blocks, window_hours=hours, getlogs_calls=q, events=len(logs))
    by = {}
    for lg in logs:
        if lg.get("removed"):
            continue
        d = decode_log(lg)
        by.setdefault((d["addr"], d["family"]), []).append(d)
    native_usd = None
    if c.get("native_gecko_id"):
        p = prices.get([f"coingecko:{c['native_gecko_id']}"]).get(f"coingecko:{c['native_gecko_id']}")
        native_usd = p and p.get("price")
    llama_chain = (c.get("llama_name") or "").lower().replace(" ", "-") or None
    ALIAS = {"op-mainnet": "optimism", "binance": "bsc", "hyperliquid-l1": "hyperliquid", "polygon-zkevm": "polygon_zkevm",
             "zksync-era": "era", "avalanche": "avax", "gnosis": "xdai"}
    llama_chain = ALIAS.get(llama_chain, llama_chain)
    groups = sorted(by.items(), key=lambda kv: -len(kv[1]))
    done_comp = {}
    for (addr, fam), evs in groups[:MAX_MARKETS * 2]:
        if len(res["markets"]) >= MAX_MARKETS:
            break
        evs.sort(key=lambda e: e["block"])
        liqs = [e.get("liquidator") for e in evs if e.get("liquidator")]
        m = {"id": f"{key}:{addr}", "chain": key, "chain_name": c["name"], "contract": addr, "event_family": fam, "family": "unknown",
             "events": len(evs), "window_hours": hours, "window_blocks": blocks, "liquidators": len(set(liqs)),
             "top_liquidators": [a for a, _ in sorted({x: liqs.count(x) for x in set(liqs)}.items(), key=lambda kv: -kv[1])[:3]],
             "evidence": [ev("onchain_state", f"eth_getLogs {key} 直近 {blocks} ブロック（{hours} 時間）", {"events": len(evs), "last_tx": evs[-1].get("tx")})],
             "permission": "unverified", "sim": None, "template": None}
        try:
            ok = False
            if fam == "aave":
                ok = char_aave(evm, addr, evs, m)
            elif fam == "comp2":
                ok = char_comp2(evm, addr, evs, m, llama_chain, prices)
                if ok and m["contract"] in done_comp:   # 同じ comptroller の別の cToken → 1 つの市場に足す
                    o = done_comp[m["contract"]]
                    o["events"] += m["events"]
                    o["repaid_usd"] = round((o.get("repaid_usd") or 0) + (m.get("repaid_usd") or 0), 2)
                    if o.get("gross_usd") is not None and m.get("gross_usd") is not None:
                        o["gross_usd"] = round(o["gross_usd"] + m["gross_usd"], 2)
                    o["liquidators"] = len(set(o["_liqs"]) | set(liqs))
                    o["_liqs"] += liqs
                    continue
                if ok:
                    m["id"] = f"{key}:{m['contract'].lower()}"
                    m["_liqs"] = list(liqs)
                    done_comp[m["contract"]] = m
            elif fam == "morpho":
                ok = char_morpho(evm, addr, evs, m, llama_chain, prices)
            elif fam == "comet":
                ok = char_comet(evm, addr, evs, m)
            elif fam == "euler":
                ok = char_euler(evm, addr, evs, m, llama_chain, prices)
            if not ok:
                m["note"] = "イベントは清算の形だが、系統を決める関数が呼べなかった（読む道具が無い）"
        except Exception as e:  # noqa: BLE001
            m["note"] = "読み取りの途中で失敗：" + str(e)[:120]
        m["gas"] = gas_sample(evm, evs, native_usd)
        fees = [g["fee_usd"] for g in m["gas"] if g.get("fee_usd") is not None]
        m["gas_usd_median"] = round(statistics.median(fees), 4) if fees else None
        if m.get("sim"):
            m["evidence"].append(ev("simulation", f"eth_call 清算の関数を関係ない送り主 {RANDOM} から", m["sim"]))
        if (m.get("borrow_usd") or 0) > 5e10 or (m.get("supply_usd") or 0) > 1e11:
            m["usd_unreliable"] = "残高のドル換算が 500 億ドルを超える（オラクルが止まっている・単位が違う）。粗利は数えない"
            m["gross_usd_raw"], m["gross_usd"] = m.get("gross_usd"), None
        if hours and m.get("gross_usd") is not None:
            m["gross_usd_24h"] = round(m["gross_usd"] / hours * 24, 2) if hours < 24 else m["gross_usd"]
        if m["family"] != "unknown" and SPEC.get(fam):
            m["evidence"].append(ev("official_spec", SPEC[fam]))
        res["markets"].append(m)
    for m in res["markets"]:
        m.pop("_liqs", None)
        if m["family"] == "unknown":
            m["verdict"] = verdict(UNEXPLORED, "清算のイベントは出ているが、系統を確かめる読み取りが未実装", m["evidence"])
        elif m["permission"] == "open":
            m["verdict"] = verdict(VERIFIED, f"{m['family']}：清算が実際に起きており、関係ない送り主から健全性の確認まで進む", m["evidence"])
        elif m["permission"] == "denied":
            m["verdict"] = verdict(INFEASIBLE, "清算の関数が権限で止まる：" + str(m["sim"]), m["evidence"])
        else:
            m["verdict"] = verdict(UNEXPLORED, "系統は分かったが、だれでも呼べるかの試算がはっきりしない：" + str(m["sim"]), m["evidence"])
    res["other_emitters"] = max(0, len(groups) - len(res["markets"]))
    res["rpc_calls"] = evm.calls
    res["rpc_errors"] = evm.errors
    return res


def main():
    chains = load("chains.json", {})
    conn = load("conn.json", {})
    prev = load("liq_scan.json", {})
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    budget = int(sys.argv[2]) if len(sys.argv) > 2 else 2400
    todo = [chains[k] for k, v in conn.items() if v.get("kind") == "evm" and v.get("state") == "rpc_ok" and k in chains]
    if only == "markets":      # 前に清算の市場が見つかったチェーンだけをもう 1 回（続きの計測）
        todo = [c for c in todo if (prev.get(c["key"]) or {}).get("markets")]
    elif only != "all":
        todo = [c for c in todo if c["key"] == only or only in c["aliases"]]
    todo.sort(key=lambda c: ((prev.get(c["key"]) or {}).get("checked_at", ""), -(c.get("tvl_usd") or 0)))
    prices = Prices()
    t0 = time.time()
    n = 0
    with ThreadPoolExecutor(32) as ex:
        futs = {ex.submit(scan_chain, c, conn[c["key"]], prices): c for c in todo}
        for f in as_completed(futs):
            try:
                r = f.result()
            except Exception as e:  # noqa: BLE001
                c = futs[f]
                r = {"key": c["key"], "state": "scan_error", "reason": str(e)[:160], "checked_at": now(), "markets": []}
            prev[r["key"]] = r
            n += 1
            if r.get("markets"):
                print(f"  {r['key']} {chains[r['key']]['name']}: {r.get('events')} events / {r.get('window_hours')}h → "
                      + ", ".join(f"{m['family']}:{m['events']}:{m['permission']}" for m in r["markets"]), flush=True)
            if n % 50 == 0:
                save("liq_scan.json", prev)
                print(f"  .. {n}/{len(todo)} {round(time.time() - t0)}s", flush=True)
            if time.time() - t0 > budget:
                print("budget reached; 残りは次の回", flush=True)
                break
    save("liq_scan.json", prev)
    ms = [m for r in prev.values() for m in r.get("markets", [])]
    print("chains scanned", sum(1 for r in prev.values() if r.get("state") == "scanned"), "cannot",
          sum(1 for r in prev.values() if r.get("state") == "cannot_scan"), "markets", len(ms),
          {s: sum(1 for m in ms if m["verdict"]["status"] == s) for s in (VERIFIED, UNEXPLORED, INFEASIBLE)})


if __name__ == "__main__":
    main()
