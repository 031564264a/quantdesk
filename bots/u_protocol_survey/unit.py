"""u_protocol_survey（runner の単位）：DefiLlama の EVM プロトコルを 1 チェーンずつ全部並べる調査表。

なぜ（12-16 19:13 オーナー指示「あいかわさんと全く同じようにして」）：
  あいかわさんは DefiLlama の EVM プロトコルを 1 チェーンずつ全部見て、「誰がこのプロトコルから、どうやって稼いでいるか」を
  台帳や RPC で確かめて wiki に書く（2 日で 235 チェーン一巡、TVL で 98%・件数で 43%。再巡回は必須）。
  漏斗は「機械的チェック → LLM で全体把握 → 有望なものを深掘り」。この単位は機械的チェックの段：
  プロトコル × チェーンの一覧（TVL・種類・フォーク元）を作り、調べた／取り手あり／取れない／触らない（法律）を付け、
  次に深掘りする順番（TVL の大きい未調査から）を出す。深掘り（LLM）は notes/protocols/<chain>-<slug>.md に書く。
6 時間に 1 回、DefiLlama の一覧を取り直す（再巡回）。読むだけ。
"""
import json
import re
import time
from pathlib import Path

import requests

INTERVAL_SEC = 6 * 3600
ENABLED = True
URL = "https://api.llama.fi/protocols"
ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "notes" / "protocols"
SB = ROOT / "runner" / "scoreboard.json"
NON_EVM = {"Solana", "Bitcoin", "Tron", "TON", "Sui", "Aptos", "Near", "Cardano", "Stellar", "Algorand", "Osmosis", "Cosmos", "Injective",
           "Starknet", "Ripple", "XRPL", "Hedera", "Tezos", "Stacks", "Polkadot", "Kusama", "Elrond", "MultiversX", "Terra", "Terra2",
           "Secret", "Juno", "Neutron", "Sei", "Flow", "Waves", "EOS", "ICP", "Litecoin", "Dogecoin", "Radix", "Eclipse", "Fuel",
           "Movement", "Thorchain", "Mixin", "Bifrost", "Persistence", "Archway", "Stride", "Kujira", "Sora", "Ergo", "Zilliqa",
           "Vechain", "Icon", "Wax", "Ontology", "Neo", "Off Chain", "Hyperliquid L1", "Babylon", "Doge", "Lightning"}
SKIP_CAT = {"CEX", "Chain", "Bridge", "Canonical Bridge"}
NO_TOUCH_CAT = {"Prediction Market", "Gaming", "Gambling", "Lottery", "SoFi", "Privacy"}   # 法律（CLAUDE.md の 3）：触らない
# 種類ごとに「何を確かめるか」（誰が・どうやって稼いでいるか）
CHECK = {
    "Lending": "清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート",
    "CDP": "清算・オークション（Take/Kick）・償還（Redemption）",
    "Dexs": "裁定（同じペアの他の DEX との価格差）・手数料の回収（collect）",
    "Derivatives": "清算・keeper の報酬・資金調達率の精算",
    "Yield": "harvest の呼び出し報酬（callFee）",
    "Yield Aggregator": "harvest の呼び出し報酬（callFee）",
    "Liquid Staking": "償還・引き出しの列の精算・割安な LST の裁定",
    "Liquid Restaking": "償還・割安な LRT の裁定",
    "Options": "清算・満期の精算",
    "Synthetics": "清算・価格の更新報酬",
    "Algo-Stables": "償還の裁定",
    "Insurance": "精算の keeper",
    "Farm": "harvest・複利の呼び出し報酬",
    "RWA": "償還",
    "Services": "keeper の報酬",
    "Launchpad": "（取り手を探す）",
}
CHAIN_MAP = {"Arbitrum": "arbitrum", "Ethereum": "ethereum", "Base": "base", "OP Mainnet": "optimism", "Optimism": "optimism",
             "Polygon": "polygon", "BSC": "bsc", "Avalanche": "avalanche", "xDai": "gnosis", "Gnosis": "gnosis", "Scroll": "scroll",
             "Linea": "linea", "Mantle": "mantle", "Sonic": "sonic", "Celo": "celo", "zkSync Era": "zksync", "Ink": "ink",
             "Unichain": "unichain", "Soneium": "soneium", "Plasma": "plasma", "Berachain": "berachain", "Mode": "mode", "Blast": "blast",
             "Metis": "metis", "Fantom": "fantom", "Katana": "katana", "World Chain": "worldchain", "Flare": "flare", "Taiko": "taiko",
             "Manta": "manta", "Moonbeam": "moonbeam", "Kava": "kava", "CORE": "core", "Fraxtal": "fraxtal", "Hyperliquid": "hyperevm",
             "HyperEVM": "hyperevm", "MegaETH": "megaeth", "Monad": "monad", "Abstract": "abstract", "Corn": "corn", "Hemi": "hemi",
             "BOB": "bob", "Lisk": "lisk", "Swellchain": "swellchain", "Story": "story", "Robinhood": "robinhood", "Polygon zkEVM": "polygon-zkevm",
             "Zircuit": "zircuit-mainnet", "Cronos": "cronos", "Rootstock": "rootstock", "Klaytn": "kaia", "Kaia": "kaia", "Aurora": "aurora"}


def slugify(x):
    return re.sub(r"[^a-z0-9-]+", "-", str(x).lower()).strip("-")


def market_kinds():
    """市場の表（u_liq_missed）にあるチェーンと種類：調べた印にする。"""
    try:
        s = (json.loads(SB.read_text())["board"]["u_liq_missed"]["latest"] or {}).get("summary_24h") or {}
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for mid, v in s.items():
        out.setdefault(v.get("chain") or mid.split("_")[-1], []).append((mid, v.get("count", 0), v.get("n_liquidators", 0)))
    return out


# 12-27：清算の読み手の id の頭 → その市場のプロトコル名に入る語。aave_auto・comp2 は「同じ印を出す別の契約」で
#   どのプロトコルかは分からないので、どれも調査済みにしない（前は同じ系統のフォークが全部 events_measured になった）
NAMES_OF = (("aave_auto_", ()), ("comp2_", ()), ("morpho_", ("morpho",)), ("aave2_", ("aave v2",)), ("spark_", ("spark",)),
            ("zerolend_", ("zerolend",)), ("hyperlend_", ("hyperlend",)), ("ethereum_", ("aave v3",)), ("aave_", ("aave v3",)),
            ("euler_", ("euler",)), ("comet_", ("compound v3",)))


def measured(mk, chain, p):
    """市場の表（清算イベントで測っている）にこのプロトコルの市場があれば events_measured（誰が取っているかは u_liq_missed にある）。"""
    name = str(p.get("name", "")).lower()       # 名前だけ。フォーク元（forkedFrom）では数えない
    for mid, _cnt, _n in mk.get(chain, []):
        words = next((w for head, w in NAMES_OF if mid.startswith(head)), ())
        if any(w in name for w in words):
            return "events_measured"
    return None


def note_status(chain, slug):
    f = NOTES / f"{chain}-{slug}.md"
    if not f.exists():
        return None
    t = f.read_text()
    m = re.search(r"状態[：:]\s*(\S+)", t)
    return m.group(1) if m else "researched"


def step(state):
    try:
        data = requests.get(URL, timeout=90).json()
    except Exception as e:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 1, "error": str(e)[:200]}
    mk = market_kinds()
    rows = []
    for p in data:
        cat = p.get("category") or "?"
        if cat in SKIP_CAT:
            continue
        ctv = p.get("chainTvls") or {}
        for ch in p.get("chains") or []:
            if ch in NON_EVM or ch.rsplit("-", 1)[-1] in ("borrowed", "staking", "pool2", "vesting"):   # 12-27：TVL の内訳の鍵だけ外す
                continue
            tvl = ctv.get(ch)
            tvl = tvl if isinstance(tvl, (int, float)) else 0
            chain = CHAIN_MAP.get(ch, slugify(ch))
            slug = p.get("slug") or slugify(p.get("name"))
            st = note_status(chain, slug) or measured(mk, chain, p)
            if cat in NO_TOUCH_CAT:
                st = "no_touch"
            rows.append({"chain": chain, "llama_chain": ch, "protocol": p.get("name"), "slug": slug, "category": cat,
                         "tvl": round(tvl), "forked_from": p.get("forkedFrom") or [], "parent": p.get("parentProtocol"),
                         "url": p.get("url"), "status": st or "todo", "check": CHECK.get(cat, "（取り手を探す）")})
    rows.sort(key=lambda r: -r["tvl"])
    chains = {}
    for r in rows:
        c = chains.setdefault(r["chain"], {"protocols": 0, "tvl": 0, "done": 0, "done_tvl": 0, "no_touch": 0})
        c["protocols"] += 1
        c["tvl"] += r["tvl"]
        if r["status"] not in ("todo", "no_touch"):
            c["done"] += 1
            c["done_tvl"] += r["tvl"]
        if r["status"] == "no_touch":
            c["no_touch"] += 1
    tot = len(rows)
    done = [r for r in rows if r["status"] not in ("todo", "no_touch")]
    ttvl = sum(r["tvl"] for r in rows) or 1
    queue = [r for r in rows if r["status"] == "todo"][:200]
    by_cat = {}
    for r in rows:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + 1
    out = {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0,
           "protocol_chains": tot, "chains": len(chains), "researched": len(done),
           "coverage_count": round(len(done) / tot, 4) if tot else 0, "coverage_tvl": round(sum(r["tvl"] for r in done) / ttvl, 4),
           "by_category": dict(sorted(by_cat.items(), key=lambda x: -x[1])[:30]),
           "by_chain": dict(sorted(chains.items(), key=lambda x: -x[1]["tvl"])[:120]),
           "queue": queue, "market_table_chains": sorted(mk),
           "note": "調査表（あいかわさんの DefiLlama 一巡）。queue＝TVL の大きい未調査から。深掘りは notes/protocols/<chain>-<slug>.md に"
                   "「状態：取り手あり／取れない／取り手なし」「誰が・どうやって・証拠の取引・換金ルート」を書く。6 時間ごとに取り直す（再巡回）。"}
    state["last"] = int(time.time())
    return out
