"""発見（要件 1・2・10）：複数の外部の一覧を 1 つの表にまとめ、重複を除く。DefiLlama を上限にしない。

チェーンの情報源（どれも「載っているだけ」＝ registry。接続や清算の判定は後段が実測で付ける）:
  ethereum-lists（chainid.network）／chainlist.org／DefiLlama v2 chains／DefiLlama protocols の chains／
  CoinGecko asset_platforms／GeckoTerminal networks／Cosmos chain-registry／手で持つ非 EVM の種（seeds/nonevm.json）
プロトコル：DefiLlama protocols（分類付き）／DefiLlama dexs／GeckoTerminal の dexes（チェーンごと）／オンチェーンの走査（liq_scan・arb_scan が足す）
市場：DefiLlama yields pools・lendBorrow／オンチェーンの走査が足す／CEX は ccxt の取引所ごとの銘柄数
取引所：CoinGecko exchanges・derivatives exchanges／ccxt の一覧

重複の除き方：
  EVM は chainId が鍵（eip155:<id>）。名前だけの情報源は、(1) CoinGecko の chain_identifier、(2) 名前を小文字の英数字だけにした別名の表、で既存に寄せる。
  寄せ先が無いものは name:<slug> として残す（消さない。種類は unknown）。プロトコルは slug、市場は (チェーン, 契約アドレス or 一覧の id)。
前回の発見と比べ、新しく現れたチェーン・プロトコルを new_since_last に出す（要件 10）。
"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import get_json, save, load, slug, now, OUT

HERE = Path(__file__).resolve().parent
TESTNET = re.compile(r"test|sepolia|goerli|holesky|hoodi|devnet|rinkeby|ropsten|kovan|mumbai|amoy|fuji|chapel|alfajores|"
                     r"baklava|cardona|local|sandbox|staging|stagenet|\bdev\b|preview|preprod|canary", re.I)
ILLEGAL_CATS = {"Prediction Market", "Gambling", "Luck Games", "Yield Lottery", "Ponzi", "Privacy"}   # CLAUDE.md 3：触らない
LIQ_CATS = {"Lending", "CDP", "Leveraged Farming", "Derivatives", "Options", "Synthetics", "Basis Trading", "NFT Lending",
            "Uncollateralized Lending", "Prime Brokerage"}
ARB_CATS = {"Dexs", "DEX Aggregator", "Derivatives", "Options", "Liquid Staking", "Liquid Restaking", "Bridge",
            "Cross Chain Bridge", "Algo-Stables", "Stablecoin Issuer", "Synthetics", "Basis Trading", "RWA"}


def fetch_all():
    """全情報源を取る。失敗した情報源は理由つきで sources に残し、止まらない。"""
    src, raw = {}, {}

    def grab(name, fn):
        t = time.time()
        try:
            raw[name] = fn()
            n = len(raw[name]) if hasattr(raw[name], "__len__") else 1
            src[name] = {"ok": True, "rows": n, "sec": round(time.time() - t, 1), "fetched_at": now()}
        except Exception as e:  # noqa: BLE001
            raw[name] = None
            src[name] = {"ok": False, "error": str(e)[:200], "fetched_at": now()}

    def gt_networks():
        out, page = [], 1
        while page < 40:
            j = get_json(f"https://api.geckoterminal.com/api/v2/networks?page={page}", timeout=30)
            out += j.get("data", [])
            if not j.get("links", {}).get("next"):
                break
            page += 1
            time.sleep(2.2)   # 無料枠：1 分 30 回
        return out

    def cg_exchanges():
        out = []
        for page in range(1, 8):
            try:
                j = get_json(f"https://api.coingecko.com/api/v3/exchanges?per_page=250&page={page}", timeout=40, tries=3)
            except Exception:  # noqa: BLE001  無料枠の制限。取れた分で続ける（次の回でまた取る）
                if out:
                    break
                raise
            out += j
            if len(j) < 250:
                break
            time.sleep(7)
        return out

    def l2beat():
        """一覧には橋・証明器・DeFi もまざるので、1 件ずつ読んで layer（layer2・layer3）があるものだけ残す。"""
        ids = [p["id"] for p in get_json("https://api.ethbeat.org/v1/projects", timeout=60) if not p.get("isArchived")]

        def one(i):
            try:
                d = get_json(f"https://api.ethbeat.org/v1/project/{i}", timeout=30)
                return {k: d.get(k) for k in ("id", "slug", "name", "chainId", "layer", "type", "hostChain", "stacks", "stage")}
            except Exception:  # noqa: BLE001
                return None
        with ThreadPoolExecutor(6) as ex:
            return [d for d in ex.map(one, ids) if d and d.get("layer") in ("layer2", "layer3")]

    def dexscreener():
        """DEX Screener には全件の一覧が無いので、よく使われるトークン名で検索し、出てきた (チェーン, DEX) の組を集める。"""
        seen = {}
        for q in DS_QUERIES:
            try:
                j = get_json("https://api.dexscreener.com/latest/dex/search?q=" + q, timeout=30)
            except Exception:  # noqa: BLE001
                continue
            for pr in j.get("pairs") or []:
                k = (pr.get("chainId"), pr.get("dexId"))
                o = seen.setdefault(k, {"chainId": k[0], "dexId": k[1], "pairs": 0, "liq_usd": 0, "labels": []})
                o["pairs"] += 1
                o["liq_usd"] += (pr.get("liquidity") or {}).get("usd") or 0
                for lb in pr.get("labels") or []:
                    if lb not in o["labels"]:
                        o["labels"].append(lb)
            time.sleep(0.3)
        return list(seen.values())

    def cmc_exchanges():
        """CoinMarketCap の公開ページが使っている一覧（鍵の要らない読み取り。公式の API は鍵が要るので使わない）。"""
        out = []
        for start in range(1, 3000, 100):
            j = get_json(f"https://api.coinmarketcap.com/data-api/v3/exchange/listing?start={start}&limit=100", timeout=40, tries=3)
            rows = (j.get("data") or {}).get("exchanges") or []
            out += rows
            if len(rows) < 100:
                break
            time.sleep(1)
        return out

    def gh_hyperlane():
        """GitHub hyperlane-xyz/hyperlane-registry：チェーンごとの metadata.yaml（chainId・RPC・種類）。"""
        import yaml
        names = [x["name"] for x in get_json("https://api.github.com/repos/hyperlane-xyz/hyperlane-registry/contents/chains", timeout=40)
                 if x.get("type") == "dir"]

        def one(n):
            try:
                import requests
                t = requests.get(f"https://raw.githubusercontent.com/hyperlane-xyz/hyperlane-registry/main/chains/{n}/metadata.yaml", timeout=20).text
                return yaml.safe_load(t)
            except Exception:  # noqa: BLE001
                return None
        with ThreadPoolExecutor(8) as ex:
            return [m for m in ex.map(one, names) if isinstance(m, dict)]

    def gh_llama_adapters():
        """GitHub DefiLlama/DefiLlama-Adapters の projects/ のフォルダ名（API の一覧に出る前のプロトコルも入っている）。"""
        top = get_json("https://api.github.com/repos/DefiLlama/DefiLlama-Adapters/git/trees/main", timeout=40)
        sha = next(x["sha"] for x in top["tree"] if x["path"] == "projects")
        return [x["path"] for x in get_json(f"https://api.github.com/repos/DefiLlama/DefiLlama-Adapters/git/trees/{sha}", timeout=60)["tree"]]

    jobs = {
        # L2BEAT：l2beat.com の API は 12-15 に終了し、後継の api.ethbeat.org へ転送される（12-24 オーナー確認のうえ使用）
        "l2beat": l2beat,
        "dexscreener": dexscreener,
        "coinmarketcap_exchanges": cmc_exchanges,
        "github_hyperlane_registry": gh_hyperlane,
        "github_defillama_adapters": gh_llama_adapters,
        "ethereum_lists": lambda: get_json("https://chainid.network/chains.json"),
        "chainlist": lambda: get_json("https://chainlist.org/rpcs.json"),
        "llama_chains": lambda: get_json("https://api.llama.fi/v2/chains"),
        "llama_protocols": lambda: get_json("https://api.llama.fi/protocols", timeout=120),
        "llama_dexs": lambda: get_json("https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true", timeout=120).get("protocols", []),
        "llama_yields": lambda: get_json("https://yields.llama.fi/pools", timeout=120)["data"],
        "llama_lendborrow": lambda: get_json("https://yields.llama.fi/lendBorrow", timeout=60),
        "coingecko_platforms": lambda: get_json("https://api.coingecko.com/api/v3/asset_platforms"),
        "coingecko_exchanges": cg_exchanges,
        "coingecko_derivatives": lambda: get_json("https://api.coingecko.com/api/v3/derivatives/exchanges?per_page=250"),
        "geckoterminal_networks": gt_networks,
        "cosmos_registry": lambda: get_json("https://chains.cosmos.directory/")["chains"],
    }
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda kv: grab(*kv), jobs.items()))
    # 回数の制限がある情報源は、取れなかった回は前回の取得分を使う（使ったことを sources に残す）
    for name in ("geckoterminal_networks", "coingecko_exchanges", "coingecko_derivatives", "coingecko_platforms", "dexscreener",
                 "coinmarketcap_exchanges", "github_hyperlane_registry", "github_defillama_adapters", "l2beat"):
        if raw.get(name):
            save(f"cache_{name}.json", {"at": now(), "rows": raw[name]})
        else:
            c = load(f"cache_{name}.json")
            if c:
                raw[name] = c["rows"]
                src[name] = {"ok": True, "rows": len(c["rows"]), "from_cache_at": c["at"], "error_now": src[name].get("error")}
    try:
        raw["nonevm_seed"] = json.loads((HERE / "seeds" / "nonevm.json").read_text(encoding="utf-8"))["chains"]
        src["nonevm_seed"] = {"ok": True, "rows": len(raw["nonevm_seed"]), "fetched_at": now()}
    except Exception as e:  # noqa: BLE001
        raw["nonevm_seed"] = []
        src["nonevm_seed"] = {"ok": False, "error": str(e)[:200]}
    return raw, src


DS_QUERIES = ["WETH", "USDC", "USDT", "WBTC", "DAI", "ETH", "BTC", "SOL", "BNB", "MATIC", "AVAX", "TRX", "TON", "SUI", "APT", "NEAR", "ATOM",
              "OSMO", "INJ", "SEI", "HYPE", "S", "MNT", "CRO", "KAVA", "CELO", "GLMR", "FTM", "ONE", "XDAI", "WMATIC", "WBNB", "WAVAX", "stETH",
              "wstETH", "USDe", "FRAX", "LINK", "UNI", "AAVE", "CAKE", "PEPE", "DOGE", "XRP", "ADA", "HBAR", "ALGO", "EGLD", "STX", "ICP", "FLR",
              "CORE", "BERA", "MON", "PLS", "KLAY", "KAIA", "ROSE", "METIS", "ZK", "STRK", "OP", "ARB", "BLAST", "MODE", "TAIKO", "LINEA"]


def usable_rpc(u):
    return isinstance(u, str) and "${" not in u and "API_KEY" not in u.upper() and u.startswith(("http", "ws"))


def merge_chains(raw):
    """チェーンを 1 つの表に。返り値 {key: rec}。rec.sources に載っていた情報源、aliases に別名。"""
    chains, alias = {}, {}

    def rec(key, name, kind):
        r = chains.get(key)
        if r is None:
            r = chains[key] = {"key": key, "name": name, "kind": kind, "testnet": False, "sources": [], "aliases": [],
                               "rpc": [], "ws": [], "rest": [], "grpc": [], "tvl_usd": None, "llama_name": None,
                               "gecko_id": None, "native_gecko_id": None}
        return r

    def add_alias(r, *names):
        for n in names:
            if not n:
                continue
            s = slug(n)
            if s and s not in r["aliases"]:
                r["aliases"].append(s)
            alias.setdefault(s, r["key"])

    def add_src(r, s):
        if s not in r["sources"]:
            r["sources"].append(s)

    for c in raw.get("ethereum_lists") or []:
        cid = c.get("chainId")
        if not cid:
            continue
        r = rec(f"eip155:{cid}", c.get("name"), "evm")
        add_src(r, "ethereum_lists")
        add_alias(r, c.get("name"), c.get("shortName"), c.get("chain") if c.get("chain") not in ("ETH",) else None)
        tn = bool(TESTNET.search(c.get("name", "") + " " + str(c.get("title", "")) + " " + str(c.get("network", ""))))
        r["testnet"] = tn or (c.get("status") == "deprecated" and False)
        r["deprecated"] = c.get("status") == "deprecated"
        for u in c.get("rpc", []):
            if usable_rpc(u):
                (r["ws"] if u.startswith("ws") else r["rpc"]).append(u)
        r["native_symbol"] = (c.get("nativeCurrency") or {}).get("symbol")
        r["explorers"] = [{"url": e.get("url"), "standard": e.get("standard"), "name": e.get("name")} for e in c.get("explorers") or [] if e.get("url")]
    for c in raw.get("chainlist") or []:
        cid = c.get("chainId")
        if not cid:
            continue
        r = rec(f"eip155:{cid}", c.get("name"), "evm")
        add_src(r, "chainlist")
        add_alias(r, c.get("name"), c.get("shortName"), c.get("chainSlug"))
        if c.get("isTestnet") or TESTNET.search(c.get("name", "")):
            r["testnet"] = True
        for x in c.get("rpc", []):
            u = x.get("url") if isinstance(x, dict) else x
            if usable_rpc(u):
                (r["ws"] if u.startswith("ws") else r["rpc"]).append(u)
        if c.get("tvl"):
            r["tvl_usd"] = c["tvl"]
    for c in raw.get("llama_chains") or []:
        cid, name = c.get("chainId"), c.get("name")
        if cid:
            r = rec(f"eip155:{cid}", name, "evm")
        elif slug(name) in alias:
            r = chains[alias[slug(name)]]
        else:
            r = rec(f"name:{slug(name)}", name, "unknown")
        add_src(r, "defillama")
        add_alias(r, name, c.get("gecko_id"))
        r["llama_name"] = name
        r["tvl_usd"] = c.get("tvl") or r["tvl_usd"]
        r["gecko_id"] = c.get("gecko_id") or r["gecko_id"]
        r["native_gecko_id"] = c.get("gasTokenGeckoId") or c.get("gecko_id") or r["native_gecko_id"]
    for c in raw.get("coingecko_platforms") or []:
        cid, name = c.get("chain_identifier"), c.get("name")
        if cid:
            r = rec(f"eip155:{cid}", name, "evm")
        elif slug(name) in alias or slug(c.get("id")) in alias:
            r = chains[alias.get(slug(name)) or alias[slug(c.get("id"))]]
        else:
            r = rec(f"name:{slug(c.get('id') or name)}", name, "unknown")
        add_src(r, "coingecko")
        add_alias(r, name, c.get("id"), c.get("shortname"))
        r["coingecko_platform"] = c.get("id")
        r["native_gecko_id"] = r["native_gecko_id"] or c.get("native_coin_id")
    for c in raw.get("cosmos_registry") or []:
        if c.get("network_type") != "mainnet":
            continue
        key = f"cosmos:{c.get('chain_id')}"
        s = slug(c.get("pretty_name") or c.get("name"))
        # 同じチェーンが EVM の一覧にもあるとき（Sei・Kava・Cronos など）は別の入口として残す（Cosmos 側と EVM 側で接続先も清算の形も違う）
        old = alias.get(s)
        if old and chains[old]["kind"] == "unknown":
            r = chains.pop(old)
            r["key"], r["kind"] = key, "cosmos"
            chains[key] = r
            for a in r["aliases"]:
                alias[a] = key
        else:
            r = rec(key, c.get("pretty_name") or c.get("name"), "cosmos")
            if old and old != key:
                r["same_chain_as"] = old
        add_src(r, "cosmos_registry")
        r["registry_path"] = c.get("path")
        r["status"] = c.get("status")
        if not old or chains.get(alias.get(s, key), r)["kind"] in ("unknown", "cosmos"):
            add_alias(r, c.get("pretty_name") or c.get("name"))      # 名前だけの情報源（DefiLlama の protocols など）をここへ寄せる
        for k in ("rest", "rpc"):
            for a in (c.get("best_apis") or {}).get(k, []) or []:
                if a.get("address"):
                    r[k].append(a["address"])
    for c in raw.get("nonevm_seed") or []:
        s = slug(c["name"])
        old = alias.get(s)
        if old and chains[old]["kind"] in ("unknown",):
            r = chains[old]
            r["kind"] = c["kind"]
        elif old and chains[old]["kind"] == c["kind"]:
            r = chains[old]
        else:
            r = rec(f"{c['kind']}:{s}", c["name"], c["kind"])
        add_src(r, "nonevm_seed")
        add_alias(r, c["name"], *c.get("aliases", []))
        r["probe"] = c.get("probe")
        for k in ("rpc", "ws", "rest", "grpc"):
            r[k] += c.get(k, [])
        r["seed_source"] = c.get("source")
    for n in raw.get("geckoterminal_networks") or []:
        a = n.get("attributes", {})
        cands = [slug(a.get("coingecko_asset_platform_id")), slug(a.get("name")), slug(n.get("id"))]
        key = next((alias[x] for x in cands if x and x in alias), None)
        r = chains[key] if key else rec(f"name:{slug(n.get('id'))}", a.get("name"), "unknown")
        add_src(r, "geckoterminal")
        add_alias(r, a.get("name"), n.get("id"))
        r["geckoterminal_id"] = n.get("id")
    for m in raw.get("github_hyperlane_registry") or []:
        proto, cid, nm = m.get("protocol"), m.get("chainId"), m.get("displayName") or m.get("name")
        if proto == "ethereum" and isinstance(cid, int):
            r = rec(f"eip155:{cid}", nm, "evm")
        elif proto in ("cosmos", "cosmosnative") and cid:
            r = rec(f"cosmos:{cid}", nm, "cosmos")
        else:
            s_ = slug(m.get("name"))
            r = chains[alias[s_]] if s_ in alias else rec(f"{proto or 'name'}:{s_}", nm, proto or "unknown")
        add_src(r, "github_hyperlane_registry")
        add_alias(r, m.get("name"), m.get("displayName"))
        if m.get("isTestnet"):
            r["testnet"] = True
        if proto == "ethereum":
            for x in m.get("rpcUrls") or []:
                if usable_rpc(x.get("http")):
                    r["rpc"].append(x["http"])
            for e in m.get("blockExplorers") or []:
                if e.get("apiUrl") or e.get("url"):
                    r.setdefault("explorers", []).append({"url": e.get("url"), "api": e.get("apiUrl"), "standard": e.get("family"), "name": e.get("name")})
    for p in raw.get("l2beat") or []:
        cands = [slug(p.get("slug")), slug(p.get("name")), slug(p.get("id"))]
        key = f"eip155:{p['chainId']}" if isinstance(p.get("chainId"), int) else next((alias[x] for x in cands if x and x in alias), None)
        r = (chains.get(key) or rec(key, p.get("name"), "evm")) if key else rec(f"name:{slug(p.get('slug') or p.get('name'))}", p.get("name"), "unknown")
        r["l2_type"], r["l2_host"] = p.get("type"), p.get("hostChain")
        add_src(r, "l2beat")
        add_alias(r, p.get("name"), p.get("slug"))
        r["l2_stacks"] = p.get("stacks")
    for d in raw.get("dexscreener") or []:
        s_ = slug(d.get("chainId"))
        if not s_:
            continue
        r = chains[alias[s_]] if s_ in alias else rec(f"name:{s_}", d.get("chainId"), "unknown")
        add_src(r, "dexscreener")
        add_alias(r, d.get("chainId"))
        r["dexscreener_id"] = d.get("chainId")
    # DefiLlama の protocols にだけ名前が出るチェーン（v2/chains に無いもの）
    seen = set()
    for p in raw.get("llama_protocols") or []:
        for cn in p.get("chains") or []:
            if cn in seen:
                continue
            seen.add(cn)
            s = slug(cn)
            r = chains[alias[s]] if s in alias else rec(f"name:{s}", cn, "unknown")
            add_src(r, "defillama_protocols")
            add_alias(r, cn)
            r["llama_name"] = r["llama_name"] or cn
    for r in chains.values():
        for k in ("rpc", "ws", "rest", "grpc"):
            r[k] = list(dict.fromkeys(u.rstrip("/") for u in r[k]))
    return chains, alias


def merge_protocols(raw, alias):
    """プロトコルを slug で 1 つに。チェーン名はチェーンの鍵に直す（直せない名前は name: のまま）。"""
    protos = {}

    def ck(name):
        return alias.get(slug(name), f"name:{slug(name)}")

    for p in raw.get("llama_protocols") or []:
        s = p.get("slug") or slug(p.get("name"))
        cat = p.get("category")
        protos[s] = {"slug": s, "name": p.get("name"), "category": cat, "chains": sorted({ck(c) for c in p.get("chains") or []}),
                     "tvl_usd": p.get("tvl"), "sources": ["defillama"], "url": p.get("url"), "parent": p.get("parentProtocol"),
                     "llama_module": p.get("module"), "illegal": cat in ILLEGAL_CATS,
                     "has_liquidation_category": cat in LIQ_CATS, "has_arb_category": cat in ARB_CATS,
                     "chain_tvl": {ck(k): v for k, v in (p.get("chainTvls") or {}).items()
                                   if isinstance(v, (int, float)) and "-" not in k and k not in ("borrowed", "staking", "pool2")}}
    for p in raw.get("llama_dexs") or []:
        s = p.get("slug") or slug(p.get("name"))
        r = protos.setdefault(s, {"slug": s, "name": p.get("name"), "category": p.get("category") or "Dexs", "chains": [],
                                  "tvl_usd": None, "sources": [], "illegal": False, "has_liquidation_category": False,
                                  "has_arb_category": True, "chain_tvl": {}})
        if "defillama_dexs" not in r["sources"]:
            r["sources"].append("defillama_dexs")
        r["dex_volume_24h_usd"] = p.get("total24h")
        r["chains"] = sorted(set(r["chains"]) | {ck(c) for c in p.get("chains") or []})
    # DEX Screener：DEX の id を既存の名前に寄せ、寄らないものを「DefiLlama に無い DEX」として足す
    bases = {re.sub(r"(v\d+|amm|clmm|swap|finance|exchange|protocol|dex)$", "", slug(x)) for p in protos.values() for x in (p["slug"], p["name"]) if x}
    bases |= {slug(p["slug"]) for p in protos.values()}
    for d in raw.get("dexscreener") or []:
        did = slug(d.get("dexId"))
        if not did:
            continue
        b = re.sub(r"(v\d+|amm|clmm|swap|finance|exchange|protocol|dex)$", "", did)
        hit = did in bases or b in bases or any(x.startswith(b) for x in bases if len(b) >= 5)
        if hit:
            continue
        r = protos.setdefault("ds-" + did, {"slug": "ds-" + did, "name": d.get("dexId"), "category": "Dexs", "chains": [], "tvl_usd": None,
                                            "sources": ["dexscreener"], "illegal": False, "has_liquidation_category": False,
                                            "has_arb_category": True, "chain_tvl": {}, "not_on_defillama": True})
        r["chains"] = sorted(set(r["chains"]) | {ck(d.get("chainId"))})
    # GitHub の DefiLlama-Adapters：API の一覧のどのプロトコルにも使われていないフォルダ（一覧に出る前・外されたもの）
    mods = {(p.get("llama_module") or "").split("/")[0].lower() for p in protos.values()}
    for name in raw.get("github_defillama_adapters") or []:
        if name.lower() in mods or name.startswith(("helper", "config", ".")) or name.endswith((".js", ".json", ".md")):
            continue
        protos.setdefault("gh-" + slug(name), {"slug": "gh-" + slug(name), "name": name, "category": None, "chains": [], "tvl_usd": None,
                                               "sources": ["github_defillama_adapters"], "illegal": False, "has_liquidation_category": False,
                                               "has_arb_category": False, "chain_tvl": {}, "not_on_defillama": True,
                                               "url": f"https://github.com/DefiLlama/DefiLlama-Adapters/tree/main/projects/{name}"})
    return protos


def geckoterminal_dexes(chains, protos, budget_sec=420):
    """GeckoTerminal のチェーンごとの DEX 一覧（DefiLlama に無い DEX を拾う）。無料枠が 1 分 30 回なので、
    前回の続きから時間いっぱいまで。取れたチェーンは state に残し、次の回で残りを取る（継続）。"""
    st = load("discover_gt_state.json", {"done": {}})
    t0 = time.time()
    todo = [r for r in chains.values() if r.get("geckoterminal_id") and r["geckoterminal_id"] not in st["done"]]
    todo.sort(key=lambda r: -(r.get("tvl_usd") or 0))
    for r in todo:
        if time.time() - t0 > budget_sec:
            break
        gid, out, page = r["geckoterminal_id"], [], 1
        try:
            while page <= 5:
                j = get_json(f"https://api.geckoterminal.com/api/v2/networks/{gid}/dexes?page={page}", timeout=30, tries=2)
                out += [(d["id"], d["attributes"]["name"]) for d in j.get("data", [])]
                time.sleep(2.2)
                if not j.get("links", {}).get("next"):
                    break
                page += 1
            st["done"][gid] = {"dexes": out, "at": now()}
        except Exception as e:  # noqa: BLE001
            st["done"][gid] = {"dexes": [], "error": str(e)[:120], "at": now()}
    save("discover_gt_state.json", st)
    gt2key = {r["geckoterminal_id"]: r["key"] for r in chains.values() if r.get("geckoterminal_id")}
    def base(n):   # 「Uniswap V3 (Ethereum)」「PancakeSwap AMM V3」→ uniswap / pancakeswap（版とチェーン名を落として寄せる）
        n = re.sub(r"\(.*?\)", "", str(n))
        n = re.sub(r"\b(v\d+(\.\d+)*|amm|classic|stableswap|stable|clmm|cl|dex|swap|finance|exchange|protocol|slipstream)\b", "", n, flags=re.I)
        return slug(n)

    names = {}
    for s_, p_ in protos.items():
        if s_.startswith("gt:"):
            continue
        names.setdefault(slug(p_["name"]), s_)
        if base(p_["name"]):
            names.setdefault("~" + base(p_["name"]), s_)
    for s_ in [k for k in protos if k.startswith("gt:")]:
        del protos[s_]
    added = 0
    for gid, d in st["done"].items():
        for did, dname in d.get("dexes", []):
            s = names.get(slug(re.sub(r"\(.*?\)", "", dname))) or (did if did in protos else None) or \
                (names.get("~" + base(dname)) if base(dname) else None)
            if s is None:
                s = "gt:" + did
                if s not in protos:
                    protos[s] = {"slug": s, "name": dname, "category": "Dexs", "chains": [], "tvl_usd": None, "sources": [],
                                 "illegal": False, "has_liquidation_category": False, "has_arb_category": True, "chain_tvl": {},
                                 "not_on_defillama": True}
                    added += 1
            p = protos[s]
            if "geckoterminal" not in p["sources"]:
                p["sources"].append("geckoterminal")
            if gid in gt2key and gt2key[gid] not in p["chains"]:
                p["chains"].append(gt2key[gid])
    return {"networks_done": len(st["done"]), "networks_total": len(gt2key), "dex_not_on_defillama": added}


def merge_markets(raw, alias):
    """一覧に載っている市場（DefiLlama yields）。根拠は registry だけなので、ここでは全部 unexplored。"""
    lb = {x["pool"]: x for x in raw.get("llama_lendborrow") or []}
    out = []
    for p in raw.get("llama_yields") or []:
        b = lb.get(p["pool"])
        out.append({"id": "llama:" + p["pool"], "chain": alias.get(slug(p.get("chain")), f"name:{slug(p.get('chain'))}"),
                    "protocol": p.get("project"), "symbol": p.get("symbol"), "tvl_usd": p.get("tvlUsd"),
                    "type": "lending" if b else "pool", "supply_usd": b and b.get("totalSupplyUsd"),
                    "borrow_usd": b and b.get("totalBorrowUsd"), "ltv": b and b.get("ltv"),
                    "underlying": p.get("underlyingTokens"), "source": "defillama_yields"})
    return out


def merge_venues(raw):
    """中央の取引所（CEX）と、板・無期限の取引所。CoinGecko と ccxt を id と名前で寄せる。"""
    venues = {}
    try:
        import ccxt
        ccxt_ids = list(ccxt.exchanges)
        ccxt_ver = ccxt.__version__
    except Exception:  # noqa: BLE001
        ccxt_ids, ccxt_ver = [], None
    for e in raw.get("coingecko_exchanges") or []:
        venues[slug(e["name"])] = {"key": "cex:" + e["id"], "name": e["name"], "kind": "spot", "country": e.get("country"),
                                   "volume_24h_btc": e.get("trade_volume_24h_btc"), "trust_score": e.get("trust_score"),
                                   "sources": ["coingecko"], "ccxt_id": None, "url": e.get("url")}
    for e in raw.get("coingecko_derivatives") or []:
        s = slug(re.sub(r"\(.*?\)", "", e["name"]))
        v = venues.get(s)
        if v:
            v["kind"] = "spot+derivatives"
            v["derivatives_oi_btc"] = e.get("open_interest_btc")
            v["sources"].append("coingecko_derivatives")
        else:
            venues[s + "deriv"] = {"key": "deriv:" + e["id"], "name": e["name"], "kind": "derivatives",
                                   "country": e.get("country"), "derivatives_oi_btc": e.get("open_interest_btc"),
                                   "volume_24h_btc": e.get("trade_volume_24h_btc"), "sources": ["coingecko_derivatives"],
                                   "ccxt_id": None, "url": e.get("url"), "perp_pairs": e.get("number_of_perpetual_pairs")}
    for e in raw.get("coinmarketcap_exchanges") or []:
        s_ = slug(e.get("name"))
        v = venues.get(s_) or venues.get(slug(re.sub(r"exchange|global|\.com", "", e.get("name") or "", flags=re.I)))
        if v:
            v["sources"].append("coinmarketcap")
        else:
            venues["cmc" + s_] = {"key": "cmc:" + str(e.get("slug")), "name": e.get("name"), "kind": "dex" if e.get("dexStatus") else "spot",
                                  "sources": ["coinmarketcap"], "ccxt_id": None, "url": "https://coinmarketcap.com/exchanges/" + str(e.get("slug")),
                                  "cmc_status": e.get("status")}
    CC_ALIAS = {"coinbaseexchange": "coinbase", "okx": "okx", "gate": "gate", "htx": "htx", "cryptocomexchange": "cryptocom",
                "binanceus": "binanceus", "kucoin": "kucoin", "bitgetfutures": "bitget"}
    by_name = {}
    for s, v in venues.items():
        by_name.setdefault(slug(re.sub(r"\(.*?\)|exchange|global|\.com", "", v["name"], flags=re.I)), v)
        by_name.setdefault(CC_ALIAS.get(s, s), v)
    for cid in ccxt_ids:
        v = by_name.get(slug(cid))
        if v is None:
            v = venues["ccxt" + cid] = {"key": "ccxt:" + cid, "name": cid, "kind": "unknown", "sources": [], "ccxt_id": None}
        if v["ccxt_id"] is None:
            v["ccxt_id"] = cid
            v["sources"].append("ccxt")
    return list(venues.values()), ccxt_ver


def main():
    t0 = time.time()
    raw, src = fetch_all()
    chains, alias = merge_chains(raw)
    protos = merge_protocols(raw, alias)
    gt = geckoterminal_dexes(chains, protos, budget_sec=int(sys.argv[1]) if len(sys.argv) > 1 else 420)
    markets = merge_markets(raw, alias)
    venues, ccxt_ver = merge_venues(raw)
    # 重複排除の数字（要件 2）：情報源ごとの行数の合計 → まとめた後の数
    raw_rows = sum(len(raw.get(k) or []) for k in ("ethereum_lists", "chainlist", "llama_chains", "coingecko_platforms",
                                                   "cosmos_registry", "nonevm_seed", "geckoterminal_networks", "github_hyperlane_registry", "dexscreener", "l2beat"))
    prev = load("chains.json", {})
    prev_p = load("protocols.json", {})
    new_chains = sorted(set(chains) - set(prev)) if prev else []
    new_protos = sorted(set(protos) - set(prev_p)) if prev_p else []
    main_ = [r for r in chains.values() if not r["testnet"]]
    summary = {
        "updated": now(), "sec": round(time.time() - t0), "sources": src, "geckoterminal_dexes": gt, "ccxt_version": ccxt_ver,
        "chain_rows_before_dedup": raw_rows, "chains_total": len(chains), "chains_mainnet": len(main_),
        "chains_testnet": len(chains) - len(main_),
        "chains_by_kind": {k: sum(1 for r in main_ if r["kind"] == k) for k in sorted({r["kind"] for r in main_})},
        "chains_not_on_defillama": sum(1 for r in main_ if not any(s.startswith("defillama") for s in r["sources"])),
        "chains_on_defillama": sum(1 for r in main_ if any(s.startswith("defillama") for s in r["sources"])),
        "protocols_total": len(protos), "protocols_not_on_defillama": sum(1 for p in protos.values() if p.get("not_on_defillama")),
        "protocols_illegal_excluded": sum(1 for p in protos.values() if p["illegal"]),
        "markets_listed": len(markets), "venues_total": len(venues),
        "venues_with_ccxt": sum(1 for v in venues if v.get("ccxt_id")),
        "new_since_last": {"chains": new_chains[:500], "protocols": new_protos[:500],
                           "n_chains": len(new_chains), "n_protocols": len(new_protos)},
    }
    save("chains.json", chains)
    save("protocols.json", protos)
    save("markets_listed.json", markets)
    save("venues.json", venues)
    save("discover_summary.json", summary)
    if new_chains or new_protos:
        from common import append
        append("new_found.jsonl", {"at": now(), "chains": new_chains, "protocols": new_protos})
    print(json.dumps({k: v for k, v in summary.items() if k not in ("sources", "new_since_last")}, ensure_ascii=False))
    for k, v in src.items():
        print(" ", k, v)
    print("out:", OUT)


if __name__ == "__main__":
    main()
