"""非 EVM チェーンと取引所の読み取り：読み口を 1 つずつ実際に呼び、市場を列挙する。

・読み口の表（READERS）＝チェーンやプロトコルが公開している API・RPC・インデクサ。呼んで応答が読めたものだけ「読めた」にする。
・Cosmos 系は、つながった全チェーンの REST に「市場を持つモジュール」の道（PATHS）を当てて、どのチェーンに何があるかを測る。
・取引所は ccxt の fetch_tickers（1 回で全銘柄の気配）で、同じ銘柄の買い気配・売り気配が 2 つ以上の取引所で読めるかを数える。
判定：
  読めた市場の数は「発見」。アビトラの「候補」＝同じ組に残高のある池（または気配のある取引所）が 2 つ以上。
  非 EVM の swap・清算の試算は、まだ道具が無いので「できる」とは書かない（未調査）。取引所は注文の試算の仕組みが無いので、
  気配が両方読めた銘柄を「気配で確認」として別に数える。
読むだけ。鍵は使わない。出力は data/coverage/nonevm_scan.json・cex_enum.json。

使い方：python coverage/nonevm_scan.py [readers|cosmos|cex|all]
"""
import base64
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from common import UA, ev, load, now, save

H = {**UA, "Accept": "application/json"}


def get(url, timeout=40, **kw):
    r = requests.get(url, timeout=timeout, headers=H, **kw)
    r.raise_for_status()
    return r.json()


def post(url, body, timeout=40):
    r = requests.post(url, json=body, timeout=timeout, headers={**H, "Content-Type": "application/json"})
    r.raise_for_status()
    return r.json()


def multi(pairs):
    """[(tokenA, tokenB, 残高があるか)] → (池の数, 残高のある池, 同じ組に残高のある池が 2 つ以上ある組)"""
    g = {}
    live = 0
    for a, b, ok in pairs:
        if ok and a and b:
            live += 1
            k = tuple(sorted((str(a), str(b))))
            g[k] = g.get(k, 0) + 1
    return {"pools": len(pairs), "pools_with_liquidity": live, "pairs": len(g), "pairs_multi_pool": sum(1 for v in g.values() if v >= 2)}


NEAR_RPC = ["https://free.rpc.fastnear.com", "https://near.drpc.org", "https://rpc.shitzuapes.xyz", "https://rpc.mainnet.near.org"]


def near_view(account, method, args=None):
    """NEAR の契約の view 関数を呼ぶ。接続先を順に回す（公式の接続先は回数制限が厳しい）。"""
    a = base64.b64encode(json.dumps(args or {}).encode()).decode()
    last = None
    for i in range(len(NEAR_RPC) * 2):
        url = NEAR_RPC[(near_view.n + i) % len(NEAR_RPC)]
        try:
            j = post(url, {"jsonrpc": "2.0", "id": 1, "method": "query", "params": {
                "request_type": "call_function", "finality": "final", "account_id": account, "method_name": method, "args_base64": a}}, timeout=20)
            if "result" in j and "result" in j["result"]:
                near_view.n += 1
                return json.loads(bytes(j["result"]["result"]).decode())
            last = RuntimeError(str(j.get("error") or j["result"].get("error"))[:120])
            if "result" in j:           # 契約が返したエラー（接続先のせいではない）
                raise last
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.5)
    raise last


near_view.n = 0


# ---- 読み口（1 つずつ：何を読むか・どこを呼ぶか・読めた数）----

def r_raydium():
    n, pages = 0, 0
    for page in range(1, 41):
        d = get(f"https://api-v3.raydium.io/pools/info/list?poolType=all&poolSortField=liquidity&sortType=desc&pageSize=1000&page={page}")["data"]
        n += len(d["data"])
        pages += 1
        if not d.get("hasNextPage"):
            break
        time.sleep(0.3)
    return {"markets": n, "at_least": pages == 40, "note": "残高の多い順に 4 万件まで読んだ" if pages == 40 else None}


def r_orca():
    n, cur = 0, None
    for _ in range(40):
        j = get("https://api.orca.so/v2/solana/pools?size=1000" + (f"&next={cur}" if cur else ""))
        n += len(j["data"])
        cur = ((j.get("meta") or {}).get("cursor") or {}).get("next")
        if not cur:
            break
    return {"markets": n, "at_least": bool(cur)}


def r_jupiter():
    j = get("https://lite-api.jup.ag/swap/v1/quote?inputMint=So11111111111111111111111111111111111111112"
            "&outputMint=EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v&amount=100000000")
    return {"markets": None, "sim_available": bool(j.get("outAmount")), "note": f"経路つきの見積もりが返る（{len(j.get('routePlan') or [])} 本の足）。Solana の swap の試算に使える"}


def r_kamino():
    j = get("https://api.kamino.finance/v2/kamino-market")
    return {"markets": len(j)}


def r_save():
    j = get("https://api.save.finance/v1/markets/configs?scope=all&deployment=production", timeout=90)
    return {"markets": len(j), "sub_markets": sum(len(m.get("reserves") or []) for m in j)}


def r_cetus():
    j = get("https://api-sui.cetus.zone/v2/sui/stats_pools?limit=1")
    return {"markets": j["data"]["total"]}


def r_navi():
    return {"markets": len(get("https://open-api.naviprotocol.io/api/navi/pools")["data"])}


def r_sui_graphql():
    j = post("https://graphql.mainnet.sui.io/graphql", {"query": "{ chainIdentifier }"})
    return {"markets": None, "note": "Sui の GraphQL（オブジェクト・イベントを読める。JSON-RPC は廃止）: " + str(j["data"]["chainIdentifier"])}


def r_aptos():
    j = post("https://api.mainnet.aptoslabs.com/v1/graphql", {"query": "{ ledger_infos { chain_id } }"})
    return {"markets": None, "note": f"Aptos のノード REST とインデクサ GraphQL（chain_id {j['data']['ledger_infos'][0]['chain_id']}）。プロトコルごとの読み取りは未実装"}


def r_ekubo():
    j = get("https://prod-api.ekubo.org/overview/pairs")
    tp = j.get("topPairs") or []
    return {"markets": len(tp), "note": "Ekubo の組の一覧（複数チェーンの分を含む）"}


def r_vesu():
    j = get("https://api.vesu.xyz/pools", timeout=60)["data"]
    return {"markets": len(j), "active": sum(1 for p in j if not p.get("isDeprecated"))}


def r_stonfi():
    pl = get("https://api.ston.fi/v1/pools", timeout=90)["pool_list"]
    return multi([(p.get("token0_address"), p.get("token1_address"), int(p.get("reserve0") or 0) > 0 and int(p.get("reserve1") or 0) > 0) for p in pl])


def r_dedust():
    pl = get("https://api.dedust.io/v2/pools-lite", timeout=120)
    return multi([((p.get("assets") or [None, None])[0], (p.get("assets") or [None, None])[1],
                   all(int(x or 0) > 0 for x in (p.get("reserves") or [0, 0]))) for p in pl])


def r_ref():
    return {"markets": near_view("v2.ref-finance.near", "get_number_of_pools")}


def r_burrow():
    return {"markets": len(near_view("contract.main.burrow.near", "get_assets_paged"))}


def r_xrpl():
    out, marker = [], None
    for _ in range(60):
        p = {"ledger_index": "validated", "type": "amm", "limit": 400}
        if marker:
            p["marker"] = marker
        j = post("https://xrplcluster.com", {"method": "ledger_data", "params": [p]})["result"]
        out += j.get("state") or []
        marker = j.get("marker")
        if not marker:
            break
    def a(x):
        return x.get("currency", "") + ":" + x.get("issuer", "") if isinstance(x, dict) else str(x)
    r = {"markets": len(out), "at_least": bool(marker), "note": "XRPL の AMM。同じ組の AMM は 1 つだけなので、相手は台帳の板（book_offers）"}
    r["pairs"] = len({tuple(sorted((a(s.get("Asset")), a(s.get("Asset2"))))) for s in out})
    return r


def r_stellar():
    n, url = 0, "https://horizon.stellar.org/liquidity_pools?limit=200"
    for _ in range(25):
        j = get(url)
        recs = j["_embedded"]["records"]
        n += len(recs)
        if len(recs) < 200:
            return {"markets": n}
        url = j["_links"]["next"]["href"]
    return {"markets": n, "at_least": True}


def r_tinyman():
    return {"markets": get("https://mainnet.analytics.tinyman.org/api/v1/pools/?limit=1")["count"]}


def r_mex():
    out = []
    for frm in range(0, 5000, 500):
        j = get(f"https://api.multiversx.com/mex/pairs?size=500&from={frm}")
        out += j
        if len(j) < 500:
            break
    return multi([(p.get("baseId"), p.get("quoteId"), (p.get("totalValue") or 0) > 0) for p in out])


def r_saucer():
    j = get("https://api.saucerswap.finance/pools", timeout=120)
    return multi([((p.get("tokenA") or {}).get("id"), (p.get("tokenB") or {}).get("id"),
                   int(p.get("tokenReserveA") or 0) > 0 and int(p.get("tokenReserveB") or 0) > 0) for p in j])


def r_alex():
    return {"markets": len(get("https://api.alexlab.co/v1/public/pools")["data"])}


def r_icpswap():
    j = get("https://api.icpswap.com/info/pool/all", timeout=120)["data"]
    return multi([(p.get("token0LedgerId"), p.get("token1LedgerId"), True) for p in j])


def r_osmosis():
    pl = get("https://lcd.osmosis.zone/osmosis/poolmanager/v1beta1/all-pools", timeout=180)["pools"]
    rows = []
    for p in pl:
        if p.get("pool_assets"):
            a = p["pool_assets"]
            if len(a) == 2:
                rows.append((a[0]["token"]["denom"], a[1]["token"]["denom"], all(int(x["token"]["amount"]) > 0 for x in a)))
        elif p.get("token0"):
            rows.append((p["token0"], p["token1"], int(float(p.get("current_tick_liquidity") or 0)) > 0))
        elif p.get("pool_liquidity") and len(p["pool_liquidity"]) == 2:
            a = p["pool_liquidity"]
            rows.append((a[0]["denom"], a[1]["denom"], all(int(x["amount"]) > 0 for x in a)))
    r = multi(rows)
    r["pools_all_types"] = len(pl)
    return r


def r_kava():
    c = get("https://api.data.kava.io/kava/cdp/v1beta1/params")["params"]["collateral_params"]
    h = get("https://api.data.kava.io/kava/hard/v1beta1/params")["params"]["money_markets"]
    return {"markets": len(c) + len(h), "note": f"CDP の担保 {len(c)}・Hard の貸付 {len(h)}"}


def r_injective():
    s = get("https://sentry.lcd.injective.network/injective/exchange/v1beta1/spot/markets", timeout=60)["markets"]
    d = get("https://sentry.lcd.injective.network/injective/exchange/v1beta1/derivative/markets", timeout=60)["markets"]
    return {"markets": len(s) + len(d), "note": f"板の現物 {len(s)}・無期限など {len(d)}"}


def r_dydx():
    return {"markets": len(get("https://indexer.dydx.trade/v4/perpetualMarkets")["markets"])}


def r_hyperliquid():
    p = post("https://api.hyperliquid.xyz/info", {"type": "meta"})["universe"]
    s = post("https://api.hyperliquid.xyz/info", {"type": "spotMeta"})["universe"]
    return {"markets": len(p) + len(s), "note": f"無期限 {len(p)}・現物 {len(s)}"}


def r_tron():
    j = post("https://api.trongrid.io/jsonrpc", {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []})
    return {"markets": None, "note": f"EVM と同じ JSON-RPC（eth_call・eth_getLogs）が通る。ブロック {int(j['result'], 16)}。ただし鍵なしの TronGrid は"
            " 2 ブロック以上の eth_getLogs で回数制限（300 credits/s）に当たり、過去の列挙はできなかった（12-24 実測）。鍵つきの接続先か自前のノードが要る"}


def r_starknet():
    j = post("https://starknet-rpc.publicnode.com", {"jsonrpc": "2.0", "id": 1, "method": "starknet_blockNumber", "params": []})
    return {"markets": None, "note": f"Starknet の JSON-RPC（starknet_call・starknet_getEvents）。ブロック {j['result']}"}


def cnt(url, pick=None, method="get", body=None, timeout=90):
    """一覧を返す読み口：件数だけ数える。pick＝一覧の入っている鍵（無ければ応答そのもの）。"""
    def f():
        j = get(url, timeout=timeout) if method == "get" else post(url, body or {}, timeout=timeout)
        rows = j
        for k in (pick or []):
            rows = rows[k]
        return {"markets": rows if isinstance(rows, int) else len(rows)}
    return f


def r_quote(url, key, note, body=None):
    """見積もりを返す読み口：値が返るかだけ確かめる（試算に使えるか）。"""
    def f():
        j = post(url, body) if body else get(url)
        v = j
        for k in key:
            v = v[k]
        return {"markets": None, "sim_available": bool(v), "note": note}
    return f


USDC_ST = "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN"
STRK_ETH, STRK_USDC = "0x049d36570d4e46f48e99674bd3fcc84644ddd6b96f7c741b1562b82f9e004dc7", "0x053c91253bc9682c04929ca02ed00b3e423f6710d2ee7e0d5ebb06f3ecf368a8"
MORE = [
    ("sui", "Aftermath", "dex", "池の一覧", "https://aftermath.finance/api/pools", cnt("https://aftermath.finance/api/pools", method="post")),
    ("sui", "Bluefin（現物）", "dex", "池の一覧", "https://swap.api.sui-prod.bluefin.io/api/v1/pools/info", cnt("https://swap.api.sui-prod.bluefin.io/api/v1/pools/info")),
    ("sui", "Momentum", "dex", "池の一覧", "https://api.mmt.finance/pools/v3", cnt("https://api.mmt.finance/pools/v3", ["data"])),
    ("aptos", "Thala", "dex", "池の一覧", "https://app.thala.fi/api/liquidity-pools", cnt("https://app.thala.fi/api/liquidity-pools", ["data"])),
    ("starknet", "AVNU", "sim", "swap の見積もり（経路つき）", "https://starknet.api.avnu.fi/swap/v2/quotes",
     r_quote(f"https://starknet.api.avnu.fi/swap/v2/quotes?sellTokenAddress={STRK_ETH}&buyTokenAddress={STRK_USDC}&sellAmount=0x2386f26fc10000", [0, "buyAmount"],
             "複数の DEX をまたぐ見積もり。DEX の一覧は /swap/v2/sources")),
    ("starknet", "Ekubo の見積もり", "sim", "swap の見積もり（Ekubo の池）", "https://prod-api-quoter.ekubo.org/{chain}/{amount}/{tokenA}/{tokenB}",
     r_quote(f"https://prod-api-quoter.ekubo.org/23448594291968334/10000000000000000/{STRK_ETH}/{STRK_USDC}", ["total_calculated"], "Ekubo の池だけの見積もり")),
    ("cardano", "Minswap の見積もり", "sim", "swap の見積もり（複数の DEX）", "https://agg-api.minswap.org/aggregator/estimate",
     r_quote("https://agg-api.minswap.org/aggregator/estimate", ["amount_out"], "Cardano の DEX をまたぐ見積もり",
             {"token_in": "lovelace", "token_out": "29d222ce763455e3d7a09a665ce554f00ac89d2e99a1a83d267170c64d494e", "amount": "1000000", "slippage": 0.5})),
    ("cardano", "DexHunter", "dex", "組ごとの池（DEX 別）", "https://api-us.dexhunterv3.app/stats/pools/ADA/{token}",
     cnt("https://api-us.dexhunterv3.app/stats/pools/ADA/29d222ce763455e3d7a09a665ce554f00ac89d2e99a1a83d267170c64d494e")),
    ("stellar", "Stellar の経路の見積もり", "sim", "台帳の経路（板とプール）", "https://horizon.stellar.org/paths/strict-send",
     r_quote(f"https://horizon.stellar.org/paths/strict-send?source_asset_type=native&source_amount=10&destination_assets=USDC:{USDC_ST}", ["_embedded", "records"],
             "板と流動性プールをまたぐ経路と受け取る量が返る")),
    ("xrpl", "XRPL の板", "orderbook", "台帳の板（book_offers）", "https://xrplcluster.com book_offers",
     r_quote("https://xrplcluster.com", ["result", "offers"], "AMM（amm_info）と板（book_offers）の両方を同じ接続先で読める",
             {"method": "book_offers", "params": [{"taker_gets": {"currency": "XRP"}, "taker_pays": {"currency": "USD", "issuer": "rhub8VRN55s94qWKDv6jmDy1pUykJzF3wq"}, "limit": 1}]})),
    ("algorand", "Pact", "dex", "池の数", "https://api.pact.fi/api/pools", cnt("https://api.pact.fi/api/pools?limit=1", ["count"])),
    ("algorand", "Vestige（複数の DEX）", "dex", "池の数", "https://api.vestigelabs.org/pools", cnt("https://api.vestigelabs.org/pools?network_id=0&limit=1", ["count"])),
    ("multiversx", "AshSwap aggregator（複数の DEX）", "dex", "池の一覧", "https://aggregator.ashswap.io/pools", cnt("https://aggregator.ashswap.io/pools")),
    ("cosmos:mayachain-mainnet-v1", "Maya", "dex", "池の一覧", "https://mayanode.mayachain.info/mayachain/pools", cnt("https://mayanode.mayachain.info/mayachain/pools")),
    ("cosmos:neutron-1", "Astroport（Neutron）", "dex", "池の一覧", "https://app.astroport.fi/api/pools?chainId=neutron-1", cnt("https://app.astroport.fi/api/pools?chainId=neutron-1")),
    ("cosmos:phoenix-1", "Astroport（Terra）", "dex", "池の一覧", "https://app.astroport.fi/api/pools?chainId=phoenix-1", cnt("https://app.astroport.fi/api/pools?chainId=phoenix-1")),
    ("cosmos:injective-1", "Astroport（Injective）", "dex", "池の一覧", "https://app.astroport.fi/api/pools?chainId=injective-1", cnt("https://app.astroport.fi/api/pools?chainId=injective-1")),
    ("cosmos:pacific-1", "Astroport（Sei）", "dex", "池の一覧", "https://app.astroport.fi/api/pools?chainId=pacific-1", cnt("https://app.astroport.fi/api/pools?chainId=pacific-1")),
    ("polkadot:hydration", "Hydration RPC", "node", "ノードの RPC（Substrate）", "https://hydration-rpc.n.dwellir.com",
     r_quote("https://hydration-rpc.n.dwellir.com", ["result"], "Substrate の RPC（state_call・state_getStorage）。池の読み取りは未実装",
             {"jsonrpc": "2.0", "id": 1, "method": "system_chain", "params": []})),
]

# (チェーン, 名前, 種類, 何を読むか, 呼ぶ先, 関数)
READERS = [
    ("solana", "Raydium", "dex", "池の一覧", "https://api-v3.raydium.io/pools/info/list", r_raydium),
    ("solana", "Orca", "dex", "池の一覧", "https://api.orca.so/v2/solana/pools", r_orca),
    ("solana", "Jupiter", "sim", "swap の見積もり（経路つき）", "https://lite-api.jup.ag/swap/v1/quote", r_jupiter),
    ("solana", "Kamino", "lending", "貸付の市場", "https://api.kamino.finance/v2/kamino-market", r_kamino),
    ("solana", "Save（旧 Solend）", "lending", "貸付の市場と資産", "https://api.save.finance/v1/markets/configs", r_save),
    ("sui", "Cetus", "dex", "池の数", "https://api-sui.cetus.zone/v2/sui/stats_pools", r_cetus),
    ("sui", "NAVI", "lending", "貸付の資産", "https://open-api.naviprotocol.io/api/navi/pools", r_navi),
    ("sui", "Sui GraphQL", "node", "オブジェクト・イベント", "https://graphql.mainnet.sui.io/graphql", r_sui_graphql),
    ("aptos", "Aptos ノード・インデクサ", "node", "リソース・イベント", "https://api.mainnet.aptoslabs.com/v1", r_aptos),
    ("starknet", "Starknet RPC", "node", "契約の呼び出し・イベント", "https://starknet-rpc.publicnode.com", r_starknet),
    ("starknet", "Ekubo", "dex", "組の一覧", "https://prod-api.ekubo.org/overview/pairs", r_ekubo),
    ("starknet", "Vesu", "lending", "貸付のプール", "https://api.vesu.xyz/pools", r_vesu),
    ("tron", "Tron JSON-RPC", "node", "EVM と同じ読み取り", "https://api.trongrid.io/jsonrpc", r_tron),
    ("ton", "STON.fi", "dex", "池と残高", "https://api.ston.fi/v1/pools", r_stonfi),
    ("ton", "DeDust", "dex", "池と残高", "https://api.dedust.io/v2/pools-lite", r_dedust),
    ("near", "Ref Finance", "dex", "池の数（契約の view）", "https://rpc.mainnet.near.org → v2.ref-finance.near", r_ref),
    ("near", "Burrow", "lending", "貸付の資産（契約の view）", "https://rpc.mainnet.near.org → contract.main.burrow.near", r_burrow),
    ("xrpl", "XRPL AMM", "dex", "AMM の一覧（台帳）", "https://xrplcluster.com ledger_data type=amm", r_xrpl),
    ("stellar", "Stellar 流動性プール", "dex", "プールの一覧", "https://horizon.stellar.org/liquidity_pools", r_stellar),
    ("algorand", "Tinyman", "dex", "池の数", "https://mainnet.analytics.tinyman.org/api/v1/pools/", r_tinyman),
    ("multiversx", "xExchange", "dex", "組の一覧", "https://api.multiversx.com/mex/pairs", r_mex),
    ("hedera", "SaucerSwap", "dex", "池と残高", "https://api.saucerswap.finance/pools", r_saucer),
    ("stacks", "ALEX", "dex", "池の一覧", "https://api.alexlab.co/v1/public/pools", r_alex),
    ("icp", "ICPSwap", "dex", "池の一覧", "https://api.icpswap.com/info/pool/all", r_icpswap),
    ("cosmos:osmosis-1", "Osmosis", "dex", "全部の池と残高", "https://lcd.osmosis.zone/osmosis/poolmanager/v1beta1/all-pools", r_osmosis),
    ("cosmos:kava_2222-10", "Kava CDP・Hard", "lending", "担保と貸付の設定", "https://api.data.kava.io/kava/{cdp,hard}/v1beta1/params", r_kava),
    ("cosmos:injective-1", "Injective exchange", "orderbook", "板の市場", "https://sentry.lcd.injective.network/injective/exchange/v1beta1", r_injective),
    ("cosmos:dydx-mainnet-1", "dYdX v4", "perp", "無期限の市場", "https://indexer.dydx.trade/v4/perpetualMarkets", r_dydx),
    ("hyperliquid", "Hyperliquid", "perp", "無期限と現物の市場", "https://api.hyperliquid.xyz/info", r_hyperliquid),
]


def run_readers():
    def one(row):
        chain, name, kind, what, url, fn = row
        o = {"chain": chain, "name": name, "kind": kind, "reads": what, "endpoint": url, "checked_at": now()}
        t = time.time()
        try:
            o.update(fn())
            o["state"] = "read"
            o["evidence"] = [ev("conn_test", url, {"sec": round(time.time() - t, 1)})]
        except Exception as e:  # noqa: BLE001
            o["state"], o["error"] = "failed", f"{type(e).__name__}: {str(e)[:140]}"
        return o
    with ThreadPoolExecutor(8) as ex:
        return list(ex.map(one, READERS + MORE))


# ---- Cosmos 系：全チェーンの REST にモジュールの道を当てる ----
PATHS = [
    ("wasm", "CosmWasm（契約。DEX・貸付はこの上）", "/cosmwasm/wasm/v1/code?pagination.limit=1", lambda j: int((j.get("pagination") or {}).get("total") or 0) or len(j.get("code_infos") or [])),
    ("osmosis_pools", "Osmosis 型の池", "/osmosis/poolmanager/v1beta1/num_pools", lambda j: int(j["num_pools"])),
    ("gamm", "gamm の池", "/osmosis/gamm/v1beta1/num_pools", lambda j: int(j["num_pools"])),
    ("kava_cdp", "Kava CDP", "/kava/cdp/v1beta1/params", lambda j: len(j["params"]["collateral_params"])),
    ("kava_hard", "Kava Hard（貸付）", "/kava/hard/v1beta1/params", lambda j: len(j["params"]["money_markets"])),
    ("umee_leverage", "Umee の貸付", "/umee/leverage/v1/registered_tokens", lambda j: len(j["registry"])),
    ("injective_exchange", "Injective の板", "/injective/exchange/v1beta1/spot/markets", lambda j: len(j["markets"])),
    ("crescent", "Crescent の板と池", "/crescent/liquidity/v1beta1/pairs", lambda j: len(j["pairs"])),
    ("thorchain", "THORChain の池", "/thorchain/pools", lambda j: len(j)),
    ("mayachain", "Maya の池", "/mayachain/pools", lambda j: len(j)),
    ("neutron_dex", "Neutron の DEX", "/neutron/dex/pool_metadata", lambda j: len(j.get("pool_metadata") or [])),
    ("elys_amm", "Elys の池", "/elys-network/elys/amm/pool", lambda j: len(j.get("pool") or [])),
    ("dydx_clob", "dYdX の板", "/dydxprotocol/clob/clob_pair", lambda j: len(j.get("clob_pair") or [])),
    ("comdex_lend", "Comdex の貸付", "/comdex/lend/v1beta1/pools", lambda j: len(j.get("pools") or [])),
    ("evm_module", "EVM のモジュール（EVM の列挙の対象）", "/cosmos/evm/vm/v1/params", lambda j: 1 if j.get("params") else 0),
    ("evm_module_old", "EVM のモジュール（旧）", "/ethermint/evm/v1/params", lambda j: 1 if j.get("params") else 0),
    ("evmos_evm", "EVM のモジュール（evmos）", "/evmos/evm/v1/params", lambda j: 1 if j.get("params") else 0),
]


def run_cosmos():
    chains, conn = load("chains.json", {}), load("conn.json", {})
    todo = [(k, v) for k, v in conn.items() if v.get("kind") == "cosmos" and v.get("state") == "rpc_ok"]

    def one(kv):
        k, v = kv
        rest = [h["url"] for h in v.get("http_ok", []) if h.get("type") == "rest"]
        o = {"key": k, "name": (chains.get(k) or {}).get("name"), "checked_at": now(), "modules": {}, "rest": rest[:1]}
        if not rest:
            o["state"] = "no_rest"
            return o
        o["state"] = "read"
        for mod, label, path, fn in PATHS:
            try:
                r = requests.get(rest[0].rstrip("/") + path, timeout=25, headers=H)
                if r.status_code == 200:
                    n = fn(r.json())
                    if n:
                        o["modules"][mod] = {"label": label, "count": n, "path": path}
            except Exception:  # noqa: BLE001
                continue
        return o
    with ThreadPoolExecutor(48) as ex:
        return list(ex.map(one, todo))


# ---- 取引所：ccxt の fetch_tickers で、同じ銘柄の気配が 2 つ以上の取引所で読めるか ----

def run_cex():
    import ccxt
    venues = load("conn_venues.json", {})
    ids = sorted({v["ccxt_id"] for v in venues.values() if v.get("ok") and v.get("ccxt_id")})

    def one(cid):
        o = {"ccxt_id": cid, "checked_at": now()}
        try:
            ex = getattr(ccxt, cid)({"enableRateLimit": True, "timeout": 25000})
            mk = ex.load_markets()
            o["markets"] = len(mk)
            o["by_type"] = {}
            for m in mk.values():
                o["by_type"][m.get("type")] = o["by_type"].get(m.get("type"), 0) + 1
            o["has_liquidation_api"] = False       # ccxt の統一 API に、他人の建玉を清算するメソッドは無い（清算は取引所が行う）
            o["quoted"] = []
            if ex.has.get("fetchTickers"):
                tk = ex.fetch_tickers()
                o["quoted"] = [s for s, t in tk.items() if s in mk and (t.get("bid") or 0) > 0 and (t.get("ask") or 0) > 0]
                o["state"] = "tickers_read"
            else:
                o["state"] = "no_tickers_api"
        except Exception as e:  # noqa: BLE001
            o["state"], o["error"] = "failed", f"{type(e).__name__}: {str(e)[:120]}"
        return o
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(one, ids))
    listed, quoted = {}, {}
    for r in res:
        for s in r.get("quoted", []):
            quoted.setdefault(s, []).append(r["ccxt_id"])
    out = {"at": now(), "exchanges": len(res), "exchanges_tickers_read": sum(1 for r in res if r.get("state") == "tickers_read"),
           "exchanges_failed": {r["ccxt_id"]: r.get("error") or r.get("state") for r in res if r.get("state") != "tickers_read"},
           "markets_total": sum(r.get("markets", 0) for r in res),
           "symbols_quoted": len(quoted), "symbols_quoted_on_2plus": sum(1 for v in quoted.values() if len(v) >= 2),
           "spot_on_2plus": sum(1 for s, v in quoted.items() if len(v) >= 2 and ":" not in s),
           "swap_on_2plus": sum(1 for s, v in quoted.items() if len(v) >= 2 and ":" in s),
           "evidence": [ev("conn_test", "ccxt fetch_tickers（買い気配と売り気配が両方 0 より大きい銘柄）")],
           "per_exchange": [{k: (len(v) if k == "quoted" else v) for k, v in r.items()} for r in res],
           "symbols_2plus": {s: v for s, v in quoted.items() if len(v) >= 2}}
    return out


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    out = load("nonevm_scan.json", {})
    if what in ("readers", "all"):
        out["readers"] = run_readers()
        save("nonevm_scan.json", out)
        for r in out["readers"]:
            print(f"  {r['chain']:22} {r['name']:24} {r['kind']:9} {r['state']:7}", {k: r[k] for k in ("markets", "pools", "pools_with_liquidity", "pairs_multi_pool", "sub_markets", "at_least", "sim_available", "error") if r.get(k) is not None}, flush=True)
    if what in ("cosmos", "all"):
        out["cosmos"] = run_cosmos()
        save("nonevm_scan.json", out)
        agg = {}
        for c in out["cosmos"]:
            for m, d in c["modules"].items():
                a = agg.setdefault(m, {"chains": 0, "count": 0})
                a["chains"] += 1
                a["count"] += d["count"]
        print("cosmos chains", len(out["cosmos"]), "with any module", sum(1 for c in out["cosmos"] if c["modules"]), agg, flush=True)
    if what in ("cex", "all"):
        c = run_cex()
        save("cex_enum.json", c)
        print({k: v for k, v in c.items() if k not in ("per_exchange", "symbols_2plus", "evidence")})


if __name__ == "__main__":
    main()
