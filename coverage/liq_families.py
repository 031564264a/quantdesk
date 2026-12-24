"""清算の読み口を足す段：列挙（enum_scan）が「未調査」に残した EVM の清算市場を調べ直し、まだ読めない系統の読み口を足す。

第 1 部：enum_scan.json の unexplored を（系統・試算の結果）で組に分け、公式のソースで意味が確かめられる取り消しだけを読み替える。
        読み替えの根拠は OFFICIAL に URL 付きで置く。意味が公式で確かめられないもの（フォーク独自の番号など）は未調査のまま残す。
        よりよい試算（別の資産の組・cToken の liquidateBorrow・実際の借り手・市場 ID の読み直し）があるものは試算をやり直す。
第 2 部：清算の入口が違う系統（Liquity v1/v2・Maker の Dog・Fraxlend・Silo v2・Venus・Gearbox・Curve・GMX・Dolomite など）を、
        公式の登録簿（工場・レジストリ）から最近の動きに頼らずに列挙し、借入の残高を読み、関係ない送り主からの eth_call で権限を確かめる。

読むだけ（eth_call・eth_getLogs・eth_getStorageAt と公開の HTTP）。署名・送信はしない。既存のファイルは書き換えない。
線は置かない（借入が 0 でなければ「借入がある」）。時間と回数の上限で読めなかった分は数として残す。
出力：data/coverage/liq_families.json

使い方：python coverage/liq_families.py [all|part1|part2] [第 1 部の秒] [第 2 部の秒]
"""
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from common import Evm, RpcError, UA, addr_word, ev, load, now, pad_addr, pad_int, save, sel, topic, try_call, word
from liq_scan import classify_sim, revert_reason, HEALTHY, AAVE_PAST_AUTH, arr_addrs, RANDOM
from liq_scan import u as _u
from enum_scan import e_aave, e_comp, e_comet, e_euler, finish, mk, mc, VICTIM, L_MORPHO

ZERO = "0x" + "0" * 40
T_BORROW = topic("Borrow(address,uint256,uint256,uint256)")
IMPL_SLOT = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"

# ---------- 公式のソースで確かめた意味（読み替えの根拠。ここに無いものは読み替えない） ----------
GH = "https://github.com/"
OFFICIAL = {
    "aave_v2:64": ("paused", "LP_IS_PAUSED（プール全体が止められている）", GH + "aave/protocol-v2/blob/master/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v2:2": ("reserve_state", "VL_NO_ACTIVE_RESERVE（その資産が無効。別の資産の組で試す）", GH + "aave/protocol-v2/blob/master/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v2:23": ("unclear", "LP_LIQUIDATION_CALL_FAILED（清算の係への delegatecall そのものが失敗。権限か状態かはこの番号では決まらない）",
                   GH + "aave/protocol-v2/blob/master/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v2:83": ("unclear", "公式の v2 の Errors.sol に 83 は無い（フォーク独自の番号）", GH + "aave/protocol-v2/blob/master/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v3:29": ("reserve_state", "RESERVE_PAUSED（その資産が止められている。別の資産の組で試す）", GH + "aave/aave-v3-core/blob/master/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v3:27": ("reserve_state", "RESERVE_INACTIVE（その資産が無効。別の資産の組で試す）", GH + "aave/aave-v3-core/blob/master/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v3:59": ("sentinel", "PRICE_ORACLE_SENTINEL_CHECK_FAILED（見張り役が今は清算を許していない。送り主の確認ではない）",
                   GH + "aave/aave-v3-core/blob/master/contracts/protocol/libraries/logic/ValidationLogic.sol"),
    "aave_v3:97": ("reserve_state", "LIQUIDATION_GRACE_SENTINEL_CHECK_FAILED（その資産は清算の猶予期間の中。v3.1 以降）",
                   GH + "aave-dao/aave-v3-origin/blob/v3.3.0/src/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v3:96": ("unclear", "v3.1 以降の公式では CALLER_NOT_RISK_OR_POOL_OR_EMERGENCY_ADMIN だが、公式の liquidationCall はこれを出さない＝フォーク。"
                              "フォークのソースが検証されていないので権限とは決めない", GH + "aave-dao/aave-v3-origin/blob/v3.3.0/src/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v3:128": ("unclear", "公式の Errors.sol に 128 は無い（フォーク独自の番号）", GH + "aave-dao/aave-v3-origin/blob/v3.3.0/src/contracts/protocol/libraries/helpers/Errors.sol"),
    "aave_v3:ParaProxy": ("other_entry", "ParaSpace 型：清算は PoolCore の liquidateERC20(address,address,address,uint256,bool)（liquidationCall は無い）",
                          GH + "para-space/paraspace-core/blob/main/contracts/protocol/pool/PoolCore.sol"),
    "compound_v2:code": ("codes", "ComptrollerErrorReporter.Error：0 NO_ERROR・1 UNAUTHORIZED・2 COMPTROLLER_MISMATCH・3 INSUFFICIENT_SHORTFALL・8 MARKET_NOT_ENTERED・"
                                  "9 MARKET_NOT_LISTED・13 PRICE_ERROR・17 TOO_MUCH_REPAY。公式の liquidateBorrowAllowed に送り主の確認は無い。"
                                  "0 と 3 だけを「だれでも呼べる」、1 を「権限」と読む。2・8・17・18 はフォークの分岐なので、実際の借り手での試算が 0/3 を返したときだけ読み替える",
                         GH + "compound-finance/compound-protocol/blob/master/contracts/ErrorReporter.sol"),
    "compound_v2:ctoken": ("entry", "CToken.liquidateBorrow → LiquidateComptrollerRejection(uint256)＝comptroller が返した番号", GH + "compound-finance/compound-protocol/blob/master/contracts/CToken.sol"),
    "venus_il": ("entry", "Venus の isolated pools：preLiquidateHook は ActionPaused → MarketNotListed → MinimalCollateralViolated → InsufficientShortfall の順。送り主の確認は無い",
                 GH + "VenusProtocol/isolated-pools/blob/main/contracts/Comptroller.sol"),
    "morpho_blue": ("entry", "Morpho.liquidate に送り主の確認は無い（MARKET_NOT_CREATED → 入力 → 利息 → オラクル → HEALTHY_POSITION）。オラクルの取り消しは権限ではないが、健全性の確認まで進んでいないので未調査のまま",
                    GH + "morpho-org/morpho-blue/blob/main/src/Morpho.sol"),
    "euler_v2": ("entry", "EVK：LTVList が空の金庫は担保が 1 つも設定されていない（借りられない）", GH + "euler-xyz/euler-vault-kit/blob/master/src/EVault/modules/Liquidation.sol"),
}
# 独自エラー（4 バイト）→（判定, 名前, 出典）。名前は公式のソースにあるものだけ
CUSTOM = {}
for _sig, _p, _src in (
    ("LiquidateComptrollerRejection(uint256)", "code", GH + "compound-finance/compound-protocol/blob/master/contracts/CToken.sol"),
    ("InsufficientShortfall()", "open", GH + "VenusProtocol/isolated-pools/blob/main/contracts/Comptroller.sol"),
    ("MinimalCollateralViolated(uint256,uint256)", "open", GH + "VenusProtocol/isolated-pools/blob/main/contracts/Comptroller.sol"),
    ("ActionPaused(address,uint8)", "paused", GH + "VenusProtocol/isolated-pools/blob/main/contracts/Comptroller.sol"),
    ("PriceOracleSentinelCheckFailed()", "sentinel", GH + "aave-dao/aave-v3-origin/blob/main/src/contracts/protocol/libraries/helpers/Errors.sol"),
    ("LiquidationGraceSentinelCheckFailed()", "reserve_state", GH + "aave-dao/aave-v3-origin/blob/main/src/contracts/protocol/libraries/helpers/Errors.sol"),
    ("ReservePaused()", "reserve_state", GH + "aave-dao/aave-v3-origin/blob/main/src/contracts/protocol/libraries/helpers/Errors.sol"),
    ("ReserveInactive()", "reserve_state", GH + "aave-dao/aave-v3-origin/blob/main/src/contracts/protocol/libraries/helpers/Errors.sol"),
    ("CallerNotPoolAdmin()", "denied", GH + "aave-dao/aave-v3-origin/blob/main/src/contracts/protocol/libraries/helpers/Errors.sol"),
    ("BorrowerSolvent()", "open", GH + "FraxFinance/fraxlend/blob/main/src/contracts/FraxlendPairCore.sol"),
    ("LiquidatePaused()", "paused", GH + "FraxFinance/fraxlend/blob/main/src/contracts/FraxlendPairCore.sol"),
    ("UserIsSolvent()", "open", GH + "silo-finance/silo-contracts-v2/blob/master/silo-core/contracts/hooks/liquidation/PartialLiquidation.sol"),
    ("NothingToLiquidate()", "open", GH + "liquity/bold/blob/main/contracts/src/TroveManager.sol"),
    ("CreditAccountNotLiquidatableException()", "open", GH + "Gearbox-protocol/core-v3/blob/main/contracts/credit/CreditFacadeV3.sol"),
    ("CreditAccountDoesNotExistException()", "open", GH + "Gearbox-protocol/core-v3/blob/main/contracts/credit/CreditManagerV3.sol"),
    ("Unauthorized(address,string)", "denied", GH + "gmx-io/gmx-synthetics/blob/main/contracts/role/RoleModule.sol"),
):
    CUSTOM[sel(_sig)] = (_p, _sig, _src)

P1_SEC = 1500
P2_SEC = 900
MAX_SUB = 80
MAX_PAIRS = 24        # Aave：別の資産の組を試す数
MAX_LOG_CALLS = 60    # Morpho：1 契約の CreateMarket を読み直す回数
MAX_IDS = 400
INNER = 6


# ---------- 小さな道具 ----------

def raw_data(r):
    """取り消しの文から戻りデータ（0x…）を取り出す。無ければ None。"""
    best = None
    for h in re.findall(r"0x[0-9a-fA-F]{8,}", str(r)):
        if best is None or len(h) > len(best):
            best = h
    return best


def norm_reason(r):
    """revert_reason が読めない形（"Reverted 45" など）を足して読む。"""
    s = str(r)
    x = revert_reason(s)
    if x.startswith("custom:0x08c379a0"):          # Error(string) だが、データが途中で切れている。文の中の理由を読む
        m = re.search(r'execution reverted: ([^"]+)"', s)
        if m:
            return m.group(1).replace("\\'", "'").strip()
    if x == s[:160]:
        m = re.search(r'Reverted ([^"\\]+)"', s)
        if m and not m.group(1).startswith("0x"):
            return m.group(1).strip()
        if bare(s):
            return "理由なしの取り消し（データが空）"
    return x


def custom_of(r):
    d = raw_data(r)
    if d and d[:10].lower() in CUSTOM:
        return CUSTOM[d[:10].lower()], d
    return None, d


_URLS = {}


def evm_of(conn, key):
    """そのチェーンの接続先の束。今つながるものだけを残す（つながらない接続先が混ざると、取り消しと接続の失敗の区別がぶれる）。"""
    if key not in _URLS:
        good = []
        for h in (conn.get(key) or {}).get("http_ok", []):
            try:
                j = requests.post(h["url"], json={"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}, timeout=6, headers=UA).json()
                if int(j["result"], 16) > 0:
                    good.append(h["url"])
            except Exception:  # noqa: BLE001
                continue
        _URLS[key] = good
    return Evm(_URLS[key], timeout=15) if _URLS[key] else None


def bare(r):
    return bool(re.search(r'"data": "0x"', str(r))) or bool(re.fullmatch(r'\{"code": -?\d+, "message": "(evm: )?execution reverted"\}', str(r).strip()))


def u(evm, to, sig, *args, block="latest", frm=None):
    """liq_scan.u と同じ。接続の失敗はやり直し、理由なしの取り消しは別の接続先でもう 1 回だけ確かめる（理由を落とす接続先がある）。"""
    ok, r = None, None
    for i in range(4):
        ok, r = _u(evm, to, sig, *args, block=block, frm=frm)
        if ok is not None:
            break
        time.sleep(0.8 * (i + 1))
    if ok is False and bare(r) and len(evm.urls) > 1:
        with evm.lock:
            evm.urls.append(evm.urls.pop(0))
        ok2, r2 = _u(evm, to, sig, *args, block=block, frm=frm)
        if ok2 is False and not bare(r2):
            return ok2, r2
    return ok, r


def many(evm, calls):
    """まとめ読み。Multicall3 が無いチェーンは 1 件ずつ。"""
    if not calls:
        return []
    out = mc(evm, calls)
    if all(x is None for x in out):
        out = []
        for to, data in calls:
            ok, r = try_call(evm, to, data)
            out.append(r if ok is True and len(r) > 2 else None)
    return out


def load_enum():
    """enum_scan.json は別の作業が書き換え中。1 回だけ読む（壊れて読めたら 1 分待ってやり直す）。書かない。"""
    for _ in range(4):
        d = load("enum_scan.json", None)
        if isinstance(d, dict) and d:
            return d
        time.sleep(60)
    return {}


def group_of(m):
    s = str(m.get("sim"))
    fam = m["family"]
    if fam == "unknown":
        return "unknown:" + (m.get("found_by") or "").split("（")[0]
    if s == "None":
        return fam + ":試算なし"
    if s.startswith("接続の失敗"):
        return fam + ":接続の失敗"
    if s.startswith("{"):
        return fam + (":VM execution error" if "VM execution" in s else ":理由なしの取り消し")
    if "ParaProxy" in s:
        return fam + ":ParaProxy"
    if "LTVList" in s:
        return fam + ":LTVList が空"
    return fam + ":" + s[:40]


# ---------- 第 1 部：系統ごとの調べ直し ----------

def aave_step(ok, r, v3):
    """1 回の試算 →（判定, 文, 種類）。種類：open / denied / reserve_state / sentinel / pool_paused / unclear。"""
    if ok is None:
        return "unclear", "接続の失敗：" + str(r)[:80], "conn"
    if ok is True:
        return "open", "取り消されずに通った（権限の確認が無い）", "open"
    cu, _ = custom_of(r)
    rs = norm_reason(r).strip()
    if cu:
        kind = cu[0]
        if kind in ("open", "denied"):
            return kind, f"{cu[1]}（{cu[2]}）", kind
        return "unclear", cu[1], kind
    p, s = classify_sim(False, "execution reverted: " + rs if len(rs) <= 40 else r, "aave")
    if p in ("open", "denied"):
        return p, s, p
    key = ("aave_v3:" if v3 else "aave_v2:") + rs
    if key in OFFICIAL:
        k = OFFICIAL[key][0]
        return "unclear", rs, ("pool_paused" if k == "paused" else k)
    if "ParaProxy" in rs:
        return "unclear", rs, "other_entry"
    return "unclear", rs, "unclear"


def sentinel_blocks(evm, pool):
    """Aave v3：見張り役（PriceOracleSentinel）が今は清算を許していないことをチェーンで確かめる。"""
    ok, ap = u(evm, pool, "ADDRESSES_PROVIDER()")
    if ok is not True or not word(ap, 0):
        return None
    ok, se = u(evm, addr_word(ap, 0), "getPriceOracleSentinel()")
    if ok is not True or not word(se, 0):
        return None
    ok, al = u(evm, addr_word(se, 0), "isLiquidationAllowed()")
    if ok is True and word(al, 0) == 0:
        return addr_word(se, 0)
    return None


def x_aave(evm, m, dl):
    e_aave(evm, m, dl)
    if m["family"] == "unknown" or not m["sub_total"] or m["permission"] in ("open", "denied"):
        return
    v3 = m["family"] == "aave_v3"
    pool = m["contract"]
    ok, rl = u(evm, pool, "getReservesList()")
    reserves = arr_addrs(rl) if ok is True and word(rl, 1) is not None else []
    if not reserves:
        m["x_note"] = "今回は資産の一覧を読み直せなかった"
        return
    sig, extra = "liquidationCall(address,address,address,uint256,bool)", [pad_int(0)]
    kinds, tried, first = [], 0, None
    pairs = [(reserves[0], reserves[0])] + [(c, d) for d in reserves[:6] for c in reserves[:6] if (c, d) != (reserves[0], reserves[0])]
    for c, d in pairs[:MAX_PAIRS]:
        if time.time() > dl:
            break
        ok, r = u(evm, pool, sig, pad_addr(c), pad_addr(d), pad_addr(VICTIM), pad_int(1), *extra, frm=RANDOM)
        p, s, kind = aave_step(ok, r, v3)
        tried += 1
        if kind == "other_entry" and sig.startswith("liquidationCall"):       # ParaSpace 型は入口が違う
            sig = "liquidateERC20(address,address,address,uint256,bool)"
            m["entry"] = sig
            ok, r = u(evm, pool, sig, pad_addr(c), pad_addr(d), pad_addr(VICTIM), pad_int(1), *extra, frm=RANDOM)
            p, s, kind = aave_step(ok, r, v3)
        first = first or (p, s, kind)
        kinds.append(kind)
        if kind in ("open", "denied"):
            m["permission"], m["sim"] = p, s
            m["pairs_tried"] = tried
            return
        if kind not in ("reserve_state", "conn"):       # プール全体の状態か、分からない取り消し。組を変えても同じ
            break
    m["pairs_tried"] = tried
    if not first:
        return
    m["permission"], m["sim"] = first[0], first[1]
    k0 = first[2]
    if k0 == "pool_paused":
        m["x_paused"] = OFFICIAL["aave_v2:64"][1]
    elif k0 == "sentinel":
        se = sentinel_blocks(evm, pool) if v3 else None
        if se:
            m["x_paused"] = f"見張り役 {se} の isLiquidationAllowed() が false（PRICE_ORACLE_SENTINEL_CHECK_FAILED。健全度 0.95 以上の清算が今は止まる）"
            m["evidence"].append(ev("onchain_state", f"eth_call {se} isLiquidationAllowed()", False))
    elif kinds and all(k == "reserve_state" for k in kinds) and tried >= min(len(pairs), MAX_PAIRS, 6):
        if first[1] in ("97", "LiquidationGraceSentinelCheckFailed()"):     # 猶予期間はチェーンで確かめられたときだけ「止まっている」にする
            try:
                ts = int(evm.call("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
            except Exception:  # noqa: BLE001
                ts = None
            gp = many(evm, [(pool, sel("getLiquidationGracePeriod(address)") + pad_addr(a)) for a in reserves[:6]])
            until = [word(x, 0) for x in gp if x]
            if ts and until and any(t > ts for t in until):
                m["x_paused"] = f"試した {tried} 組すべてが清算の猶予期間の中（getLiquidationGracePeriod が今より後。LIQUIDATION_GRACE_SENTINEL_CHECK_FAILED）"
                m["evidence"].append(ev("onchain_state", f"eth_call {pool} getLiquidationGracePeriod(asset)", {"now": ts, "until": until}))
            else:
                m["x_note"] = "97 だが、猶予期間（getLiquidationGracePeriod）をチェーンで確かめられなかった＝公式の番号と同じ意味とは決めない"
        else:
            m["x_paused"] = f"試した {tried} 組すべてで資産が止まっているか無効（{first[1]}）"


def comp_markets(evm, comp):
    ok, am = u(evm, comp, "getAllMarkets()")
    if ok is True and word(am, 1) is not None:
        return arr_addrs(am), "getAllMarkets()"
    cts = []
    for i in range(MAX_SUB):                     # 古い Comptroller：getAllMarkets が無く allMarkets(uint256) だけ
        ok, r = u(evm, comp, "allMarkets(uint256)", pad_int(i))
        if ok is not True or len(r) != 66 or not word(r, 0):
            break
        cts.append(addr_word(r, 0))
    return cts, "allMarkets(uint256)"


def comp_step(ok, r):
    """cToken.liquidateBorrow の試算 →（判定, 文, 止まっているか）。"""
    if ok is None:
        return "unclear", "接続の失敗：" + str(r)[:80], False
    if ok is True:
        code = word(r, 0)
        return "unclear", f"liquidateBorrow が取り消さずに番号 {code} を返した（古い CToken：comptroller の番号は外から見えない）", False
    cu, d = custom_of(r)
    if cu:
        kind, name, src = cu
        if kind == "code":
            code = word("0x" + d[10:], 0)
            if code == 3:
                return "open", "LiquidateComptrollerRejection(3＝INSUFFICIENT_SHORTFALL)：健全性の確認まで進んだ", False
            if code == 1:
                return "denied", "LiquidateComptrollerRejection(1＝UNAUTHORIZED)", False
            return "unclear", f"LiquidateComptrollerRejection({code})", False
        if kind == "open":
            return "open", f"{name}：健全性の確認まで進んだ（{src}）", False
        if kind == "paused":
            return "unclear", name, True
        if kind == "denied":
            return "denied", name, False
    rs = norm_reason(r)
    p, s = classify_sim(False, "execution reverted: " + rs if len(rs) <= 60 and not rs.startswith("custom:") else r, "comp2")
    if p == "unclear" and "liquidator_not_allowed" in rs.lower():      # 契約そのものが「この清算者は許されていない」と答えている
        return "denied", "権限で取り消し：" + rs[:80], False
    if p == "unclear" and "paused" in rs.lower():
        return "unclear", rs, True
    return p, s, False


def recent_borrowers(evm, ctoken):
    """試算の相手にする実際の借り手を、その cToken の Borrow の記録から探す（試算の相手を選ぶためだけに使う。判定には使わない）。"""
    try:
        latest = evm.block_number()
    except RpcError:
        return []
    for span in (500_000, 50_000, 5_000):
        try:
            logs = evm.call("eth_getLogs", [{"address": ctoken, "fromBlock": hex(max(0, latest - span)), "toBlock": hex(latest), "topics": [T_BORROW]}], tries=1)
        except RpcError:
            continue
        out = []
        for lg in reversed(logs):
            b = "0x" + lg["data"][26:66]
            if len(b) == 42 and b not in out:
                out.append(b)
            if len(out) >= 4:
                break
        return out
    return []


def x_comp(evm, m, dl, comp=None):
    comp = comp or m["contract"]
    if comp == m["contract"]:
        e_comp(evm, m, dl)
        if m["family"] != "unknown" and (m["permission"] in ("open", "denied") or m["sub_total"] == 0):
            return
    cts, how = comp_markets(evm, comp)
    if not cts:
        return
    if m["family"] == "unknown" or m["sub_with_borrow"] is None:
        m["family"], m["sub_total"] = "compound_v2", len(cts)
        m["evidence"].append(ev("onchain_state", f"eth_call {comp} {how} / cToken の totalBorrows"))
    tbs = many(evm, [(c, sel("totalBorrows()")) for c in cts[:MAX_SUB]])
    bor = [c for c, x in zip(cts, tbs) if x and word(x, 0)]
    if any(x is not None for x in tbs):
        m["sub_with_borrow"] = len(bor)
    cb = bor[0] if bor else cts[0]
    col = next((c for c in cts if c != cb), cb)
    hook = "liquidateBorrowAllowed(address,address,address,address,uint256)"
    notes, paused = [], False
    if m["sim"] is None:                          # e_comp が読めなかった（古い Comptroller）ときは、同じ試算をここでやる
        ok, r = u(evm, comp, hook, pad_addr(cb), pad_addr(cb), pad_addr(RANDOM), pad_addr(VICTIM), pad_int(1), frm=cb)
        if ok is True and word(r, 0) is not None and len(r) == 66:
            code = word(r, 0)
            m["permission"], m["sim"] = {0: ("open", "許可"), 3: ("open", "INSUFFICIENT_SHORTFALL（健全性の確認まで進んだ）"),
                                         1: ("denied", "UNAUTHORIZED")}.get(code, ("unclear", f"コード {code}"))
        else:
            m["permission"], m["sim"] = classify_sim(ok, r, "comp2")
        if m["permission"] in ("open", "denied"):
            return
    notes.append("関数 liquidateBorrowAllowed：" + str(m["sim"])[:60])
    # 1) 本当の入口：cToken.liquidateBorrow を関係ない送り主から
    for c2 in (col, cb):
        ok, r = u(evm, cb, "liquidateBorrow(address,uint256,address)", pad_addr(VICTIM), pad_int(1), pad_addr(c2), frm=RANDOM)
        p, s, pz = comp_step(ok, r)
        paused = paused or pz
        notes.append("liquidateBorrow：" + s[:80])
        if p in ("open", "denied"):
            m["permission"], m["sim"] = p, s
            m["probe"] = "cToken.liquidateBorrow（相手は借入の無い番地）"
            return
    # 2) 実際の借り手を相手にする（担保に入れている市場を getAssetsIn で読む）
    for cbx in bor[:3]:
        if time.time() > dl:
            break
        for b in recent_borrowers(evm, cbx):
            ok, ai = u(evm, comp, "getAssetsIn(address)", pad_addr(b))
            cols = arr_addrs(ai) if ok is True and word(ai, 1) is not None else []
            c2 = next((c for c in cols if c.lower() != cbx.lower()), cols[0] if cols else cbx)
            ok, r = u(evm, comp, hook, pad_addr(cbx), pad_addr(c2), pad_addr(RANDOM), pad_addr(b), pad_int(1), frm=cbx)
            if ok is True and len(r) == 66 and word(r, 0) in (0, 3, 1):
                code = word(r, 0)
                m["permission"] = "denied" if code == 1 else "open"
                m["sim"] = f"実際の借り手 {b} を相手に liquidateBorrowAllowed が {code}（{ {0: 'NO_ERROR', 3: 'INSUFFICIENT_SHORTFALL', 1: 'UNAUTHORIZED'}[code] }）を返した"
                m["probe"] = "実際の借り手（Borrow の記録から選んだ）"
                return
            ok, r = u(evm, cbx, "liquidateBorrow(address,uint256,address)", pad_addr(b), pad_int(1), pad_addr(c2), frm=RANDOM)
            p, s, pz = comp_step(ok, r)
            paused = paused or pz
            if p in ("open", "denied"):
                m["permission"], m["sim"] = p, f"実際の借り手 {b} を相手に：{s}"
                m["probe"] = "実際の借り手（Borrow の記録から選んだ）"
                return
            notes.append(f"実際の借り手：{s[:60]}")
            break
    if paused:
        m["x_paused"] = "清算の関数が「止められている」と答える：" + "／".join(notes)[:200]
    m["sim"] = "／".join(notes)[:300]


def addr_logs(evm, addr, t0, dl):
    """その契約の記録を、最初のブロックから読む（通らない幅は半分に割る）。返り値 (logs, 読めなかった区間の数)。"""
    try:
        latest = evm.block_number()
    except RpcError:
        return [], 1
    out, stack, calls, gaps = [], [(0, latest)], 0, 0
    while stack:
        lo, hi = stack.pop()
        if time.time() > dl or calls >= MAX_LOG_CALLS:
            gaps += 1
            continue
        calls += 1
        try:
            out += evm.call("eth_getLogs", [{"address": addr, "fromBlock": hex(lo), "toBlock": hex(hi), "topics": [t0]}], tries=1)
        except RpcError:
            if hi - lo < 2000:
                gaps += 1
                continue
            mid = (lo + hi) // 2
            stack += [(lo, mid), (mid + 1, hi)]
    return out, gaps


def x_morpho(evm, m, dl, api_ids=None):
    addr = m["contract"]
    ids = list(api_ids or [])
    src = "Morpho の公式 API" if ids else "CreateMarket の記録（契約を指定して最初のブロックから）"
    gaps = 0
    if not ids:
        logs, gaps = addr_logs(evm, addr, L_MORPHO, min(dl, time.time() + 60))
        ids = list(dict.fromkeys(lg["topics"][1] for lg in logs if len(lg["topics"]) == 2))
    if not ids:
        m["x_note"] = f"市場 ID を読み直せなかった（読めなかった区間 {gaps}）"
        return
    rr = many(evm, [(addr, sel("market(bytes32)") + i[2:]) for i in ids[:MAX_IDS]])
    read = [(i, x) for i, x in zip(ids, rr) if x and word(x, 5) is not None]
    if not read:
        return
    withb = [i for i, x in read if word(x, 2)]
    m["family"], m["sub_total"], m["sub_read"], m["sub_with_borrow"] = "morpho_blue", len(ids), len(read), len(withb)
    if gaps or len(read) < len(ids):
        m["partial"] = f"市場 ID {len(ids)} 件のうち {len(read)} 件を読んだ（記録の読めなかった区間 {gaps}）"
    m["evidence"].append(ev("onchain_state", f"eth_call {addr} market(id)（{len(read)} 件。ID は {src}）", {"ids": len(ids), "with_borrow": len(withb)}))
    notes = []
    for mid in (withb + [i for i, _ in read if i not in withb])[:6]:
        ok, mp = u(evm, addr, "idToMarketParams(bytes32)", mid[2:])
        if ok is not True or word(mp, 4) is None or not word(mp, 0):
            continue
        data = sel("liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes)") + mp[2:2 + 320] + \
            pad_addr(VICTIM) + pad_int(1) + pad_int(0) + pad_int(9 * 32) + pad_int(0)
        ok, r = try_call(evm, addr, data, frm=RANDOM)
        p, s = classify_sim(ok, r, "morpho")
        m["permission"], m["sim"] = p, s
        if p in ("open", "denied"):
            return
        notes.append(norm_reason(r)[:50] if ok is False else s[:50])
    if notes:
        m["sim"] = "／".join(dict.fromkeys(notes))[:200]


def x_euler(evm, m, dl):
    e_euler(evm, m, dl)


def ident(evm, addr, explorers):
    """読めなかった契約が何かの手がかり（判定には使わない）：コードの大きさ・実装の番地・name/symbol・Blockscout の検証済みの名前。"""
    info = {}
    try:
        code = evm.call("eth_getCode", [addr, "latest"])
        info["code_bytes"] = max(0, len(code) // 2 - 1)
        impl = evm.call("eth_getStorageAt", [addr, IMPL_SLOT, "latest"])
        if int(impl, 16):
            info["implementation"] = "0x" + impl[-40:]
    except Exception:  # noqa: BLE001
        pass
    for sg in ("name()", "symbol()"):
        ok, r = u(evm, addr, sg)
        try:
            if ok is True and len(r) >= 194 and word(r, 0) == 32:
                info[sg[:-2]] = bytes.fromhex(r[130:130 + 2 * word(r, 1)]).decode("utf-8", "replace")[:40]
        except Exception:  # noqa: BLE001
            pass
    for sg in ("comptrollerImplementation()", "owner()", "admin()"):
        ok, r = u(evm, addr, sg)
        if ok is True and len(r) == 66 and word(r, 0):
            info[sg[:-2]] = addr_word(r, 0)
    for base in explorers[:2]:
        try:
            j = requests.get(f"{base}/api/v2/addresses/{addr}", timeout=8, headers=UA)
            if "json" not in j.headers.get("content-type", ""):
                info["explorer"] = f"{base}：JSON を返さない（ボット対策か別の種類）"
                continue
            j = j.json()
            info["explorer"] = base
            info["explorer_name"] = j.get("name")
            info["explorer_impl_names"] = [x.get("name") for x in (j.get("implementations") or [])][:3]
            break
        except Exception:  # noqa: BLE001
            continue
    return info


def slot_pool(evm, addr):
    """Aave の設定係（configurator）の保存領域から、プール（getReservesList に答える番地）を探す。"""
    for i in range(0, 8):
        try:
            v = evm.call("eth_getStorageAt", [addr, hex(i), "latest"])
        except Exception:  # noqa: BLE001
            continue
        for a in ("0x" + v[-40:], "0x" + v[-44:-4]):          # 先頭に bool が詰まっている形も見る
            if int(a, 16) == 0 or a.lower() == addr.lower():
                continue
            ok, rl = u(evm, a, "getReservesList()")
            if ok is True and word(rl, 1) is not None and word(rl, 0) == 32:
                return a.lower()
            for g in ("getPool()", "getLendingPool()"):
                ok, r = u(evm, a, g)
                if ok is True and len(r) == 66 and word(r, 0):
                    return addr_word(r, 0).lower()
    return None


def x_unknown(evm, m, dl, old, explorers, known):
    src = old.get("found_by") or ""
    for fn in (x_aave, x_comp, e_comet, x_euler):
        try:
            fn(evm, m, dl)
        except RpcError:
            pass
        if m["family"] != "unknown":
            return
    if src.startswith("CreateMarket") or "Morpho" in str(old.get("reason")):
        x_morpho(evm, m, dl)
        if m["family"] != "unknown":
            return
    for sg in ("comptroller()", "POOL()"):                    # cToken・aToken から本体へ
        ok, r = u(evm, m["contract"], sg)
        if ok is True and len(r) == 66 and word(r, 0):
            root = addr_word(r, 0).lower()
            m["resolved_root"] = root
            if root in known:
                m["duplicate_of"] = root
                return
            mm = mk(m["chain"], {"name": m["chain_name"]}, root, "unknown", src)
            (x_comp if sg == "comptroller()" else x_aave)(evm, mm, dl)
            if mm["family"] != "unknown":
                for k in ("family", "sub_total", "sub_with_borrow", "permission", "sim", "evidence", "x_paused", "probe", "partial"):
                    if k in mm:
                        m[k] = mm[k]
                return
    if src.startswith("ReserveInitialized"):
        root = slot_pool(evm, m["contract"])
        if root:
            m["resolved_root"] = root
            if root in known:
                m["duplicate_of"] = root
                return
            mm = mk(m["chain"], {"name": m["chain_name"]}, root, "unknown", src)
            x_aave(evm, mm, dl)
            if mm["family"] != "unknown":
                for k in ("family", "sub_total", "sub_with_borrow", "permission", "sim", "evidence", "x_paused", "partial"):
                    if k in mm:
                        m[k] = mm[k]
                return
    ok, r = u(evm, m["contract"], "getTroveOwnersCount()")
    if ok is True and len(r) == 66:
        m["hint"] = "Liquity 型（getTroveOwnersCount に答える）"
    m["ident"] = ident(evm, m["contract"], explorers)


def fin(m):
    """判定。止まっている（公式の意味が確かめられた）ものは paused。それ以外は enum_scan の finish と同じ決まり。"""
    if m.get("duplicate_of"):
        m["status"], m["reason"] = "duplicate", f"市場そのものではない（設定係・cToken など）。本体 {m['duplicate_of']} は列挙に別にある"
        return m
    if m.get("x_paused") and m["permission"] not in ("open", "denied") and m["family"] != "unknown":
        m["status"], m["reason"] = "paused", m["x_paused"]
        if m["sim"]:
            m["evidence"].append(ev("simulation", f"eth_call 清算の関数を関係ない送り主 {RANDOM} から（相手 {VICTIM}）", m["sim"]))
        return m
    finish(m)
    if m["status"] == "unexplored" and m.get("x_note"):
        m["reason"] += "／" + m["x_note"]
    return m


def part1(conn, chains, sec):
    t0 = time.time()
    dl_all = t0 + sec
    enum = load_enum()
    allm = [m for v in enum.values() if isinstance(v, dict) for m in v.get("liq_markets", [])]
    known = {}
    for m in allm:
        if m["family"] != "unknown":
            known.setdefault(m["chain"], set()).add(m["contract"])
    todo = [m for m in allm if m["status"] == "unexplored"]
    before = {"enum_markets": len(allm), "by_status": {}, "unexplored": len(todo), "groups": {}}
    for m in allm:
        before["by_status"][m["status"]] = before["by_status"].get(m["status"], 0) + 1
    for m in todo:
        g = group_of(m)
        before["groups"][g] = before["groups"].get(g, 0) + 1
    api_ids = {}
    if any(m["family"] == "morpho_blue" or "Morpho" in str(m.get("reason")) for m in todo):
        try:
            from enum_scan import morpho_ids
            api_ids, _ = morpho_ids()
        except Exception:  # noqa: BLE001
            api_ids = {}
    by_chain = {}
    for m in todo:
        by_chain.setdefault(m["chain"], []).append(m)

    def do_chain(item, inner=INNER):
        key, ms = item
        evm = evm_of(conn, key)
        exps = [e["url"].rstrip("/") for e in (chains.get(key) or {}).get("explorers", [])
                if "blockscout" in (str(e.get("standard")) + str(e.get("name")) + str(e.get("url"))).lower()]
        exps = list(dict.fromkeys(exps))

        def one(old):
            m = mk(key, {"name": old.get("chain_name")}, old["contract"], "unknown", old.get("found_by") or "")
            m["old"] = {"family": old["family"], "sim": old.get("sim"), "reason": old.get("reason"), "group": group_of(old),
                        "sub_total": old.get("sub_total"), "sub_with_borrow": old.get("sub_with_borrow")}
            if evm is None or time.time() > dl_all:
                m["family"] = old["family"]
                m["status"], m["reason"] = "unexplored", "接続先が無い" if evm is None else "時間切れで調べ直していない"
                m["unexamined"] = True
                return m
            dl = min(dl_all, time.time() + 150)
            try:
                fam = old["family"]
                if fam in ("aave_v2", "aave_v3"):
                    x_aave(evm, m, dl)
                elif fam == "compound_v2":
                    x_comp(evm, m, dl)
                elif fam == "morpho_blue":
                    x_morpho(evm, m, dl, api_ids.get((key, old["contract"])))
                elif fam == "euler_v2":
                    x_euler(evm, m, dl)
                elif fam == "compound_v3_comet":
                    e_comet(evm, m, dl)
                else:
                    x_unknown(evm, m, dl, old, exps, known.get(key, set()))
            except Exception as e:  # noqa: BLE001
                m["x_note"] = "読み取りの途中で失敗：" + str(e)[:100]
            if m["family"] == "unknown" and old["family"] != "unknown":
                m["family"] = old["family"]          # 前は読めた系統。今回は接続の都合で読めなかった
                m["sub_total"], m["sub_with_borrow"] = old.get("sub_total"), old.get("sub_with_borrow")
                m["x_note"] = (m.get("x_note") or "") + " 今回は契約を読み直せなかった"
            return fin(m)

        with ThreadPoolExecutor(inner) as ex:
            return list(ex.map(one, ms))

    out = []
    with ThreadPoolExecutor(24) as ex:
        for part in ex.map(do_chain, list(by_chain.items())):
            out += part
    # 接続の都合で読めなかったものは、1 件ずつ（同時に読まずに）もう 1 回だけやり直す
    def flaky(m):
        t = str(m.get("x_note")) + str(m.get("sim")) + str(m.get("reason"))
        return m["status"] == "unexplored" and not m.get("unexamined") and any(w in t for w in ("読み直せなかった", "接続の失敗", "読み取りの途中で失敗", "Rate Limit", "rate limit"))
    olds = {m["id"]: m for m in todo}
    again = {}
    for m in out:
        if flaky(m):
            again.setdefault(m["chain"], []).append(olds[m["id"]])
    retried = sum(len(v) for v in again.values())
    if again and time.time() < dl_all:
        with ThreadPoolExecutor(12) as ex:
            new = {m["id"]: m for part in ex.map(lambda it: do_chain(it, 1), list(again.items())) for m in part}
        out = [new[m["id"]] if m["id"] in new and (new[m["id"]]["status"] != "unexplored" or not flaky(new[m["id"]])) else m for m in out]
    after, trans, zero_debt = {}, {}, 0
    for m in out:
        after[m["status"]] = after.get(m["status"], 0) + 1
        t = trans.setdefault(m["old"]["group"], {})
        t[m["status"]] = t.get(m["status"], 0) + 1
        if m["status"] == "unexplored" and m["family"] != "unknown" and m.get("sub_with_borrow") == 0:
            zero_debt += 1
    return {"seconds": round(time.time() - t0), "retried_after_connection_trouble": retried, "before": before, "after": after, "by_group": dict(sorted(trans.items(), key=lambda kv: -sum(kv[1].values()))),
            "still_unexplored_with_zero_debt": zero_debt, "identified_from_unknown": sum(1 for m in out if m["old"]["family"] == "unknown" and m["family"] != "unknown"),
            "unexamined": sum(1 for m in out if m.get("unexamined")), "official": {k: {"meaning": v[1], "source": v[2]} for k, v in OFFICIAL.items()},
            "markets": out}


# ---------- 第 2 部：入口が違う系統 ----------

def rec(fam, key, contract, label, sub_total, sub_debt, perm, sim, paused=None, extra=None, evs=None):
    m = {"id": f"{key}:{contract.lower()}", "chain": key, "contract": contract.lower(), "family": fam, "label": label, "sub_total": sub_total,
         "sub_with_borrow": sub_debt, "permission": perm, "sim": sim, "evidence": evs or []}
    if extra:
        m.update(extra)
    if paused:
        m["status"], m["reason"] = "paused", paused
    elif perm == "denied":
        m["status"], m["reason"] = "infeasible", "清算の関数が権限で止まる：" + str(sim)[:160]
    elif perm != "open":
        m["status"], m["reason"] = "unexplored", "だれでも呼べるかの試算がはっきりしない：" + str(sim)[:160]
    elif not sub_debt:
        m["status"], m["reason"] = "no_borrow", "だれでも呼べるが、借入が今は無い"
    else:
        m["status"], m["reason"] = "can", "登録簿から読めた・借入がある・関係ない送り主から健全性の確認まで進む"
    m["evidence"].append(ev("simulation", f"eth_call を関係ない送り主 {RANDOM} から", str(sim)[:200]))
    return m


def gen_step(ok, r, open_words=(), paused_words=("paused", "not-live")):
    """（判定, 文, 止まっているか）。独自エラーは CUSTOM、文字列は系統ごとの「状態で止まった」言葉で読む。"""
    if ok is None:
        return "unclear", "接続の失敗：" + str(r)[:80], False
    if ok is True:
        return "open", "取り消されずに通った", False
    cu, _ = custom_of(r)
    if cu:
        if cu[0] in ("open", "denied"):
            return cu[0], cu[1], False
        if cu[0] == "paused":
            return "unclear", cu[1], True
    rs = norm_reason(r)
    low = rs.lower()
    if any(w.lower() in low for w in open_words):
        return "open", "対象の状態で取り消し（権限ではない）：" + rs[:80], False
    if any(w in low for w in paused_words):
        return "unclear", rs[:80], True
    p, s = classify_sim(False, r, "x")
    return p, s, False


def f_liquity_v1(conn):
    src = "https://github.com/liquity/dev/blob/main/packages/contracts/contracts/TroveManager.sol"
    key, tm = "eip155:1", "0xA39739EF8b0231DbFA0DcdA07d7e29faAbCf4bb2"
    evm = evm_of(conn, key)
    ok, n = u(evm, tm, "getTroveOwnersCount()")
    ok2, d = u(evm, tm, "getEntireSystemDebt()")
    if ok is not True or ok2 is not True:
        return {"official": src, "markets": [], "note": "TroveManager を読めなかった"}
    ok, r = u(evm, tm, "liquidate(address)", pad_addr(VICTIM), frm=RANDOM)
    p, s, pz = gen_step(ok, r, ("Trove does not exist or is closed", "nothing to liquidate"))
    if word(n, 0):
        ok, o = u(evm, tm, "getTroveFromTroveOwnersArray(uint256)", pad_int(0))
        if ok is True and word(o, 0):
            ok, r = u(evm, tm, "liquidate(address)", pad_addr(addr_word(o, 0)), frm=RANDOM)
            p2, s2, _ = gen_step(ok, r, ("nothing to liquidate",))
            if p2 == "open":
                p, s = "open", s + "／実際の Trove を相手に：" + s2
    m = rec("liquity_v1", key, tm, "Liquity v1（LUSD）", 1, 1 if word(d, 0) else 0, p, s, None, {"troves": word(n, 0)},
            [ev("official_spec", src, "liquidate(address)・batchLiquidateTroves(address[]) は外から呼べる。最初の確認は Trove の状態"),
             ev("onchain_state", f"eth_call {tm} getTroveOwnersCount/getEntireSystemDebt", {"troves": word(n, 0), "debt_wei": word(d, 0)})])
    return {"official": src, "enumeration": "公式の配置（TroveManager は 1 つ）。フォークは登録簿が無いので、第 1 部の unknown のうち getTroveOwnersCount に答えるものを hint に残す",
            "markets": [m]}


def f_liquity_v2(conn):
    src = "https://github.com/liquity/bold/blob/main/contracts/src/TroveManager.sol"
    adr = "https://github.com/liquity/bold/blob/main/contracts/addresses/1.json"
    key, reg = "eip155:1", "0xf949982b91c8c61e952b3ba942cbbfaef5386684"
    evm = evm_of(conn, key)
    ok, n = u(evm, reg, "totalCollaterals()")
    if ok is not True or not word(n, 0):
        return {"official": src, "markets": [], "note": "CollateralRegistry を読めなかった"}
    ms = []
    for i in range(min(word(n, 0), 20)):
        ok, t = u(evm, reg, "getTroveManager(uint256)", pad_int(i))
        if ok is not True or not word(t, 0):
            continue
        tm = addr_word(t, 0)
        ok, d = u(evm, tm, "getEntireBranchDebt()")
        ok2, sh = u(evm, tm, "shutdownTime()")
        data = sel("batchLiquidateTroves(uint256[])") + pad_int(32) + pad_int(1) + pad_int(1)
        ok3, r = try_call(evm, tm, data, frm=RANDOM)
        p, s, pz = gen_step(ok3, r)
        ms.append(rec("liquity_v2", key, tm, f"Liquity v2 の枝 {i}", 1, 1 if ok is True and word(d, 0) else 0, p, s, None,
                      {"shutdown_time": word(sh, 0) if ok2 is True else None},
                      [ev("official_spec", src, "batchLiquidateTroves(uint256[]) に送り主の確認は無い。清算できる Trove が無ければ NothingToLiquidate()"),
                       ev("onchain_state", f"eth_call {reg} totalCollaterals/getTroveManager、{tm} getEntireBranchDebt")]))
    return {"official": src, "addresses": adr, "enumeration": "CollateralRegistry.totalCollaterals() / getTroveManager(i)", "markets": ms}


def f_maker(conn):
    src = "https://github.com/makerdao/dss/blob/master/src/dog.sol"
    key = "eip155:1"
    dog, reg, vat = "0x135954d155898D42C90D2a57824C690e0c7BEf1B", "0x5a464C28D19848f44199D003BeF5ecc87d090F87", "0x35D1b3F3D7966A1DFe207aa4514C12a259A0492B"
    evm = evm_of(conn, key)
    ok, r = u(evm, reg, "list()")
    if ok is not True or word(r, 1) is None:
        return {"official": src, "markets": [], "note": "IlkRegistry.list() を読めなかった"}
    n = word(r, 1)
    ilks = [r[2 + 128 + 64 * i: 2 + 192 + 64 * i] for i in range(n)]
    vi = many(evm, [(vat, sel("ilks(bytes32)") + i) for i in ilks])
    di = many(evm, [(dog, sel("ilks(bytes32)") + i) for i in ilks])
    clips = [addr_word(x, 0) if x else None for x in di]
    st = many(evm, [(c, sel("stopped()")) for c in clips if c and int(c, 16)])
    stopped = dict(zip([c for c in clips if c and int(c, 16)], st))
    ok, lv = u(evm, dog, "live()")
    ms = []

    def one(j):
        ilk = ilks[j]
        name = bytes.fromhex(ilk).rstrip(b"\0").decode("ascii", "replace")
        art = word(vi[j], 0) if vi[j] else None
        ok, r = u(evm, dog, "bark(bytes32,address,address)", ilk, pad_addr(VICTIM), pad_addr(RANDOM), frm=RANDOM)
        p, s, pz = gen_step(ok, r, ("Dog/not-unsafe",))
        clip = clips[j]
        paused = None
        extra = {"ilk": name, "clip": clip}
        if clip is None:
            m = rec("maker_dog", key, dog, name, 1, 1 if art else 0, "unclear", "Dog.ilks を読めなかった", None, extra)
            m["id"] += ":" + name
            return m
        if p == "open" and int(clip, 16) == 0:
            m = rec("maker_dog", key, dog, name, 1, 1 if art else 0, "unclear", s, None, extra)
            m["id"] += ":" + name
            m["status"], m["reason"] = "infeasible", "この ilk には清算の係（clip）が設定されていない。bark は危ない金庫でも clip.kick で取り消される（dog.sol）"
            return m
        if clip and stopped.get(clip) and word(stopped[clip], 0):
            paused = f"Clipper {clip} の stopped が {word(stopped[clip], 0)}（1 以上は新しい競りを始められない。clip.sol）"
        elif pz:
            paused = "Dog が止まっている：" + s
        m = rec("maker_dog", key, dog, name, 1, 1 if art else 0, p, s, paused, extra,
                [ev("onchain_state", f"eth_call Vat.ilks({name}).Art / Dog.ilks.clip / Clipper.stopped", {"Art": art})])
        m["id"] += ":" + name
        return m

    with ThreadPoolExecutor(INNER) as ex:
        ms = list(ex.map(one, range(n)))
    return {"official": src, "enumeration": f"IlkRegistry {reg} の list()（{n} 件）。借入は Vat.ilks(ilk).Art", "dog_live": word(lv, 0) if ok is True else None,
            "spec": "bark(ilk, urn, kpr) に送り主の確認は無い。順に Dog/not-live → Dog/not-unsafe → Dog/liquidation-limit-hit", "markets": ms}


def f_fraxlend(conn):
    src = "https://github.com/FraxFinance/fraxlend/blob/main/src/contracts/FraxlendPairCore.sol"
    key, reg = "eip155:1", "0xD6E9D27C75Afd88ad24Cd5EdccdC76fd2fc3A751"
    evm = evm_of(conn, key)
    ok, r = u(evm, reg, "getAllPairAddresses()")
    if ok is not True or word(r, 1) is None:
        return {"official": src, "markets": [], "note": "FraxlendPairRegistry.getAllPairAddresses() を読めなかった"}
    pairs = arr_addrs(r)
    tb = many(evm, [(p, sel("totalBorrow()")) for p in pairs])
    nm = many(evm, [(p, sel("name()")) for p in pairs])

    def one(j):
        p_ = pairs[j]
        debt = 1 if tb[j] and word(tb[j], 0) else 0
        label = ""
        try:
            label = bytes.fromhex(nm[j][130:130 + 2 * word(nm[j], 1)]).decode("utf-8", "replace")[:60] if nm[j] else ""
        except Exception:  # noqa: BLE001
            pass
        ok, r = u(evm, p_, "liquidate(uint128,uint256,address)", pad_int(1), pad_int(2 ** 64), pad_addr(VICTIM), frm=RANDOM)
        p, s, pz = gen_step(ok, r)
        entry = "liquidate(uint128,uint256,address)"
        if p == "unclear" and not pz:              # 古い版の組は入口の形が違う
            for sg, args in (("liquidateClean(uint128,uint256,address)", [pad_int(1), pad_int(2 ** 64), pad_addr(VICTIM)]),
                             ("liquidate(uint256,address)", [pad_int(1), pad_addr(VICTIM)])):
                ok, r = u(evm, p_, sg, *args, frm=RANDOM)
                p2, s2, pz2 = gen_step(ok, r)
                if p2 != "unclear" or pz2:
                    p, s, pz, entry = p2, s2, pz2, sg
                    break
        return rec("fraxlend", key, p_, label, 1, debt, p, s, "isLiquidatePaused（LiquidatePaused）" if pz else None, {"entry": entry},
                   [ev("onchain_state", f"eth_call {p_} totalBorrow()", word(tb[j], 0) if tb[j] else None)])

    with ThreadPoolExecutor(INNER) as ex:
        ms = list(ex.map(one, range(len(pairs))))
    return {"official": src, "enumeration": f"FraxlendPairRegistry {reg} の getAllPairAddresses()（{len(pairs)} 件）",
            "spec": "liquidate に送り主の確認は無い。順に LiquidatePaused → PastDeadline → BorrowerSolvent", "markets": ms}


def f_silo_v2(conn, dl):
    src = "https://github.com/silo-finance/silo-contracts-v2/blob/master/silo-core/contracts/hooks/liquidation/PartialLiquidation.sol"
    ms, per, notes = [], {}, []
    for name, key in (("sonic", "eip155:146"), ("arbitrum_one", "eip155:42161"), ("mainnet", "eip155:1"), ("avalanche", "eip155:43114"),
                      ("optimism", "eip155:10"), ("base", "eip155:8453")):
        path = f"silo-core/deployments/{name}/SiloFactory.sol.json"
        url = f"https://raw.githubusercontent.com/silo-finance/silo-contracts-v2/master/{path}"
        facs = []
        try:
            facs.append(requests.get(url, timeout=30, headers=UA).json()["address"])
        except Exception as e:  # noqa: BLE001
            notes.append(f"{name}：公式の配置ファイルを読めなかった（{str(e)[:60]}）")
            continue
        try:                                   # 前の版の工場：同じファイルの履歴（公式のリポジトリ）
            cm = requests.get(f"https://api.github.com/repos/silo-finance/silo-contracts-v2/commits?path={path}&per_page=30", timeout=30, headers=UA).json()
            for c in cm if isinstance(cm, list) else []:
                a = requests.get(f"https://raw.githubusercontent.com/silo-finance/silo-contracts-v2/{c['sha']}/{path}", timeout=30, headers=UA).json()["address"]
                if a not in facs:
                    facs.append(a)
            if not isinstance(cm, list):
                notes.append(f"{name}：工場の履歴（GitHub の API）を読めなかった。今の工場だけ読んだ")
        except Exception as e:  # noqa: BLE001
            notes.append(f"{name}：工場の履歴を読めなかった（{str(e)[:60]}）。今の工場だけ読んだ")
        evm = evm_of(conn, key)
        if evm is None:
            notes.append(f"{name}：接続先が無い")
            continue
        for fac in facs:
            silo_factory(evm, key, fac, url, per, notes, ms, dl)
    return {"official": src, "enumeration": "公式の配置ファイル（今の版と、同じファイルの履歴にある前の版）の SiloFactory → getNextSiloId() → idToSiloConfig(id) → SiloConfig.getSilos()。"
            "借入は Silo.getDebtAssets()",
            "spec": "PartialLiquidation.liquidationCall に送り主の確認は無い。健全な相手は UserIsSolvent()。OnlyAllowedRole()（0x94572de9）で止まる Silo は別の清算の係を使っている"
                    "（名前は署名の辞書から。公式のソースでは確かめていないので未調査のまま）", "chains": per,
            "notes": notes + ["Silo v1（SiloRepository の NewSilo の記録）は読んでいない"], "markets": ms}


def silo_factory(evm, key, fac, url, per, notes, ms, dl):
    if True:
        ok, r = u(evm, fac, "getNextSiloId()")
        if ok is not True or word(r, 0) is None or len(r) != 66:
            notes.append(f"{key}：工場 {fac} の getNextSiloId を読めなかった")
            return
        nxt = word(r, 0)
        ok, r = u(evm, fac, "idToSiloConfig(uint256)", pad_int(1))
        first = 1
        if not (ok is True and word(r, 0)):      # 新しい工場は ID が途中の番号から始まる。始まりを 2 分探しで探す
            lo, hi = 1, nxt
            for step in (1000, 100, 10, 1):
                while lo + step < hi:
                    ok, r = u(evm, fac, "idToSiloConfig(uint256)", pad_int(lo + step))
                    if ok is True and word(r, 0):
                        break
                    lo += step
            first = lo
        ids = list(range(first, nxt))
        cfg = many(evm, [(fac, sel("idToSiloConfig(uint256)") + pad_int(i)) for i in ids])
        cfgs = [(i, addr_word(x, 0)) for i, x in zip(ids, cfg) if x and word(x, 0)]
        sl = many(evm, [(c, sel("getSilos()")) for _, c in cfgs])
        rows = [(i, c, addr_word(x, 0), addr_word(x, 1)) for (i, c), x in zip(cfgs, sl) if x and word(x, 1) is not None]
        calls = []
        for _, _, s0, s1 in rows:
            calls += [(s0, sel("getDebtAssets()")), (s1, sel("getDebtAssets()")), (s0, sel("asset()")), (s1, sel("asset()")), (s0, sel("hookReceiver()"))]
        rr = many(evm, calls)
        per.setdefault(key, []).append({"factory": fac, "first_id_read": first, "next_id": nxt, "configs": len(cfgs), "read": len(rows), "source": url})

        def one(j):
            i, c, s0, s1 = rows[j]
            d0, d1, a0, a1, hk = rr[5 * j: 5 * j + 5]
            debt = sum(1 for d in (d0, d1) if d and word(d, 0))
            if time.time() > dl or not (a0 and a1 and hk and word(hk, 0)):
                m = rec("silo_v2", key, c, f"Silo v2 #{i}", 2, debt, "unclear", "清算の係（hookReceiver）か資産を読めなかった" if time.time() <= dl else "時間切れ")
                m["unexamined"] = time.time() > dl
                return m
            hook = addr_word(hk, 0)
            p, s, pz = "unclear", None, False
            for ca, da in ((addr_word(a0, 0), addr_word(a1, 0)), (addr_word(a1, 0), addr_word(a0, 0))):
                ok, r = u(evm, hook, "liquidationCall(address,address,address,uint256,bool)", pad_addr(ca), pad_addr(da), pad_addr(VICTIM), pad_int(1),
                          pad_int(0), frm=RANDOM)
                p, s, pz = gen_step(ok, r)
                if p != "unclear":
                    break
            return rec("silo_v2", key, c, f"Silo v2 #{i}", 2, debt, p, s, None, {"hook": hook, "silos": [s0, s1]},
                       [ev("onchain_state", f"eth_call {fac} idToSiloConfig({i}) → getSilos → getDebtAssets", {"silos_with_debt": debt})])

        with ThreadPoolExecutor(INNER) as ex:
            ms += list(ex.map(one, range(len(rows))))


def f_venus(conn, dl):
    src_core = "https://github.com/VenusProtocol/venus-protocol/blob/main/contracts/Comptroller/Diamond/facets/PolicyFacet.sol"
    src_liq = "https://github.com/VenusProtocol/venus-protocol/blob/main/contracts/Liquidator/Liquidator.sol"
    src_il = "https://github.com/VenusProtocol/isolated-pools/blob/main/contracts/Comptroller.sol"
    ms, notes = [], []
    key, uni = "eip155:56", "0xfD36E2c2a6789Db23113685031d7F16329158384"
    evm = evm_of(conn, key)
    if evm:
        cts, _ = comp_markets(evm, uni)
        tbs = many(evm, [(c, sel("totalBorrows()")) for c in cts])
        bor = [c for c, x in zip(cts, tbs) if x and word(x, 0)]
        ok, lc = u(evm, uni, "liquidatorContract()")
        liq = addr_word(lc, 0) if ok is True and word(lc, 0) else None
        if cts:
            cb = bor[0] if bor else cts[0]
            col = next((c for c in cts if c != cb), cb)
            hook = "liquidateBorrowAllowed(address,address,address,address,uint256)"
            ok, r = u(evm, uni, hook, pad_addr(cb), pad_addr(col), pad_addr(RANDOM), pad_addr(VICTIM), pad_int(1), frm=cb)
            direct = word(r, 0) if ok is True and len(r) == 66 else norm_reason(r)[:60]
            via = None
            p, s = "unclear", f"直接：{direct}"
            if liq:
                ok, r = u(evm, uni, hook, pad_addr(cb), pad_addr(col), pad_addr(liq), pad_addr(VICTIM), pad_int(1), frm=cb)
                via = word(r, 0) if ok is True and len(r) == 66 else norm_reason(r)[:60]
                ok, rs = u(evm, liq, "liquidationRestricted(address)", pad_addr(VICTIM))
                ok2, r2 = u(evm, liq, "liquidateBorrow(address,address,uint256,address)", pad_addr(cb), pad_addr(VICTIM), pad_int(1), pad_addr(col), frm=RANDOM)
                p2, s2, _ = gen_step(ok2, r2)
                s = f"直接は番号 {direct}（1＝UNAUTHORIZED：清算者が liquidatorContract でない）。Liquidator {liq} 経由の関数の答えは {via}（3＝INSUFFICIENT_SHORTFALL）。" \
                    f"Liquidator.liquidateBorrow を関係ない送り主から：{s2}"
                if via == 3 and direct == 1 and p2 == "open":
                    p = "open"
                elif via == 3 and direct == 1:
                    p = "unclear"
            elif direct in (0, 3):
                p = "open"
            ms.append(rec("venus_core", key, uni, "Venus Core Pool", len(cts), len(bor), p, s, None, {"liquidator_contract": liq, "direct_code": direct, "via_liquidator_code": via},
                          [ev("official_spec", src_core, "liquidateBorrowAllowed：liquidatorContract が設定されていれば、清算者がそれ以外だと UNAUTHORIZED"),
                           ev("official_spec", src_liq, "Liquidator.liquidateBorrow はだれでも呼べる（借り手ごとの制限 liquidationRestricted があるときだけ許可の一覧）"),
                           ev("onchain_state", f"eth_call {uni} getAllMarkets / vToken の totalBorrows", {"markets": len(cts), "with_borrow": len(bor)})]))
    regs = {"eip155:56": "0x9F7b01A536aFA00EF10310A162877fd792cD0666", "eip155:1": "0x61CAff113CCaf05FFc6540302c37adcf077C5179",
            "eip155:42161": "0x382238f07Bc4Fe4aA99e561adE8A4164b5f815DA", "eip155:204": "0x345a030Ad22e2317ac52811AC41C1A63cfa13aEe",
            "eip155:8453": "0xeef902918DdeCD773D4B422aa1C6e1673EB9136F", "eip155:10": "0x147780799840d541C1d7c998F0cbA996d11D62bb",
            "eip155:324": "0xFD96B926298034aed9bBe0Cca4b651E41eB87Bc4", "eip155:130": "0x0C52403E16BcB8007C1e54887E1dFC1eC9765D7C"}
    for key, reg in regs.items():
        evm = evm_of(conn, key)
        if evm is None:
            notes.append(f"{key}：接続先が無い")
            continue
        ok, r = u(evm, reg, "getAllPools()")
        if ok is not True or word(r, 1) is None:
            notes.append(f"{key}：PoolRegistry {reg} の getAllPools を読めなかった")
            continue
        h = r[2:]
        off = int(h[:64], 16) * 2
        n = int(h[off:off + 64], 16)
        base = off + 64
        comps = []
        for i in range(n):
            so = int(h[base + 64 * i: base + 64 * (i + 1)], 16) * 2 + base
            comps.append("0x" + h[so + 128 + 24: so + 192])
        for comp in comps:
            m = mk(key, {"name": key}, comp, "unknown", "Venus の PoolRegistry.getAllPools()")
            try:
                x_comp(evm, m, min(dl, time.time() + 90))
            except Exception as e:  # noqa: BLE001
                m["x_note"] = str(e)[:80]
            fin(m)
            m["family"] = "venus_isolated"
            m["evidence"].append(ev("official_spec", src_il, OFFICIAL["venus_il"][1]))
            ms.append(m)
    return {"official": [src_core, src_liq, src_il], "addresses": ["https://github.com/VenusProtocol/venus-protocol/blob/main/deployments/bscmainnet_addresses.json",
                                                                 "https://github.com/VenusProtocol/isolated-pools/tree/main/deployments"],
            "enumeration": "Core：Unitroller.getAllMarkets()。Isolated：PoolRegistry.getAllPools() → 各 Comptroller.getAllMarkets()。借入は vToken.totalBorrows()",
            "notes": notes, "markets": ms}


def f_gearbox(conn, dl):
    src = "https://github.com/Gearbox-protocol/core-v3/blob/main/contracts/credit/CreditFacadeV3.sol"
    ms, notes = [], []
    for key, reg in (("eip155:1", "0xA50d4E7D8946a7c90652339CDBd262c375d54D99"),):
        evm = evm_of(conn, key)
        ok, r = u(evm, reg, "getCreditManagers()")
        if ok is not True or word(r, 1) is None:
            notes.append(f"{key}：ContractsRegister {reg} の getCreditManagers を読めなかった")
            continue
        cms = arr_addrs(r)

        def one(cm):
            ok, v = u(evm, cm, "version()")
            ver = word(v, 0) if ok is True else None
            ok, f = u(evm, cm, "creditFacade()")
            ok2, pl = u(evm, cm, "pool()")
            if not ver or ver < 300 or ok is not True or not word(f, 0) or ok2 is not True:
                m = rec("gearbox", key, cm, f"CreditManager v{ver}", 1, None, "unclear", "v3 より前の版（入口が違う）か、facade を読めない")
                m["unexamined"] = True
                return m
            facade = addr_word(f, 0)
            ok, b = u(evm, addr_word(pl, 0), "creditManagerBorrowed(address)", pad_addr(cm))
            debt = 1 if ok is True and word(b, 0) else 0
            ok, ac = u(evm, cm, "creditAccounts(uint256,uint256)", pad_int(0), pad_int(1))
            acct = arr_addrs(ac)[0] if ok is True and word(ac, 1) else VICTIM
            data = sel("liquidateCreditAccount(address,address,(address,bytes)[])") + pad_addr(acct) + pad_addr(RANDOM) + pad_int(96) + pad_int(0)
            ok, r = try_call(evm, facade, data, frm=RANDOM)
            p, s, pz = gen_step(ok, r)
            return rec("gearbox_v3", key, cm, f"CreditManager v{ver}", 1, debt, p, s, "CreditFacade が止まっている（Pausable: paused。緊急の清算者だけが呼べる）" if pz else None,
                       {"facade": facade, "probe_account": acct},
                       [ev("onchain_state", f"eth_call pool.creditManagerBorrowed({cm})", word(b, 0) if ok is not None and isinstance(b, str) and b.startswith("0x") else None)])

        with ThreadPoolExecutor(INNER) as ex:
            ms += list(ex.map(one, cms))
    return {"official": src, "enumeration": "ContractsRegister.getCreditManagers()（v3.0 までの登録簿）。借入は pool.creditManagerBorrowed(cm)",
            "spec": "liquidateCreditAccount は whenNotPausedOrEmergency だけ（止まっていなければ送り主の確認は無い）。健全なら CreditAccountNotLiquidatableException()",
            "notes": notes + ["v3.1 のだれでも作れる市場（MarketConfigurator の登録簿）と、Ethereum 以外のチェーンは読んでいない"], "markets": ms}


def f_curve(conn, dl):
    src = "https://docs.curve.finance/crvUSD/controller/"
    ms, notes = [], []
    facts = (("eip155:1", "0xC9332fdCB1C491Dcc683bAe86Fe3cb70360738BC", "n_collaterals()", "crvUSD"),
             ("eip155:1", "0xeA6876DDE9e3467564acBeE1Ed5bac88783205E0", "market_count()", "LlamaLend"),
             ("eip155:42161", "0xcaEC110C784c9DF37240a8Ce096D352A75922DeA", "market_count()", "LlamaLend"))
    for key, fac, cnt, label in facts:
        evm = evm_of(conn, key)
        if evm is None:
            continue
        ok, r = u(evm, fac, cnt)
        if ok is not True or word(r, 0) is None or len(r) != 66:
            notes.append(f"{key}：{label} の工場 {fac} の {cnt} を読めなかった")
            continue
        n = word(r, 0)
        cs = many(evm, [(fac, sel("controllers(uint256)") + pad_int(i)) for i in range(n)])
        ctrls = [addr_word(x, 0) for x in cs if x and word(x, 0)]
        td = many(evm, [(c, sel("total_debt()")) for c in ctrls])
        l0 = many(evm, [(c, sel("loans(uint256)") + pad_int(0)) for c in ctrls])

        def one(j):
            c = ctrls[j]
            debt = 1 if td[j] and word(td[j], 0) else 0
            user = addr_word(l0[j], 0) if l0[j] and word(l0[j], 0) else None
            ok, r = u(evm, c, "liquidate(address,uint256)", pad_addr(VICTIM), pad_int(0), frm=RANDOM)
            p, s, pz = gen_step(ok, r, ("Not enough rekt", "Loan doesn't exist"))
            users = [user] if user else []
            if p != "open":                       # 借入の無い番地は健全度の計算で理由なしに止まる版がある。借り手の一覧（今と前の借り手）で試す
                for i in (1, 2, 3, 4, 5):
                    ok, r = u(evm, c, "loans(uint256)", pad_int(i))
                    if ok is True and len(r) == 66 and word(r, 0) and addr_word(r, 0) not in users:
                        users.append(addr_word(r, 0))
            for us in users:
                ok, r = u(evm, c, "liquidate(address,uint256)", pad_addr(us), pad_int(0), frm=RANDOM)
                p2, s2, _ = gen_step(ok, r, ("Not enough rekt", "Loan doesn't exist"))
                if p2 == "open":
                    p, s, user = p2, f"借り手の一覧の番地 {us} を相手に：{s2}", us
                    break
            return rec("curve_" + label.lower(), key, c, f"{label} #{j}", 1, debt, p, s, None, {"factory": fac, "probe_user": user},
                       [ev("onchain_state", f"eth_call {c} total_debt()", word(td[j], 0) if td[j] else None)])

        with ThreadPoolExecutor(INNER) as ex:
            ms += list(ex.map(one, range(len(ctrls))))
    return {"official": src, "enumeration": "crvUSD：ControllerFactory.n_collaterals()/controllers(i)。LlamaLend：OneWayLendingFactory.market_count()/controllers(i)。借入は total_debt()",
            "spec": "Controller.liquidate(user, min_x) に送り主の確認は無い。健全な相手は \"Not enough rekt\"、借入の無い相手は \"Loan doesn't exist\"",
            "notes": notes + ["Curve の Controller.vy の生のソースは取れなかった（リポジトリの場所が変わった）。意味は公式の文書と、取り消しの文そのものから"], "markets": ms}


def kcc(s):
    """keccak256(abi.encode(string))（GMX v2 のキー）。"""
    from Crypto.Hash import keccak
    b = s.encode()
    enc = bytes.fromhex(pad_int(32) + pad_int(len(b))) + b.ljust((len(b) + 31) // 32 * 32, b"\0")
    return keccak.new(digest_bits=256, data=enc).hexdigest()


def f_gmx(conn, dl):
    src1 = "https://github.com/gmx-io/gmx-contracts/blob/master/contracts/core/Vault.sol"
    src2 = "https://github.com/gmx-io/gmx-synthetics/blob/main/contracts/exchange/LiquidationHandler.sol"
    ms, notes = [], []
    for key, vault in (("eip155:42161", "0x489ee077994B6658eAfA855C308275EAd8097C4A"), ("eip155:43114", "0x9ab2De34A33fB459b538c43f251eB825645e8595")):
        evm = evm_of(conn, key)
        if evm is None:
            continue
        ok, pm = u(evm, vault, "inPrivateLiquidationMode()")
        ok2, n = u(evm, vault, "allWhitelistedTokensLength()")
        if ok is not True or ok2 is not True or len(pm) != 66:
            notes.append(f"{key}：GMX v1 の Vault {vault} を読めなかった")
            continue
        tk = many(evm, [(vault, sel("allWhitelistedTokens(uint256)") + pad_int(i)) for i in range(word(n, 0))])
        toks = [addr_word(x, 0) for x in tk if x and word(x, 0)]
        pos = many(evm, [(vault, sel(f) + pad_addr(t)) for t in toks for f in ("guaranteedUsd(address)", "globalShortSizes(address)")])
        openp = sum(1 for i in range(len(toks)) if any(x and word(x, 0) for x in pos[2 * i: 2 * i + 2]))
        t0 = toks[0] if toks else ZERO
        ok, r = u(evm, vault, "liquidatePosition(address,address,address,bool,address)", pad_addr(VICTIM), pad_addr(t0), pad_addr(t0), pad_int(1), pad_addr(RANDOM),
                  frm=RANDOM)
        rs = norm_reason(r) if ok is False else str(r)[:60]
        private = bool(word(pm, 0))
        p = "denied" if private and ok is False else "unclear"
        s = f"inPrivateLiquidationMode＝{private}。関係ない送り主からの liquidatePosition の取り消し：{rs[:80]}"
        if not private:
            p, s2, _ = gen_step(ok, r, ("Vault: empty position",))
            s += "／" + s2
        ms.append(rec("gmx_v1", key, vault, "GMX v1 Vault", len(toks), openp, p, s, None, {"in_private_liquidation_mode": private},
                      [ev("official_spec", src1, "liquidatePosition：inPrivateLiquidationMode のときは isLiquidator[msg.sender] が要る（_validate(…, 34)）"),
                       ev("onchain_state", f"eth_call {vault} inPrivateLiquidationMode / guaranteedUsd / globalShortSizes", {"tokens": len(toks), "with_open_positions": openp})]))
    for key, net, role_store, data_store in (("eip155:42161", "arbitrum", "0x3c3d99FD298f679DBC2CEcd132b4eC4d0F5e6e72", "0xFD70de6b91282D8017aA4E741e9Ae325CAb992d8"),
                                             ("eip155:43114", "avalanche", "0xA44F830B6a2B6fa76657a3B92C1fe74fcB7C6AfD", "0x2F0b22339414ADeD7D5F06f9D604c7fF5b2fe3f6")):
        evm = evm_of(conn, key)
        if evm is None:
            continue
        url = f"https://raw.githubusercontent.com/gmx-io/gmx-synthetics/main/deployments/{net}/LiquidationHandler.json"
        try:
            lh = requests.get(url, timeout=30, headers=UA).json()["address"]
        except Exception as e:  # noqa: BLE001
            notes.append(f"{key}：GMX v2 の LiquidationHandler の配置ファイルを読めなかった（{str(e)[:50]}）")
            continue
        ok, hr = u(evm, role_store, "hasRole(address,bytes32)", pad_addr(RANDOM), kcc("LIQUIDATION_KEEPER"))
        ok2, cnt = u(evm, data_store, "getAddressCount(bytes32)", kcc("MARKET_LIST"))
        ok3, km = u(evm, role_store, "getRoleMemberCount(bytes32)", kcc("LIQUIDATION_KEEPER"))
        data = sel("executeLiquidation(address,address,address,bool,(address[],address[],bytes[]))") + pad_addr(VICTIM) + pad_addr(ZERO) + pad_addr(ZERO) + pad_int(1) + \
            pad_int(160) + pad_int(96) + pad_int(128) + pad_int(160) + pad_int(0) + pad_int(0) + pad_int(0)
        okc, r = try_call(evm, lh, data, frm=RANDOM)
        p, s, _ = gen_step(okc, r)
        n = word(cnt, 0) if ok2 is True and len(cnt) == 66 else None
        ms.append(rec("gmx_v2", key, lh, "GMX v2 LiquidationHandler", n, None, p, s, None,
                      {"random_has_keeper_role": bool(word(hr, 0)) if ok is True else None, "keepers": word(km, 0) if ok3 is True and len(km) == 66 else None},
                      [ev("official_spec", src2, "executeLiquidation は onlyLiquidationKeeper（RoleStore の LIQUIDATION_KEEPER の役だけ）"),
                       ev("onchain_state", f"eth_call RoleStore {role_store} hasRole(関係ない送り主, LIQUIDATION_KEEPER) / DataStore の MARKET_LIST の数", {"markets": n})]))
    return {"official": [src1, src2], "enumeration": "v1：Vault.allWhitelistedTokens(i)。v2：DataStore.getAddressCount(MARKET_LIST)。建玉は v1 だけ読んだ（guaranteedUsd・globalShortSizes）",
            "notes": notes + ["GMX v2 の建玉の残高（市場ごとの open interest）は読んでいない。ほかのパープ（Gains・Synthetix・dYdX v3 など）も読んでいない"], "markets": ms}


def f_compforks(conn, dl):
    """入口は Compound v2 と同じで、公式の番地が分かっているもの（Moonwell）。"""
    src = "https://docs.moonwell.fi/moonwell/protocol-information/contracts"
    ms = []
    for key, comp, label in (("eip155:8453", "0xfBb21d0380beE3312B33c4353c8936a0F13EF26C", "Moonwell（Base）"),
                             ("eip155:10", "0xCa889f40aae37FFf165BccF69aeF1E82b5C511B9", "Moonwell（Optimism）"),
                             ("eip155:1284", "0x8E00D5e02E65A19337Cdba98bbA9F84d4186a180", "Moonwell（Moonbeam）")):
        evm = evm_of(conn, key)
        if evm is None:
            continue
        m = mk(key, {"name": label}, comp, "unknown", "公式の番地（Moonwell の文書）")
        try:
            x_comp(evm, m, min(dl, time.time() + 90))
        except Exception as e:  # noqa: BLE001
            m["x_note"] = str(e)[:80]
        fin(m)
        if m["family"] == "compound_v2":
            m["family"] = "moonwell"
        m["label"] = label
        ms.append(m)
    return {"official": src, "enumeration": "Comptroller.getAllMarkets()（Compound v2 と同じ読み口）。借入は mToken.totalBorrows()", "markets": ms}


def f_aaveforks(conn, dl):
    """入口は Aave v2 と同じで、公式の番地が分かっているもの（Radiant）。列挙では aave として読まれている。"""
    src = "https://docs.radiant.capital/radiant/contracts-and-security/contracts"
    ms = []
    for key, pool, label in (("eip155:42161", "0xF4B1486DD74D07706052A33d31d7c0AAFD0659E1", "Radiant v2（Arbitrum）"),
                             ("eip155:56", "0xd50Cf00b6e600Dd036Ba8eF475677d816d6c4281", "Radiant v2（BNB）"),
                             ("eip155:1", "0xA950974f64aA33f27F6C5e017eEE93BF7588ED07", "Radiant v2（Ethereum）"),
                             ("eip155:8453", "0x30798cFe2CCa822321ceed7e6085e633aAbC492F", "Radiant v2（Base）")):
        evm = evm_of(conn, key)
        if evm is None:
            continue
        m = mk(key, {"name": label}, pool, "unknown", "公式の番地（Radiant の文書）")
        try:
            x_aave(evm, m, min(dl, time.time() + 90))
        except Exception as e:  # noqa: BLE001
            m["x_note"] = str(e)[:80]
        fin(m)
        if m["family"] != "unknown":
            m["read_as"], m["family"] = m["family"], "radiant"
        m["label"] = label
        ms.append(m)
    return {"official": src, "enumeration": "LendingPool.getReservesList()（Aave v2 と同じ読み口）",
            "notes": ["系統が unknown のものは、その番地が今は getReservesList に答えない（理由なしの取り消し）"], "markets": ms}


def f_dolomite(conn, dl):
    src = "https://github.com/dolomite-exchange/dolomite-margin/blob/master/contracts/protocol/impl/LiquidateOrVaporizeImpl.sol"
    key, dm = "eip155:42161", "0x6Bd780E7fDf01D77e4d475c821f1e7AE05409072"
    evm = evm_of(conn, key)
    ok, n = u(evm, dm, "getNumMarkets()")
    if ok is not True or len(n) != 66:
        return {"official": src, "markets": [], "note": "DolomiteMargin.getNumMarkets() を読めなかった"}
    par = many(evm, [(dm, sel("getMarketTotalPar(uint256)") + pad_int(i)) for i in range(word(n, 0))])
    debt = sum(1 for x in par if x and word(x, 0))
    ok, g = u(evm, dm, "getIsGlobalOperator(address)", pad_addr(RANDOM))
    isop = bool(word(g, 0)) if ok is True and len(g) == 66 else None
    m = rec("dolomite", key, dm, "DolomiteMargin", word(n, 0), debt, "unclear",
            f"operate の Liquidate は requireIsGlobalOperator(msg.sender)（公式のソース）。関係ない送り主の getIsGlobalOperator＝{isop}。"
            "だれでも呼べる清算の代理（global operator の契約）を通る道は、試算していない", None, {"random_is_global_operator": isop},
            [ev("official_spec", src, "liquidate：state.requireIsGlobalOperator(msg.sender)"),
             ev("onchain_state", f"eth_call {dm} getNumMarkets/getMarketTotalPar/getIsGlobalOperator", {"markets": word(n, 0), "with_borrow": debt})])
    return {"official": src, "enumeration": "DolomiteMargin.getNumMarkets() / getMarketTotalPar(id).borrow",
            "notes": ["直接の入口は権限で止まることを公式のソースと役の読み取りで確かめた。代理の契約（LiquidatorProxy）経由の試算は operate の引数の組み立てが要るので未実装"],
            "markets": [m]}


def part2(conn, sec):
    t0 = time.time()
    dl = t0 + sec
    fams = {}
    jobs = {"liquity_v1": lambda: f_liquity_v1(conn), "liquity_v2": lambda: f_liquity_v2(conn), "maker_dog": lambda: f_maker(conn),
            "fraxlend": lambda: f_fraxlend(conn), "silo_v2": lambda: f_silo_v2(conn, dl), "venus": lambda: f_venus(conn, dl),
            "gearbox_v3": lambda: f_gearbox(conn, dl), "curve": lambda: f_curve(conn, dl), "gmx": lambda: f_gmx(conn, dl),
            "moonwell": lambda: f_compforks(conn, dl), "radiant": lambda: f_aaveforks(conn, dl), "dolomite": lambda: f_dolomite(conn, dl)}

    def run(item):
        name, fn = item
        try:
            r = fn()
        except Exception as e:  # noqa: BLE001
            r = {"markets": [], "error": f"{type(e).__name__}: {str(e)[:200]}"}
        ms = r.get("markets", [])
        c = {}
        for m in ms:
            c[m["status"]] = c.get(m["status"], 0) + 1
        r["counts"] = {"markets": len(ms), "can": c.get("can", 0), "no_borrow": c.get("no_borrow", 0), "paused": c.get("paused", 0),
                       "infeasible": c.get("infeasible", 0), "unexplored": c.get("unexplored", 0),
                       "sub_markets_with_borrow_in_can": sum(m.get("sub_with_borrow") or 0 for m in ms if m["status"] == "can")}
        return name, r

    with ThreadPoolExecutor(4) as ex:
        for name, r in ex.map(run, list(jobs.items())):
            fams[name] = r
    not_done = {
        "silo_v1": "SiloRepository の NewSilo の記録からの列挙と flashLiquidate の試算（呼び戻しを受ける契約の上書きが要る）は未実装",
        "ionic_midas": "Fuse 型の PoolDirectory の公式の番地を確かめていない。Comptroller は MarketListed の記録から compound_v2 として列挙に入っている",
        "granary": "公式の番地の一覧を確かめていない。プールは ReserveInitialized の記録から aave_v2 として列挙に入っている",
        "dolomite_proxy": "代理の契約経由の清算の試算は未実装（直接の入口は権限で止まる）",
        "gearbox_v3_1": "だれでも作れる市場の登録簿と、Ethereum 以外は未実装",
        "perps_other": "GMX 以外のパープは未実装",
    }
    return {"seconds": round(time.time() - t0), "families": fams, "not_finished": not_done}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    s1 = int(sys.argv[2]) if len(sys.argv) > 2 else P1_SEC
    s2 = int(sys.argv[3]) if len(sys.argv) > 3 else P2_SEC
    conn, chains = load("conn.json", {}), load("chains.json", {})
    out = load("liq_families.json", {}) or {}
    out["at"] = now()
    if mode in ("all", "part1"):
        out["part1"] = part1(conn, chains, s1)
    if mode in ("all", "part2"):
        out["part2"] = part2(conn, s2)
    p1, p2 = out.get("part1") or {}, out.get("part2") or {}
    ms = list(p1.get("markets", [])) + [m for f in p2.get("families", {}).values() for m in f.get("markets", [])]
    st = lambda s: sum(1 for m in ms if m["status"] == s)   # noqa: E731
    out.update({
        "read": len(ms), "candidates": len(ms), "examined": sum(1 for m in ms if not m.get("unexamined")), "can": st("can"),
        "cannot": st("no_borrow") + st("paused") + st("infeasible"), "cannot_detail": {"no_borrow": st("no_borrow"), "paused": st("paused"), "infeasible": st("infeasible")},
        "undetermined": st("unexplored") - sum(1 for m in ms if m.get("unexamined") and m["status"] == "unexplored"),
        "duplicate": st("duplicate"), "unexamined": sum(1 for m in ms if m.get("unexamined")),
        "evidence": [ev("official_spec", v[2], f"{k}：{v[1]}") for k, v in OFFICIAL.items()] +
                    [ev("official_spec", v[2], v[1]) for v in CUSTOM.values()] +
                    [ev("simulation", f"eth_call 清算の関数を関係ない送り主 {RANDOM} から（相手 {VICTIM} か実際の借り手）")],
        "rules": "can＝系統を読めた＋借入が 0 でない＋関係ない送り主から健全性の確認まで進む。paused＝公式の意味が確かめられた停止。infeasible＝権限で止まる。"
                 "意味を公式で確かめられない取り消しは unexplored のまま。enum_scan.json は読むだけ（書いていない）",
    })
    save("liq_families.json", out)
    if p1:
        print("第 1 部", p1["seconds"], "秒  前：未調査", p1["before"]["unexplored"], "→ 後：", p1["after"], " 系統が読めた unknown", p1["identified_from_unknown"])
        for g, t in p1["by_group"].items():
            print("  ", g, t)
    if p2:
        print("第 2 部", p2["seconds"], "秒")
        for name, f in p2["families"].items():
            print("  ", name, f["counts"], f.get("error") or f.get("note") or "")
    print({k: out[k] for k in ("read", "examined", "can", "cannot", "cannot_detail", "undetermined", "duplicate", "unexamined")})


if __name__ == "__main__":
    main()
