"""CosmWasm（Cosmos の契約）の上の DEX の池と貸付の市場を数え、アビトラの可否を「契約への問い合わせ（smart query）の試算」で決める。

読むだけ。署名・送信はしない（smart query は署名が要らない GET）。鍵は使わない。出力は data/coverage/sim_cosmwasm.json だけ。

やり方
 1. wasm のあるチェーン（data/coverage/nonevm_scan.json の cosmos）ごとに、コードの番号を全部並べる（/cosmwasm/wasm/v1/code）。
 2. コードごとに最初の契約を 1 つ取り、わざと知らない問い合わせ {"zz_probe":{}} を送る。契約は
    「unknown variant ... expected one of `pairs`, `pair`, ...」と自分の問い合わせの一覧を返すので、それで種類を決める
    （工場＝pairs を持つ／池＝pool と simulation を持つ／wasmswap 型＝token1_for_token2_price／貸付らしい＝liquidat・borrow・debt など）。
    チェーンの状態だけで決めるので、アドレスを覚えや外の一覧に頼らない。Astroport の公式 API の池の一覧は照らし合わせに足す。
 3. 工場は {"pairs":{"limit":30,"start_after":...}} を最後まで読む。池は {"pool":{}} で残高を読む。
 4. 候補＝同じ 2 つの資産の組で、残高のある池が 2 つ以上。各池に {"simulation":{"offer_asset":...}} を両方向に送る
    （入れる量はその池の残高の 1000 分の 1）。できる＝2 つの池が両方向とも正の答え。
 5. 貸付らしい契約は、読めた問い合わせと「liquidat を含む問い合わせの名前」を証拠として並べるだけ（清算の試算はしていないので undetermined）。

時間の上限（既定 36 分）で切れた分は、調べていない数（unscanned・unread・unexamined）として残す。
コードの仕分けは出力に残し、次の実行はその続きから始める（池の残高と試算は毎回読み直す）。

使い方：python coverage/sim_cosmwasm.py [分=36] [--only cosmos:neutron-1,cosmos:phoenix-1]
"""
import base64
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from common import UA, ev, load, now, save

OUTNAME = "sim_cosmwasm.json"
H = {**UA, "Accept": "application/json"}
PROBE = {"zz_probe": {}}
WORKERS = 4                       # 1 チェーンあたりの並行数（回数制限を守る）
ASTRO_API = "https://app.astroport.fi/api/pools"
ASTRO_CHAINS = ["neutron-1", "phoenix-1", "injective-1", "pacific-1"]
LEND_RE = re.compile(r"liquidat|borrow|debt|collateral|loan|lease|lend|red_bank|credit_manager|money_market", re.I)
LEND_READS = ["markets", "markets_v2", "all_markets", "market_list", "config", "get_config", "state", "status",
              "lpp_balance", "params", "total_debt", "vaults"]
HASH = {}                         # wasm のハッシュ → (型の名前, 問い合わせの一覧)。同じ中身のコードは 1 回だけ聞く
HLOCK = threading.Lock()
SAVE_LOCK = threading.Lock()


class Net:
    """1 チェーンの読み口の束。順番に回して使い、429 や失敗が出た読み口はしばらく休ませる。呼んだ回数と失敗を数える。"""

    def __init__(self, rests):
        self.bases = [r.rstrip("/") for r in rests]
        self.rest = self.bases[0]
        self.s = requests.Session()
        self.calls = 0
        self.r429 = 0
        self.neterr = 0
        self.i = 0
        self.cool = {}
        self.lock = threading.Lock()

    def pick(self):
        with self.lock:
            t = time.time()
            for _ in range(len(self.bases)):
                self.i = (self.i + 1) % len(self.bases)
                b = self.bases[self.i]
                if self.cool.get(b, 0) <= t:
                    return b
        return None

    def get(self, path, params=None, timeout=25, tries=4):
        last = "?"
        for i in range(tries):
            b = self.pick()
            if b is None:
                time.sleep(3 + 2 * i)
                b = self.bases[self.i]
            self.calls += 1
            try:
                r = self.s.get(b + path, params=params, timeout=timeout, headers=H)
            except Exception as e:  # noqa: BLE001
                last = type(e).__name__
                self.cool[b] = time.time() + 5
                continue
            if r.status_code == 429:
                self.r429 += 1
                last = "429"
                self.cool[b] = time.time() + 8 * (i + 1)
                continue
            try:
                j = r.json()
            except Exception:  # noqa: BLE001
                last = f"http {r.status_code} 本文が JSON でない"
                self.cool[b] = time.time() + 5
                continue
            if r.status_code in (502, 503, 504):
                last = f"http {r.status_code}"
                self.cool[b] = time.time() + 5
                continue
            return r.status_code, j
        self.neterr += 1
        return None, last

    def smart(self, addr, q, timeout=25):
        """("ok", data)／("contract", 契約の断りの文)／("net", 接続の失敗)。"""
        b = base64.b64encode(json.dumps(q, separators=(",", ":")).encode()).decode()
        st, j = self.get(f"/cosmwasm/wasm/v1/contract/{addr}/smart/{b}", timeout=timeout)
        if st is None:
            return "net", j
        if st == 200 and isinstance(j, dict) and "data" in j:
            return "ok", j["data"]
        msg = str(j.get("message") if isinstance(j, dict) else j)
        low = msg.lower()
        if any(k in low for k in ("query wasm contract failed", "error parsing", "unknown variant", "out of gas", "not found",
                                  "wasmvm error", "error calling the vm", "codespace wasm")):
            return "contract", msg[:400]
        return "net", f"http {st}: {msg[:200]}"

    def pages(self, path, key, deadline, limit=100):
        """ページを最後まで読む。(行, 全部読めたか)。続きの鍵は読み口が違っても同じ（チェーンの状態の鍵）。"""
        out, nk = [], None
        while True:
            if time.time() > deadline:
                return out, False
            p = {"pagination.limit": str(limit)}
            if nk:
                p["pagination.key"] = nk
            st, j = self.get(path, p, timeout=40)
            if st != 200 or not isinstance(j, dict):
                return out, False
            out += j.get(key) or []
            nk = (j.get("pagination") or {}).get("next_key")
            if not nk:
                return out, True


def endpoints(c, chains_json):
    """読み口の候補（nonevm_scan・chains.json・cosmos/chain-registry）を試し、wasm の問い合わせに答えるものだけ残す（最大 6）。"""
    cand = list(c.get("rest") or [])
    e = (chains_json or {}).get(c["key"]) or {}
    cand += e.get("rest") or []
    if e.get("registry_path"):
        try:
            r = requests.get(f"https://raw.githubusercontent.com/cosmos/chain-registry/master/{e['registry_path']}/chain.json", timeout=20, headers=H)
            cand += [x.get("address") for x in ((r.json().get("apis") or {}).get("rest") or [])]
        except Exception:  # noqa: BLE001
            pass
    seen, uniq = set(), []
    for u in cand:
        u = (u or "").rstrip("/")
        if u.startswith("http") and u not in seen:
            seen.add(u)
            uniq.append(u)

    def test(u):
        try:
            t = time.time()
            r = requests.get(u + "/cosmwasm/wasm/v1/code", params={"pagination.limit": "1"}, timeout=8, headers=H)
            if r.status_code == 200 and r.json().get("code_infos"):
                return u, time.time() - t
        except Exception:  # noqa: BLE001
            pass
        return u, None
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(test, uniq[:25]))
    ok = [u for u, t in sorted((x for x in res if x[1] is not None), key=lambda x: x[1])]
    first = (c.get("rest") or [""])[0].rstrip("/")
    ok = ([first] if first in ok else []) + [u for u in ok if u != first]
    return ok[:6] or [first]


def parse_err(msg):
    """契約の断りの文から、型の名前と問い合わせの一覧を取り出す。"""
    t = re.search(r"Error parsing into type ([^:]+(?:::[^:\s]+)*):", msg)
    typ = t.group(1) if t else None
    tail = msg.split("expected", 1)[1] if "expected" in msg else ""
    vs = [v for v in re.findall(r"`([A-Za-z0-9_]+)`", tail) if v != "zz_probe"]
    return typ, vs


def classify(typ, vs):
    v = set(vs)
    if "pairs" in v and ("pair" in v or "config" in v):
        return "factory"
    if "simulation" in v and "pool" in v:
        return "pair"
    if "token1_for_token2_price" in v:
        return "wasmswap"
    if any(LEND_RE.search(x) for x in vs) or (typ and LEND_RE.search(typ)):
        return "lending"
    return "other"


def leaf(x):
    """資産の書き方（{"native_token":{"denom":..}}・{"token":{"contract_addr":..}}・{"native":".."} など）から名前 1 つを取り出す。"""
    while isinstance(x, dict) and x:
        x = next(iter(x.values()))
    return x if isinstance(x, str) else json.dumps(x, sort_keys=True)


def dex_name(typ):
    return (typ or "unknown").split("::")[0]


def scan_code(net, cid, h):
    """コード 1 つの仕分け。返り値 None は接続の失敗（次の実行でやり直す）。"""
    st, j = net.get(f"/cosmwasm/wasm/v1/code/{cid}/contracts", {"pagination.limit": "1"})
    if st != 200 or not isinstance(j, dict):
        return None
    cs = j.get("contracts") or []
    if not cs:
        return {"cls": "empty"}
    with HLOCK:
        hit = HASH.get(h) if h else None
    if hit:
        typ, vs = hit
    else:
        kind, d = net.smart(cs[0], PROBE)
        if kind == "net":
            return None
        if kind == "ok":
            return {"cls": "other", "first": cs[0], "note": "知らない問い合わせに答えた（型が読めない）"}
        typ, vs = parse_err(d)
        if h and (typ or vs):
            with HLOCK:
                HASH[h] = (typ, vs)
        if not vs:
            return {"cls": "other", "first": cs[0], "type": typ, "note": d[:120]}
    return {"cls": classify(typ, vs), "first": cs[0], "type": typ, "variants": vs}


def read_factory(net, addr, deadline):
    """工場の pairs を最後まで読む。(池の行, 全部読めたか, 断りの文)。"""
    rows, seen, start, use_limit = [], set(), None, True
    while True:
        if time.time() > deadline:
            return rows, False, "時間切れ"
        q = {"limit": 30} if use_limit else {}
        if start is not None:
            q["start_after"] = start
        kind, d = net.smart(addr, {"pairs": q}, timeout=40)
        if kind != "ok":
            if use_limit and start is None and kind == "contract":
                use_limit = False
                continue
            return rows, False, f"{kind}: {d[:160]}"
        ps = d.get("pairs") if isinstance(d, dict) else d
        if not isinstance(ps, list):
            return rows, False, "pairs が一覧でない"
        new = 0
        for p in ps:
            if not isinstance(p, dict):
                continue
            a = p.get("contract_addr") or p.get("contract") or p.get("address") or p.get("pair_addr")
            if not a or a in seen:
                continue
            seen.add(a)
            new += 1
            rows.append({"addr": a, "infos": p.get("asset_infos"), "pair_type": p.get("pair_type")})
        if not ps or new == 0 or (use_limit and len(ps) < 30) or not use_limit:
            return rows, True, None
        start = ps[-1].get("asset_infos")
        if start is None:
            return rows, False, "続きの鍵（asset_infos）が無い"


def read_pool(net, p):
    """池の残高を読む。p に assets（名前）・infos（契約の書き方のまま）・reserves を入れる。"""
    if p.get("kind") == "wasmswap":
        kind, d = net.smart(p["addr"], {"info": {}})
        if kind != "ok" or not isinstance(d, dict):
            p["read"] = f"{kind}: {str(d)[:120]}"
            return p
        try:
            p["infos"] = [d["token1_denom"], d["token2_denom"]]
            p["assets"] = [leaf(d["token1_denom"]), leaf(d["token2_denom"])]
            p["reserves"] = [str(int(d["token1_reserve"])), str(int(d["token2_reserve"]))]
            p["read"] = "ok"
        except Exception as e:  # noqa: BLE001
            p["read"] = f"形が違う: {type(e).__name__}"
        return p
    kind, d = net.smart(p["addr"], {"pool": {}})
    if kind != "ok" or not isinstance(d, dict):
        p["read"] = f"{kind}: {str(d)[:120]}"
        return p
    a = d.get("assets")
    try:
        p["infos"] = [x["info"] for x in a]
        p["assets"] = [leaf(x["info"]) for x in a]
        p["reserves"] = [str(int(x["amount"])) for x in a]
        p["read"] = "ok"
    except Exception as e:  # noqa: BLE001
        p["read"] = f"形が違う: {type(e).__name__}"
    return p


def sim_one(net, p, i, amt):
    """池 p に、i 番目の資産を amt 入れたときの見積もり。(種類, 出る量 or 文)。"""
    if p.get("kind") == "wasmswap":
        q = {"token1_for_token2_price": {"token1_amount": str(amt)}} if i == 0 else {"token2_for_token1_price": {"token2_amount": str(amt)}}
        kind, d = net.smart(p["addr"], q)
        if kind != "ok":
            return kind, d
        try:
            return "ok", int(d.get("token2_amount") if i == 0 else d.get("token1_amount"))
        except Exception:  # noqa: BLE001
            return "contract", f"形が違う: {str(d)[:80]}"
    offer = {"info": p["infos"][i], "amount": str(amt)}
    kind, d = net.smart(p["addr"], {"simulation": {"offer_asset": offer}})
    if kind == "contract" and "missing field `referral`" in str(d):      # Wynd の池は referral（紹介の有無）が必須
        kind, d = net.smart(p["addr"], {"simulation": {"offer_asset": offer, "referral": False}})
    if kind != "ok":
        return kind, d
    try:
        return "ok", int(d.get("return_amount"))
    except Exception:  # noqa: BLE001
        return "contract", f"形が違う: {str(d)[:80]}"


def sim_pool(net, p):
    """池 1 つを両方向に試算。{"ok":bool, "net":bool, "dirs":[...]}。0 が返ったら量を 100 倍（残高の 10 分の 1）にしてもう 1 回。"""
    res = {"addr": p["addr"], "dex": p.get("dex"), "dirs": []}
    good, net_fail = 0, False
    for i in (0, 1):
        r = int(p["reserves"][i])
        amt = max(1, r // 1000)
        kind, out = sim_one(net, p, i, amt)
        if kind == "ok" and out == 0 and r // 10 > amt:
            amt = r // 10
            kind, out = sim_one(net, p, i, amt)
        res["dirs"].append({"in": p["assets"][i], "amount_in": str(amt), "out": (str(out) if kind == "ok" else None),
                            "error": (None if kind == "ok" else f"{kind}: {str(out)[:140]}")})
        if kind == "ok" and out > 0:
            good += 1
        elif kind == "net" or "out of gas" in str(out).lower() or "error parsing" in str(out).lower() or "形が違う" in str(out):
            net_fail = True                                # ガス上限で切れた・問い合わせの形が合わない（道具の側の理由）も「答えが出なかった」に入れる
    res["ok"] = good == 2
    res["net"] = net_fail
    return res


def sim_pair(net, key, pools, deadline):
    """候補 1 組。残高の多い池から試算し、2 つ通ったら終わり。"""
    pools = sorted(pools, key=lambda p: -int(p["reserves"][0]) * int(p["reserves"][1]))
    sims, okp, net_fail, left = [], [], False, 0
    for n, p in enumerate(pools):
        if time.time() > deadline:
            left = len(pools) - n
            break
        if sorted(p["assets"]) != list(key):
            continue
        r = sim_pool(net, p)
        sims.append(r)
        if r["ok"]:
            okp.append(p["addr"])
        net_fail = net_fail or r["net"]
        if len(okp) >= 2:
            left = 0
            break
    row = {"pair": list(key), "pools": [p["addr"] for p in pools], "dex": sorted({str(p.get("dex")) for p in pools}),
           "ok_pools": okp, "sims": sims}
    if len(okp) >= 2:
        row["status"], row["reason"] = "can", "2 つの池が両方向とも正の見積もりを返した"
    elif left and not sims:
        row["status"], row["reason"] = "unexamined", "時間切れで試算していない"
    elif left or net_fail:
        row["status"], row["reason"] = "undetermined", ("時間切れで残りの池を試算していない" if left else "接続の失敗・読み口のガス上限（out of gas）・問い合わせの形の違いで、試算の答えが出なかった池がある")
    else:
        errs = [d["error"] or f"0 が返った（入れた量 {d['amount_in']}）" for s in sims if not s["ok"] for d in s["dirs"] if d["error"] or d["out"] in ("0", None)]
        row["status"], row["reason"] = "cannot", "両方向に通る池が 2 つに足りない：" + (errs[0] if errs else "?")
    return row


def lending_read(net, cid, info, deadline):
    """貸付らしいコード 1 つ：契約の数・名札・読めた問い合わせ・liquidat を含む問い合わせの名前。清算の試算はしない。"""
    vs = info.get("variants") or []
    cs, full = net.pages(f"/cosmwasm/wasm/v1/code/{cid}/contracts", "contracts", deadline)
    out = []
    try_qs = vs[:15]
    for n, a in enumerate((cs or [info.get("first")])[:3]):
        if time.time() > deadline:
            break
        st, j = net.get(f"/cosmwasm/wasm/v1/contract/{a}")
        label = ((j or {}).get("contract_info") or {}).get("label") if st == 200 and isinstance(j, dict) else None
        reads, n_markets = {}, 0
        for qn in try_qs:                                  # 引数なしで通る問い合わせだけが読める（引数が要るものは契約が断る）
            kind, d = net.smart(a, {qn: {}})
            if kind == "ok":
                reads[qn] = json.dumps(d, ensure_ascii=False)[:300]
                if "market" in qn.lower() or "vault" in qn.lower() or "pools" in qn.lower():
                    lst = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), []) if isinstance(d, dict) else []
                    n_markets = max(n_markets, len(lst))
            else:
                reads[qn] = f"{kind}: {str(d)[:100]}"
        if n == 0:
            try_qs = [k for k, v in reads.items() if not v.startswith(("contract:", "net:"))]
        ok_reads = [k for k, v in reads.items() if not v.startswith(("contract:", "net:"))]
        if ok_reads and n_markets == 0:
            n_markets = 1
        liq = [v for v in vs if "liquidat" in v.lower()]
        out.append({"contract": a, "code_id": cid, "label": label, "type": info.get("type"), "contracts_of_code": len(cs),
                    "contracts_listed_fully": full, "query_variants": vs, "reads": reads, "markets_read": n_markets,
                    "liquidation_query_names": liq,
                    "liquidation_execute_msg": "未確認（実行メッセージの一覧は問い合わせからは読めない。公式のスキーマを確かめていない）",
                    "status": "undetermined" if ok_reads else "unread",
                    "reason": ("読めた。清算の試算はしていないので可否は決めない" if ok_reads else "引数なしで読める問い合わせが無い・通らなかった"),
                    "evidence": [ev("onchain_state", f"{net.rest}/cosmwasm/wasm/v1/contract/{a}/smart/…",
                                    {"probe": "zz_probe の断りの文から問い合わせの一覧", "ok_reads": ok_reads})]})
    return out


def astro_pools(chain_id):
    try:
        r = requests.get(ASTRO_API, params={"chainId": chain_id}, timeout=60, headers=H)
        j = r.json()
        if isinstance(j, list):
            return j, None
        return [], str(j)[:120]
    except Exception as e:  # noqa: BLE001
        return [], type(e).__name__


def do_chain(c, prev, t0, budget, chains_json):
    key = c["key"]
    net = Net(endpoints(c, chains_json))
    d_scan, d_read, d_sim, d_lend = t0 + budget * 0.45, t0 + budget * 0.70, t0 + budget * 0.86, t0 + budget * 0.96
    out = {"key": key, "name": c.get("name"), "rest": net.rest, "rest_used": net.bases, "checked_at": now()}
    workers = min(16, WORKERS * len(net.bases))

    # 1. コードの一覧
    codes, full = net.pages("/cosmwasm/wasm/v1/code", "code_infos", d_scan)
    for _ in range(3):                                     # 最初の 1 枚が読めないときは、少し待ってやり直す
        if codes or time.time() > d_scan:
            break
        time.sleep(20)
        codes, full = net.pages("/cosmwasm/wasm/v1/code", "code_infos", d_scan)
    if not codes:
        out.update({"state": "unreachable", "reason": "コードの一覧が読めない", "scan": (prev or {}).get("scan") or {}})
        return out
    ids = {int(x["code_id"]): x.get("data_hash") for x in codes}
    ps = (prev or {}).get("scan") or {}
    scanned = set(ps.get("scanned") or []) & set(ids)
    interesting = {int(k): v for k, v in (ps.get("interesting") or {}).items() if int(k) in ids}
    for k, v in interesting.items():                      # 前の実行の仕分けを、同じ中身のコードに使い回す
        if ids.get(k) and v.get("variants"):
            HASH.setdefault(ids[k], (v.get("type"), v["variants"]))
    empty = int(ps.get("empty") or 0)
    todo = [i for i in sorted(ids) if i not in scanned]

    # 2. コードの仕分け（続きから）
    lock = threading.Lock()

    def one(cid):
        nonlocal empty
        if time.time() > d_scan:
            return
        r = scan_code(net, cid, ids[cid])
        if r is None:
            return
        with lock:
            scanned.add(cid)
            if r["cls"] == "empty":
                empty += 1
            elif r["cls"] != "other":
                interesting[cid] = r
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    out["scan"] = {"codes_total": len(ids), "codes_listed_fully": full, "scanned": sorted(scanned), "codes_scanned": len(scanned),
                   "codes_unscanned": len(ids) - len(scanned), "empty": empty,
                   "interesting": {str(k): v for k, v in sorted(interesting.items())}}
    by = {}
    for cid, v in interesting.items():
        by.setdefault(v["cls"], []).append(cid)

    # 3. 工場と池の一覧
    pools, factories = {}, []
    for cid in sorted(by.get("factory", [])):
        cs, cfull = net.pages(f"/cosmwasm/wasm/v1/code/{cid}/contracts", "contracts", d_read)
        typ = interesting[cid].get("type")
        for fa in cs:
            st, j = net.get(f"/cosmwasm/wasm/v1/contract/{fa}")
            label = ((j or {}).get("contract_info") or {}).get("label") if st == 200 and isinstance(j, dict) else None
            rows, comp, err = read_factory(net, fa, d_read)
            factories.append({"factory": fa, "code_id": cid, "label": label, "type": typ, "dex": dex_name(typ), "pairs_listed": len(rows),
                              "listed_fully": comp, "error": err, "source": "チェーンの上で見つけた（問い合わせの一覧に pairs がある契約）"})
            for r in rows:
                pools.setdefault(r["addr"], {"addr": r["addr"], "dex": f"{dex_name(typ)}@{fa[-6:]}", "src": "factory", "factory": fa,
                                             "pair_type": r.get("pair_type"),
                                             "assets": [leaf(x) for x in (r["infos"] or [])] or None})
        if not cfull:
            factories.append({"code_id": cid, "error": "このコードの契約の一覧を最後まで読めなかった"})
    code_pairs_unlisted = 0
    for cls in ("pair", "wasmswap"):
        for cid in sorted(by.get(cls, [])):
            cs, cfull = net.pages(f"/cosmwasm/wasm/v1/code/{cid}/contracts", "contracts", d_read)
            if not cfull:
                code_pairs_unlisted += 1
            typ = interesting[cid].get("type")
            for a in cs:
                pools.setdefault(a, {"addr": a, "dex": dex_name(typ), "src": f"code:{cid}", "assets": None})
                if cls == "wasmswap":
                    pools[a]["kind"] = "wasmswap"
    api = None
    cid_plain = key.split(":", 1)[1]
    if cid_plain in ASTRO_CHAINS:
        lst, err = astro_pools(cid_plain)
        added = 0
        for x in lst:
            a = x.get("poolAddress")
            if a and a not in pools:
                added += 1
                pools[a] = {"addr": a, "dex": "astroport(api)", "src": "astroport_api", "pair_type": x.get("poolType"),
                            "assets": [y.get("denom") for y in x.get("assets") or []] or None}
        api = {"url": f"{ASTRO_API}?chainId={cid_plain}", "listed": len(lst), "not_found_onchain_scan": added, "error": err}
    out["astroport_api"] = api
    out["factories"] = factories

    # 4. 池の残高。同じ組が 2 つ以上あると分かっている池を先に読む
    grp = {}
    for p in pools.values():
        if p.get("assets") and len(p["assets"]) == 2:
            grp.setdefault(tuple(sorted(p["assets"])), []).append(p["addr"])
    multi = {a for v in grp.values() if len(v) >= 2 for a in v}
    order = sorted(pools.values(), key=lambda p: (0 if p["addr"] in multi else (1 if p.get("assets") is None else 2)))

    def rp(p):
        if time.time() > d_read:
            p["read"] = "unread"
            return
        read_pool(net, p)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(rp, order))

    # 5. 候補と試算
    g2 = {}
    for p in pools.values():
        if p.get("read") == "ok" and len(p["assets"]) == 2 and p["assets"][0] != p["assets"][1] and all(int(x) > 0 for x in p["reserves"]):
            g2.setdefault(tuple(sorted(p["assets"])), []).append(p)
    cands = [(k, v) for k, v in g2.items() if len(v) >= 2]
    with ThreadPoolExecutor(workers) as ex:
        pairs = list(ex.map(lambda kv: sim_pair(net, kv[0], kv[1], d_sim), cands))

    # 6. 貸付らしい契約
    markets, lend_unread = [], 0
    for cid in sorted(by.get("lending", [])):
        if time.time() > d_lend:
            lend_unread += 1
            continue
        markets += lending_read(net, cid, interesting[cid], d_lend)

    for p in pools.values():
        p.pop("infos", None)
    n_read = sum(1 for p in pools.values() if p.get("read") == "ok")
    cnt = lambda s: sum(1 for r in pairs if r["status"] == s)  # noqa: E731
    out.update({
        "state": "read", "calls": net.calls, "http_429": net.r429, "net_errors": net.neterr,
        "factories_found": sum(1 for f in factories if f.get("factory")),
        "dex_found": sorted({f["dex"] for f in factories if f.get("factory") and f.get("pairs_listed")} |
                            {p["dex"] for p in pools.values() if p.get("read") == "ok" and p["src"] != "factory"}),
        "pools_listed": len(pools), "pools_read": n_read,
        "pools_with_liquidity": sum(len(v) for v in g2.values()),
        "pools_unread": sum(1 for p in pools.values() if p.get("read") == "unread"),
        "pools_read_failed": sum(1 for p in pools.values() if p.get("read") not in ("ok", "unread")),
        "pair_codes_not_listed_fully": code_pairs_unlisted,
        "candidates": len(cands), "examined": cnt("can") + cnt("cannot") + cnt("undetermined"),
        "can": cnt("can"), "cannot": cnt("cannot"), "undetermined": cnt("undetermined"), "unexamined": cnt("unexamined"),
        "lending_codes": len(by.get("lending", [])), "lending_codes_unread": lend_unread,
        "lending_contracts_read": sum(1 for m in markets if m["status"] == "undetermined"),
        "lending_markets_read": sum(m["markets_read"] for m in markets),
        "pairs": pairs, "markets": markets, "pools": list(pools.values()),
    })
    return out


def lending_summary(chains):
    """貸付らしい契約を、チェーンと型の名前ごとにまとめる（名前と問い合わせに liquidat があるかも）。"""
    rows = {}
    for k, c in chains.items():
        for m in c.get("markets") or []:
            t = (m.get("type") or "?").replace("::QueryMsg", "")
            r = rows.setdefault((k, t), {"chain": k, "type": t, "contracts_read": 0, "contracts_of_code": 0, "markets_read": 0,
                                         "liquidation_in_name_or_queries": False, "codes": set()})
            r["contracts_read"] += 1 if m["status"] == "undetermined" else 0
            r["markets_read"] += m["markets_read"]
            if m["code_id"] not in r["codes"]:
                r["codes"].add(m["code_id"])
                r["contracts_of_code"] += m.get("contracts_of_code") or 0
            if "liquidat" in t.lower() or m.get("liquidation_query_names"):
                r["liquidation_in_name_or_queries"] = True
    out = []
    for r in rows.values():
        r["codes"] = sorted(r["codes"])
        r["status"] = "undetermined"
        out.append(r)
    return sorted(out, key=lambda r: (r["chain"], r["type"]))


def total(chains, budget_min):
    cs = list(chains.values())
    s = lambda k: sum(int(c.get(k) or 0) for c in cs)  # noqa: E731
    sc = lambda k: sum(int((c.get("scan") or {}).get(k) or 0) for c in cs)  # noqa: E731
    return {
        "at": now(), "budget_min": budget_min,
        "wasm_chains": len(cs), "chains_read": sum(1 for c in cs if c.get("state") == "read"),
        "chains_unreachable": sum(1 for c in cs if c.get("state") == "unreachable"),
        "chains_not_started": sum(1 for c in cs if c.get("state") == "unexamined"),
        "codes_total": sc("codes_total"), "codes_scanned": sc("codes_scanned"), "codes_unscanned": sc("codes_unscanned"),
        "chains_with_factory": sorted(c["key"] for c in cs if c.get("factories_found")),
        "chains_with_pools_read": sorted(c["key"] for c in cs if c.get("pools_read")),
        "factories_found": s("factories_found"), "pools_listed": s("pools_listed"), "read": s("pools_read"), "pools_read": s("pools_read"),
        "pools_with_liquidity": s("pools_with_liquidity"), "pools_unread": s("pools_unread"), "pools_read_failed": s("pools_read_failed"),
        "candidates": s("candidates"), "examined": s("examined"), "can": s("can"), "cannot": s("cannot"),
        "undetermined": s("undetermined"), "unexamined": s("unexamined"),
        "lending_codes": s("lending_codes"), "lending_codes_unread": s("lending_codes_unread"),
        "lending_contracts_read": s("lending_contracts_read"), "lending_markets_read": s("lending_markets_read"),
        "lending_status": "全部 undetermined（読めただけ。清算の試算はしていない）。貸付らしさは問い合わせ・型の名前の言葉（liquidat・borrow・debt・collateral・loan・lease・lend など）で拾ったので、貸付でない契約も混じる",
        "lending_by_type": lending_summary(chains),
        "skipped": ["Osmosis の本体の池（poolmanager）は nonevm_sim.json で済み。ここは Osmosis の上の CosmWasm の池だけ",
                    "Injective の Helix は本体の exchange モジュール（契約ではない）なので対象外"],
        "evidence": [
            ev("conn_test", "data/coverage/nonevm_scan.json の cosmos（wasm のあるチェーンの REST）"),
            ev("onchain_state", "GET {rest}/cosmwasm/wasm/v1/code と /code/{id}/contracts、契約への {\"zz_probe\":{}}（断りの文の問い合わせ一覧で仕分け）"),
            ev("onchain_state", "工場の {\"pairs\":{...}} と池の {\"pool\":{}}（残高）"),
            ev("simulation", "池ごとの {\"simulation\":{\"offer_asset\":...}}（wasmswap 型は token1_for_token2_price）を両方向。量は残高の 1000 分の 1"),
            ev("official_spec", ASTRO_API + "?chainId=…（Astroport の公式アプリの池の一覧。照らし合わせ用）"),
        ],
        "chains": chains,
    }


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    budget_min = float(args[0]) if args else 36.0
    only = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    scan = load("nonevm_scan.json") or {}
    wasm = [c for c in scan.get("cosmos") or [] if "wasm" in (c.get("modules") or {}) and c.get("rest")]
    prev = (load(OUTNAME) or {}).get("chains") or {}
    chains_json = load("chains.json") or {}
    chains = {c["key"]: (prev.get(c["key"]) or {"key": c["key"], "name": c.get("name"), "state": "unexamined"}) for c in wasm}
    todo = [c for c in wasm if not only or c["key"] in only]
    t0, budget = time.time(), budget_min * 60
    print(f"wasm のあるチェーン {len(wasm)}（今回 {len(todo)}）・上限 {budget_min} 分", flush=True)

    def run(c):
        try:
            r = do_chain(c, prev.get(c["key"]), t0, budget, chains_json)
        except Exception as e:  # noqa: BLE001
            r = {"key": c["key"], "name": c.get("name"), "state": "unreachable", "reason": f"{type(e).__name__}: {str(e)[:160]}",
                 "scan": (prev.get(c["key"]) or {}).get("scan") or {}}
        with SAVE_LOCK:
            chains[c["key"]] = r
            save(OUTNAME, total(chains, budget_min))
        sc = r.get("scan") or {}
        print(f"{time.time() - t0:6.0f}s {c['key']:28s} {r.get('state')} codes {sc.get('codes_scanned')}/{sc.get('codes_total')} "
              f"factories {r.get('factories_found')} pools {r.get('pools_read')}/{r.get('pools_listed')} cand {r.get('candidates')} "
              f"can {r.get('can')} cannot {r.get('cannot')} undet {r.get('undetermined')} unex {r.get('unexamined')} "
              f"lend {r.get('lending_markets_read')} 429 {r.get('http_429')}", flush=True)
    with ThreadPoolExecutor(len(todo) or 1) as ex:
        list(ex.map(run, todo))
    t = total(chains, budget_min)
    save(OUTNAME, t)
    print(json.dumps({k: v for k, v in t.items() if k not in ("chains", "evidence", "lending_by_type")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
