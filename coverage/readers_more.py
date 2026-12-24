"""まだ読み口の無い非 EVM のチェーン：鍵なしの公開の接続先で、DEX の池・貸し借りの市場を一覧できるか、池ごとの見積もり（試算）の道具があるかを実際に試す。

1 チェーンにつき：接続先・返ってくるもの・読めた数・試算の道具（1 回試す）を記録する。
ここでは可否（できる・できない）は決めない。数と、試算の道具が見つかったかだけを書き、ほかは undetermined（判定なし）。
sim.level の意味：quote_tested＝池を指定した見積もりが実際に返った／call_tested＝読み取りの呼び出しは通ったが見積もりの関数は試していない／none＝見つけていない。
読むだけ（署名・送信なし、鍵なし）。出力は data/coverage/readers_more.json。

使い方：python coverage/readers_more.py
"""
import base64
import json
import struct
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from common import UA, ev, now, save

H = {**UA, "Accept": "application/json"}
M64 = (1 << 64) - 1


def get(url, timeout=30, **kw):
    r = requests.get(url, timeout=timeout, headers=H, **kw)
    r.raise_for_status()
    return r.json()


def post(url, body, timeout=30):
    r = requests.post(url, json=body, timeout=timeout, headers={**H, "Content-Type": "application/json"})
    return r.json()


def rd(endpoint, returns, count, kind="dex_pools", note=None):
    d = {"endpoint": endpoint, "kind": kind, "returns": returns, "count": count}
    if note:
        d["note"] = note
    return d


def sim(level, method=None, detail=None):
    return {"level": level, "method": method, "detail": detail}


# ---------- Substrate（Polkadot の仲間）：保管庫の鍵を数える ----------
def _rotl(x, r):
    return ((x << r) | (x >> (64 - r))) & M64


def xxh64(data, seed):
    """xxHash64（Substrate の twox128 に要る。仕様：https://github.com/Cyan4973/xxHash/blob/dev/doc/xxhash_spec.md）"""
    p1, p2, p3, p4, p5 = 11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579, 2870177450012600261
    n, i = len(data), 0

    def rnd(acc, lane):
        return (_rotl((acc + lane * p2) & M64, 31) * p1) & M64
    if n >= 32:
        v = [(seed + p1 + p2) & M64, (seed + p2) & M64, seed, (seed - p1) & M64]
        while i + 32 <= n:
            for j in range(4):
                v[j] = rnd(v[j], struct.unpack_from("<Q", data, i + 8 * j)[0])
            i += 32
        h = (_rotl(v[0], 1) + _rotl(v[1], 7) + _rotl(v[2], 12) + _rotl(v[3], 18)) & M64
        for j in range(4):
            h = ((h ^ rnd(0, v[j])) * p1 + p4) & M64
    else:
        h = (seed + p5) & M64
    h = (h + n) & M64
    while i + 8 <= n:
        h = (_rotl(h ^ rnd(0, struct.unpack_from("<Q", data, i)[0]), 27) * p1 + p4) & M64
        i += 8
    if i + 4 <= n:
        h = (_rotl(h ^ (struct.unpack_from("<I", data, i)[0] * p1 & M64), 23) * p2 + p3) & M64
        i += 4
    while i < n:
        h = (_rotl(h ^ (data[i] * p5 & M64), 11) * p1) & M64
        i += 1
    h ^= h >> 33
    h = (h * p2) & M64
    h ^= h >> 29
    h = (h * p3) & M64
    return h ^ (h >> 32)


def twox128(s):
    b = s.encode()
    return struct.pack("<Q", xxh64(b, 0)).hex() + struct.pack("<Q", xxh64(b, 1)).hex()


def sub_count(rpc, pallet, item, cap=20000):
    prefix = "0x" + twox128(pallet) + twox128(item)
    n, start = 0, prefix
    while n < cap:
        j = post(rpc, {"jsonrpc": "2.0", "id": 1, "method": "state_getKeysPaged", "params": [prefix, 1000, start]})
        keys = j.get("result")
        if keys is None:
            raise RuntimeError(str(j.get("error"))[:100])
        n += len(keys)
        if len(keys) < 1000:
            break
        start = keys[-1]
    return n


def substrate(chain, rpc, items):
    """items: [(pallet, item, 種類)]"""
    name = post(rpc, {"jsonrpc": "2.0", "id": 1, "method": "system_chain", "params": []}).get("result")
    readers = []
    for pallet, item, kind in items:
        try:
            c = sub_count(rpc, pallet, item)
            readers.append(rd(f"{rpc} state_getKeysPaged（{pallet}.{item}）", "保管庫の鍵（1 件＝1 つの池か市場）", c, kind,
                              None if c else "0 件。保管庫の名前が違うか、本当に空かは未確認"))
        except Exception as e:  # noqa: BLE001
            readers.append(rd(f"{rpc} state_getKeysPaged（{pallet}.{item}）", f"失敗：{str(e)[:80]}", 0, kind))
    v = post(rpc, {"jsonrpc": "2.0", "id": 1, "method": "state_call", "params": ["Core_version", "0x"]})
    s = sim("call_tested", f"{rpc} state_call（ランタイム API）", "Core_version は返った。池の見積もりのランタイム API は試していない（引数の SCALE 符号化が要る）") \
        if v.get("result") else sim("none", None, f"state_call が通らない：{str(v.get('error'))[:80]}")
    return {"chain": chain, "node_says": name, "readers": readers, "sim": s}


def hydration():
    return substrate("polkadot:hydration", "https://hydration-rpc.n.dwellir.com",
                     [("Omnipool", "Assets", "dex_pools"), ("Stableswap", "Pools", "dex_pools"), ("XYK", "PoolAssets", "dex_pools"), ("LBP", "PoolData", "dex_pools")])


def acala():
    return substrate("polkadot:acala", "https://acala-rpc-0.aca-api.network",
                     [("Dex", "LiquidityPool", "dex_pools"), ("StableAsset", "Pools", "dex_pools"), ("CdpEngine", "CollateralParams", "lending_markets")])


def karura():
    return substrate("kusama:karura", "https://karura-rpc-0.aca-api.network",
                     [("Dex", "LiquidityPool", "dex_pools"), ("StableAsset", "Pools", "dex_pools"), ("CdpEngine", "CollateralParams", "lending_markets")])


def bifrost():
    return substrate("polkadot:bifrost", "https://hk.p.bifrost-rpc.liebi.com",
                     [("ZenlinkProtocol", "PairStatuses", "dex_pools"), ("StableAsset", "Pools", "dex_pools"), ("LendMarket", "Markets", "lending_markets")])


def interlay():
    return substrate("polkadot:interlay", "https://api.interlay.io/parachain",
                     [("DexGeneral", "PairStatuses", "dex_pools"), ("DexStable", "Pools", "dex_pools"), ("Loans", "Markets", "lending_markets")])


def assethub():
    return substrate("polkadot:asset-hub", "https://polkadot-asset-hub-rpc.polkadot.io", [("AssetConversion", "Pools", "dex_pools")])


def astar():
    return substrate("polkadot:astar", "https://rpc.astar.network", [("ZenlinkProtocol", "PairStatuses", "dex_pools")])


# ---------- Tezos ----------
def tezos():
    readers = []
    j = get("https://spicyb.sdaotools.xyz/api/rest/PoolListAll")
    readers.append(rd("https://spicyb.sdaotools.xyz/api/rest/PoolListAll", "SpicySwap の池（組・残高）", len(j.get("pair_info") or [])))
    for fac, nm in (("KT1FWHLMk5tHbwuSsp31S4Jum4dTVmkXpfJw", "QuipuSwap FA1.2 の工場"), ("KT1PvEyN1xCFCgorN92QCfYjw3axS6jawCiJ", "QuipuSwap FA2 の工場（旧）"),
                    ("KT1SwH9P1Tx8a58Mm6qBExQFTcy2rwZyZiXS", "QuipuSwap FA2 の工場"), ("KT1Lw8hCoaBrHeTeMXbqHPG4sS4K1xn7yKcD", "QuipuSwap FA1.2 の工場（旧）")):
        c = get(f"https://api.tzkt.io/v1/contracts/count?creator={fac}")
        readers.append(rd(f"https://api.tzkt.io/v1/contracts?creator={fac}", f"{nm}が作った契約（1 件＝1 つの池）", c))
    st = get("https://api.tzkt.io/v1/contracts/KT1TxqZ8QtKvLu3V3JH7Gx58n7Co8pgtpQU5/storage")
    readers.append(rd("https://api.tzkt.io/v1/contracts/KT1TxqZ8QtKvLu3V3JH7Gx58n7Co8pgtpQU5/storage", "Sirius（tzBTC/XTZ の池）の保管庫：xtzPool・tokenPool", 1 if st.get("xtzPool") else 0))
    return {"chain": "tezos", "readers": readers,
            "not_found": ["Plenty の一覧（https://config.mainnet.plenty.network/pools・https://api.plenty.network/... は接続できない）", "Youves の市場の一覧", "TzKT の alias での絞り込みは契約には効かない"],
            "sim": sim("none", None, "池の保管庫（tez_pool・token_pool）は TzKT で読める。取引の試算（ノードの run_operation・run_script_view）は試していない")}


# ---------- Waves ----------
def waves():
    readers = []
    wx = get("https://wx.network/api/v1/liquidity_pools/stats")["items"]
    readers.append(rd("https://wx.network/api/v1/liquidity_pools/stats", "WX Network の池（アドレス・2 つの資産）", len(wx)))
    sw = get("https://backend.swop.fi/exchangers/data")["data"]
    readers.append(rd("https://backend.swop.fi/exchangers/data", "Swop.fi の池（残高・手数料）", len(sw)))
    try:
        pz = get("https://puzzle-js-back.herokuapp.com/api/v1/pools")
        readers.append(rd("https://puzzle-js-back.herokuapp.com/api/v1/pools", "Puzzle Swap の池", len(pz)))
    except Exception as e:  # noqa: BLE001
        readers.append(rd("https://puzzle-js-back.herokuapp.com/api/v1/pools", f"失敗：{type(e).__name__}", 0))
    s = sim("none")
    for p in wx[:5]:
        url = f"https://nodes.wavesnodes.com/utils/script/evaluate/{p['address']}"
        j = post(url, {"expr": "calculateAmountOutForSwapREADONLY(1000000, false, 0)"})
        out = (((j.get("result") or {}).get("value") or {}).get("_2") or {}).get("value")
        if out:
            s = sim("quote_tested", "ノードの POST /utils/script/evaluate/<池>（calculateAmountOutForSwapREADONLY）",
                    {"pool": p["address"], "amount_in": 1000000, "amount_out": out, "url": url})
            break
        s = sim("none", None, f"evaluate が答えない：{str(j)[:100]}")
    return {"chain": "waves", "readers": readers, "sim": s}


# ---------- Antelope（EOS・WAX・Telos） ----------
def alcor(chain, host):
    pools = get(f"https://{host}/api/v2/swap/pools", timeout=60)
    readers = [rd(f"https://{host}/api/v2/swap/pools", "Alcor の池（集中流動性：sqrtPriceX64・liquidity・tick）", len(pools))]
    s = sim("none")
    best = sorted((p for p in pools if p.get("active") and (p.get("tvlUSD") or 0) > 0), key=lambda p: -(p.get("tvlUSD") or 0))[:3]
    for p in best:
        a, b = p["tokenA"], p["tokenB"]
        amt = f"{1:.{a['decimals']}f}"
        try:
            j = get(f"https://{host}/api/v2/swapRouter/getRoute", params={"trade_type": "EXACT_INPUT", "input": a["id"], "output": b["id"], "amount": amt,
                                                                           "slippage": "0.30", "maxHops": 1})
            if j.get("output"):
                s = sim("quote_tested", f"https://{host}/api/v2/swapRouter/getRoute（maxHops=1 で池 1 つの経路）",
                        {"pool_id": p["id"], "route": j.get("route"), "input": f"{amt} {a['symbol']}", "output": f"{j['output']} {b['symbol']}"})
                break
        except Exception as e:  # noqa: BLE001
            s = sim("none", None, f"getRoute が答えない：{type(e).__name__}")
    return {"chain": chain, "readers": readers, "sim": s}


def eos():
    r = alcor("antelope:eos", "eos.alcor.exchange")
    try:
        n, lb = 0, None
        for _ in range(30):
            body = {"json": True, "code": "swap.defi", "scope": "swap.defi", "table": "pairs", "limit": 500}
            if lb is not None:
                body["lower_bound"] = lb
            j = post("https://eos.greymass.com/v1/chain/get_table_rows", body)
            n += len(j.get("rows") or [])
            if not j.get("more"):
                break
            lb = j.get("next_key")
        r["readers"].append(rd("https://eos.greymass.com/v1/chain/get_table_rows（swap.defi の pairs）", "Defibox の池（reserve0・reserve1。チェーンの表）", n))
    except Exception as e:  # noqa: BLE001
        r["readers"].append(rd("https://eos.greymass.com/v1/chain/get_table_rows（swap.defi の pairs）", f"失敗：{type(e).__name__}", 0))
    return r


def wax():
    return alcor("antelope:wax", "wax.alcor.exchange")


def telos():
    return alcor("antelope:telos", "telos.alcor.exchange")


def proton():
    return alcor("antelope:proton（XPR）", "proton.alcor.exchange")


# ---------- Ergo ----------
def ergo():
    j = get("https://api.ergodex.io/v1/amm/pools/stats", timeout=60)
    return {"chain": "ergo", "readers": [rd("https://api.ergodex.io/v1/amm/pools/stats", "Spectrum（ErgoDEX）の池（lockedX・lockedY）", len(j))],
            "not_found": ["https://api.spectrum.fi/v1/amm/... は 404"],
            "sim": sim("none", None, "池ごとの見積もりの API は見つけていない。残高からの定積の計算はできる（未実施）")}


# ---------- Radix ----------
def radix():
    n, cur, pages = 0, 0, 0
    while pages < 300:
        j = get(f"https://api.ociswap.com/pools?limit=100&cursor={cur}")
        n += len(j.get("data") or [])
        pages += 1
        nx = j.get("next_cursor")
        if not nx or not j.get("data"):
            break
        cur = nx
    readers = [rd("https://api.ociswap.com/pools?limit=100&cursor=N", "Ociswap の池", n, note=None if pages < 300 else "300 ページで打ち切り")]
    g = post("https://mainnet.radixdlt.com/status/gateway-status", {})
    readers.append(rd("https://mainnet.radixdlt.com/status/gateway-status", "Radix の Gateway（接続だけ）", 1 if g.get("ledger_state") else 0, "connection"))
    s = sim("none", None, "Ociswap の /preview/swap は 502。Gateway の /transaction/preview（試しの実行）は取引の組み立てが要るので試していない")
    try:
        r = requests.get("https://api.ociswap.com/preview/swap", params={
            "input_address": "resource_rdx1tknxxxxxxxxxradxrdxxxxxxxxx009923554798xxxxxxxxxradxrd", "input_amount": "10",
            "output_address": "resource_rdx1t4upr78guuapv5ept7d7ptekk9mqhy605zgms33mcszen8l9fac8vf"}, timeout=30, headers=H)
        if r.status_code == 200 and r.json().get("output_amount"):
            s = sim("quote_tested", "https://api.ociswap.com/preview/swap", {"output_amount": r.json().get("output_amount")})
    except Exception:  # noqa: BLE001
        pass
    return {"chain": "radix", "readers": readers, "not_found": ["CaviarNine の一覧（https://api-core.caviarnine.com/v1.0/public/pools は接続できない）"], "sim": s}


# ---------- Flow ----------
def flow_script(code):
    r = requests.post("https://rest-mainnet.onflow.org/v1/scripts", json={"script": base64.b64encode(code.encode()).decode(), "arguments": []},
                      timeout=30, headers=H)
    if r.status_code != 200:
        raise RuntimeError(r.text[:160])
    return json.loads(base64.b64decode(r.json()))


def flow():
    n = int(flow_script("import SwapFactory from 0xb063c16cac85dbd1\naccess(all) fun main(): Int { return SwapFactory.getAllPairsLength() }")["value"])
    readers = [rd("https://rest-mainnet.onflow.org/v1/scripts（SwapFactory.getAllPairsLength）", "IncrementFi の池の数（Cadence の読み取りスクリプト）", n)]
    try:
        m = flow_script("import LendingComptroller from 0xf80cb737bfe7c792\naccess(all) fun main(): Int { return LendingComptroller.getAllMarkets().length }")
        readers.append(rd("https://rest-mainnet.onflow.org/v1/scripts（LendingComptroller.getAllMarkets）", "IncrementFi の貸し借りの市場の数", int(m["value"]), "lending_markets"))
    except Exception as e:  # noqa: BLE001
        readers.append(rd("https://rest-mainnet.onflow.org/v1/scripts（LendingComptroller.getAllMarkets）", f"失敗：{str(e)[:100]}", 0, "lending_markets"))
    s = sim("call_tested", "https://rest-mainnet.onflow.org/v1/scripts（読み取りスクリプト）", "池の数は返った。見積もりは下で試す")
    try:
        code = ("import SwapFactory from 0xb063c16cac85dbd1\nimport SwapRouter from 0xa6850776a94e6551\n"
                "access(all) fun main(): [AnyStruct] {\n  let info = SwapFactory.getSlicedPairInfos(from: 0, to: 1)[0] as! [AnyStruct]\n"
                "  let k0 = info[0] as! String\n  let k1 = info[1] as! String\n"
                "  let out = SwapRouter.getAmountsOut(amountIn: 1.0, tokenKeyPath: [k0, k1])\n  return [k0, k1, out[1]]\n}")
        v = flow_script(code)["value"]
        s = sim("quote_tested", "https://rest-mainnet.onflow.org/v1/scripts（SwapRouter.getAmountsOut を池の 2 トークンで）",
                {"token_in": v[0]["value"], "token_out": v[1]["value"], "amount_in": "1.0", "amount_out": v[2]["value"]})
    except Exception as e:  # noqa: BLE001
        s["detail"] = f"見積もりのスクリプトは失敗：{str(e)[:160]}"
    return {"chain": "flow", "readers": readers, "sim": s}


# ---------- Hedera ----------
def hedera():
    v1 = get("https://api.saucerswap.finance/pools", timeout=90)
    readers = [rd("https://api.saucerswap.finance/pools", "SaucerSwap V1 の池（残高つき）", len(v1))]
    try:
        v2 = get("https://api.saucerswap.finance/v2/pools", timeout=90)
        readers.append(rd("https://api.saucerswap.finance/v2/pools", "SaucerSwap V2 の池（集中流動性）", len(v2)))
    except Exception as e:  # noqa: BLE001
        readers.append(rd("https://api.saucerswap.finance/v2/pools", f"失敗：{type(e).__name__}", 0))
    num = int(v1[0]["contractId"].split(".")[-1])
    to = "0x" + hex(num)[2:].rjust(40, "0")
    j = post("https://mainnet-public.mirrornode.hedera.com/api/v1/contracts/call", {"data": "0x0902f1ac", "to": to, "block": "latest"})
    s = sim("call_tested", "ミラーノードの POST /api/v1/contracts/call（eth_call と同じ）",
            {"pool": v1[0]["contractId"], "getReserves": (j.get("result") or "")[:130], "note": "池の getReserves は返った。ルーターの見積もり関数は試していない"}) \
        if j.get("result") else sim("none", None, f"contracts/call が通らない：{str(j)[:100]}")
    return {"chain": "hedera", "readers": readers, "sim": s}


# ---------- Stacks（ALEX 以外） ----------
def stacks():
    base = "https://api.hiro.so/v2/contracts/call-read/SP1Y5YSTAHZ88XYK1VPDH24GY0HPX5J4JECTMY4A1/univ2-core"
    body = {"sender": "SP1Y5YSTAHZ88XYK1VPDH24GY0HPX5J4JECTMY4A1", "arguments": []}
    j = post(f"{base}/get-nr-pools", body)
    n = int(j["result"][4:], 16) if j.get("okay") else 0
    readers = [rd(f"{base}/get-nr-pools", "Velar の池の数（契約の読み取り専用の関数）", n)]
    try:
        b = get("https://api.bitflowapis.finance/getAllTokensAndPools", timeout=60)
        readers.append(rd("https://api.bitflowapis.finance/getAllTokensAndPools", "Bitflow のトークン（池の一覧は返らなかった）", len(b.get("tokens") or []), "tokens"))
    except Exception as e:  # noqa: BLE001
        readers.append(rd("https://api.bitflowapis.finance/getAllTokensAndPools", f"失敗：{type(e).__name__}", 0, "tokens"))
    p = post(f"{base}/get-pool", {**body, "arguments": ["0x0100000000000000000000000000000001"]})
    s = sim("call_tested", "Hiro の POST /v2/contracts/call-read/<契約>/<関数>（読み取り専用の呼び出し）",
            "Velar の get-pool(1) は reserve0・reserve1 を返した。見積もりの関数は試していない") if p.get("okay") else sim("none", None, str(p)[:100])
    return {"chain": "stacks", "readers": readers, "not_found": ["https://api.velar.co/pools は接続できない", "Zest・Granite（貸し借り）の一覧"], "sim": s}


# ---------- Zilliqa ----------
def zilliqa():
    j = post("https://api.zilliqa.com", {"id": "1", "jsonrpc": "2.0", "method": "GetSmartContractSubState",
                                         "params": ["459CB2d3BAF7e61cFbD5FE362f289aE92b2BaBb0", "pools", []]}, timeout=60)
    pools = (j.get("result") or {}).get("pools") or {}
    return {"chain": "zilliqa", "readers": [rd("https://api.zilliqa.com GetSmartContractSubState（ZilSwap の pools）", "ZilSwap の池（ZIL の残高・トークンの残高）", len(pools))],
            "sim": sim("none", None, "契約の状態（残高）は読める。呼び出しの試算の道具は見つけていない。残高からの定積の計算はできる（未実施）")}


# ---------- ICON ----------
def icon():
    j = get("https://balanced.icon.community/api/v1/pools", timeout=60)
    b = post("https://ctz.solidwallet.io/api/v3", {"jsonrpc": "2.0", "id": 1, "method": "icx_getLastBlock"})
    return {"chain": "icon", "readers": [rd("https://balanced.icon.community/api/v1/pools", "Balanced の池（base・quote の量）", len(j)),
                                        rd("https://ctz.solidwallet.io/api/v3 icx_getLastBlock", "ICON のノード（接続だけ）", 1 if b.get("result") else 0, "connection")],
            "sim": sim("none", None, "icx_call（読み取りの呼び出し）はあるが、Balanced の DEX の契約のアドレスを確かめられず、試せていない")}


# ---------- Provenance ----------
def provenance():
    j = get("https://api.provenance.io/provenance/exchange/v1/markets?pagination.count_total=true&pagination.limit=200")
    n = int((j.get("pagination") or {}).get("total") or len(j.get("markets") or []))
    return {"chain": "cosmos:provenance", "readers": [rd("https://api.provenance.io/provenance/exchange/v1/markets", "exchange モジュールの市場（板）", n, "orderbook_markets")],
            "sim": sim("none", None, "池（AMM）ではなく板。見積もりの道具は見つけていない")}


# ---------- 接続だけ確かめたもの ----------
def aleo():
    h = get("https://api.explorer.provable.com/v1/mainnet/block/height/latest")
    m = get("https://api.explorer.provable.com/v1/mainnet/program/arcn_pool_v2_2_4.aleo/mappings")
    return {"chain": "aleo", "readers": [rd("https://api.explorer.provable.com/v1/mainnet/program/arcn_pool_v2_2_4.aleo/mappings", f"Arcane の池のプログラムの表の名前：{m}（高さ {h}）", 0,
                                            "mapping_names", "表の名前は読めるが、鍵（池）を並べる方法は見つけていない")],
            "sim": sim("none", None, "見つけていない")}


def fuel():
    j = post("https://mainnet.fuel.network/v1/graphql", {"query": "{ chain { name latestBlock { height } } }"})
    ok = bool((j.get("data") or {}).get("chain"))
    return {"chain": "fuel", "readers": [rd("https://mainnet.fuel.network/v1/graphql", "Fuel のノード（接続だけ）", 1 if ok else 0, "connection")],
            "not_found": ["Mira の池の一覧（https://prod.api.mira.ly/pools・https://api.mira.ly/pools は接続できない）"],
            "sim": sim("none", None, "GraphQL に dryRun（試しの実行）はあるが、取引の組み立てが要るので試していない")}


def movement():
    j = get("https://mainnet.movementnetwork.xyz/v1")
    v = post("https://mainnet.movementnetwork.xyz/v1/view", {"function": "0x1::chain_id::get", "type_arguments": [], "arguments": []})
    s = sim("call_tested", "https://mainnet.movementnetwork.xyz/v1/view（Move の view 関数）", f"0x1::chain_id::get は {v} を返した。DEX の見積もりの関数は試していない") \
        if isinstance(v, list) else sim("none", None, str(v)[:100])
    return {"chain": "movement", "readers": [rd("https://mainnet.movementnetwork.xyz/v1", "Movement のノード（接続だけ）", 1 if j.get("chain_id") else 0, "connection")],
            "not_found": ["DEX の池の一覧（鍵なしの API は見つけていない）"], "sim": s}


def sei_native():
    j = get("https://rest.sei-apis.com/cosmwasm/wasm/v1/code?pagination.limit=1&pagination.count_total=true")
    n = int((j.get("pagination") or {}).get("total") or 0)
    return {"chain": "cosmos:pacific-1（Sei の CosmWasm 側）", "readers": [rd("https://rest.sei-apis.com/cosmwasm/wasm/v1/code", "置かれた CosmWasm のコードの数", n, "wasm_codes")],
            "not_found": ["CosmWasm の DEX の池の一覧（工場の契約を確かめていない）"],
            "sim": sim("none", None, "CosmWasm の smart query（読み取り）はあるが、池の契約を確かめていないので試していない")}


def kaspa():
    j = get("https://api.kaspa.org/info/blockdag")
    k = get("https://api.kasplex.org/v1/krc20/tokenlist")
    return {"chain": "kaspa", "readers": [rd("https://api.kaspa.org/info/blockdag", "Kaspa のノード（接続だけ）", 1 if j.get("networkName") else 0, "connection"),
                                         rd("https://api.kasplex.org/v1/krc20/tokenlist", "KRC-20 のトークン（最初のページ）", len(k.get("result") or []), "tokens")],
            "not_found": ["Kaspa の本体には契約が無く、DEX の池は無い（KRC-20 は刻印）。L2 の Kasplex は EVM"],
            "sim": sim("none", None, "見つけていない")}


def conflux_core():
    j = post("https://main.confluxrpc.com", {"jsonrpc": "2.0", "id": 1, "method": "cfx_epochNumber", "params": []})
    return {"chain": "conflux-core", "readers": [rd("https://main.confluxrpc.com cfx_epochNumber", "Conflux Core のノード（接続だけ）", 1 if j.get("result") else 0, "connection")],
            "not_found": ["Core 側の DEX の池の一覧（Swappi は eSpace＝EVM 側）"],
            "sim": sim("none", None, "cfx_call（読み取りの呼び出し）はあるが、相手の契約を確かめていないので試していない")}


CHAINS = [hydration, acala, karura, bifrost, interlay, assethub, astar, tezos, waves, eos, wax, telos, proton, ergo, radix, flow, hedera, stacks, zilliqa, icon,
          provenance, aleo, fuel, movement, sei_native, kaspa, conflux_core]
NOT_REACHED = ["Parallel・Centrifuge・Moonbeam 以外の Polkadot/Kusama のパラチェーン（Phala・Pendulum・Basilisk など）", "Antelope の UX・Ultra（https://ultra.alcor.exchange は 502）",
               "Stacks の Zest・Granite・StackingDAO・Charisma", "Tezos の Plenty・Youves・3Route", "Radix の CaviarNine・DefiPlaza・WEFT（貸し借り）",
               "Waves の Puzzle Lend・Vires（貸し借り）", "Ergo の SigmaUSD・Duckpools", "Flow の他の DEX（BloctoSwap・KittyPunch＝EVM 側）",
               "Hedera の HeliSwap・Bonzo（貸し借り）", "Fuel の Mira・Swaylend", "Movement の各 DEX", "Zilliqa の他の DEX（XCAD など）", "ICON の他のプロトコル",
               "Bitcoin 側の Runes・BRC-20 の AMM（Dotswap など）", "Nervos CKB・Chia・Mina・Kadena・Elrond 以外の小さな非 EVM"]


def run(f):
    t = time.time()
    try:
        r = f()
    except Exception as e:  # noqa: BLE001
        r = {"chain": f.__name__, "readers": [], "sim": sim("none"), "error": f"{type(e).__name__}: {str(e)[:160]}"}
    cnt = sum(x["count"] for x in r["readers"] if x["kind"] in ("dex_pools", "lending_markets", "orderbook_markets"))
    r["markets_read"] = cnt
    r["has_reader"] = cnt > 0
    r["feasibility"] = "undetermined"          # ここでは可否を決めない
    r["seconds"] = round(time.time() - t, 1)
    r["checked_at"] = now()
    return r


def main():
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(run, CHAINS))
    out = {
        "at": now(), "chains_attempted": len(res),
        "chains_with_reader": sum(1 for r in res if r["has_reader"]),
        "chains_with_quote_tested": sum(1 for r in res if r["sim"]["level"] == "quote_tested"),
        "chains_with_call_tested": sum(1 for r in res if r["sim"]["level"] == "call_tested"),
        "chains_with_nothing": sum(1 for r in res if not r["has_reader"]),
        "markets_read": sum(r["markets_read"] for r in res),
        "examined": len(res), "can": 0, "cannot": 0, "undetermined": len(res), "unexamined": len(NOT_REACHED),
        "note": "ここでは可否を決めない（数と、試算の道具が見つかったかだけ）。全部 undetermined。unexamined は手を付けていない項目の数",
        "not_reached": NOT_REACHED,
        "evidence": [ev("conn_test", "各チェーンの readers の endpoint（実際に呼んだ結果の数）"),
                     ev("simulation", "sim.level が quote_tested のチェーンは、池を指定した見積もりを 1 回実際に呼んだ"),
                     ev("official_spec", "https://github.com/Cyan4973/xxHash/blob/dev/doc/xxhash_spec.md（Substrate の保管庫の鍵の twox128）")],
        "markets": res,
    }
    save("readers_more.json", out)
    for r in res:
        print(r["chain"], "| 読めた数", r["markets_read"], "| 試算", r["sim"]["level"], "|", r.get("error") or "",
              "|", [(x["count"], x["endpoint"][:60]) for x in r["readers"]])
    print(json.dumps({k: v for k, v in out.items() if k not in ("markets", "evidence", "not_reached")}, ensure_ascii=False))


if __name__ == "__main__":
    assert twox128("System") == "26aa394eea5630e07c48ae0c9558cef7", "twox128 の実装が違う"
    main()
