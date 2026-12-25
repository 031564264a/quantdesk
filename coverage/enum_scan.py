"""列挙の段：期間で区切らず、「清算ができるか」「アビトラができるか」をチェーンと市場ごとに判定する。

見つけ方（イベントが最近あったかどうかは使わない）：
  清算  ＝ 市場を作ったときの記録（ReserveInitialized・MarketListed・CreateMarket・CometDeployed・ProxyCreated）を
          チェーンの最初のブロックまでさかのぼって集める → 契約を読んで系統と借入の有無を確かめる → 関係ない送り主からの試算で権限を確かめる。
  アビトラ ＝ 池を作ったときの記録（PairCreated・PoolCreated・Pool）を同じくさかのぼって集める → 同じ組の池が 2 つ以上ある組について、
          残高を読み、池の swap を eth_call で試算する（両方向）。
判定：
  清算ができる    ＝ 系統を読めた ＋ 借入が今ある ＋ 関係ない送り主から健全性の確認まで進む
  アビトラができる ＝ 同じ組に、残高があり swap の試算が両方向に通る池が 2 つ以上ある
さかのぼれた範囲（最初のブロックまで読めたか）はチェーンごとに記録する。読めなかった分は「未調査」で、できる・できないのどちらにも数えない。
読むだけ。出力は data/coverage/enum_scan.json。

使い方：python coverage/enum_scan.py [all|<chain key>] [全体の秒] [1 チェーンの段ごとの秒]
"""
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from common import Evm, RpcError, rank_urls_for_logs, addr_word, ev, load, now, pad_addr, pad_int, save, sel, topic, try_call, word
from liq_scan import classify_sim, arr_addrs, u, RANDOM
from arb_scan import quote_v3, QUOTER, QUOTER_CODE

VICTIM = "0x00000000000000000000000000000000c0ffee03"     # 借入の無い番地（清算の試算の相手。健全性の確認で止まるはず）
L_AAVE = topic("ReserveInitialized(address,address,address,address,address)")
L_COMP = topic("MarketListed(address)")
L_MORPHO = topic("CreateMarket(bytes32,(address,address,address,address,uint256))")
L_COMET = topic("CometDeployed(address,address)")
L_EULER = topic("ProxyCreated(address,bool,address,bytes)")
LIQ_T = [L_AAVE, L_COMP, L_MORPHO, L_COMET, L_EULER]
P_V2 = topic("PairCreated(address,address,address,uint256)")
P_V3 = topic("PoolCreated(address,address,uint24,int24,address)")
P_SOLID = topic("PairCreated(address,address,bool,address,uint256)")
P_ALG = topic("Pool(address,address,address)")
POOL_T = [P_V2, P_V3, P_SOLID, P_ALG]
LADDER = (None, 5_000_000, 1_000_000, 200_000, 50_000, 10_000, 2_000, 500)
MAX_LOGS = 400_000
MAX_SUB = 80          # 1 つのプール・comptroller で読む資産の数
MAX_IDS = 800         # 1 つの Morpho で読む市場 ID の数
MAX_VAULTS = 400      # 1 チェーンで読む Euler 型の金庫の数
MAX_PAIRS = 600       # 1 チェーンで試算する組の数
MAX_POOLS_PER_PAIR = 4
INNER = 8             # 1 チェーンの中で同時に読む数


def best_log_url(urls, topics, latest, deadline):
    """接続先ごとに、アドレスなしの eth_getLogs が通る最大の幅を実際に試す。返り値 (url, 幅)。"""
    best = (None, 0)
    for url in urls[:4]:
        e = Evm([url], timeout=20)
        for span in LADDER:
            span = min(span or latest + 1, latest + 1)
            if span <= best[1] or time.time() > deadline:
                break
            try:
                e.call("eth_getLogs", [{"fromBlock": hex(latest + 1 - span), "toBlock": hex(latest), "topics": [topics]}], tries=1)
                best = (url, span)
                break
            except RpcError:
                continue
        if best[1] >= latest + 1:
            break
    return best


def hist(urls, topics, latest, span, deadline):
    """最新から最初のブロックまでを幅 span の区間に切り、同時に読む。通らない区間は半分に割ってやり直す。
    返り値 (logs, 読めたブロック数, 読めなかった区間の数, 回数)。"""
    ranges, hi = [], latest
    while hi >= 0:
        lo = max(0, hi - span + 1)
        ranges.append((lo, hi))
        hi = lo - 1
    logs, lock, stat = [], threading.Lock(), {"read": 0, "gaps": 0, "calls": 0}
    local = threading.local()

    def get(lo, hi, depth=0):
        if time.time() > deadline or len(logs) >= MAX_LOGS:
            return False
        if not hasattr(local, "e"):
            local.e = Evm([urls[threading.get_ident() % len(urls)]], timeout=25)
        try:
            r = local.e.call("eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": [topics]}], tries=1)
            with lock:
                logs.extend(x for x in r if not x.get("removed"))
                stat["read"] += hi - lo + 1
                stat["calls"] += 1
            return True
        except RpcError:
            with lock:
                stat["calls"] += 1
            if hi - lo < 200 or depth >= 6:
                return False
            mid = (lo + hi) // 2
            a = get(mid + 1, hi, depth + 1)
            b = get(lo, mid, depth + 1)
            return a and b

    with ThreadPoolExecutor(INNER) as ex:
        oks = list(ex.map(lambda r: get(*r), ranges))
    stat["gaps"] = sum(1 for o in oks if not o)
    return logs, stat["read"], stat["gaps"], stat["calls"]


def scan_hist(urls, topics, latest, sec):
    dl = time.time() + sec
    url, span = best_log_url(urls, topics, latest, time.time() + sec * 0.2)
    if not url:
        return [], {"state": "cannot", "complete": False, "calls": 0, "covered_frac": 0}
    logs, read, gaps, calls = hist([url], topics, latest, span, dl)
    return logs, {"state": "ok", "latest": latest, "span": span, "complete": gaps == 0 and read >= latest + 1, "unread_ranges": gaps, "calls": calls,
                  "logs": len(logs), "covered_frac": round(read / (latest + 1), 6), "capped": len(logs) >= MAX_LOGS}


MC3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
BATCH = 150


def mc(evm, calls):
    """Multicall3.aggregate3。calls=[(to, data)]。返り値 [戻り値の hex か None]。"""
    out = []
    for i in range(0, len(calls), BATCH):
        part = calls[i:i + BATCH]
        heads, tails, off = [], [], 32 * len(part)
        for to, data in part:
            b = data[2:]
            body = pad_addr(to) + pad_int(1) + pad_int(96) + pad_int(len(b) // 2) + b.ljust((len(b) + 63) // 64 * 64, "0")
            heads.append(pad_int(off))
            tails.append(body)
            off += len(body) // 2
        data = "0x82ad56cb" + pad_int(32) + pad_int(len(part)) + "".join(heads) + "".join(tails)
        try:
            r = evm.call("eth_call", [{"to": MC3, "data": data}, "latest"])
        except RpcError:
            out += [None] * len(part)
            continue
        h = r[2:]
        base = 64 * 2      # 配列の要素の先頭（offset と長さの後ろ）
        n = int(h[64:128], 16)
        for j in range(n):
            o = int(h[base + 64 * j: base + 64 * (j + 1)], 16) * 2 + base
            okf = int(h[o:o + 64], 16)
            ln = int(h[o + 128:o + 192], 16)
            out.append("0x" + h[o + 192:o + 192 + ln * 2] if okf and ln else None)
        out += [None] * (len(part) - n)
    return out


# ---------- 清算 ----------

def mk(key, c, contract, family, src):
    return {"id": f"{key}:{contract.lower()}", "chain": key, "chain_name": c["name"], "contract": contract.lower(), "family": family,
            "found_by": src, "sub_total": None, "sub_with_borrow": None, "permission": "unverified", "sim": None, "status": "unexplored",
            "reason": None, "evidence": []}


def finish(m):
    if m["family"] == "unknown":
        m["status"], m["reason"] = "unexplored", m["reason"] or "系統を読めなかった"
    elif m.get("no_collateral"):
        m["status"], m["reason"], m["sim"] = "no_borrow", "担保の設定が無い金庫（借りられないので清算の対象にならない）", None
    elif m["sub_total"] == 0:
        m["status"], m["reason"] = "no_borrow", "資産が 1 つも登録されていない（清算の対象が無い）"
    elif (m["family"] == "aave_v2" and str(m["sim"]).strip() == "64") or (m["family"] == "aave_v3" and str(m["sim"]).strip() == "29"):
        m["status"], m["reason"] = "paused", "プールか資産が止められている（Aave の Errors：v2 の 64＝LP_IS_PAUSED、v3 の 29＝RESERVE_PAUSED）。今は清算できない"
    elif m["permission"] == "denied":
        m["status"], m["reason"] = "infeasible", "清算の関数が権限で止まる：" + str(m["sim"])
    elif m["permission"] != "open":
        m["status"], m["reason"] = "unexplored", "だれでも呼べるかの試算がはっきりしない：" + str(m["sim"])
    elif not m["sub_with_borrow"]:
        m["status"], m["reason"] = "no_borrow", "だれでも呼べるが、借入が今は無い（清算の対象が無い）"
    else:
        m["status"], m["reason"] = "can", "系統を読めた・借入がある・関係ない送り主から健全性の確認まで進む"
    if m["sim"]:
        m["evidence"].append(ev("simulation", f"eth_call 清算の関数を関係ない送り主 {RANDOM} から（相手 {VICTIM}）", m["sim"]))
    return m


def e_aave(evm, m, dl):
    pool = m["contract"]
    ok, r = u(evm, pool, "ADDRESSES_PROVIDER()")
    v3 = ok is True and len(r) >= 66 and word(r, 0)
    if not v3:
        ok, r = u(evm, pool, "getAddressesProvider()")
        if not (ok is True and len(r) >= 66 and word(r, 0)):
            return
    ok, rl = u(evm, pool, "getReservesList()")
    if ok is not True or word(rl, 1) is None:
        return
    reserves = arr_addrs(rl)
    m["family"] = "aave_v3" if v3 else "aave_v2"
    m["sub_total"] = len(reserves)
    debt = []
    for a in reserves[:MAX_SUB]:
        if time.time() > dl:
            m["partial"] = "時間切れで一部の資産だけ読んだ"
            break
        ok, rd = u(evm, pool, "getReserveData(address)", pad_addr(a))
        if ok is not True:
            continue
        vd = addr_word(rd, 10) if v3 else addr_word(rd, 9)
        ok, x = u(evm, vd, "totalSupply()")
        if ok is True and word(x, 0):
            debt.append(a)
    m["sub_with_borrow"] = len(debt)
    m["evidence"].append(ev("onchain_state", f"eth_call {pool} getReservesList/getReserveData/借入トークンの totalSupply",
                            {"reserves": len(reserves), "with_borrow": len(debt)}))
    if not reserves:
        return
    ok, r = u(evm, pool, "liquidationCall(address,address,address,uint256,bool)", pad_addr(reserves[0]), pad_addr(debt[0] if debt else reserves[0]),
              pad_addr(VICTIM), pad_int(1), pad_int(0), frm=RANDOM)
    m["permission"], m["sim"] = classify_sim(ok, r, "aave")


def e_comp(evm, m, dl):
    comp = m["contract"]
    ok, am = u(evm, comp, "getAllMarkets()")
    if ok is not True or word(am, 1) is None:
        return
    cts = arr_addrs(am)
    m["family"] = "compound_v2"
    m["sub_total"] = len(cts)
    bor = []
    for c in cts[:MAX_SUB]:
        if time.time() > dl:
            m["partial"] = "時間切れで一部の資産だけ読んだ"
            break
        ok, tb = u(evm, c, "totalBorrows()")
        if ok is True and word(tb, 0):
            bor.append(c)
    m["sub_with_borrow"] = len(bor)
    m["evidence"].append(ev("onchain_state", f"eth_call {comp} getAllMarkets / cToken の totalBorrows", {"markets": len(cts), "with_borrow": len(bor)}))
    if not cts:
        return
    cb = bor[0] if bor else cts[0]
    ok, r = u(evm, comp, "liquidateBorrowAllowed(address,address,address,address,uint256)", pad_addr(cb), pad_addr(cb), pad_addr(RANDOM),
              pad_addr(VICTIM), pad_int(1), frm=cb)
    if ok is True and word(r, 0) is not None:
        code = word(r, 0)
        m["permission"], m["sim"] = {0: ("open", "許可"), 3: ("open", "INSUFFICIENT_SHORTFALL（健全性の確認まで進んだ）"),
                                     1: ("denied", "UNAUTHORIZED")}.get(code, ("unclear", f"コード {code}"))
    else:
        m["permission"], m["sim"] = classify_sim(ok, r, "comp2")
        if m["permission"] == "unclear" and "repay" in str(m["sim"]).lower():     # 返済額の確認まで進んだ＝権限の確認は通った
            m["permission"], m["sim"] = "open", "返済額の確認で取り消し（権限ではない）：" + str(m["sim"])[:60]


def e_morpho(evm, m, ids, dl):
    addr = m["contract"]
    m["sub_total"] = len(ids)
    withb, params, read = 0, None, 0
    for mid in ids[:MAX_IDS]:
        if time.time() > dl:
            break
        ok, mkt = u(evm, addr, "market(bytes32)", mid[2:])
        if ok is not True or word(mkt, 5) is None:
            continue
        read += 1
        if word(mkt, 2):
            withb += 1
        if params is None and (word(mkt, 2) or read <= 3):
            ok, mp = u(evm, addr, "idToMarketParams(bytes32)", mid[2:])
            if ok is True and word(mp, 4) is not None and word(mp, 0):
                params = mp
    if not read:
        return
    m["family"] = "morpho_blue"
    m["sub_read"] = read
    m["sub_with_borrow"] = withb
    if read < len(ids):
        m["partial"] = f"市場 ID {len(ids)} 件のうち {read} 件だけ読んだ"
    m["evidence"].append(ev("onchain_state", f"eth_call {addr} market(id)（{read} 件）", {"ids": len(ids), "with_borrow": withb}))
    if params:
        data = sel("liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes)") + params[2:2 + 320] + \
            pad_addr(VICTIM) + pad_int(1) + pad_int(0) + pad_int(9 * 32) + pad_int(0)
        ok, r = try_call(evm, addr, data, frm=RANDOM)
        m["permission"], m["sim"] = classify_sim(ok, r, "morpho")


def e_comet(evm, m, dl):
    addr = m["contract"]
    ok, bt = u(evm, addr, "baseToken()")
    ok2, na = u(evm, addr, "numAssets()")
    if ok is not True or ok2 is not True or not word(bt, 0):
        return
    m["family"] = "compound_v3_comet"
    m["sub_total"] = 1
    ok, tb = u(evm, addr, "totalBorrow()")
    m["sub_with_borrow"] = 1 if ok is True and word(tb, 0) else 0
    m["evidence"].append(ev("onchain_state", f"eth_call {addr} baseToken/numAssets/totalBorrow", {"assets": word(na, 0)}))
    data = sel("absorb(address,address[])") + pad_addr(RANDOM) + pad_int(64) + pad_int(1) + pad_addr(VICTIM)
    ok, r = try_call(evm, addr, data, frm=RANDOM)
    m["permission"], m["sim"] = classify_sim(ok, r, "comet")


def e_euler(evm, m, dl):
    addr = m["contract"]
    ok, a = u(evm, addr, "asset()")
    ok2, d = u(evm, addr, "maxLiquidationDiscount()")
    ok3, tb = u(evm, addr, "totalBorrows()")
    if ok is not True or ok2 is not True or ok3 is not True or not word(a, 0) or word(d, 0) is None:
        return
    m["family"] = "euler_v2"
    m["sub_total"] = 1
    m["sub_with_borrow"] = 1 if word(tb, 0) else 0
    m["evidence"].append(ev("onchain_state", f"eth_call {addr} asset/maxLiquidationDiscount/totalBorrows"))
    ok, lt = u(evm, addr, "LTVList()")
    cols = arr_addrs(lt) if ok is True and word(lt, 1) is not None else []
    if not cols:
        if ok is True:
            m["no_collateral"] = True
        m["permission"], m["sim"] = "unclear", "担保の一覧（LTVList）が空か読めない"
        return
    ok, r = u(evm, addr, "checkLiquidation(address,address,address)", pad_addr(RANDOM), pad_addr(VICTIM), pad_addr(cols[0]))
    if ok is True:
        m["permission"], m["sim"] = "open", "checkLiquidation が関係ない清算者で返った"
    else:
        m["permission"], m["sim"] = classify_sim(ok, r, "euler")


def liq_enum(key, c, evm, logs, prev_markets, sec):
    dl = time.time() + sec
    roots, morpho_ids, skipped = {}, {}, {}
    conf = {}
    for lg in logs:
        t0, em, tp = lg["topics"][0], lg["address"].lower(), lg["topics"]
        if t0 == L_AAVE and len(tp) == 3:
            conf.setdefault(em, "0x" + tp[2][-40:])
        elif t0 == L_COMP:
            roots.setdefault(em, ("comp", "MarketListed"))
        elif t0 == L_MORPHO and len(tp) == 2:
            roots.setdefault(em, ("morpho", "CreateMarket"))
            morpho_ids.setdefault(em, []).append(tp[1])
        elif t0 == L_COMET and len(tp) == 3:
            roots.setdefault("0x" + tp[1][-40:], ("comet", "CometDeployed"))
        elif t0 == L_EULER and len(tp) == 2:
            roots.setdefault("0x" + tp[1][-40:], ("euler", "ProxyCreated"))
    for cf, atoken in conf.items():       # 設定係（configurator）→ aToken → プール
        ok, r = u(evm, atoken, "POOL()")
        if ok is True and word(r, 0):
            roots.setdefault(addr_word(r, 0).lower(), ("aave", "ReserveInitialized"))
        else:
            roots.setdefault(cf, ("unknown_aave_configurator", "ReserveInitialized"))
    for pm in prev_markets:                # 清算のイベントから前に見つけた契約も足す（見つけ方を足すだけ。判定はここでやり直す）
        fam = {"aave_v3": "aave", "aave_v2": "aave", "compound_v2": "comp", "morpho_blue": "morpho", "compound_v3_comet": "comet",
               "euler_v2": "euler"}.get(pm.get("family"), "unknown")
        roots.setdefault(pm["contract"].lower(), (fam, "清算のイベント"))
    order = {}
    for addr, (fam, src) in roots.items():
        if fam == "euler":
            order[addr] = len([1 for x in order.values() if x >= 0])
        else:
            order[addr] = -1

    def do_root(item):
        addr, (fam, src) = item
        m = mk(key, c, addr, "unknown", src)
        if time.time() > dl:
            m["reason"] = "時間切れで読んでいない"
            return finish(m)
        try:
            if fam == "aave":
                e_aave(evm, m, dl)
            elif fam == "comp":
                e_comp(evm, m, dl)
            elif fam == "morpho":
                ids = list(dict.fromkeys(morpho_ids.get(addr, [])))
                if ids:
                    e_morpho(evm, m, ids, dl)
                else:
                    m["reason"] = "Morpho 型だが、市場 ID の一覧（CreateMarket の記録）を読めていない"
            elif fam == "comet":
                e_comet(evm, m, dl)
            elif fam == "euler":
                if order[addr] >= MAX_VAULTS:
                    m["reason"] = "上限で読んでいない"
                else:
                    e_euler(evm, m, dl)
                    if m["family"] == "unknown" and src == "ProxyCreated":
                        return None   # ProxyCreated は貸付以外の工場も出す。金庫の関数に答えないものは市場ではない
            else:
                m["reason"] = "清算のイベントは出たが、系統を読む道具が無い" if fam == "unknown" else "設定係から先のプールを読めなかった"
        except Exception as e:  # noqa: BLE001
            m["reason"] = "読み取りの途中で失敗：" + str(e)[:100]
        return finish(m)

    with ThreadPoolExecutor(INNER) as ex:
        out = [m for m in ex.map(do_root, list(roots.items())) if m]
    for m in out:
        if m["reason"] in ("時間切れで読んでいない", "上限で読んでいない"):
            skipped[m["reason"]] = skipped.get(m["reason"], 0) + 1
    return out, skipped


# ---------- アビトラ ----------

def quote_v2(evm, pool, zero_out, amount_out, block):
    """v2 型の池の swap を試算する。受け取り先に置いたコードが、呼び戻し（uniswapV2Call など）の (sender, amount0) を返して取り消す。
    ＝ 池が実際にトークンを送り出し、呼び戻しまで進んだことを確かめる（手数料の確認の前まで）。"""
    data = sel("swap(uint256,uint256,address,bytes)") + pad_int(amount_out if zero_out else 0) + pad_int(0 if zero_out else amount_out) + \
        pad_addr(QUOTER) + pad_int(128) + pad_int(1) + "01".ljust(64, "0")
    try:
        evm.call("eth_call", [{"from": QUOTER, "to": pool, "data": data}, block, {QUOTER: {"code": QUOTER_CODE}}])
        return False, "取り消されなかった"
    except RpcError as e:
        s = str(e)
        hx = re.search(r"0x([0-9a-fA-F]{128})(?![0-9a-fA-F])", s)
        if not hx:
            if "argument" in s or "param" in s:
                return None, "接続先が eth_call の上書き（state override）に対応していない"
            return False, s[:100]
        h = hx.group(1)
        if int(h[:64], 16) == int(QUOTER, 16) and int(h[64:], 16) == (amount_out if zero_out else 0):
            return True, None
        return False, "呼び戻しの中身が合わない"


def pool_check(evm, p, block):
    """残高を読み、両方向の swap を試算する。p に ok / error を書く。"""
    a = p["pool"]
    if p["kind"] in ("v3", "algebra"):
        ok, s = try_call(evm, a, sel("slot0()" if p["kind"] == "v3" else "globalState()"), block)
        ok2, l = try_call(evm, a, sel("liquidity()"), block)
        if ok is not True or ok2 is not True or not word(s, 0):
            p["ok"], p["error"] = False, "価格を読めない"
            return
        L, sp = word(l, 0) or 0, word(s, 0) / 2 ** 96
        if not L:
            p["ok"], p["error"] = False, "今の価格帯に流動性が無い"
            return
        errs = []
        for z, r in ((True, L / sp), (False, L * sp)):
            o, err = quote_v3(evm, a, z, max(1000, int(r * 1e-4)), block)
            if o is None:
                errs.append(err)
        p["ok"], p["error"] = (not errs), (errs[0] if errs else None)
    else:
        ok, r = try_call(evm, a, sel("getReserves()"), block)
        if ok is not True or word(r, 1) is None:
            p["ok"], p["error"] = False, "残高を読めない"
            return
        r0, r1 = word(r, 0), word(r, 1)
        if r0 < 10000 or r1 < 10000:
            p["ok"], p["error"] = False, "残高が無い"
            return
        errs, unsup = [], False
        for z, rr in ((True, r0), (False, r1)):
            o, err = quote_v2(evm, a, z, rr // 10000, block)
            if o is None:
                unsup = True
            if o is not True:
                errs.append(err)
        p["ok"], p["error"] = (None if unsup else not errs), (errs[0] if errs else None)


def arb_enum(key, c, evm, logs, prev_pairs, sec):
    dl = time.time() + sec
    pools = {}
    for lg in logs:
        t0, tp, d = lg["topics"][0], lg["topics"], lg["data"]
        if len(tp) < 3:
            continue
        ta, tb = "0x" + tp[1][-40:], "0x" + tp[2][-40:]
        kind, pool = {P_V2: ("v2", addr_word(d, 0)), P_V3: ("v3", addr_word(d, 1)), P_SOLID: ("solidly", addr_word(d, 1)),
                      P_ALG: ("algebra", addr_word(d, 0))}.get(t0, (None, None))
        if not pool or int(pool, 16) == 0:
            continue
        pools[pool.lower()] = {"pool": pool.lower(), "kind": kind, "factory": lg["address"].lower(), "t0": ta.lower(), "t1": tb.lower()}
    for pr in prev_pairs:                  # スワップのイベントから前に見つけた池も足す
        for q in pr.get("pools", []):
            k = {"v3": "v3", "v2": "v2", "solidly": "solidly"}.get(q.get("kind"))
            if k == "v3" and q.get("dex_type") == "algebra":
                k = "algebra"
            if k and q.get("pool"):
                pools.setdefault(q["pool"].lower(), {"pool": q["pool"].lower(), "kind": k, "factory": q.get("factory"),
                                                     "t0": pr["tokens"][0], "t1": pr["tokens"][1]})
    groups, freq = {}, {}
    for p in pools.values():
        groups.setdefault(tuple(sorted((p["t0"], p["t1"]))), []).append(p)
        for t in (p["t0"], p["t1"]):
            freq[t] = freq.get(t, 0) + 1
    cands = [(k, g) for k, g in groups.items() if len(g) >= 2]
    cands.sort(key=lambda kg: -(freq[kg[0][0]] + freq[kg[0][1]]))     # 多くの池に出てくるトークンの組から（WETH・USDC など）
    pre = None
    if len(cands) > MAX_PAIRS // 2:       # 候補が多いチェーンは、Multicall3 で残高をまとめ読みし、残高の無い池を先に落とす
        try:
            has_mc = len(evm.call("eth_getCode", [MC3, "latest"]) or "") > 10
        except Exception:  # noqa: BLE001
            has_mc = False
        if has_mc:
            plist = [p for _, g in cands for p in g]
            rr = mc(evm, [(p["pool"], sel("liquidity()") if p["kind"] in ("v3", "algebra") else sel("getReserves()")) for p in plist])
            for p, x in zip(plist, rr):
                if x is None:
                    p["live"] = None
                elif p["kind"] in ("v3", "algebra"):
                    p["live"] = bool(word(x, 0))
                else:
                    p["live"] = bool(len(x) >= 130 and (word(x, 0) or 0) >= 10000 and (word(x, 1) or 0) >= 10000)
            before = len(cands)
            cands = [(k, [p for p in g if p.get("live") is not False]) for k, g in cands]
            cands = [(k, g) for k, g in cands if len(g) >= 2]
            pre = {"candidates_before": before, "dropped_no_liquidity": before - len(cands), "pools_read": len(plist)}
    res = {"pools_total": len(pools), "factories": len({p["factory"] for p in pools.values()}), "prefilter": pre,
           "by_kind": {k: sum(1 for p in pools.values() if p["kind"] == k) for k in ("v2", "v3", "solidly", "algebra")},
           "pairs_total": len(groups), "candidates": len(cands), "examined": 0, "can": 0, "cannot": 0, "sim_unsupported": 0, "pairs": []}
    block = "latest"

    def do_pair(item):
        (ta, tb), g = item
        if time.time() > dl:
            return None
        okp, unsup = [], 0
        for p in g[:MAX_POOLS_PER_PAIR * 2]:
            if len(okp) >= 2 or time.time() > dl:
                break
            try:
                pool_check(evm, p, block)
            except Exception as e:  # noqa: BLE001
                p["ok"], p["error"] = False, str(e)[:80]
            if p["ok"] is True:
                okp.append(p)
            elif p["ok"] is None:
                unsup += 1
        return ta, tb, okp, unsup

    with ThreadPoolExecutor(INNER) as ex:
        results = [r for r in ex.map(do_pair, cands[:MAX_PAIRS]) if r]
    for ta, tb, okp, unsup in results:
        res["examined"] += 1
        if len(okp) >= 2:
            res["can"] += 1
            res["pairs"].append({"id": f"{key}:{ta}-{tb}", "tokens": [ta, tb], "status": "can",
                                 "pools": [{k: p.get(k) for k in ("pool", "kind", "factory")} for p in okp],
                                 "evidence": [ev("onchain_state", "池を作った記録と残高の読み取り"),
                                              ev("simulation", "池の swap を eth_call で両方向に試算（受け取り先のコードを上書き）")]})
        elif unsup:
            res["sim_unsupported"] += 1
        else:
            res["cannot"] += 1
    res["unexamined"] = len(cands) - res["examined"]
    if pre:                               # 残高が無くて落とした組は「調べた・できない」に数える
        res["candidates"] += pre["dropped_no_liquidity"]
        res["examined"] += pre["dropped_no_liquidity"]
        res["cannot"] += pre["dropped_no_liquidity"]
    return res


def scan_chain(c, conn, prev_liq, prev_arb, sec):
    key = c["key"]
    res = {"key": key, "name": c["name"], "checked_at": now()}
    urls = [h["url"] for h in conn.get("http_ok", [])]
    ranked = rank_urls_for_logs(urls, LIQ_T + POOL_T)
    if not ranked:
        res["state"], res["reason"] = "cannot_scan", "アドレスなしの eth_getLogs が通る公開の接続先が無い"
        return res
    lu = [x[0] for x in ranked]
    evm = Evm(lu + [x for x in urls if x not in lu])
    try:
        latest = Evm(lu).block_number()
    except Exception as e:  # noqa: BLE001
        res["state"], res["reason"] = "scan_error", str(e)[:160]
        return res
    res["state"] = "scanned"
    logs, res["liq_hist"] = scan_hist(lu, LIQ_T, latest, sec)
    res["liq_markets"], res["liq_skipped"] = liq_enum(key, c, evm, logs, (prev_liq or {}).get("markets", []), sec)
    logs, res["pool_hist"] = scan_hist(lu, POOL_T, latest, sec * 1.5)
    res["arb"] = arb_enum(key, c, evm, logs, (prev_arb or {}).get("pairs", []), sec * 1.5)
    res["rpc_calls"] = evm.calls
    return res


def extra_chain(c, conn, r, roots, sec):
    """エクスプローラーで見つけた契約（検証済みの名前から）を、同じ読み取りと試算で判定して足す。"""
    key, dl = c["key"], time.time() + sec
    evm = Evm([h["url"] for h in conn.get("http_ok", [])])
    have = {m["contract"] for m in r.get("liq_markets", [])}
    todo = [x for x in roots if x["query"] in ("Comptroller", "Unitroller", "LendingPool", "PoolAddressesProvider", "Comet", "EVault", "Morpho",
                                               "Liquidat", "GitHub")]

    def do(x):
        addr = x["address"]
        if x["query"] in ("PoolAddressesProvider", "GitHub"):
            ok, pr = u(evm, addr, "getPool()")
            if ok is not True or not word(pr, 0):
                ok, pr = u(evm, addr, "getLendingPool()")
            if ok is True and word(pr, 0) and len(pr) == 66:
                addr = addr_word(pr, 0).lower()
            elif x["query"] != "GitHub":
                return None
        src = "GitHub（DefiLlama-Adapters の番地）" if x["query"] == "GitHub" else "エクスプローラーの検証済み契約"
        if addr in have or time.time() > dl:
            return None
        m = mk(key, c, addr, "unknown", f"{src}（{x.get('name')}）")
        try:
            for fn in (e_aave, e_comp, e_comet, e_euler):
                fn(evm, m, dl)
                if m["family"] != "unknown":
                    break
        except Exception as e:  # noqa: BLE001
            m["reason"] = "読み取りの途中で失敗：" + str(e)[:100]
        if m["family"] == "unknown":
            return None       # 名前が似ているだけの契約（実装・ライブラリ・清算の bot など）は市場ではない
        return finish(m)

    with ThreadPoolExecutor(INNER) as ex:
        new = [m for m in ex.map(do, todo) if m]
    seen = set(have)
    for m in new:
        if m["contract"] not in seen:
            seen.add(m["contract"])
            r.setdefault("liq_markets", []).append(m)
    r["explorer_roots"] = len(roots)
    return r


RANK = {"can": 3, "no_borrow": 3, "paused": 3, "infeasible": 3, "unexplored": 1}


def merge_chain(old, new):
    """同じチェーンの前の結果と今の結果を合わせる。接続の失敗で読めなかった回が、前に読めた結果を消さないようにする。
    契約ごと：判定がついた方を残す（両方ついていれば新しい方）。組ごと：試算が通った組の和。どの結果も時刻は evidence に残る。"""
    if not old or old.get("state") not in ("scanned", "roots_only"):
        return new
    if new.get("state") != "scanned":
        return {**old, "last_failed": {"at": now(), "state": new.get("state"), "reason": new.get("reason")}}
    r = dict(new)
    by = {m["contract"].lower(): m for m in old.get("liq_markets", [])}
    for m in new.get("liq_markets", []):
        k, o = m["contract"].lower(), by.get(m["contract"].lower())
        if o is None or RANK.get(m["status"], 0) >= RANK.get(o["status"], 0):
            by[k] = m
    r["liq_markets"] = list(by.values())
    if not old.get("arb"):
        return r
    a, b = old["arb"], new["arb"]
    big = dict(b if b["examined"] >= a["examined"] else a)       # 数は多く調べた回のもの
    pairs = {p["id"]: p for p in a["pairs"]}
    pairs.update({p["id"]: p for p in b["pairs"]})
    extra = len(pairs) - big["can"]
    big.update(pairs=list(pairs.values()), can=len(pairs), can_from_other_run=extra)
    r["arb"] = big
    for h in ("liq_hist", "pool_hist"):
        if ((old.get(h) or {}).get("covered_frac") or 0) > ((new.get(h) or {}).get("covered_frac") or 0):
            r[h] = old[h]
    return r


def retry_chain(c, conn, r, sec):
    """判定がついていない契約だけを、同じ読み取りと試算でもう一度判定する。判定がつかなければ前の記録を残す。"""
    key, dl = c["key"], time.time() + sec
    evm = Evm([h["url"] for h in conn.get("http_ok", [])])

    def do(m):
        if m["status"] != "unexplored" or m["family"] == "morpho_blue" or time.time() > dl:
            return m
        n = mk(key, c, m["contract"], "unknown", m["found_by"])
        try:
            for fn in (e_aave, e_comp, e_comet, e_euler):
                fn(evm, n, dl)
                if n["family"] != "unknown":
                    break
        except Exception:  # noqa: BLE001
            return m
        if n["family"] == "unknown":
            return {**m, "reason": "系統を読めなかった"} if (m.get("reason") or "").startswith("上限") else m
        finish(n)
        return n if n["status"] != "unexplored" or m["family"] == "unknown" else m
    with ThreadPoolExecutor(INNER) as ex:
        r["liq_markets"] = list(ex.map(do, r.get("liq_markets", [])))
    return r


def morpho_ids():
    """Morpho の公式 API（blue-api.morpho.org。2027-01-31 に終了予定と応答に出る）から、全市場の ID をチェーンと契約ごとに集める。"""
    import requests
    by, skip, total = {}, 0, None
    while total is None or skip < total:
        q = "{ markets(first: 1000, skip: %d) { pageInfo { countTotal } items { marketId morphoBlue { address chain { id } } } } }" % skip
        j = requests.post("https://blue-api.morpho.org/graphql", json={"query": q}, timeout=60).json()["data"]["markets"]
        total = j["pageInfo"]["countTotal"]
        for it in j["items"]:
            mb = it.get("morphoBlue") or {}
            if mb.get("address") and (mb.get("chain") or {}).get("id"):
                by.setdefault((f"eip155:{mb['chain']['id']}", mb["address"].lower()), []).append(it["marketId"])
        skip += 1000
    return by, total


def morpho_chain(c, conn, r, addr, ids, sec):
    key, dl = c["key"], time.time() + sec
    evm = Evm([h["url"] for h in conn.get("http_ok", [])])
    old = next((m for m in r.get("liq_markets", []) if m["contract"] == addr), None)
    ids = list(dict.fromkeys(ids + ([] if not old else [])))
    m = mk(key, c, addr, "unknown", "Morpho の公式 API（市場 ID の一覧）")
    # 市場 ID ごとの借入を同時に読む（e_morpho は順に読むので、ここでは ID を分けて並べる）
    chunks = [ids[i::INNER] for i in range(INNER)]
    parts = []

    def part(ch):
        mm = mk(key, c, addr, "unknown", "")
        if ch:
            e_morpho(evm, mm, ch, dl)
        return mm
    with ThreadPoolExecutor(INNER) as ex:
        parts = list(ex.map(part, chunks))
    good = [x for x in parts if x["family"] == "morpho_blue"]
    if not good:
        return r
    m["family"], m["sub_total"] = "morpho_blue", len(ids)
    m["sub_read"] = sum(x.get("sub_read", 0) for x in good)
    m["sub_with_borrow"] = sum(x["sub_with_borrow"] or 0 for x in good)
    best = next((x for x in good if x["permission"] == "open"), good[0])
    m["permission"], m["sim"] = best["permission"], best["sim"]
    if m["sub_read"] < len(ids):
        m["partial"] = f"市場 ID {len(ids)} 件のうち {m['sub_read']} 件だけ読んだ"
    m["evidence"] = [ev("official_spec", "https://blue-api.morpho.org/graphql markets（ID の一覧）"),
                     ev("onchain_state", f"eth_call {addr} market(id)（{m['sub_read']} 件）", {"ids": len(ids), "with_borrow": m["sub_with_borrow"]})]
    finish(m)
    if old is None or (m["sub_with_borrow"] or 0) >= (old.get("sub_with_borrow") or 0):
        r["liq_markets"] = [x for x in r.get("liq_markets", []) if x["contract"] != addr] + [m]
    return r


def summary(out):
    sc = [r for r in out.values() if r.get("state") == "scanned"]
    ms = [m for r in out.values() for m in r.get("liq_markets", [])]     # ログを読めないチェーンでも、GitHub・エクスプローラーの番地から読めた市場は数える
    st = lambda s: [m for m in ms if m["status"] == s]   # noqa: E731
    s = {"at": now(), "chains_scanned": len(sc), "chains_cannot_scan": sum(1 for r in out.values() if r.get("state") != "scanned"),
         "liq_hist_complete": sum(1 for r in sc if r["liq_hist"].get("complete")),
         "pool_hist_complete": sum(1 for r in sc if r["pool_hist"].get("complete")),
         "liq": {"chains_can": len({m["chain"] for m in st("can")}), "markets_can": len(st("can")),
                 "sub_markets_can": sum(m["sub_with_borrow"] or 0 for m in st("can")),
                 "markets_no_borrow": len(st("no_borrow")), "markets_paused": len(st("paused")), "markets_infeasible": len(st("infeasible")), "markets_unexplored": len(st("unexplored")),
                 "by_family": {f: sum(1 for m in st("can") if m["family"] == f) for f in sorted({m["family"] for m in st("can")})}},
         "arb": {"chains_can": sum(1 for r in sc if r["arb"]["can"]), "pairs_can": sum(r["arb"]["can"] for r in sc),
                 "pools_total": sum(r["arb"]["pools_total"] for r in sc), "candidates": sum(r["arb"]["candidates"] for r in sc),
                 "examined": sum(r["arb"]["examined"] for r in sc), "cannot": sum(r["arb"]["cannot"] for r in sc),
                 "sim_unsupported": sum(r["arb"]["sim_unsupported"] for r in sc), "unexamined": sum(r["arb"]["unexamined"] for r in sc)},
         "both_chains": sum(1 for r in sc if r["arb"]["can"] and any(m["status"] == "can" for m in r["liq_markets"])),
         "liq_found_by": {}}
    for m in st("can"):
        k = m["found_by"].split("（")[0]
        s["liq_found_by"][k] = s["liq_found_by"].get(k, 0) + 1
    return s


def main():
    chains, conn = load("chains.json", {}), load("conn.json", {})
    pl, pa = load("liq_scan.json", {}), load("arb_scan.json", {})
    out = load("enum_scan.json", {})
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    budget = int(sys.argv[2]) if len(sys.argv) > 2 else 14400
    sec = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    if len(sys.argv) > 4:
        global MAX_PAIRS
        MAX_PAIRS = int(sys.argv[4])
    if only == "merge":            # 控えのファイルと合わせる：enum_scan.py merge <控えの名前>
        for k, o in load(sys.argv[5] if len(sys.argv) > 5 else "enum_scan.round3.json", {}).items():
            out[k] = merge_chain(o, out[k]) if k in out else o
        save("enum_scan.json", out)
        s = summary(out)
        save("enum_summary.json", s)
        print(s)
        return
    if only == "morpho":
        global MAX_IDS
        MAX_IDS = 100000
        by, total = morpho_ids()
        jobs = [(chains[k], conn[k], out.setdefault(k, {"key": k, "name": chains[k]["name"], "state": "roots_only", "liq_markets": []}), a, ids)
                for (k, a), ids in by.items() if k in chains and k in conn and conn[k].get("state") == "rpc_ok"]
        print("morpho api markets", total, "chains x contracts", len(by), "reachable", len(jobs), flush=True)
        for j in jobs:                 # 同じチェーンに契約が 2 つあることがあるので順に
            r = morpho_chain(*j, sec)
            out[r["key"]] = r
            mm = next((m for m in r["liq_markets"] if m["contract"] == j[3]), None)
            print(f"  {r['key']} {r.get('name')}: ID {len(j[4])} → {mm and (mm['status'], mm.get('sub_with_borrow'), mm.get('sub_read'))}", flush=True)
        save("enum_scan.json", out)
        s = summary(out)
        save("enum_summary.json", s)
        print(s)
        return
    if only == "retry":
        jobs = [(chains[k], conn[k], r, sec) for k, r in out.items() if k in chains and k in conn
                and any(m["status"] == "unexplored" for m in r.get("liq_markets", []))]
        with ThreadPoolExecutor(24) as ex:
            for r in ex.map(lambda j: retry_chain(*j), jobs):
                out[r["key"]] = r
        save("enum_scan.json", out)
        s = summary(out)
        save("enum_summary.json", s)
        print(s)
        return
    if only == "extra":
        er = {}
        for name in ("explorer_roots.json", "github_roots.json"):
            for k, v in load(name, {}).items():
                er.setdefault(k, {"roots": []})["roots"] += v.get("roots", [])
        jobs = [(chains[k], conn[k], out[k], v["roots"]) for k, v in er.items() if v.get("roots") and k in out and k in conn]
        with ThreadPoolExecutor(32) as ex:
            for r in ex.map(lambda j: extra_chain(*j, sec), jobs):
                out[r["key"]] = r
        save("enum_scan.json", out)
        s = summary(out)
        save("enum_summary.json", s)
        print(s)
        return
    todo = [chains[k] for k, v in conn.items() if v.get("kind") == "evm" and v.get("state") == "rpc_ok" and k in chains]
    if only == "rest":
        todo = [c for c in todo if c["key"] not in out]
    elif only == "slow":       # 時間切れで読み残した契約があるチェーンだけ、時間と上限を増やしてやり直す
        global MAX_VAULTS
        MAX_VAULTS, MAX_PAIRS = 3000, max(MAX_PAIRS, 2500)
        todo = [c for c in todo if any((m.get("reason") or "").startswith(("時間切れ", "上限")) for m in out.get(c["key"], {}).get("liq_markets", []))
                or out.get(c["key"], {}).get("arb", {}).get("unexamined")]
    elif only != "all":
        todo = [c for c in todo if c["key"] == only or only in c["aliases"]]
    todo.sort(key=lambda c: -(c.get("tvl_usd") or 0))
    t0, n = time.time(), 0
    with ThreadPoolExecutor(48) as ex:
        futs = {ex.submit(scan_chain, c, conn[c["key"]], pl.get(c["key"]), pa.get(c["key"]), sec): c for c in todo}
        for f in as_completed(futs):
            c = futs[f]
            try:
                r = f.result()
            except Exception as e:  # noqa: BLE001
                r = {"key": c["key"], "name": c["name"], "state": "scan_error", "reason": str(e)[:160], "checked_at": now()}
            out[r["key"]] = merge_chain(out.get(r["key"]), r)
            n += 1
            if r.get("state") == "scanned":
                lm = r["liq_markets"]
                print(f"  {r['key']} {r['name']}: 清算 can {sum(1 for m in lm if m['status'] == 'can')}/{len(lm)}"
                      f"（さかのぼり {r['liq_hist'].get('covered_frac')}） アビトラ can {r['arb']['can']}/{r['arb']['candidates']}"
                      f"（池 {r['arb']['pools_total']}、さかのぼり {r['pool_hist'].get('covered_frac')}）", flush=True)
            if n % 20 == 0:
                save("enum_scan.json", out)
                print(f"  .. {n}/{len(todo)} {round(time.time() - t0)}s", flush=True)
            if time.time() - t0 > budget:
                print("budget reached; 残りは rest で", flush=True)
                break
    save("enum_scan.json", out)
    s = summary(out)
    save("enum_summary.json", s)
    print(s)


if __name__ == "__main__":
    main()
