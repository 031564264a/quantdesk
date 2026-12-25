"""非 EVM の貸付・無期限で「清算を関係ない人が呼べるか」を、署名なし・資金なしの試算で確かめる。読むだけ（送らない・鍵を持たない）。

やり方（EVM の liq_scan.classify_sim と同じ考え方）：清算の関数を、関係ない送り主から、清算できない相手（借入の無い番地、または健全な借り手）に
対して試しに動かし、どこで止まるかを見る。健全性・対象の状態の確認で止まる＝権限の確認は通った（open）。権限で止まる＝denied。
公式の文書だけでは can にしない。can は「試算が健全性の確認まで進んだ」かつ「借入が今ある」ものだけ。

チェーンごとの試算の口（どれも署名なし）：
  Tron      … EVM 型の JSON-RPC の eth_call（Comptroller.liquidateBorrowAllowed を jToken の番地から）
  Starknet  … starknet_call（呼び主は 0x0。書き込みの関数もそのまま試せる）
  Sui       … GraphQL の simulateTransaction（送り主は鍵の無い番地。返すコインは試算のガスのコインから切り出す＝SUI だけ）
  Solana    … simulateTransaction（sigVerify=false）。手数料の払い手は鍵の無い PDA（市場の authority）、清算者は鍵の無い番地
  Cosmos    … POST /cosmos/tx/v1beta1/simulate（Injective。送り主は鍵の無いゼロ番地）
  NEAR      … view の呼び出ししか無い（書き込みの関数は試算の口が無い）→ 判定がつかない
  Aptos     … /transactions/simulate は手数料の残高が要る → 鍵の無い番地では手前で止まる → 判定がつかない

実行：cd coverage && python liq_nonevm.py        出力：data/coverage/liq_nonevm.json
"""
import base64
import hashlib
import json
import sys
import time

import requests

from common import UA, Evm, ROOT, ev, load, now, pad_addr, pad_int, save, word
from liq_scan import RANDOM, arr_addrs, classify_sim, u
from nonevm_scan import near_view

H = {**UA, "Content-Type": "application/json"}
VICTIM = "0x00000000000000000000000000000000c0ffee03"      # 借入の無い番地（清算の相手。健全性の確認で止まるはず）
S32 = "0x" + "00" * 28 + "c0ffee01"                         # 32 バイトの番地のチェーン（Sui）での関係ない送り主。鍵は無い
V32 = "0x" + "00" * 28 + "c0ffee03"
SPEC_FILE = ROOT / "coverage" / "seeds" / "nonevm_liq_spec.json"


def jget(url, timeout=40):
    r = requests.get(url, timeout=timeout, headers=UA)
    r.raise_for_status()
    return r.json()


def jpost(url, body, timeout=60):
    return requests.post(url, json=body, timeout=timeout, headers=H).json()


def base(name, chain, spec):
    s = spec.get(name) or {}
    return {"protocol": name, "chain": chain, "spec_verdict": s.get("verdict"), "spec_source": s.get("source"), "markets_read": None,
            "markets_with_borrow": None, "call": None, "raw": None, "permission": "unverified", "status": "undetermined", "reason": None,
            "markets": [], "evidence": [ev("official_spec", s.get("source"), s.get("detail"))] if s else []}


def decide(p):
    """permission と借入の数から status を決める（公式の文書だけでは can にしない）。"""
    if p["permission"] == "denied":
        p["status"], p["reason"] = "denied", "清算の関数が権限で止まる：" + str(p["raw"])[:160]
    elif p["permission"] != "open":
        p["status"] = "undetermined"
        p["reason"] = p["reason"] or ("試算で権限の有無がはっきりしない：" + str(p["raw"])[:160])
    elif not p["markets_with_borrow"]:
        p["status"], p["reason"] = "no_borrow", "関係ない送り主から健全性の確認まで進むが、借入が今は無い"
    else:
        p["status"] = "can"
        p["reason"] = p["reason"] or "関係ない送り主・署名なしの試算が健全性（対象の状態）の確認まで進んだ。借入がある"
    return p


# ---------- 1. JustLend（Tron・Compound v2 型） ----------

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58d(s, n):
    v = 0
    for ch in s:
        v = v * 58 + B58.index(ch)
    return v.to_bytes(n, "big")


def b58e(b):
    v, o = int.from_bytes(b, "big"), ""
    while v:
        v, r = divmod(v, 58)
        o = B58[r] + o
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + o


def tron_hex(t):
    b = b58d(t, 25)
    assert hashlib.sha256(hashlib.sha256(b[:21]).digest()).digest()[:4] == b[21:], "Tron の番地の検査が合わない"
    return "0x" + b[1:21].hex()


COMP_CODE = {0: ("open", "0 許可"), 3: ("open", "3 INSUFFICIENT_SHORTFALL（健全性の確認まで進んだ）"), 1: ("denied", "1 UNAUTHORIZED"),
             9: ("unclear", "9 MARKET_NOT_LISTED")}


def tron_u(evm, to, sig, *args, frm=None):
    """Tron の公開の口（鍵なし）は回数の制限が厳しい。応えが無いときは待ってやり直す。"""
    r = (None, "未実行")
    for i in range(5):
        r = u(evm, to, sig, *args, frm=frm)
        if r[0] is not None:
            return r
        time.sleep(3 * (i + 1))
    return r


def justlend(spec):
    p = base("JustLend", "tron", spec)
    unit_b58 = "TGjYzgCyPobsNS9n6WcbdLVR9dH7mWqFx7"       # 公式の文書 docs.justlend.org/developers/contracts_overview の Unitroller
    unit = tron_hex(unit_b58)
    url = "https://api.trongrid.io/jsonrpc"
    evm = Evm([url], timeout=12)
    ok, am = tron_u(evm, unit, "getAllMarkets()")
    if ok is not True or word(am, 1) is None:
        p["reason"] = "getAllMarkets を読めなかった：" + str(am)[:120]
        return p
    cts = arr_addrs(am)
    p["markets_read"] = len(cts)
    p["evidence"].append(ev("official_spec", "https://docs.justlend.org/developers/contracts_overview", f"Unitroller {unit_b58}＝{unit}"))
    bor, perms = [], []
    for c in cts:
        ok, tb = tron_u(evm, c, "totalBorrows()")
        tbv = word(tb, 0) if ok is True else None
        m = {"market": c, "total_borrows_raw": tbv, "status": "undetermined", "sim": None}
        if tbv:
            bor.append(c)
        # 清算の許可の関数を、jToken の番地から（Compound v2 は jToken が comptroller に聞く）。清算者＝関係ない番地、相手＝借入の無い番地
        time.sleep(0.4)
        ok, r = tron_u(evm, unit, "liquidateBorrowAllowed(address,address,address,address,uint256)", pad_addr(c), pad_addr(c), pad_addr(RANDOM),
                       pad_addr(VICTIM), pad_int(1), frm=c)
        if ok is True and word(r, 0) is not None:
            perm, sim = COMP_CODE.get(word(r, 0), ("unclear", f"コード {word(r, 0)}"))
        else:
            perm, sim = classify_sim(ok, r, "comp2")
        m["sim"], m["permission"] = sim, perm
        m["status"] = "denied" if perm == "denied" else "undetermined" if perm != "open" else "can" if tbv else "no_borrow"
        perms.append(perm)
        p["markets"].append(m)
        time.sleep(0.4)
    p["markets_with_borrow"] = len(bor)
    p["call"] = (f"eth_call（{url}）Unitroller {unit}.liquidateBorrowAllowed(jToken, jToken, 清算者={RANDOM}, 借り手={VICTIM}, 1) を from=jToken で、"
                 f"市場 {len(cts)} 個それぞれ")
    cnt = {k: perms.count(k) for k in set(perms)}
    p["raw"] = {"permission_counts": cnt, "sims": sorted({m["sim"] for m in p["markets"]})}
    p["permission"] = "denied" if cnt.get("denied") else "open" if cnt.get("open") else "unclear"
    p["evidence"] += [ev("onchain_state", f"eth_call {url} getAllMarkets / jToken.totalBorrows", {"markets": len(cts), "with_borrow": len(bor)}),
                      ev("simulation", p["call"], p["raw"])]
    decide(p)
    if p["status"] == "can":
        p["reason"] = (f"liquidateBorrowAllowed が関係ない清算者に対して {cnt.get('open', 0)}/{len(cts)} 市場で健全性の確認（コード 3）まで進んだ。"
                       f"借入のある市場 {len(bor)}")
    return p


# ---------- 2. Vesu（Starknet） ----------

def sn_keccak(name):
    from Crypto.Hash import keccak
    return hex(int(keccak.new(digest_bits=256, data=name.encode()).hexdigest(), 16) & ((1 << 250) - 1))


def felt_text(msg):
    """取り消しの文の中の felt を短い文字列に直す（例 0x6e6f742d... → not-undercollateralized）。"""
    out = []
    for w in str(msg).replace(",", " ").replace('"', " ").split():
        if w.startswith("0x") and 6 < len(w) <= 64:
            try:
                b = bytes.fromhex(w[2:].rjust(len(w[2:]) + len(w[2:]) % 2, "0"))
                if all(32 <= ch < 127 for ch in b):
                    out.append(b.decode())
            except ValueError:
                pass
    return out


VESU_HEALTH = ("not-undercollateralized", "not-liquidatable", "healthy")
VESU_DENY = ("caller", "not-owner", "unauthorized", "only", "not-allowed", "forbidden")


def vesu(spec):
    p = base("Vesu", "starknet", spec)
    url = "https://starknet-rpc.publicnode.com"
    pools = jget("https://api.vesu.xyz/pools")["data"]
    p["markets_read"] = len(pools)
    selq = sn_keccak("liquidate_position")
    perms = []
    for pl in pools:
        pairs = pl.get("pairs") or []
        debt = [x for x in pairs if int(x["totalDebt"]["value"]) > 0]
        m = {"market": pl["id"], "name": pl["name"], "version": pl.get("protocolVersion"), "deprecated": pl.get("isDeprecated"),
             "pairs": len(pairs), "pairs_with_debt": len(debt), "sim": None, "permission": "unverified", "status": "undetermined"}
        p["markets"].append(m)
        if not pairs:
            m["status"], m["reason"] = "no_borrow", "担保と借入の組が 1 つも無いプール（清算の対象が無い）"
            continue
        x = (debt or pairs)[0]
        if pl.get("protocolVersion") == "v1":      # v1：singleton.liquidate_position({pool_id, 担保, 借入, 相手, receive_as_shares, data=[最小の担保 u256, 返す額 u256]})
            to = pl["singletonContractAddress"]
            cd = [pl["id"], x["collateralAssetAddress"], x["debtAssetAddress"], "0xc0ffee03", "0x0", "0x4", "0x0", "0x0", "0x1", "0x0"]
        else:                                       # v2：プールの契約.liquidate_position({担保, 借入, 相手, 最小の担保 u256, 返す額 u256})
            to = pl["id"]
            cd = [x["collateralAssetAddress"], x["debtAssetAddress"], "0xc0ffee03", "0x0", "0x0", "0x1", "0x0"]
        try:
            j = jpost(url, {"jsonrpc": "2.0", "id": 1, "method": "starknet_call", "params": {
                "request": {"contract_address": to, "entry_point_selector": selq, "calldata": cd}, "block_id": "latest"}}, timeout=40)
        except Exception as e:  # noqa: BLE001
            m["sim"] = "接続の失敗：" + str(e)[:80]
            perms.append("unclear")
            continue
        if "result" in j:
            perm, sim = "open", "取り消されずに通った"
        else:
            txt = felt_text(json.dumps(j.get("error")))
            low = " ".join(txt).lower()
            sim = "取り消し：" + (", ".join(txt) or json.dumps(j.get("error"))[:140])
            perm = "open" if any(w in low for w in VESU_HEALTH) else "denied" if any(w in low for w in VESU_DENY) else "unclear"
        m["sim"], m["permission"], m["contract"] = sim, perm, to
        m["status"] = "denied" if perm == "denied" else "undetermined" if perm != "open" else "can" if debt else "no_borrow"
        perms.append(perm)
        time.sleep(0.2)
    p["markets_with_borrow"] = sum(1 for m in p["markets"] if m["pairs_with_debt"])
    cnt = {k: perms.count(k) for k in set(perms)}
    p["call"] = (f"starknet_call（{url}・呼び主は 0x0・署名なし）liquidate_position(担保, 借入, 相手=0xc0ffee03（借入なし）, 最小 0, 返す額 1)："
                 "v2 はプールの契約、v1 は singleton。プールごとに 1 組")
    p["raw"] = {"permission_counts": cnt, "sims": sorted({str(m["sim"]) for m in p["markets"] if m["sim"]})[:8]}
    p["permission"] = "denied" if cnt.get("denied") else "open" if cnt.get("open") else "unclear"
    p["evidence"] += [ev("onchain_state", "https://api.vesu.xyz/pools（プール・組・借入の額）",
                         {"pools": len(pools), "with_debt": p["markets_with_borrow"], "pairs_with_debt": sum(m["pairs_with_debt"] for m in p["markets"])}),
                      ev("simulation", p["call"], p["raw"])]
    decide(p)
    if p["status"] == "can":
        p["reason"] = (f"liquidate_position が {cnt.get('open', 0)} プールで not-undercollateralized（健全性の確認）まで進んだ。"
                       f"借入のあるプール {p['markets_with_borrow']}。can のプール {sum(1 for m in p['markets'] if m['status'] == 'can')}")
    return p


# ---------- 3. Burrow（NEAR） ----------

def burrow(spec):
    p = base("Burrow", "near", spec)
    acct = "contract.main.burrow.near"
    assets = near_view(acct, "get_assets_paged", {})
    p["markets_read"] = len(assets)
    p["markets_with_borrow"] = sum(1 for _, x in assets if int(x["borrowed"]["balance"]) > 0)
    p["evidence"].append(ev("onchain_state", f"NEAR RPC call_function {acct}.get_assets_paged",
                            {"assets": len(assets), "with_borrow": p["markets_with_borrow"]}))
    args = {"actions": [{"Liquidate": {"account_id": "nobody-c0ffee03.near", "in_assets": [], "out_assets": []}}]}
    try:
        near_view(acct, "execute", args)
        raw = "view の呼び出しが通った（想定外）"
    except Exception as e:  # noqa: BLE001
        raw = str(e)[:200]
    p["call"] = f"NEAR RPC query call_function（view）で {acct}.execute({json.dumps(args)})"
    p["raw"] = raw
    p["permission"] = "unclear"
    p["reason"] = ("NEAR の公開 RPC には署名なしで書き込みの関数を試す口が無い（query call_function は view だけ。入金 1 yoctoNEAR を付けられず、"
                   "清算の本体より手前で止まる。もう 1 つの入口 priceoracle.near の oracle_call は別の契約を呼ぶので view では動かない）：" + raw[:120])
    p["evidence"].append(ev("simulation", p["call"], raw))
    return decide(p)


# ---------- 4. NAVI・Scallop（Sui） ----------

SUI_GQL = "https://graphql.mainnet.sui.io/graphql"
SIM_Q = ("query($t:JSON!,$c:Boolean){ simulateTransaction(transaction:$t, checksEnabled:$c, doGasSelection:false){ effects{ status "
         "executionError{ abortCode message module{name} function{name} } } outputs{ returnValues{ value{ bcs } } } } }")


def gql(q, v=None):
    for i in range(3):
        try:
            j = jpost(SUI_GQL, {"query": q, "variables": v or {}}, timeout=60)
            if "errors" in j and not j.get("data"):
                raise RuntimeError(json.dumps(j["errors"])[:200])
            return j["data"]
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 + i)
    raise last


def pure(b):
    return {"kind": "PURE", "pure": base64.b64encode(b).decode()}


def obj(i):
    return {"objectId": i}


def inp(n):
    return {"kind": "INPUT", "input": n}


def sui_sim(inputs, cmds, checks=False):
    """署名なしの試算。checksEnabled=false だと試算用のガスのコインが付くので、そこから SUI を切り出せる。"""
    tx = {"sender": S32, "kind": {"programmableTransaction": {"inputs": inputs, "commands": cmds}}}
    r = gql(SIM_Q, {"t": tx, "c": checks})["simulateTransaction"]
    e = r["effects"]
    err = e.get("executionError") or {}
    return {"status": e["status"], "abort": int(err["abortCode"]) if err.get("abortCode") else None, "module": (err.get("module") or {}).get("name"),
            "function": (err.get("function") or {}).get("name"), "message": (err.get("message") or "")[:200]}, r.get("outputs")


def navi(spec):
    p = base("NAVI", "sui", spec)
    cfg = jget("https://open-api.naviprotocol.io/api/navi/config")["data"]
    pools = jget("https://open-api.naviprotocol.io/api/navi/pools")["data"]
    pkg = cfg["package"]
    p["markets_read"] = len(pools)
    p["markets_with_borrow"] = sum(1 for x in pools if float(x.get("totalBorrow") or 0) > 0)
    p["evidence"].append(ev("onchain_state", "https://open-api.naviprotocol.io/api/navi/pools（公式の API。資産ごとの totalBorrow）",
                            {"assets": len(pools), "with_borrow": p["markets_with_borrow"], "package": pkg}))
    # エラーの番号の意味を、契約の error モジュールの関数を試算で呼んで読む（文書に頼らない）
    fn = gql('query($p:SuiAddress!){ package(address:$p){ module(name:"error"){ functions(first:50){ nodes{name} } } } }', {"p": pkg})
    names = [n["name"] for n in fn["package"]["module"]["functions"]["nodes"]]
    _, outs = sui_sim([], [{"moveCall": {"package": pkg, "module": "error", "function": n, "typeArguments": [], "arguments": []}} for n in names])
    codes = {int.from_bytes(base64.b64decode(o["returnValues"][0]["value"]["bcs"]), "little"): n for n, o in zip(names, outs or [])}
    by = {x["id"]: x for x in pools}
    debt = by[0]                                   # 返す資産は SUI（試算のガスのコインから切り出せるのは SUI だけ）
    colls = [x for x in pools if x["id"] != 0 and float(x.get("totalSupply") or 0) > 0][:8]

    def run(victim, coll):
        inputs = [obj("0x6"), obj(cfg["priceOracle"]), obj(cfg["storage"]), pure(bytes([debt["id"]])), obj(debt["contract"]["pool"]),
                  pure(bytes([coll["id"]])), obj(coll["contract"]["pool"]), pure(bytes.fromhex(victim[2:].rjust(64, "0"))),
                  pure((1000).to_bytes(8, "little")), obj(cfg["incentiveV2"]), obj(cfg["incentiveV3"]), obj("0x5"), pure((1000).to_bytes(8, "little"))]
        cmds = [{"splitCoins": {"coin": {"kind": "GAS"}, "amounts": [inp(12)]}},
                {"moveCall": {"package": pkg, "module": "incentive_v3", "function": "entry_liquidation_v2",
                              "typeArguments": [debt["suiCoinType"], coll["suiCoinType"]],
                              "arguments": [inp(0), inp(1), inp(2), inp(3), inp(4), {"kind": "RESULT", "result": 0}, inp(5), inp(6), inp(7), inp(8),
                                            inp(9), inp(10), inp(11)]}}]
        r, _ = sui_sim(inputs, cmds)
        r["code_name"] = codes.get(r["abort"])
        return r

    sims = []
    r0 = run(V32, colls[0])
    sims.append({"victim": V32, "kind": "借入の無い番地", "collateral": colls[0]["token"]["symbol"], **r0})
    # 実際に SUI を借りている人（直近の BorrowEvent）にも同じ呼び出しをする：健全なら user_is_healthy で止まるはず
    borrower = None
    try:
        evs = gql('{ events(last:50, filter:{module:"%s::incentive_v3"}){ nodes{ contents{type{repr} json} } } }' % pkg)["events"]["nodes"]
        for e in reversed(evs):
            c = e["contents"]
            if c["type"]["repr"].endswith("::BorrowEvent") and int(c["json"].get("reserve", -1)) == 0:
                borrower = c["json"]["sender"]
                break
    except Exception as e:  # noqa: BLE001
        sims.append({"kind": "借り手の検索に失敗", "message": str(e)[:120]})
    if borrower:
        for coll in colls:
            r = run(borrower, coll)
            sims.append({"victim": borrower, "kind": "直近に SUI を借りた番地", "collateral": coll["token"]["symbol"], **r})
            if r["code_name"] != "user_have_no_collateral":
                break
    OPEN = {"user_have_no_loan", "user_is_healthy", "user_have_no_collateral", "ltv_is_not_enough"}
    DENY = {"not_liquidatable", "user_restricted", "not_owner", "invalid_user", "required_parent_account_cap"}
    names_seen = [s.get("code_name") for s in sims if "abort" in s]
    ok_all = [s.get("status") == "SUCCESS" for s in sims if "status" in s]
    p["permission"] = ("denied" if any(n in DENY for n in names_seen) else
                       "open" if any(n in OPEN for n in names_seen) or any(ok_all) else "unclear")
    p["call"] = (f"Sui GraphQL simulateTransaction（{SUI_GQL}・checksEnabled=false・送り主 {S32}・署名なし）："
                 f"SplitCoins(Gas,1000) → {pkg}::incentive_v3::entry_liquidation_v2<SUI, 担保>(…, 相手, 1000, …)")
    p["raw"] = {"sims": sims, "error_codes_read": {str(k): v for k, v in sorted(codes.items()) if 1500 <= k <= 1608}}
    p["evidence"].append(ev("simulation", p["call"], {"sims": sims}))
    p["markets"] = [{"market": f"返す資産 SUI（id 0）× 担保 {s.get('collateral')}", "victim": s.get("victim"), "sim": f"{s.get('abort')} {s.get('code_name')}",
                     "status": "can" if s.get("code_name") in OPEN else "undetermined"} for s in sims if "abort" in s]
    decide(p)
    if p["status"] == "can":
        other = sorted({n for n in names_seen if n and n not in OPEN})
        p["reason"] = ("関係ない送り主の清算が logic::execute_liquidate の対象の状態の確認（" + "・".join(sorted({n for n in names_seen if n in OPEN})) +
                       "）まで進んだ。" + (f"実在の借り手への試算は {'・'.join(other)}（値段が古い。値段の更新を付けていない）で止まり、健全性までは見ていない。" if other else "") + "試したのは返す資産が SUI の組だけ（他の資産は返すコインを試算で用意できない）。"
                       "契約には manage::set_designated_liquidators・set_protected_liquidation_users があり、運営が特定の借り手を守る設定はできる")
    return p


def scallop(spec):
    p = base("Scallop", "sui", spec)
    orig = "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"
    mk = jget("https://sdk.api.scallop.io/api/market/migrate")
    pools = mk.get("pools") or []
    p["markets_read"] = len(pools)
    p["markets_with_borrow"] = sum(1 for x in pools if float(x.get("borrowAmount") or 0) > 0)
    p["evidence"].append(ev("onchain_state", "https://sdk.api.scallop.io/api/market/migrate（公式の API。資産ごとの borrowAmount）",
                            {"assets": len(pools), "with_borrow": p["markets_with_borrow"], "collaterals": len(mk.get("collaterals") or [])}))
    pv = gql('{ packageVersions(address:"%s", last:1){ nodes{ address version } } }' % orig)["packageVersions"]["nodes"][-1]
    pkg = pv["address"]
    obs = [n["address"] for n in gql('{ objects(first:12, filter:{type:"%s::obligation::Obligation"}){ nodes{ address } } }' % orig)["objects"]["nodes"]]
    usdc = next((x["coinType"] for x in pools if x.get("coinName") == "usdc"), None)
    # 公式の文書（liquidation-function.md）の例に出ている共有オブジェクト
    ver, market = "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7", "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9"
    reg, xo = "0x200abe9bf19751cc566ae35aa58e2b7e4ff688fc1130f8d8909ea09bc137d668", "0x93d5bf0936b71eb27255941e532fac33b5a5c7759e377b4923af0a1359ad494f"
    sims, seen = [], set()
    for ob in obs:
        inputs = [obj(ver), obj(ob), obj(market), obj(reg), obj(xo), obj("0x6"), pure((1000).to_bytes(8, "little"))]
        cmds = [{"splitCoins": {"coin": {"kind": "GAS"}, "amounts": [inp(6)]}},
                {"moveCall": {"package": pkg, "module": "liquidate", "function": "liquidate_entry", "typeArguments": ["0x2::sui::SUI", usdc],
                              "arguments": [inp(0), inp(1), inp(2), {"kind": "RESULT", "result": 0}, inp(3), inp(4), inp(5)]}}]
        try:
            r, _ = sui_sim(inputs, cmds)
        except Exception as e:  # noqa: BLE001
            r = {"status": "ERR", "abort": None, "message": str(e)[:120]}
        sims.append({"obligation": ob, **r})
        seen.add(r.get("abort"))
        if 1537 in seen and len(sims) >= 3:
            break
        time.sleep(0.3)
    # 公式の文書：1537＝清算できる額が 0（健全）、770＝借入の報酬の預け入れで錠がかかっている（相手の状態。送り主の権限ではない）
    p["permission"] = "open" if (1537 in seen or any(s["status"] == "SUCCESS" for s in sims)) else "unclear"
    p["call"] = (f"Sui GraphQL simulateTransaction（{SUI_GQL}・checksEnabled=false・送り主 {S32}・署名なし）："
                 f"SplitCoins(Gas,1000) → {pkg}（版 {pv['version']}）::liquidate::liquidate_entry<SUI, USDC>(version, obligation, market, coin, registry, x_oracle, clock)。"
                 f"相手は実在の obligation {len(sims)} 個（値段の更新は付けていない）")
    p["raw"] = {"sims": sims, "codes": {"1537": "清算できる額が 0（健全）", "770": "obligation に錠（借入の報酬の預け入れ）"}}
    p["evidence"].append(ev("simulation", p["call"], {"sims": sims}))
    p["markets"] = [{"market": s["obligation"], "sim": f"{s.get('abort')} {s.get('module')}::{s.get('function')}",
                     "status": "can" if s.get("abort") == 1537 else "undetermined"} for s in sims]
    decide(p)
    if p["status"] == "can":
        p["reason"] = ("関係ない送り主の清算が liquidation_evaluator::calculate_liquidation_amounts の 1537（清算できる額が 0＝健全）まで進んだ。"
                       f"770（錠）で止まった obligation は {sum(1 for s in sims if s.get('abort') == 770)} 個（錠は相手の状態で、外すには別の手順が要る）")
    return p


# ---------- 5. Save・marginfi（Solana） ----------

SOL_RPC = "https://api.mainnet-beta.solana.com"


def sol(method, params):
    for i in range(4):
        try:
            r = requests.post(SOL_RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=90, headers=H)
            if r.status_code == 429:
                time.sleep(8 * (i + 1))
                continue
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:200])
            return j["result"]
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3)
    raise RuntimeError(f"Solana RPC {method}: {locals().get('last', '429')}")


def cu16(n):
    o = b""
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            o += bytes([b | 0x80])
        else:
            return o + bytes([b])


def sol_tx(payer, ixs, signers=()):
    """署名の欄がゼロの legacy 取引（試算専用。送れない）。ixs=[(program, [(key, writable)], data)]"""
    meta = {}

    def add(k, s, w):
        a = meta.setdefault(k, [False, False])
        a[0] |= s
        a[1] |= w
    add(payer, True, True)
    for prog, accs, _ in ixs:
        for k, w in accs:
            add(k, k in signers, w)
        add(prog, False, False)
    order = sorted(meta, key=lambda k: (k != payer, not meta[k][0], not meta[k][1]))
    ns = sum(1 for k in order if meta[k][0])
    ro_s = sum(1 for k in order if meta[k][0] and not meta[k][1])
    ro_u = sum(1 for k in order if not meta[k][0] and not meta[k][1])
    msg = bytes([ns, ro_s, ro_u]) + cu16(len(order)) + b"".join(b58d(k, 32) for k in order) + b"\0" * 32 + cu16(len(ixs))
    for prog, accs, data in ixs:
        msg += bytes([order.index(prog)]) + cu16(len(accs)) + bytes(order.index(k) for k, _ in accs) + cu16(len(data)) + data
    return base64.b64encode(cu16(ns) + b"\0" * 64 * ns + msg).decode()


def save_fi(spec):
    p = base("Save（旧 Solend）", "solana", spec)
    prog, token = "So1endDq2YkqhipRh3WViPa8hdiSpxWy6z3Z6tMCpAo", "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
    cfg = jget("https://api.save.finance/v1/markets/configs?scope=all&deployment=production")
    reserves = [(m, r) for m in cfg for r in m["reserves"]]
    p["markets_read"] = len(reserves)
    # reserve の口座の借入の額（liquidity.borrowed_amount_wads：179 バイト目から 16 バイト）をチェーンから読む
    with_b, read = set(), 0
    for i in range(0, len(reserves), 100):
        part = [r["address"] for _, r in reserves[i:i + 100]]
        try:
            vals = sol("getMultipleAccounts", [part, {"encoding": "base64", "dataSlice": {"offset": 179, "length": 16}}])["value"]
        except Exception:  # noqa: BLE001
            continue
        for a, v in zip(part, vals):
            if v:
                read += 1
                if int.from_bytes(base64.b64decode(v["data"][0]), "little") > 0:
                    with_b.add(a)
        time.sleep(1.0)
    p["markets_with_borrow"] = len(with_b)
    p["evidence"].append(ev("onchain_state", f"{SOL_RPC} getMultipleAccounts（reserve の borrowed_amount_wads）＋ https://api.save.finance/v1/markets/configs",
                            {"lending_markets": len(cfg), "reserves": len(reserves), "reserves_read_onchain": read, "with_borrow": len(with_b)}))
    main = next(m for m in cfg if m.get("isPrimary"))
    mkt, auth = main["address"], main["authorityAddress"]      # authority は PDA（鍵が無い）。system の口座で SOL を持つので、試算の手数料の払い手に使う
    res = {r["address"]: r for r in main["reserves"]}
    liq = b58e(hashlib.sha256(b"coverage-audit liquidator (no key)").digest())     # 清算者：ハッシュから作った番地（鍵は無い）
    good = {"SOL", "USDC", "USDT"}                              # オラクルが動いている資産の組だけ（古いオラクルの reserve は更新の命令で止まる）
    obs = [a["pubkey"] for a in sol("getProgramAccounts", [prog, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}, "filters": [
        {"dataSize": 1300}, {"memcmp": {"offset": 10, "bytes": mkt}}, {"memcmp": {"offset": 202, "bytes": b58e(bytes([1, 1]))}}]}])]
    p["obligations_1dep_1bor_main"] = len(obs)

    def refresh(r):
        accs = [(r["address"], True), (r["pythOracle"], False), (r["switchboardOracle"], False)]
        if r.get("extraOracle") and r["extraOracle"] != "1" * 32:
            accs.append((r["extraOracle"], False))
        return (prog, accs, bytes([3]))

    sims = []
    for i in range(0, min(len(obs), 800), 100):
        if len(sims) >= 3:
            break
        vals = sol("getMultipleAccounts", [obs[i:i + 100], {"encoding": "base64"}])["value"]
        time.sleep(1.0)
        for ob, a in zip(obs[i:i + 100], vals):
            d = base64.b64decode(a["data"][0])
            dep, bor = b58e(d[204:236]), b58e(d[292:324])
            bw = int.from_bytes(d[340:356], "little")
            if not (dep in res and bor in res and bw > 0 and dep != bor):
                continue
            if res[dep]["liquidityToken"]["symbol"] not in good or res[bor]["liquidityToken"]["symbol"] not in good:
                continue
            rr, wr = res[bor], res[dep]
            ixs = [refresh(rr), refresh(wr), (prog, [(ob, True), (dep, False), (bor, False)], bytes([7])),
                   (prog, [(liq, True), (liq, True), (liq, True), (rr["address"], True), (rr["liquidityAddress"], True), (wr["address"], True),
                           (wr["collateralMintAddress"], True), (wr["collateralSupplyAddress"], True), (wr["liquidityAddress"], True),
                           (wr["liquidityFeeReceiverAddress"], True), (ob, True), (mkt, False), (auth, False), (liq, False), (token, False)],
                    bytes([17]) + (1).to_bytes(8, "little"))]
            try:
                v = sol("simulateTransaction", [sol_tx(auth, ixs, signers=(liq,)), {
                    "encoding": "base64", "sigVerify": False, "replaceRecentBlockhash": True, "commitment": "processed"}])["value"]
            except Exception as e:  # noqa: BLE001
                v = {"err": "RPC:" + str(e)[:100], "logs": []}
            logs = [x for x in (v.get("logs") or []) if x.startswith("Program log:")][-3:]
            sims.append({"obligation": ob, "deposit": wr["liquidityToken"]["symbol"], "borrow": rr["liquidityToken"]["symbol"],
                         "borrowed": bw / 1e18, "err": v.get("err"), "logs": logs})
            time.sleep(1.0)
            if len(sims) >= 3:
                break
    txt = json.dumps(sims).lower()
    healthy = any(isinstance(s["err"], dict) and s["err"].get("InstructionError", [0, 0])[0] == 3
                  and s["err"]["InstructionError"][1] == {"Custom": 29} for s in sims)     # 29＝LendingError::ObligationHealthy
    p["permission"] = "open" if healthy or any(s["err"] is None for s in sims) else "denied" if "invalid signer" in txt or "unauthorized" in txt else "unclear"
    p["call"] = (f"simulateTransaction（{SOL_RPC}・sigVerify=false・replaceRecentBlockhash）：RefreshReserve×2 → RefreshObligation → "
                 f"LiquidateObligationAndRedeemReserveCollateral(1)。清算者 {liq}（鍵なし）、手数料の払い手 {auth}（市場の authority の PDA・鍵なし）、"
                 f"相手は main 市場の実在の obligation {len(sims)} 個")
    p["raw"] = {"sims": sims}
    p["evidence"].append(ev("simulation", p["call"], {"sims": sims}))
    p["markets"] = [{"market": f"main {mkt}：obligation {s['obligation']}（預け {s['deposit']}・借り {s['borrow']}）", "sim": json.dumps(s["err"]) + " " + " / ".join(s["logs"][-1:]),
                     "status": "can" if isinstance(s["err"], dict) and s["err"].get("InstructionError", [0, 0])[1] == {"Custom": 29} else "undetermined"} for s in sims]
    decide(p)
    if p["status"] == "can":
        p["reason"] = (f"鍵の無い清算者からの清算の命令が ObligationHealthy（Custom 29「Cannot liquidate healthy obligations」）まで進んだ。"
                       f"試算したのは main 市場だけ（全 {len(cfg)} 市場は同じプログラム。ほかの {len(cfg) - 1} 市場は未試算）")
    p["unexamined_lending_markets"] = len(cfg) - 1
    return p


def marginfi(spec):
    p = base("marginfi（P0）", "solana", spec)
    p["status"], p["permission"] = "undetermined", "unverified"
    p["reason"] = ("試算していない：lending_account_liquidate は清算者自身の marginfi の口座（authority＝署名者）が要る。鍵の無い送り主で試すには、"
                   "同じ取引で口座を作り、銀行・オラクル・相手の残高の口座を全部並べる必要があり、今回は組み立てていない")
    return p


# ---------- 6. Injective・Umee（Cosmos） ----------

def pb(n, b):
    return cu16(n << 3 | 2) + cu16(len(b)) + b


def pbv(n, v):
    return cu16(n << 3) + cu16(v)


def cosmos_tx(type_url, msg):
    """署名の無い Tx（protobuf を手で組む）。simulate 専用。"""
    body = pb(1, pb(1, type_url.encode()) + pb(2, msg))
    auth = pb(1, pb(2, pb(1, pbv(1, 1)))) + pb(2, pbv(2, 2_000_000))
    return base64.b64encode(pb(1, body) + pb(2, auth) + pb(3, b"")).decode()


def injective(spec):
    p = base("Injective（無期限）", "cosmos:injective-1", spec)
    lcd = "https://injective-rest.publicnode.com"       # sentry.lcd.injective.network・lcd.injective.network は simulate の応答が途中で切れる
    sender = "inj1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqe2hm49"   # ゼロ番地（鍵は無い。チェーン上に口座として在り sequence 0）
    markets = jget(lcd + "/injective/exchange/v1beta1/derivative/markets", timeout=60).get("markets") or []
    pos = jget(lcd + "/injective/exchange/v1beta1/positions", timeout=90).get("state") or []
    first = {}
    for x in pos:
        first.setdefault(x["market_id"], x)
    p["markets_read"] = len(markets)
    p["markets_with_borrow"] = len(first)
    p["evidence"].append(ev("onchain_state", f"{lcd}/injective/exchange/v1beta1/derivative/markets・/positions",
                            {"derivative_markets": len(markets), "positions": len(pos), "markets_with_position": len(first)}))
    name = {m["market"]["market_id"]: m["market"]["ticker"] for m in markets if m.get("market")}
    perms = []
    old = {m["market"]: m for m in ((PREV.get(p["protocol"]) or {}).get("markets") or []) if m.get("permission") in ("open", "denied")}
    for m in old.values():                           # 前の回で判定のついた市場はそのまま残す（読み直しの失敗で消さない）
        if "no liquidity on the orderbook" in str(m.get("sim")).lower():
            m["permission"], m["status"] = "open", "can"
        p["markets"].append(m)
        perms.append(m["permission"])
    cap, t_end = 400, time.time() + 16 * 60          # 1 件 4〜6 秒。16 分で切り、残りは未調査として数える
    for mid, x in list(first.items())[:cap]:
        if mid in old:
            continue
        if time.time() > t_end:
            break
        msg = pb(1, sender.encode()) + pb(2, x["subaccount_id"].encode()) + pb(3, mid.encode())
        try:
            r = requests.post(lcd + "/cosmos/tx/v1beta1/simulate", json={"tx_bytes": cosmos_tx("/injective.exchange.v1beta1.MsgLiquidatePosition", msg)},
                              timeout=40, headers=H)
            j = r.json()
            raw = j.get("message") or ("通った：gas_used " + str((j.get("gas_info") or {}).get("gas_used")))
        except Exception as e:  # noqa: BLE001
            raw = "接続の失敗：" + str(e)[:80]
        raw = raw.split(" [/")[0][:220]
        low = raw.lower()
        perm = ("open" if "not liquidable" in low or "no liquidity on the orderbook" in low or low.startswith("通った") else
                "denied" if any(w in low for w in ("unauthorized", "not authorized", "permission", "not allowed")) else "unclear")
        perms.append(perm)
        p["markets"].append({"market": mid, "ticker": name.get(mid), "subaccount": x["subaccount_id"], "sim": raw, "permission": perm,
                             "status": "can" if perm == "open" else "denied" if perm == "denied" else "undetermined"})
        time.sleep(0.25)
    cnt = {k: perms.count(k) for k in set(perms)}
    p["markets_unexamined"] = len(first) - len(perms)
    p["liquidable_now_no_orderbook"] = sum(1 for m in p["markets"] if "no liquidity on the orderbook" in m["sim"].lower())
    p["permission"] = "denied" if cnt.get("denied") else "open" if cnt.get("open") else "unclear"
    p["call"] = (f"POST {lcd}/cosmos/tx/v1beta1/simulate（署名なし・送り主 {sender}）：/injective.exchange.v1beta1.MsgLiquidatePosition"
                 "{sender, subaccount_id, market_id}。相手は建玉のある市場ごとに実在の建玉 1 つ")
    p["raw"] = {"permission_counts": cnt, "examples": [m["sim"] for m in p["markets"][:3]],
                "unclear_examples": [m["sim"] for m in p["markets"] if m["permission"] == "unclear"][:5]}
    p["evidence"].append(ev("simulation", p["call"], p["raw"]))
    decide(p)
    if p["status"] == "can":
        p["reason"] = (f"MsgLiquidatePosition が関係ない送り主から {cnt.get('open', 0)}/{len(perms)} 市場で「position not liquidable」（清算の値段の確認）まで進んだ。"
                       f"未試算の市場 {p['markets_unexamined']}。「no liquidity on the orderbook」（清算の実行まで進み、板に相手が無い）は {p['liquidable_now_no_orderbook']} 件。"
                       "実際の清算には建玉を引き受ける証拠金が要る")
    return p


def umee(spec):
    p = base("Umee / UX", "cosmos", spec)
    tried = []
    try:
        reg = jget("https://raw.githubusercontent.com/cosmos/chain-registry/master/umee/chain.json", timeout=30)
        p["chain_registry_status"] = reg.get("status")
        urls = [a["address"] for a in reg.get("apis", {}).get("rest", [])][:6]
    except Exception as e:  # noqa: BLE001
        urls, p["chain_registry_status"] = ["https://umee-api.polkachu.com", "https://umee-rest.publicnode.com"], "読めない：" + str(e)[:60]
    alive = None
    for url in urls:
        try:
            j = requests.get(url.rstrip("/") + "/cosmos/base/tendermint/v1beta1/blocks/latest", timeout=12, headers=UA).json()
            t = j["block"]["header"]["time"]
            tried.append({"url": url, "latest_block_time": t})
            alive = alive or url
        except Exception as e:  # noqa: BLE001
            tried.append({"url": url, "error": type(e).__name__})
    p["call"] = "GET {rest}/cosmos/base/tendermint/v1beta1/blocks/latest（chain-registry の接続先 %d 個）" % len(urls)
    p["raw"] = {"endpoints": tried}
    p["reason"] = (f"chain-registry の status が {p['chain_registry_status']}。公開の接続先 {len(urls)} 個のうち応えたのは {sum(1 for t in tried if 'latest_block_time' in t)} 個。"
                   "試算の口に届かないので MsgLiquidate を試せない")
    p["evidence"].append(ev("conn_test", "https://raw.githubusercontent.com/cosmos/chain-registry/master/umee/chain.json", p["raw"]))
    return p


# ---------- 7. Echelon（Aptos） ----------

def ed_valid(b):
    """32 バイトが ed25519 の点として読めるか（Aptos の API は読めない公開鍵を断る）。"""
    q = 2 ** 255 - 19
    dd = (-121665 * pow(121666, -1, q)) % q
    y = int.from_bytes(b, "little") & ((1 << 255) - 1)
    if y >= q:
        return False
    x2 = (y * y - 1) * pow(dd * y * y + 1, -1, q) % q
    return x2 == 0 or pow(x2, (q - 1) // 2, q) == 1


def echelon(spec):
    p = base("Echelon", "aptos", spec)
    api = "https://api.mainnet.aptoslabs.com/v1"
    pkg = "0xc6bc659f1649553c1a3fa05d9727433dc03843baac29473c817d06d39e7621ba"

    def view(fn, args):
        for k in range(3):                          # 鍵なしの口は回数の制限がある。断られたら待ってやり直す
            try:
                j = jpost(api + "/view", {"function": f"{pkg}::lending::{fn}", "type_arguments": [], "arguments": args}, timeout=30)
                if isinstance(j, list):
                    return j
            except Exception:  # noqa: BLE001
                pass
            time.sleep(5 * (k + 1))
        raise RuntimeError("view を読めない：" + fn)

    ms = [m["inner"] for m in view("market_objects", [])[0]]
    p["markets_read"] = len(ms)
    wb, paused, coin_mk = 0, 0, []
    t_end = time.time() + 5 * 60                    # 市場の読みは 5 分まで。読めなかった市場は markets_unread に数える
    for m in ms:
        if time.time() > t_end:
            p["markets"].append({"market": m, "total_liability_raw": None, "liquidation_paused": None, "status": "undetermined", "reason": "時間切れで読んでいない"})
            continue
        try:
            tl = int(view("market_total_liability", [m])[0])
            pz = bool(view("liquidation_paused", [m])[0])
            is_coin = bool(view("market_is_coin", [m])[0])
        except Exception:  # noqa: BLE001
            tl, pz, is_coin = None, None, None
        wb += 1 if tl else 0
        paused += 1 if pz else 0
        if is_coin:
            coin_mk.append(m)
        p["markets"].append({"market": m, "total_liability_raw": tl, "liquidation_paused": pz, "status": "undetermined"})
        time.sleep(0.5)
    p["markets_unread"] = sum(1 for m in p["markets"] if m["total_liability_raw"] is None)
    p["markets_with_borrow"] = wb
    p["evidence"].append(ev("onchain_state", f"{api}/view {pkg}::lending::market_objects / market_total_liability / liquidation_paused",
                            {"markets": len(ms), "with_borrow": wb, "liquidation_paused": paused}))
    # 送り主：ハッシュから作った公開鍵（対応する秘密鍵はだれも知らない）の番地。残高は無い
    i = 0
    while True:
        pub = hashlib.sha256(b"coverage-audit unrelated sender (no private key) %d" % i).digest()
        if ed_valid(pub):
            break
        i += 1
    addr = "0x" + hashlib.sha3_256(pub + b"\x00").hexdigest()
    apt = "0x761a97787fa8b3ae0cef91ebc2d96e56cc539df5bc88dadabee98ae00363a831"       # 公式の文書に載っている APT の市場
    usdc = "0xa9c51ca3bcd93978d0c4aada7c4cf47c0791caced3cdc4e15f2c8e0797d1f93c"
    body = {"sender": addr, "sequence_number": "0", "max_gas_amount": "200000", "gas_unit_price": "100",
            "expiration_timestamp_secs": str(int(time.time()) + 600),
            "payload": {"type": "entry_function_payload", "function": f"{pkg}::scripts::liquidate", "type_arguments": ["0x1::aptos_coin::AptosCoin"],
                        "arguments": [V32, apt, usdc, "1", "0"]},
            "signature": {"type": "ed25519_signature", "public_key": "0x" + pub.hex(), "signature": "0x" + "00" * 64}}
    try:
        j = jpost(api + "/transactions/simulate", body, timeout=40)
        j = j[0] if isinstance(j, list) else j
        raw = j.get("vm_status") or json.dumps(j)[:200]
    except Exception as e:  # noqa: BLE001
        raw = "接続の失敗：" + str(e)[:100]
    p["call"] = (f"POST {api}/transactions/simulate（署名はゼロ・送り主 {addr}＝鍵の無い番地）：{pkg}::scripts::liquidate<AptosCoin>"
                 f"(相手 {V32}, APT の市場, USDC の市場, 1, 0)")
    p["raw"] = raw
    low = str(raw).lower()
    if "insufficient_balance_for_transaction_fee" in low:
        p["permission"] = "unclear"
        p["reason"] = ("Aptos の simulate は送り主に手数料の残高が要り、鍵の無い番地では清算の本体より手前（INSUFFICIENT_BALANCE_FOR_TRANSACTION_FEE）で止まる。"
                       "残高のある他人の口座の公開鍵を借りれば進むが、それはしていない。手数料の肩代わり（fee payer 0x0）も INVALID_AUTH_KEY で通らない")
    elif "move abort" in low or "abort" in low:
        p["permission"] = "denied" if any(w in low for w in ("unauthorized", "not_authorized", "permission", "eperm")) else "unclear"
        p["reason"] = "清算の関数の中で止まったが、理由を権限か健全性か読み分けられない：" + str(raw)[:160]
    p["evidence"].append(ev("simulation", p["call"], raw))
    return decide(p)


# ---------- まとめ ----------

# ====================== 2 回目（残りのプロトコル） ======================

PREV = {}            # 前の結果（protocol → dict）。main が入れる
DETERMINED = ("can", "denied", "cannot", "no_borrow")


def static_cannot(name):
    """公式の文書が「プロトコルだけが清算する」と書いている物：試算なしで cannot（根拠は official_spec）。"""
    def fn(spec):
        p = base(name, (spec.get(name) or {}).get("chain"), spec)
        p["permission"], p["status"] = "denied", "cannot"
        p["call"] = "試算なし（外から呼ぶ清算の関数が無い）"
        p["reason"] = "公式の文書：清算はプロトコル自身が行い、外の人が呼ぶ清算の入口が無い（" + str((spec.get(name) or {}).get("detail")) + "）"
        return p
    return fn


def static_undetermined(name, reason, extra=None):
    def fn(spec):
        p = base(name, (spec.get(name) or {}).get("chain"), spec)
        p["status"], p["reason"] = "undetermined", reason
        for e in extra or []:
            p["evidence"].append(e)
        return p
    return fn


# ---------- Cosmos の共通（bech32・複数メッセージの Tx・CosmWasm） ----------

B32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def bech32(hrp, data):
    def polymod(v):
        g, c = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3], 1
        for x in v:
            b = c >> 25
            c = (c & 0x1ffffff) << 5 ^ x
            for i in range(5):
                c ^= g[i] if (b >> i) & 1 else 0
        return c
    acc, bits, d = 0, 0, []
    for b in data:
        acc, bits = acc << 8 | b, bits + 8
        while bits >= 5:
            bits -= 5
            d.append(acc >> bits & 31)
    if bits:
        d.append(acc << (5 - bits) & 31)
    e = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]
    pm = polymod(e + d + [0] * 6) ^ 1
    return hrp + "1" + "".join(B32[x] for x in d + [(pm >> 5 * (5 - i)) & 31 for i in range(6)])


def zero_addr(hrp):
    """ゼロ番地（20 バイトの 0）。鍵は無い。多くのチェーンで口座として在り（sequence 0）、焼かれたお金を持っている。"""
    return bech32(hrp, bytes(20))


def dummy_addr(hrp):
    return bech32(hrp, bytes(16) + bytes.fromhex("c0ffee03"))


def cosmos_tx_multi(msgs):
    body = b"".join(pb(1, pb(1, t.encode()) + pb(2, m)) for t, m in msgs)
    auth = pb(1, pb(2, pb(1, pbv(1, 1)))) + pb(2, pbv(2, 5_000_000))
    return base64.b64encode(pb(1, body) + pb(2, auth) + pb(3, b"")).decode()


def wasm_msg(sender, contract, msg, funds=()):
    m = pb(1, sender.encode()) + pb(2, contract.encode()) + pb(3, json.dumps(msg).encode())
    m += b"".join(pb(5, pb(1, d.encode()) + pb(2, str(a).encode())) for d, a in funds)
    return ("/cosmwasm.wasm.v1.MsgExecuteContract", m)


def as_list(x):
    return [x] if isinstance(x, str) else list(x or [])


def cosmos_sim(rests, msgs):
    """署名なしの simulate。接続先を順に試す。返り値 (文, 使った接続先)。"""
    last = "接続先なし"
    for url in as_list(rests):
        try:
            r = requests.post(url.rstrip("/") + "/cosmos/tx/v1beta1/simulate", json={"tx_bytes": cosmos_tx_multi(msgs)}, timeout=40, headers=H)
            j = r.json()
        except Exception as e:  # noqa: BLE001
            last = "接続の失敗：" + type(e).__name__
            continue
        if "gas_info" in j and not j.get("message"):
            return "通った：gas_used " + str((j.get("gas_info") or {}).get("gas_used")), url
        msg = str(j.get("message") or j)
        if "runtime error" in msg or "Not Implemented" in msg or "not found: unknown request" in msg:
            last = "接続先の失敗：" + msg[:80]
            continue
        msg = msg.replace("failed to execute message; ", "").split(": execute wasm contract failed")[0].split(" [CosmWasm/")[0].split(" [kava-labs")[0].split(" [cosmos/")[0]
        return msg[:300], url
    return last, None


def cw_query(rests, contract, msg):
    q = base64.b64encode(json.dumps(msg).encode()).decode()
    for url in as_list(rests):
        try:
            j = requests.get(f"{url.rstrip('/')}/cosmwasm/wasm/v1/contract/{contract}/smart/{q}", timeout=30, headers=UA).json()
            if "data" in j:
                return j["data"]
        except Exception:  # noqa: BLE001
            continue
    return None


def acct_exists(rests, addr):
    for url in as_list(rests):
        try:
            j = requests.get(f"{url.rstrip('/')}/cosmos/auth/v1beta1/accounts/{addr}", timeout=20, headers=UA).json()
            if "account" in j:
                return True
            if j.get("code") == 5:
                return False
        except Exception:  # noqa: BLE001
            continue
    return None


def balances(rests, addr):
    for url in as_list(rests):
        try:
            j = requests.get(f"{url.rstrip('/')}/cosmos/bank/v1beta1/balances/{addr}?pagination.limit=500", timeout=30, headers=UA).json()
            if "balances" in j:
                return {b["denom"]: int(b["amount"]) for b in j["balances"]}
        except Exception:  # noqa: BLE001
            continue
    return {}


CW_OPEN = ("account is healthy", "not liquidatable", "safely collateralized", "not liquidat", "health", "no balance in specified collateral", "cannot liquidate", "not an available coin",
           "nothing to liquidate", "no debt", "solvent", "not unhealthy", "ltv", "collateral ratio", "within valid", "not below", "no collateral",
           "cannot be liquidated", "not undercollateralized")
CW_DENY = ("unauthorized", "not authorized", "permission", "only owner", "not owner", "not allowed", "whitelist", "sender is not", "forbidden",
           "not the owner", "access denied")


def cw_class(raw):
    low = str(raw).lower()
    if any(w in low for w in CW_DENY):
        return "denied"
    if low.startswith("通った") or any(w in low for w in CW_OPEN):
        return "open"
    return "unclear"


def has_borrow(o):
    """入れ子の中に、名前に debt・borrow・liabilit を含む 0 でない数があるか。"""
    if isinstance(o, dict):
        for k, v in o.items():
            if any(w in k.lower() for w in ("debt", "borrow", "liabilit")) and isinstance(v, (str, int)):
                try:
                    if float(v) > 0:
                        return True
                except ValueError:
                    pass
            if isinstance(v, (dict, list)) and has_borrow(v):
                return True
    elif isinstance(o, list):
        return any(has_borrow(x) for x in o)
    return False


REST_FIX = {"cosmos:injective-1": ["https://injective-rest.publicnode.com"],
            "cosmos:Oraichain": ["https://lcd.orai.io", "https://oraichain-rest.publicnode.com", "https://api.orai.io", "https://oraichain-api.kynraze.com"],
            "cosmos:osmosis-1": ["https://lcd.osmosis.zone", "https://osmosis-rest.publicnode.com"]}
QUERY_FIX = {"cosmos:osmosis-1": ["https://osmosis-rest.publicnode.com", "https://rest-osmosis.ecostake.com"]}


def cw_targets(prefixes):
    """data/coverage/sim_cosmwasm.json（先に作った一覧）から、型の名前が合う契約を取り出す。"""
    c = load("sim_cosmwasm.json") or {}
    out = []
    for key, ch in (c.get("chains") or {}).items():
        rest = REST_FIX.get(key) or as_list(ch.get("rest_used") or ch.get("rest"))
        for m in ch.get("markets") or []:
            t = m.get("type") or ""
            if any(t.startswith(x) for x in prefixes):
                out.append({"chain": key, "rest": rest, "qrest": QUERY_FIX.get(key) or rest, "type": t, "contract": m["contract"], "label": m.get("label")})
    return out


def cw_finish(p, call):
    perms = [m["permission"] for m in p["markets"] if m.get("permission") in ("open", "denied", "unclear")]
    cnt = {k: perms.count(k) for k in set(perms)}
    p["call"] = call
    p["raw"] = {"permission_counts": cnt, "sims": [{"market": m["market"], "sim": m.get("sim")} for m in p["markets"]][:40]}
    opn = [m for m in p["markets"] if m.get("permission") == "open"]
    p["permission"] = "open" if opn else "denied" if cnt.get("denied") else "unclear"
    p["evidence"].append(ev("simulation", call, p["raw"]))
    for m in p["markets"]:
        m["status"] = ("denied" if m.get("permission") == "denied" else "undetermined" if m.get("permission") != "open"
                       else "can" if m.get("with_borrow") else "no_borrow")
    p["markets_with_borrow"] = sum(1 for m in p["markets"] if m.get("with_borrow"))
    if any(m["status"] == "can" for m in p["markets"]):
        p["status"] = "can"
        p["reason"] = (f"契約 {len(p['markets'])} 個のうち can {sum(1 for m in p['markets'] if m['status'] == 'can')}・"
                       f"借入なし {sum(1 for m in p['markets'] if m['status'] == 'no_borrow')}・権限で止まる {cnt.get('denied', 0)}・"
                       f"判定がつかない {sum(1 for m in p['markets'] if m['status'] == 'undetermined')}。送り主はゼロ番地（鍵なし）")
    elif opn:
        p["status"], p["reason"] = "no_borrow", "関係ない送り主から対象の状態の確認まで進むが、借入が今は無い"
    elif cnt.get("denied"):
        p["status"], p["reason"] = "denied", "清算の入口が権限で止まる：" + str([m.get("sim") for m in p["markets"] if m.get("permission") == "denied"][:2])[:200]
    else:
        p["status"], p["reason"] = "undetermined", "試算で権限の有無がはっきりしない：" + str([m.get("sim") for m in p["markets"]][:3])[:240]
    return p


# ---------- Kava（CDP・Hard） ----------

KAVA = ["https://kava-rest.publicnode.com", "https://api.data.kava.io"]


def kget(path):
    for url in KAVA:
        try:
            return requests.get(url + path, timeout=40, headers=UA).json()
        except Exception:  # noqa: BLE001
            continue
    return {}


def kava_hard(spec):
    p = base("Kava Lend（Hard）", "cosmos:kava_2222-10", spec)
    z = zero_addr("kava")
    mm = (kget("/kava/hard/v1beta1/params").get("params") or {}).get("money_markets") or []
    tb = {c["denom"]: int(c["amount"]) for c in kget("/kava/hard/v1beta1/total-borrowed").get("borrowed_coins") or []}
    bs = kget("/kava/hard/v1beta1/borrows?pagination.limit=200").get("borrows") or []
    p["markets_read"] = len(mm)
    p["markets_with_borrow"] = sum(1 for m in mm if tb.get(m["denom"], 0) > 0)
    p["evidence"].append(ev("onchain_state", KAVA[0] + "/kava/hard/v1beta1/params・total-borrowed・borrows",
                            {"money_markets": len(mm), "with_borrow": p["markets_with_borrow"], "borrows_listed": len(bs)}))
    seen, sims = set(), []
    for b in bs:                                     # 借入の通貨ごとに実在の借り手 1 人を相手にする
        d = (b.get("amount") or [{}])[0].get("denom")
        if d in seen or not d:
            continue
        seen.add(d)
        raw, _ = cosmos_sim(KAVA, [("/kava.hard.v1beta1.MsgLiquidate", pb(1, z.encode()) + pb(2, b["borrower"].encode()))])
        sims.append({"market": d, "borrower": b["borrower"], "sim": raw, "permission": cw_class(raw), "with_borrow": tb.get(d, 0) > 0})
        time.sleep(0.3)
    p["markets"] = sims
    cw_finish(p, f"POST {KAVA[0]}/cosmos/tx/v1beta1/simulate（署名なし・送り主 {z}＝ゼロ番地）：/kava.hard.v1beta1.MsgLiquidate{{keeper, borrower}}。相手は借入の通貨ごとに実在の借り手 1 人")
    p["markets_with_borrow"] = sum(1 for m in mm if tb.get(m["denom"], 0) > 0)
    return p


def kava_cdp(spec):
    p = base("Kava CDP", "cosmos:kava_2222-10", spec)
    z = zero_addr("kava")
    cps = (kget("/kava/cdp/v1beta1/params").get("params") or {}).get("collateral_params") or []
    p["markets_read"] = len(cps)
    sims = []
    for cp in cps:
        ty = cp["type"]
        cd = kget(f"/kava/cdp/v1beta1/cdps?collateral_type={ty}&pagination.limit=1").get("cdps") or []
        m = {"market": ty, "with_borrow": bool(cd), "sim": None, "permission": "unverified"}
        if cd:
            raw, _ = cosmos_sim(KAVA, [("/kava.cdp.v1beta1.MsgLiquidate", pb(1, z.encode()) + pb(2, cd[0]["owner"].encode()) + pb(3, ty.encode()))])
            m.update({"borrower": cd[0]["owner"], "sim": raw, "permission": cw_class(raw)})
        else:
            m["reason"] = "この担保の型の CDP が今は無い"
        sims.append(m)
        time.sleep(0.3)
    p["markets"] = sims
    p["evidence"].append(ev("onchain_state", KAVA[0] + "/kava/cdp/v1beta1/params・cdps", {"collateral_types": len(cps), "with_cdp": sum(1 for m in sims if m["with_borrow"])}))
    return cw_finish(p, f"POST {KAVA[0]}/cosmos/tx/v1beta1/simulate（署名なし・送り主 {z}＝ゼロ番地）：/kava.cdp.v1beta1.MsgLiquidate{{keeper, borrower, collateral_type}}。相手は担保の型ごとに実在の CDP 1 つ")


# ---------- CosmWasm：Mars（red-bank・credit manager）・Neptune・moneymarket・Nolus ----------

def mars_red_bank(spec):
    p = base("Mars red-bank（CosmWasm）", "cosmos", spec)
    ts = cw_targets(("mars_types::red_bank", "perma_pod_types::red_bank"))
    p["markets_read"] = len(ts)
    for t in ts:
        hrp = t["contract"].split("1")[0]
        z, v = zero_addr(hrp), dummy_addr(hrp)
        m = {"market": f"{t['chain']}:{t['contract']}", "type": t["type"], "sim": None, "permission": "unverified", "with_borrow": False}
        p["markets"].append(m)
        mk = cw_query(t["qrest"], t["contract"], {"markets": {"limit": 30}}) or cw_query(t["qrest"], t["contract"], {"markets": {}})
        if isinstance(mk, list):
            m["assets"], m["assets_with_debt"] = len(mk), sum(1 for x in mk if int(float(x.get("debt_total_scaled") or 0)) > 0)
            m["with_borrow"] = m["assets_with_debt"] > 0
        if not acct_exists(t["rest"], z):
            m["sim"], m["permission"] = f"ゼロ番地 {z} がこのチェーンに口座として無い（simulate は送り主の口座が要る）", "unclear"
            continue
        bal = balances(t["rest"], z)
        denoms = [x["denom"] for x in mk] if isinstance(mk, list) else []
        pay = next((d for d in denoms if bal.get(d, 0) > 0), None)
        if not pay:
            m["sim"], m["permission"] = "ゼロ番地が、この市場で返せる通貨を持っていない（返す額を付けないと手前で止まる）", "unclear"
            continue
        coll = next((d for d in denoms if d != pay), pay)
        raw, used = cosmos_sim(t["rest"], [wasm_msg(z, t["contract"], {"liquidate": {"user": v, "collateral_denom": coll}}, [(pay, 1)])])
        m.update({"sim": raw, "permission": cw_class(raw), "rest": used, "sender": z, "funds": f"1{pay}"})
        time.sleep(0.4)
    return cw_finish(p, "POST {rest}/cosmos/tx/v1beta1/simulate（署名なし・送り主はゼロ番地）：MsgExecuteContract red-bank {liquidate:{user: 借入の無い番地, collateral_denom}}＋返す額 1 単位")


def mars_cm(spec):
    """Mars の Credit Manager：清算は自分の口座（NFT）の update_credit_account の中の liquidate。同じ取引で口座を作ってから呼ぶ。"""
    p = base("Mars", "cosmos:osmosis-1", spec)
    ts = cw_targets(("mars_types::credit_manager",))
    p["markets_read"] = len(ts)
    for t in ts:
        hrp = t["contract"].split("1")[0]
        z = zero_addr(hrp)
        m = {"market": f"{t['chain']}:{t['contract']}", "sim": None, "permission": "unverified", "with_borrow": False}
        p["markets"].append(m)
        cfg = cw_query(t["qrest"], t["contract"], {"config": {}}) or {}
        ds = cw_query(t["qrest"], t["contract"], {"all_debt_shares": {"limit": 10}}) or []
        m["with_borrow"] = bool(ds)
        nid = cw_query(t["qrest"], cfg.get("account_nft"), {"next_id": {}}) if cfg.get("account_nft") else None
        if not ds or nid is None or not acct_exists(t["rest"], z):
            m["sim"], m["permission"] = f"読めない（借入 {len(ds)} 件・次の口座の番号 {nid}・ゼロ番地の口座）", "unclear"
            continue
        raw = None
        for d in ds[:4]:                              # 相手は借入のある実在の口座。取り上げる担保は相手の預け入れから選ぶ
            pos = cw_query(t["qrest"], t["contract"], {"positions": {"account_id": d["account_id"]}}) or {}
            req = ({"deposit": pos["deposits"][0]["denom"]} if pos.get("deposits") else
                   {"lend": pos["lends"][0]["denom"]} if pos.get("lends") else None)
            if not req:
                continue
            msgs = [wasm_msg(z, t["contract"], {"create_credit_account": "default"}),
                    wasm_msg(z, t["contract"], {"update_credit_account": {"account_id": str(nid), "actions": [{"liquidate": {
                        "liquidatee_account_id": d["account_id"], "debt_coin": {"denom": d["denom"], "amount": "1"}, "request": req}}]}})]
            raw, used = cosmos_sim(t["rest"], msgs)
            m.update({"sim": raw, "permission": cw_class(raw), "rest": used, "liquidatee_account_id": d["account_id"], "request": req})
            time.sleep(0.4)
            if m["permission"] != "unclear":
                break
        if raw is None:
            m["sim"], m["permission"] = "相手の口座に預け入れが見つからない", "unclear"
    p = cw_finish(p, "POST {rest}/cosmos/tx/v1beta1/simulate（署名なし・送り主はゼロ番地）：① credit manager {create_credit_account} → "
                     "② {update_credit_account:{account_id: 今作った番号, actions:[{liquidate:{liquidatee_account_id: 実在の借り手, debt_coin, request}}]}}")
    stale = [m for m in p["markets"] if "stale" in str(m.get("sim")).lower() or "too old" in str(m.get("sim")).lower()]
    if p["status"] == "undetermined" and stale:
        p["reason"] = (f"口座を作る所（①）は通り、清算（②）は相手の健全性の計算の中でオラクルの値段が古い（stale）ために止まる：{len(stale)} 契約。"
                       "権限の取り消しは出ていないが、健全性の確認そのものまでは届いていない。値段が更新されない間は、だれも清算できない："
                       + str(stale[0].get("sim"))[-150:])
    return p


def neptune(spec):
    p = base("Neptune（CosmWasm）", "cosmos:injective-1", spec)
    ts = cw_targets(("neptune::market", "neptune_money_market::market"))
    p["markets_read"] = len(ts)
    for t in ts:
        z, v = zero_addr("inj"), dummy_addr("inj")
        m = {"market": f"{t['chain']}:{t['contract']}", "type": t["type"], "sim": None, "permission": "unverified", "with_borrow": False}
        p["markets"].append(m)
        mk = cw_query(t["qrest"], t["contract"], {"get_all_markets": {}})
        m["assets"] = len(mk) if isinstance(mk, list) else None
        m["with_borrow"] = has_borrow(mk)
        if t["type"].startswith("neptune::market"):
            target, idx = v, 0
            ac = cw_query(t["qrest"], t["contract"], {"get_all_accounts": {"limit": 30}})
            for a in ac if isinstance(ac, list) else []:
                try:
                    if any(int(d[1].get("shares") or 0) > 0 for d in a[1].get("debt_pool_accounts") or []):
                        target, idx = a[0][0], a[0][1]
                        m["target"] = "借入のある実在の口座"
                        break
                except Exception:  # noqa: BLE001
                    continue
            msg = {"liquidate": {"account_addr": target, "account_index": int(idx), "ask_assets": [], "offer_assets": []}}
        else:
            msg = {"liquidate": {"liquidation_operations": [], "tokens_sent": []}}
        raw, used = cosmos_sim(t["rest"], [wasm_msg(z, t["contract"], msg)])
        perm = cw_class(raw)
        if not msg["liquidate"].get("account_addr") and perm == "open":
            perm = "unclear"          # 相手も額も無い空の清算が通っただけ。健全性の確認まで進んだ証拠にならない
            m["reason"] = "空の指定の清算が通っただけで、健全性の確認までは見ていない"
        if "paused" in raw.lower():
            m["reason"] = "清算が止められている（契約の設定）。今はだれも清算できない"
        m.update({"sim": raw, "permission": perm, "rest": used, "msg": msg})
        time.sleep(0.4)
    return cw_finish(p, "POST {rest}/cosmos/tx/v1beta1/simulate（署名なし・送り主はゼロ番地）：MsgExecuteContract market {liquidate:{…}}"
                        "（新しい版は account_addr・account_index・ask_assets・offer_assets、古い版は liquidation_operations・tokens_sent。空の指定）")


def moneymarket(spec):
    p = base("moneymarket（Anchor 型・CosmWasm）", "cosmos", spec)
    ts = cw_targets(("moneymarket::overseer",))
    p["markets_read"] = len(ts)
    for t in ts:
        hrp = t["contract"].split("1")[0]
        z = zero_addr(hrp)
        m = {"market": f"{t['chain']}:{t['contract']}", "sim": None, "permission": "unverified", "with_borrow": False}
        p["markets"].append(m)
        cfg = cw_query(t["qrest"], t["contract"], {"config": {}}) or {}
        st = cw_query(t["qrest"], cfg.get("market_contract"), {"state": {}}) if cfg.get("market_contract") else None
        m["total_liabilities"] = (st or {}).get("total_liabilities")
        m["with_borrow"] = bool(st) and float((st or {}).get("total_liabilities") or 0) > 0
        ac = cw_query(t["qrest"], t["contract"], {"all_collaterals": {"limit": 5}}) or {}
        lst = ac.get("all_collaterals") or []
        target = lst[0]["borrower"] if lst else dummy_addr(hrp)
        if not acct_exists(t["rest"], z):
            m["sim"], m["permission"] = f"ゼロ番地 {z} の口座を確かめられない", "unclear"
            continue
        raw, used = cosmos_sim(t["rest"], [wasm_msg(z, t["contract"], {"liquidate_collateral": {"borrower": target}})])
        m.update({"sim": raw, "permission": cw_class(raw), "rest": used, "borrower": target})
        time.sleep(0.4)
    return cw_finish(p, "POST {rest}/cosmos/tx/v1beta1/simulate（署名なし・送り主はゼロ番地）：MsgExecuteContract overseer {liquidate_collateral:{borrower}}"
                        "（相手は all_collaterals の先頭の実在の借り手。無ければ借入の無い番地）")


def nolus(spec):
    """Nolus の lease：清算は lease 自身が price_alarm・time_alarm を受けて行う。外の人が開いている lease にそれを送れるかを見る。"""
    p = base("Nolus（CosmWasm）", "cosmos:pirin-1", spec)
    ts = cw_targets(("lease::api::query::QueryMsg",))
    p["markets_read"] = len(ts)
    z = zero_addr("nolus")
    states, opened = {}, []
    t_end = time.time() + 240
    for t in ts:
        if time.time() > t_end:
            break
        st = cw_query(t["qrest"], t["contract"], {"state": {}})
        k = next(iter(st), "?") if isinstance(st, dict) and st else "読めない"
        states[k] = states.get(k, 0) + 1
        if k == "opened":
            opened.append(t)
    if not opened:
        c = load("sim_cosmwasm.json") or {}
        codes = sorted({cid for x in c.get("lending_by_type") or [] if x.get("chain") == "cosmos:pirin-1" for cid in x.get("codes") or []}, reverse=True)
        rest = REST_FIX.get("cosmos:pirin-1") or ["https://lcd.nolus.network"]
        t_end, looked = time.time() + 300, 0
        for cid in codes:
            if time.time() > t_end or len(opened) >= 4:
                break
            try:
                cs = requests.get(f"{rest[0]}/cosmwasm/wasm/v1/code/{cid}/contracts?pagination.limit=15&pagination.reverse=true", timeout=30, headers=UA).json().get("contracts") or []
            except Exception:  # noqa: BLE001
                continue
            for a in cs:
                st = cw_query(rest, a, {"state": {}})
                looked += 1
                k = next(iter(st), "?") if isinstance(st, dict) and st else "読めない"
                states["新しいコード:" + k] = states.get("新しいコード:" + k, 0) + 1
                if k == "opened":
                    opened.append({"chain": "cosmos:pirin-1", "rest": rest, "qrest": rest, "contract": a})
                    if len(opened) >= 4:
                        break
        p["new_code_contracts_looked"] = looked
    p["lease_states"] = states
    p["evidence"].append(ev("onchain_state", "lease の {state:{}}（data/coverage/sim_cosmwasm.json の lease 契約）", states))
    for t in opened[:4]:
        m = {"market": f"{t['chain']}:{t['contract']}", "with_borrow": True, "sims": {}}
        for msg in ({"price_alarm": []}, {"time_alarm": {}}):
            raw, used = cosmos_sim(t["rest"], [wasm_msg(z, t["contract"], msg)])
            m["sims"][next(iter(msg))] = raw
            time.sleep(0.4)
        m["sim"] = json.dumps(m["sims"], ensure_ascii=False)
        cls = [cw_class(x) for x in m["sims"].values()]
        m["permission"] = "denied" if "denied" in cls else "open" if all(c == "open" for c in cls) else "unclear"
        p["markets"].append(m)
    if not opened:
        p["status"], p["reason"] = "undetermined", f"開いている lease が一覧に無い（状態の内訳 {states}）。閉じた lease は alarm を受けても何もしないので、試算の意味が無い"
        p["markets_with_borrow"] = 0
        return p
    p = cw_finish(p, f"POST {{rest}}/cosmos/tx/v1beta1/simulate（署名なし・送り主 {z}＝ゼロ番地）：開いている lease に {{price_alarm:[]}} と {{time_alarm:{{}}}}")
    p["markets_with_borrow"] = len(opened)
    if p["status"] == "denied":
        p["reason"] = ("開いている lease は、清算のきっかけ（price_alarm・time_alarm）を外の人から受け付けない（[Lease] [Access Control] Unauthorized access!）。"
                       "清算は lease 自身がオラクル・時計の契約からの知らせで行う。オラクル側の知らせの配り（dispatch）を外の人が呼べるかは試していない")
    return p


# ---------- Suilend（Sui） ----------

def suilend(spec):
    p = base("Suilend", "sui", spec)
    orig = "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf"
    lm = "0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1"       # main の LendingMarket（共有オブジェクト）
    pool = orig + "::suilend::MAIN_POOL"
    pyth = "0x55300367a2d40813727ccac4ecee977a39fb9cdb46f2e6b2c354b9798f5de2c0"     # refresh_reserve_price_pro_compatible が受け取る PriceInfoObject の型（関数の引数を読んだ）
    pkg = gql('{ packageVersions(address:"%s", last:1){ nodes{ address version } } }' % orig)["packageVersions"]["nodes"][-1]["address"]
    rs = gql('{ object(address:"%s"){ asMoveObject{ contents{ json } } } }' % lm)["object"]["asMoveObject"]["contents"]["json"]["reserves"]

    def cname(r):
        return r["coin_type"].get("name") if isinstance(r["coin_type"], dict) else r["coin_type"]

    def pid(r):
        return base64.b64decode(r["price_identifier"]["bytes"]).hex()
    idx = {cname(r): i for i, r in enumerate(rs)}
    p["markets_read"] = len(rs)
    p["markets_with_borrow"] = sum(1 for r in rs if int((r.get("borrowed_amount") or {}).get("value") or 0) > 0)
    p["evidence"].append(ev("onchain_state", f"{SUI_GQL} object {lm}（reserves の borrowed_amount）", {"reserves": len(rs), "with_borrow": p["markets_with_borrow"]}))
    # Pyth の値段のオブジェクト（feed id → object）を型で引く
    feed, cur = {}, None
    for _ in range(40):
        d = gql('{ objects(first:50%s, filter:{type:"%s::price_info::PriceInfoObject"}){ pageInfo{hasNextPage endCursor} nodes{ address asMoveObject{contents{json}} } } }'
                % ((', after:"%s"' % cur) if cur else "", pyth))["objects"]
        for n in d["nodes"]:
            try:
                b = n["asMoveObject"]["contents"]["json"]["price_info"]["price_feed"]["price_identifier"]["bytes"]
                feed[(base64.b64decode(b).hex() if isinstance(b, str) else bytes(b).hex())] = n["address"]
            except Exception:  # noqa: BLE001
                pass
        if not d["pageInfo"]["hasNextPage"]:
            break
        cur = d["pageInfo"]["endCursor"]
    p["pyth_price_objects_read"] = len(feed)
    # SUI を借りている obligation を直近のイベントから探す（返すコインは試算のガスから切り出した SUI だけ）
    found, cur = [], None
    t_end = time.time() + 240
    for _ in range(80):
        if time.time() > t_end:
            break
        d = gql('{ events(last:50%s, filter:{module:"%s::lending_market"}){ pageInfo{startCursor} nodes{ contents{type{repr} json} } } }'
                % ((', before:"%s"' % cur) if cur else "", pkg))["events"]
        cur = d["pageInfo"]["startCursor"]
        for e in d["nodes"]:
            if not e["contents"]["type"]["repr"].endswith("ObligationDataEvent"):
                continue
            j = e["contents"]["json"]
            g = lambda x: x["coin_type"]["name"] if isinstance(x["coin_type"], dict) else x["coin_type"]     # noqa: E731
            bs, ds = [g(b) for b in j.get("borrows", [])], [g(b) for b in j.get("deposits", [])]
            if ds and any(b.endswith("::sui::SUI") for b in bs) and all(c in idx and pid(rs[idx[c]]) in feed for c in bs + ds):
                if j["obligation_id"] not in [f[0] for f in found]:
                    found.append((j["obligation_id"], ds, bs))
        if len(found) >= 3 or not cur:
            break
    sims = []
    rfn = "refresh_reserve_price_pro_compatible"      # 今の版は古い refresh_reserve_price が 13 で止まる（実測）。pro_compatible の方を呼ぶ
    for ob, ds, bs in found[:3]:
        need, wd = sorted({idx[c] for c in ds + bs}), idx[ds[0]]
        inputs = [obj(lm), pure(bytes.fromhex(ob[2:].rjust(64, "0"))), pure((idx[next(b for b in bs if b.endswith("::sui::SUI"))]).to_bytes(8, "little")),
                  pure(wd.to_bytes(8, "little")), obj("0x6"), pure((1000).to_bytes(8, "little"))]
        cmds, om = [], {}
        for i in need:                                # 値段の更新（Pyth のオブジェクトに今載っている値を読ませる）
            o = feed[pid(rs[i])]
            if o not in om:
                inputs.append(obj(o))
                om[o] = len(inputs) - 1
            inputs.append(pure(i.to_bytes(8, "little")))
            cmds.append({"moveCall": {"package": pkg, "module": "lending_market", "function": rfn, "typeArguments": [pool],
                                      "arguments": [inp(0), inp(len(inputs) - 1), inp(4), inp(om[o])]}})
        n = len(cmds)
        cmds += [{"splitCoins": {"coin": {"kind": "GAS"}, "amounts": [inp(5)]}},
                 {"moveCall": {"package": pkg, "module": "lending_market", "function": "liquidate", "typeArguments": [pool, "0x2::sui::SUI", "0x" + ds[0]],
                               "arguments": [inp(0), inp(1), inp(2), inp(3), inp(4), {"kind": "RESULT", "result": n}]}}]
        try:
            r, _ = sui_sim(inputs, cmds)
        except Exception as e:  # noqa: BLE001
            r = {"status": "ERR", "abort": None, "module": None, "function": None, "message": str(e)[:160]}
        sims.append({"obligation": ob, "deposits": len(ds), "borrows": len(bs), **r})
        time.sleep(0.4)
    # obligation.move の定数（公式のコード）：0＝EObligationIsNotLiquidatable、9＝EOraclesAreStale
    opn = [s for s in sims if (s.get("module") == "obligation" and s.get("function") == "liquidate" and s.get("abort") == 0) or s.get("status") == "SUCCESS"]
    p["permission"] = "open" if opn else "unclear"
    p["call"] = (f"Sui GraphQL simulateTransaction（{SUI_GQL}・checksEnabled=false・送り主 {S32}・署名なし）：refresh_reserve_price_pro_compatible×n → SplitCoins(Gas,1000) → "
                 f"{pkg}::lending_market::liquidate<MAIN_POOL, SUI, 担保>(market, obligation_id, 返す reserve, 取る reserve, clock, &mut coin)。相手は SUI を借りている実在の obligation {len(sims)} 個")
    p["raw"] = {"sims": sims, "codes": {"obligation::liquidate 0": "EObligationIsNotLiquidatable（健全）", "9": "EOraclesAreStale（値段が古い）"}}
    p["evidence"] += [ev("simulation", p["call"], {"sims": sims}),
                      ev("official_spec", "https://github.com/solendprotocol/suilend/blob/mainnet/contracts/suilend/sources/obligation.move",
                         "エラーの定数。lending_market::liquidate には送り主の確認が無い（版・額・値段の古さ・健全性の確認だけ）")]
    p["markets"] = [{"market": s["obligation"], "sim": f"{s.get('abort')} {s.get('module')}::{s.get('function')} {'' if s.get('abort') is not None else s.get('message')}",
                     "status": "can" if s in opn else "undetermined"} for s in sims]
    decide(p)
    if p["status"] == "can":
        p["reason"] = "関係ない送り主の清算が obligation::liquidate の 0（EObligationIsNotLiquidatable＝健全）まで進んだ。試したのは返す資産が SUI の組だけ"
    elif p["status"] == "undetermined":
        p["reason"] = ("健全性の確認まで届かない：" + (str([(s.get("abort"), s.get("function"), s.get("message")) for s in sims])[:220] if sims else
                                           "SUI を借りていて値段のオブジェクトが全部そろう obligation を直近のイベントから見つけられなかった"))
    return p


# ---------- Aries（Aptos）：Echelon と同じ壁を実際に確かめる ----------

def aries(spec):
    p = base("Aries", "aptos", spec)
    api = "https://api.mainnet.aptoslabs.com/v1"
    pkg = "0x9770fa9c725cbd97eb50b2be5f7416efdfd1f1554beb0750d4dae4c64e860da3"
    i = 0
    while True:
        pub = hashlib.sha256(b"coverage-audit unrelated sender (no private key) %d" % i).digest()
        if ed_valid(pub):
            break
        i += 1
    addr = "0x" + hashlib.sha3_256(pub + b"\x00").hexdigest()
    fns = []
    try:
        mod = requests.get(f"{api}/accounts/{pkg}/module/controller", timeout=40, headers=UA).json()
        fns = [f for f in (mod.get("abi") or {}).get("exposed_functions", []) if "liquidat" in f["name"]]
    except Exception:  # noqa: BLE001
        pass
    p["liquidation_functions"] = [{"name": f["name"], "is_entry": f["is_entry"], "params": f["params"]} for f in fns]
    f0 = next((f for f in fns if f["is_entry"] and len(f["generic_type_params"]) == 2), None)
    raw = "controller の清算の入口を読めない"
    if f0:
        args = []
        for t in f0["params"][1:]:
            args.append(V32 if t == "address" else "0x6d61696e" if t.startswith("vector<u8>") else "1")
        body = {"sender": addr, "sequence_number": "0", "max_gas_amount": "200000", "gas_unit_price": "100",
                "expiration_timestamp_secs": str(int(time.time()) + 600),
                "payload": {"type": "entry_function_payload", "function": f"{pkg}::controller::{f0['name']}",
                            "type_arguments": ["0x1::aptos_coin::AptosCoin", "0x1::aptos_coin::AptosCoin"], "arguments": args},
                "signature": {"type": "ed25519_signature", "public_key": "0x" + pub.hex(), "signature": "0x" + "00" * 64}}
        try:
            j = jpost(api + "/transactions/simulate", body, timeout=40)
            j = j[0] if isinstance(j, list) else j
            raw = j.get("vm_status") or json.dumps(j)[:200]
        except Exception as e:  # noqa: BLE001
            raw = "接続の失敗：" + str(e)[:100]
        p["call"] = f"POST {api}/transactions/simulate（署名はゼロ・送り主 {addr}＝鍵の無い番地）：{pkg}::controller::{f0['name']}<APT, APT>({args})"
    p["raw"] = raw
    p["permission"] = "unclear"
    p["reason"] = ("Aptos の simulate は送り主に手数料の残高が要り、鍵の無い番地では清算の本体より手前で止まる（" + str(raw)[:80] +
                   "）。残高のある他人の口座は使わない。入口 controller::" + (f0["name"] if f0 else "?") + " は entry で公開されている（ABI を読んだ）")
    p["evidence"].append(ev("simulation", p["call"] or "simulate", raw))
    return decide(p)


def kamino(spec):
    p = base("Kamino Lend", "solana", spec)
    src = "https://github.com/Kamino-Finance/klend/blob/master/programs/klend/src/utils/permissioning.rs"
    p["permission"] = "unclear"
    p["finding"] = ("PermissionedOp::LIQUIDATE（1<<2）は市場ごとの設定。requires_permission＝market.is_permissioned_market() かつ"
                    "（市場の permissioned_op に LIQUIDATE がある、または関わる reserve がそれを求める）のときだけ、remaining_accounts の最後に"
                    "market.permissioning_authority の署名が要る。そうでない市場では送り主の確認は無い（liquidator は Signer であるだけ）")
    p["reason"] = ("公式のコードは読んだ（権限は「許可制にした市場」だけにかかる）。試算はしていない：清算の命令は同じ取引の中の RefreshReserve・RefreshObligation と"
                   "実在のトークン口座 3 つ（Anchor が中身を読む）を求め、reserve の口座の並びとオラクルの口座を手で組み立てる必要があり、今回は組んでいない。"
                   "市場ごとに許可制かどうかも未読")
    p["evidence"] += [ev("official_spec", src, p["finding"]),
                      ev("official_spec", "https://github.com/Kamino-Finance/klend/blob/master/programs/klend/src/handlers/handler_liquidate_obligation_and_redeem_reserve_collateral.rs",
                         "process_impl：check_permissions_and_strip(lending_market, [repay_reserve, withdraw_reserve], PermissionedOp::LIQUIDATE, remaining_accounts)")]
    return p


def drift(spec):
    p = base("Drift", "solana", spec)
    ids = {"Drift（旧）": "dRiftyHA39MWEi3m9aunc5MzRF1JYuBsbn6VPcn33UH", "Velocity": "vELoC1audYbSYVRXn1vPaV8Axoa9oU6BYmNGZZBDZ1P"}
    on = {}
    for k, a in ids.items():
        try:
            v = sol("getAccountInfo", [a, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}])["value"]
            on[k] = {"address": a, "executable": bool(v and v["executable"])}
        except Exception as e:  # noqa: BLE001
            on[k] = {"address": a, "error": str(e)[:60]}
    p["programs"] = on
    p["permission"] = "unclear"
    p["reason"] = ("docs.drift.trade は docs.velocity.exchange へ転送される。Velocity の文書は別のプログラム（vELoC1…）を説明し、"
                   "「前のデプロイからオンチェーンの状態も番地も引き継がない」と書く＝Drift のプログラム（dRifty…）と同じではない。"
                   "Velocity の文書は清算の命令を「全部 permissionless（LiqPaused が立っていなければ）」と書くが、それは Velocity の話。"
                   "どちらも清算者自身の User 口座（authority＝署名者・証拠金入り）が要り、鍵の無い送り主では試算を組めていない")
    p["evidence"] += [ev("official_spec", "https://docs.velocity.exchange/developers/concepts/program-vault-addresses.md", "Velocity のプログラム vELoC1audYbSYVRXn1vPaV8Axoa9oU6BYmNGZZBDZ1P。前のデプロイから状態を引き継がない"),
                      ev("official_spec", "https://docs.velocity.exchange/developers/trading-automation/keeper-bots/liquidation-bot.md", "liquidate_perp ほか 6 命令は permissionless（Velocity）"),
                      ev("onchain_state", SOL_RPC + " getAccountInfo", on)]
    return p


R2_TARGETS = [
    ("dYdX v4", static_cannot("dYdX v4")), ("Hyperliquid", static_cannot("Hyperliquid")),
    ("Kava Lend（Hard）", kava_hard), ("Kava CDP", kava_cdp), ("Mars", mars_cm), ("Mars red-bank（CosmWasm）", mars_red_bank),
    ("Neptune（CosmWasm）", neptune), ("moneymarket（Anchor 型・CosmWasm）", moneymarket), ("Nolus（CosmWasm）", nolus),
    ("Suilend", suilend), ("Aries", aries), ("Kamino Lend", kamino), ("Drift", drift),
    ("Folks Finance", static_undetermined("Folks Finance", "試算していない：Algorand の algod には署名なしの simulate（allow-empty-signatures）があるが、取引を msgpack で組む道具が無く（pip install をしない決まり）、"
                                           "送り主には最低残高と手数料が要る。鍵の無い資金つきの番地を用意できていない")),
    ("EVAA", static_undetermined("EVAA", "試算していない：清算は清算者の財布の契約から master へ送るメッセージで、試し実行（emulate）には残高のある財布の契約が要る。鍵の無い番地では手前で止まる。"
                                 "公式の文書は「第三者の清算者」とだけ書く")),
    ("Liqwid", static_undetermined("Liqwid", "試算していない：Cardano は UTXO 型で、清算の取引を組むには清算者の入力（UTXO）と担保の UTXO が要る。署名なしで評価できる公開の口を確かめられていない")),
]


TARGETS = [("JustLend", justlend), ("Vesu", vesu), ("Burrow", burrow), ("NAVI", navi), ("Scallop", scallop), ("Save（旧 Solend）", save_fi),
           ("marginfi（P0）", marginfi), ("Injective（無期限）", injective), ("Umee / UX", umee), ("Echelon", echelon)]
TARGETS += R2_TARGETS


def main():
    only = set(sys.argv[1:])
    seed = json.loads(SPEC_FILE.read_text(encoding="utf-8"))["protocols"]
    spec = {s["protocol"]: s for s in seed}
    out, t0 = [], time.time()
    prev = {p["protocol"]: p for p in ((load("liq_nonevm.json") or {}).get("protocols") or [])}
    PREV.update(prev)
    for name, fn in TARGETS:
        if only and not any(o.lower() in name.lower() for o in only):
            if name in prev:                        # 名前を指定した実行：指定しなかった物は前の結果をそのまま残す
                out.append(prev[name])
            continue
        t = time.time()
        try:
            p = fn(spec)
        except Exception as e:  # noqa: BLE001
            p = base(name, (spec.get(name) or {}).get("chain"), spec)
            p["status"], p["reason"] = "undetermined", f"実行中の失敗：{type(e).__name__}: {str(e)[:200]}"
        p["seconds"] = round(time.time() - t, 1)
        old = prev.get(name)
        if old and old.get("status") in DETERMINED and p["status"] not in DETERMINED:
            old["last_attempt"] = {"at": now(), "status": p["status"], "reason": str(p["reason"])[:200]}     # 読み直しの失敗で前の判定を消さない
            p = old
        out.append(p)
        save("liq_nonevm.json", summary(seed, out + [prev[n] for n, _ in TARGETS if n in prev and n not in {q["protocol"] for q in out}], t0))
        print(f"{p['protocol']:<22} {p['status']:<13} 読んだ市場 {p['markets_read']} 借入あり {p['markets_with_borrow']} 権限 {p['permission']}  {str(p['reason'])[:110]}",
              flush=True)
    res = summary(seed, out, t0)
    save("liq_nonevm.json", res)
    print(json.dumps({k: res[k] for k in ("read", "candidates", "examined", "can", "cannot", "no_borrow", "undetermined", "unexamined",
                                           "markets_read_total", "markets_with_borrow_total", "seconds")}, ensure_ascii=False))
    return res


def summary(seed, out, t0):
    done = {p["protocol"] for p in out}
    rest = [{"protocol": s["protocol"], "chain": s["chain"], "spec_verdict": s["verdict"], "status": "unexamined",
             "reason": "今回の試算の対象に入れていない（公式の文書の判定だけ）"} for s in seed if s["protocol"] not in done]
    st = [p["status"] for p in out]
    res = {"at": now(), "note": "非 EVM の清算：関係ない送り主・署名なし・資金なしの試算で、権限の確認があるかを見た。can は試算が健全性の確認まで進み、借入がある物だけ",
           "read": len(seed), "candidates": len(out), "examined": sum(1 for s in st if s != "unexamined"),
           "can": st.count("can"), "cannot": st.count("denied") + st.count("cannot"), "no_borrow": st.count("no_borrow"), "undetermined": st.count("undetermined"),
           "unexamined": st.count("unexamined") + len(rest),
           "markets_read_total": sum(p["markets_read"] or 0 for p in out), "markets_with_borrow_total": sum(p["markets_with_borrow"] or 0 for p in out),
           "seconds": round(sum(p.get("seconds") or 0 for p in out), 1),
           "evidence": [ev("official_spec", "coverage/seeds/nonevm_liq_spec.json（公式の文書の判定 22 件）。CosmWasm の契約は data/coverage/sim_cosmwasm.json の一覧から"),
                        ev("simulation", "チェーンごとの署名なしの試算（各 protocols[].call）")],
           "protocols": out, "not_targeted": rest}
    return res


if __name__ == "__main__":
    main()
