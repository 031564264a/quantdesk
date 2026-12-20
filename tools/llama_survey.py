"""llama_survey（機械の係、LLM なし）：DefiLlama に載っている EVM のプロトコルを 1 チェーンずつ全部見て、
「誰がこのプロトコルから、どうやって稼いでいるか」の候補を RPC で集める。

なぜ（2026-12-18 オーナー指示）：あいかわさんは「EVM のプロトコルを 1 チェーンずつ全部見る調査（DefiLlama、2 日で 235 チェーン、
  TVL で 98%・件数で 43%）」で、誰がどうやって稼いでいるかを台帳や RPC で確かめて wiki に書いていた（notes/sources/aikawa-hibiki.md）。
  「機械的チェックはプロトコルのイベントから行う」。tx_skim（全取引の流し見）は送り主から見る。これはプロトコルの側から見る。
やること（1 回の実行で、1 つのチェーンの続きを最大 MAX_PROTOCOLS 件。終われば次のチェーン。全部終われば一巡として最初から＝再巡回）：
  0. 対象（12-18 オーナー指示）：DefiLlama のチェーン全部（611）× 各チェーンのページのプロトコル一覧の全行（例：Arbitrum 1,079 行。親プロトコルは
     子をそれぞれ調べる）。一覧は protocol-rankings（ページが読むのと同じ API）、取れなければ api.llama.fi/protocols で代える。
     法的に触らない分類・アダプタの無いもの・RPC で確かめられないチェーンの行も、理由を付けて残す（数を落とさない）。
  1. DefiLlama のチェーン全部（chains2 の chainsUnique、12-18 時点 611）と protocols を読む。chainId は DefiLlama の config・v2、無ければ chainlist で補い、
     eth_chainId で確かめる。chainId の無いもの（EVM でない・分からない）は理由つきで index に残す。チェーンを TVL の大きい順、プロトコルをそのチェーンの TVL の大きい順に並べる。
  2. プロトコルの DefiLlama アダプタ（GitHub の DefiLlama-Adapters/projects/<module>）からアドレスを拾い、eth_getCode でそのチェーンに契約があるかを確かめる。
  3. 契約ごとに直近 BLOCKS ブロックのログ（eth_getLogs）を読み、イベントの種類を数え、取引を最大 MAX_TXS 件、取引と受領書で読む：
     送り主（tx.from）ごとに、回数・ガス・ERC20 の出入り（送り主と、送り主が呼んだプロトコル外の契約の分）を足す。
  4. 「受け取るだけ（出すトークンが無い）で 2 回以上」の送り主を稼ぎ手の候補として出す。値段は付けない（scout が受領書で確かめる）。
出力：data/llama_survey/<chain>.json（プロトコルごと）と data/llama_survey/index.json（巡回の進み・網羅率）。qd-sync が wiki status/ に写す。
読むだけで、取引は送らない。RPC は中継の research レーン（127.0.0.1:8545/research/<chain>）。手元で試すときは --rpcs に public_rpcs.json。
法的に NG なもの（予測市場・賭博・宝くじ型・ポンジ・プライバシー＝ミキサー）は分類で外し、契約を読まない（CLAUDE.md の 3）。
"""
import argparse
import os
import sys
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path

LLAMA = "https://api.llama.fi"
ADAPTER = "https://raw.githubusercontent.com/DefiLlama/DefiLlama-Adapters/main/projects/"
RELAY = "http://127.0.0.1:8545/research/"
HDR = {"X-QD-Caller": "llama_survey", "Content-Type": "application/json", "User-Agent": "quantdesk-survey"}
SKIP_CATEGORIES = {"Prediction Market", "Gambling", "Luck Games", "Yield Lottery", "Ponzi", "Privacy", "CEX", "Chain"}
MAX_PROTOCOLS = 60        # 1 回に見る一覧の行数（1 チェーン 1,000 行規模を回すため WORKERS 本で並行）
WORKERS = 6
MAX_LIST_ONLY = 40        # 1 回に一覧だけ取る（RPC で確かめられない）チェーンの数
RANKINGS = "https://defillama.com/api/public/protocol-rankings"   # チェーンのページ（defillama.com/chain/<名前>）の一覧と同じもの
MAX_CONTRACTS = 8         # 1 プロトコルで読む契約の数
MAX_TXS = 20              # 1 プロトコルで受領書まで読む取引の数
BLOCKS = 2000             # 直近何ブロックのログを読むか
DEADLINE_SEC = 780
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
EVENT_NAMES = {   # よく出るイベント（名前が分かると scout が仕分けやすい）。知らないものは topic0 のまま。
    T_TRANSFER: "Transfer",
    "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925": "Approval",
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822": "Swap(v2)",
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67": "Swap(v3)",
    "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1": "Sync",
    "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286": "LiquidationCall(aave)",
    "0xa4946ede45d0c6f06a0f5ce92c9ad3b4751452d2fe0e25010783bcab57a67e41": "Liquidate(morpho)",
    "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52": "LiquidateBorrow(compound)",
    "0x9850ab1af75177e4a9201c65a2cf7976d5d28e40ef63494b44366f86b2f9412e": "AbsorbCollateral(comet)",
    "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65": "Withdrawal(weth)",
    "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c": "Deposit(weth)",
    "0x71bab65ced2e5750775a0613be067df48ef06cf92a496ebf7663ae0660924954": "Harvest",
}
ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}(?![0-9a-fA-F])")
REQ_RE = re.compile(r"require\(\s*['\"](\./[^'\"]+)['\"]\s*\)")


def http_json(url, body=None, timeout=30):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers=HDR)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def http_text(url, timeout=20):
    req = urllib.request.Request(url, headers=HDR)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(errors="replace")


class Rpc:
    """中継（research レーン）か、手元なら公開 RPC の一覧を順に使う。数えた回数と失敗は stats に残す。"""

    def __init__(self, chain, urls=None):
        self.urls = urls or [RELAY + chain]
        self.i = 0
        self.stats = {"calls": 0, "errors": 0}

    def call(self, method, params, timeout=25):
        last = None
        for _ in range(len(self.urls) * 2):
            url = self.urls[self.i % len(self.urls)]
            self.stats["calls"] += 1
            try:
                r = http_json(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout)
                if "error" in r:
                    raise RuntimeError(str(r["error"])[:160])
                return r.get("result")
            except Exception as e:  # noqa: BLE001
                self.stats["errors"] += 1
                last = e
                self.i += 1
        raise RuntimeError(f"{method}: {last}")

    def logs(self, address, frm, to, depth=0):
        """範囲が広すぎると断られたら半分に割る（中継も割るが、手元の公開 RPC のため）。"""
        try:
            return self.call("eth_getLogs", [{"address": address, "fromBlock": hex(frm), "toBlock": hex(to)}]) or []
        except RuntimeError:
            if depth >= 3 or to - frm < 50:
                raise
            mid = (frm + to) // 2
            return self.logs(address, frm, mid, depth + 1) + self.logs(address, mid + 1, to, depth + 1)


# ---- DefiLlama ----
def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


# DefiLlama と chainlist で名前の表記が違い、名前では当たらない EVM チェーン（12-18 に確かめた chainId）。
ALIASES = {"CORE": 1116, "EthereumPoW": 10001, "EOS EVM": 17777, "SKALE Europa": 2046399126, "RSS3": 12553, "Rangers": 2025,
           "BEVM": 11501, "Kardia": 24, "FunctionX": 530, "ETHF": 513100, "MEER": 813, "JBC": 8899, "Loop": 15551,
           # 12-20 scout：DefiLlama の「Hyperliquid L1」（432 行・TVL 約 22.7 億ドル）は chainId が無く evm_no_chain_id で飛ばされていた。
           # その EVM の行（HyperLend・Felix・Morpho など）は HyperEVM（999、中継名 hyperevm、limits.yaml の本番チェーン）。
           "Hyperliquid L1": 999}


def all_chains(names, cfg, v2, chainlist):
    """DefiLlama のチェーン全部（chains2 の chainsUnique、12-18 時点 611）を、調べられるかどうかの印つきで返す。
    chainId は DefiLlama（config・v2）→ 無ければ chainlist（chainid.network）の名前の一致で補う。後で eth_chainId で確かめる。
    chainId が無いものは RPC で確かめられないので、理由（not_evm／evm_no_chain_id）を付けて残す（数から落とさない）。"""
    v2n = {c["name"]: c for c in v2}
    cl = {}
    for c in chainlist:
        # 正式名だけで当てる（12-18：shortName・chain で当てると「Meta」が chainId 11、「Ultra」が 18881 など別のチェーンに当たった）
        nm = c.get("name") or ""
        for k in (nm, re.sub(r"\b(mainnet|network|chain|l2|evm)\b", "", nm.lower()), nm.split("(")[0]):   # 「PGN (Public Goods Network)」→ PGN
            if _norm(k):
                cl.setdefault(_norm(k), c.get("chainId"))
    out, used = [], set()
    v2_only = [n for n in v2n if n not in set(names)]
    for n in dict.fromkeys(list(names) + v2_only):
        m, v = cfg.get(n) or {}, v2n.get(n) or {}
        cid, src = m.get("chainId") or v.get("chainId"), "defillama"
        if cid in (None, ""):
            cid = cl.get(_norm(n)) or cl.get(_norm(re.sub(r"\b(mainnet|network|chain)\b", "", n.lower())))
            src = "chainlist" if cid else None
            if not cid and n in ALIASES:
                cid, src = ALIASES[n], "alias"
        evm_cat = "EVM" in (m.get("categories") or [])
        if n in v2_only and cid and int(cid) in used:
            continue                                    # v2 だけの別名（Binance＝BSC、Optimism＝OP Mainnet）は二重に数えない
        if cid:
            used.add(int(cid))
        reason = None if cid else ("evm_no_chain_id" if evm_cat else "not_evm")
        out.append({"name": n, "chainId": int(cid) if cid else None, "tvl": v.get("tvl") or 0, "id_source": src,
                    "evm_category": evm_cat, "reason": reason})
    # 同じ chainId が 2 つの名前に付いたら 1 回だけ調べる（12-18：Ontology と OntologyEVM、IOTA と IOTA EVM など。
    # chainlist の名前一致で、EVM でない本体に兄弟の EVM チェーンの chainId が付く）。DefiLlama 自身の chainId を優先、次に TVL。
    owner = {}
    for c in sorted(out, key=lambda c: (c["id_source"] != "defillama", -(c["tvl"] or 0), c["name"])):
        if c["chainId"] is None:
            continue
        if c["chainId"] in owner:
            c["reason"], c["same_as"] = "same_chain_id", owner[c["chainId"]]
            c["chainId"] = None
        else:
            owner[c["chainId"]] = c["name"]
    return sorted(out, key=lambda c: (-(c["tvl"] or 0), c["name"]))


def load_all_chains():
    names = http_json(LLAMA + "/chains2", timeout=90).get("chainsUnique") or []
    cfg = http_json(LLAMA + "/config", timeout=90).get("chainCoingeckoIds") or {}
    v2 = http_json(LLAMA + "/v2/chains", timeout=60)
    try:
        chainlist = http_json("https://chainid.network/chains.json", timeout=90)
    except Exception:  # noqa: BLE001
        chainlist = []
    return all_chains(names, cfg, v2, chainlist)


def protocols_on(protocols, chain_name):
    """そのチェーンのプロトコルを、そのチェーンの TVL の大きい順。法的に NG の分類は外し、外した数も返す。"""
    keep, skipped = [], 0
    for p in protocols:
        if chain_name not in (p.get("chains") or []):
            continue
        if p.get("category") in SKIP_CATEGORIES:
            skipped += 1
            continue
        tvl = (p.get("chainTvls") or {}).get(chain_name) or 0
        keep.append({"slug": p.get("slug"), "name": p.get("name"), "category": p.get("category"),
                     "module": p.get("module"), "tvl_chain": tvl})
    keep.sort(key=lambda x: -x["tvl_chain"])
    return keep, skipped


def adapter_addresses(module, fetch=http_text):
    """アダプタの本体と、そこから require('./x') している同じフォルダのファイルから 0x のアドレスを拾う。"""
    if not module or module in ("dummy.js",):
        return [], "no_module"
    base = module.rsplit("/", 1)[0] + "/" if "/" in module else ""
    seen, texts = set(), []
    todo = [module]
    while todo and len(seen) < 6:
        m = todo.pop(0)
        if m in seen:
            continue
        seen.add(m)
        try:
            t = fetch(ADAPTER + m)
        except Exception:  # noqa: BLE001
            continue
        texts.append(t)
        for rel in REQ_RE.findall(t):
            name = rel[2:]
            if not name.endswith((".js", ".json", ".ts")):
                name += ".js"
            todo.append(base + name)
    if not texts:
        return [], "adapter_unreadable"
    addrs = []
    for t in texts:
        for a in ADDR_RE.findall(t):
            a = a.lower()
            if a not in addrs and a != "0x" + "0" * 40 and not a.startswith("0x000000000000000000000000000000000000"):
                addrs.append(a)
    return addrs, ("ok" if addrs else "no_address")


def ranking_rows(chain_name, get=None):
    """チェーンのページ（defillama.com/chain/<名前>）のプロトコル一覧を全部（100 行ずつ cursor でたどる）。取れなければ None。"""
    def _get(q):
        # 12-18：8 本並行で読むと 611 チェーン中 510 で断られた。1 本ずつ・断られたら待ってやり直す（1 本ずつなら 611 全部取れた）
        for i in range(4):
            try:
                r = http_json(RANKINGS + "?" + urllib.parse.urlencode(q), timeout=60)
                time.sleep(0.25)
                return r
            except Exception:  # noqa: BLE001
                if i == 3:
                    raise
                time.sleep(2 * (i + 1))
    get = get or _get
    q = {"chain": chain_name, "sort": "tvl", "order": "desc", "limit": 100}
    rows, pages = [], 0
    try:
        d = get(q)
        rows += d.get("rows") or []
        while d.get("hasMore") and pages < 200:
            d = get({**q, "cursor": d["nextCursor"], "snapshot": d.get("snapshot")})
            rows += d.get("rows") or []
            pages += 1
    except Exception:  # noqa: BLE001
        return None
    return rows


def _tvl(x):
    if isinstance(x, (int, float)):
        return x
    if isinstance(x, dict):
        for k in ("default", "tvl"):
            if k in x:
                return _tvl(x[k])
    return 0


def rows_to_targets(rows, protocols):
    """一覧の行 → 調べる単位。親（parent#…）は子をそれぞれ。module・category は api.llama.fi/protocols を id で引く。"""
    by_id = {str(p.get("id")): p for p in protocols}
    out = []
    for i, r in enumerate(rows):
        parts = []
        for c in (r.get("childProtocols") or [r]):
            p = by_id.get(str(c.get("id"))) or {}
            parts.append({"id": str(c.get("id")), "slug": c.get("slug") or p.get("slug"), "name": c.get("name"),
                          "category": c.get("category") or p.get("category"), "module": p.get("module")})
        out.append({"rank": r.get("rank") or i + 1, "row_id": str(r.get("id")), "slug": r.get("slug"), "name": r.get("name"),
                    "category": r.get("category"), "tvl_chain": _tvl(r.get("tvl")), "parts": parts})
    return out


def protocols_to_targets(protocols, chain_name):
    """一覧の API が使えないときの代わり（api.llama.fi/protocols のそのチェーンの分。法的に NG のものも行として残す）。"""
    rows = []
    for p in protocols:
        if chain_name not in (p.get("chains") or []):
            continue
        pid = str(p.get("id") or p.get("slug"))
        rows.append({"rank": 0, "row_id": pid, "slug": p.get("slug"), "name": p.get("name"), "category": p.get("category"),
                     "tvl_chain": (p.get("chainTvls") or {}).get(chain_name) or 0,
                     "parts": [{"id": pid, "slug": p.get("slug"), "name": p.get("name"), "category": p.get("category"),
                                "module": p.get("module")}]})
    rows.sort(key=lambda x: -x["tvl_chain"])
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return rows


def survey_row(rpc, head, row, fetch, blocks, shared, pre):
    """一覧の 1 行（親なら子を全部）を調べる。行の reason は、候補があれば candidates、無ければ子の理由のうち最も進んだもの。"""
    parts = []
    for part in row["parts"]:
        if part.get("category") in SKIP_CATEGORIES:
            parts.append({**part, "reason": "legal_no_touch" if part["category"] not in ("CEX", "Chain") else "not_onchain_protocol"})
            continue
        if not part.get("module"):
            parts.append({**part, "reason": "no_module"})
            continue
        try:
            parts.append(survey_protocol(rpc, head, part, fetch, blocks, shared, pre.get(part["id"])))
        except Exception as e:  # noqa: BLE001
            parts.append({**part, "reason": "error", "error": str(e)[:160]})
    order = ["candidates", "no_candidate", "no_logs", "rpc_error", "only_shared_tokens", "no_contract_on_chain", "no_address",
             "adapter_unreadable", "no_module", "error", "not_onchain_protocol", "legal_no_touch"]
    rs = [p.get("reason") for p in parts]
    reason = next((x for x in order if x in rs), rs[0] if rs else "empty")
    return {**{k: v for k, v in row.items() if k != "parts"}, "reason": reason, "parts": parts,
            "earner_candidates": [dict(c, part=p.get("slug")) for p in parts for c in p.get("earner_candidates") or []]}


# ---- RPC で確かめる ----
def survey_protocol(rpc, head, proto, fetch=http_text, blocks=BLOCKS, shared=frozenset(), pre=None):
    """shared：2 つ以上のプロトコルのアダプタに出てくるアドレス（USDC・WETH など共通のトークン）。読むと関係の無い送り主ばかりになるので外す。"""
    res = {**proto, "reason": None, "contracts_tried": 0, "contracts_live": [], "shared_skipped": 0, "events": {},
           "txs_read": 0, "senders": [], "earner_candidates": []}
    addrs, why = pre if pre is not None else adapter_addresses(proto.get("module"), fetch)
    if why != "ok":
        res["reason"] = why
        return res
    res["shared_skipped"] = sum(1 for a in addrs if a in shared)
    addrs = [a for a in addrs if a not in shared]
    if not addrs:
        res["reason"] = "only_shared_tokens"
        return res
    live = []
    for a in addrs[:40]:
        if len(live) >= MAX_CONTRACTS:
            break
        res["contracts_tried"] += 1
        try:
            code = rpc.call("eth_getCode", [a, "latest"])
        except RuntimeError:
            continue
        if code and code not in ("0x", "0x0"):
            live.append(a)
    res["contracts_live"] = live
    if not live:
        res["reason"] = "no_contract_on_chain"
        return res
    txs = []
    for a in live:
        try:
            lg = rpc.logs(a, max(0, head - blocks), head)
        except RuntimeError:
            res["reason"] = "rpc_error"
            continue
        for x in lg:
            t0 = (x.get("topics") or ["none"])[0]
            name = EVENT_NAMES.get(t0, t0[:10])
            res["events"][name] = res["events"].get(name, 0) + 1
            h = x.get("transactionHash")
            if h and h not in txs:
                txs.append(h)
    if not txs:
        res["reason"] = res["reason"] or "no_logs"
        return res
    live_set = set(live)
    per = {}
    for h in txs[-MAX_TXS:]:          # 新しい方から
        try:
            tx = rpc.call("eth_getTransactionByHash", [h])
            rc = rpc.call("eth_getTransactionReceipt", [h])
        except RuntimeError:
            continue
        if not tx or not rc:
            continue
        res["txs_read"] += 1
        sender = (tx.get("from") or "").lower()
        to = (tx.get("to") or "").lower()
        mine = {sender} | ({to} if to and to not in live_set else set())   # 送り主と、送り主の契約（プロトコル外）
        s = per.setdefault(sender, {"from": sender, "txs": 0, "gas_wei": 0, "to": {}, "selectors": {}, "tokens_net": {}})
        s["txs"] += 1
        s["gas_wei"] += int(rc.get("gasUsed") or "0x0", 16) * int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
        s["to"][to] = s["to"].get(to, 0) + 1
        sel = (tx.get("input") or "0x")[:10]
        s["selectors"][sel] = s["selectors"].get(sel, 0) + 1
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) != 3 or tp[0] != T_TRANSFER:
                continue
            src, dst = "0x" + tp[1][-40:].lower(), "0x" + tp[2][-40:].lower()
            try:
                amt = int(lg.get("data") or "0x0", 16)
            except ValueError:
                continue
            tok = (lg.get("address") or "").lower()
            d = (amt if dst in mine else 0) - (amt if src in mine else 0)
            if d:
                s["tokens_net"][tok] = s["tokens_net"].get(tok, 0) + d
    senders = sorted(per.values(), key=lambda s: -s["txs"])
    for s in senders:
        s["tokens_net"] = {k: str(v) for k, v in s["tokens_net"].items() if v}
    res["senders"] = senders[:10]
    res["earner_candidates"] = [
        {"from": s["from"], "txs": s["txs"], "tokens_in": list(s["tokens_net"])[:5], "to": max(s["to"], key=s["to"].get),
         "selector": max(s["selectors"], key=s["selectors"].get)}
        for s in senders
        if s["txs"] >= 2 and s["tokens_net"] and all(int(v) > 0 for v in s["tokens_net"].values())
    ]
    res["reason"] = res["reason"] or ("candidates" if res["earner_candidates"] else "no_candidate")
    return res


# ---- 巡回 ----
def load_rpcs(path):
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {int(c["chain_id"]): (c["name"], [e["url"] for e in c.get("endpoints", [])][:8]) for c in data if c.get("chain_id")}


# 中継（config/agentdesk.yaml）にあるが、サーバーの config/public_rpcs.json に無いチェーンの中継名（chainId で引く）。
# 12-20 scout：Robinhood Chain（4663、TVL 約 10 億ドル・Morpho 6.7 億ドル）が「robinhoodchain」で引かれ 471 行すべて chain_unreachable だった。
# 中継の名前は robinhood（bots/arb_paper_robinhood、requests/rpc の gather-robinhood に答えが来ている）。
RELAY_NAMES = {4663: "robinhood", 999: "hyperevm"}


def _pick_relay(c, rpcs, names):
    cid = c["chainId"]
    return rpcs.get(cid) or (names.get(cid, (RELAY_NAMES.get(cid) or _norm(c["name"]) or str(cid),))[0], None)


def step(root, rpcs_path=None, only_chain=None, max_protocols=MAX_PROTOCOLS, blocks=BLOCKS, deadline=DEADLINE_SEC,
         chains_data=None, protocols_data=None, fetch=http_text, rpc_factory=None, rankings=None, workers=WORKERS):
    """1 回の実行。巡回の位置は「この巡で済んだチェーンの名前」で持つ（TVL の順位が毎日入れ替わっても飛ばさない・重ねない）。
    RPC で確かめられないチェーン（EVM でない・chainId が分からない）は一覧だけ取って理由を付け、1 回に MAX_LIST_ONLY まで進める。"""
    out_dir = Path(root) / "data" / "llama_survey"
    out_dir.mkdir(parents=True, exist_ok=True)
    state_p = out_dir / "state.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    for k, v in (("round", 1), ("done", {}), ("offset", 0), ("current", None)):
        state.setdefault(k, v)
    if chains_data is None:
        chains = load_all_chains()
    else:   # テスト：v2 の形（name・chainId・tvl）をそのまま
        chains = all_chains([c["name"] for c in chains_data], {}, chains_data, [])
    protocols = protocols_data if protocols_data is not None else http_json(LLAMA + "/protocols", timeout=120)
    rankings = rankings or ranking_rows
    rpcs = load_rpcs(rpcs_path)
    names = load_rpcs(Path(root) / "config" / "public_rpcs.json") if (Path(root) / "config" / "public_rpcs.json").exists() else {}
    t0 = time.time()

    def targets_for(c):
        rows = rankings(c["name"])
        if rows is None:
            return protocols_to_targets(protocols, c["name"]), "api_protocols"
        return rows_to_targets(rows, protocols), "rankings"

    def file_for(c):
        return out_dir / f"{(_pick_relay(c, rpcs, names)[0] if c['chainId'] else _norm(c['name']) or 'x')}.json"

    def finish(c, result, n):
        state["done"][c["name"]] = {"round": state["round"], "at": int(time.time()), "rows": n, "result": result}
        state["current"], state["offset"] = None, 0

    def save_state():
        state_p.write_text(json.dumps(state, indent=1, ensure_ascii=False))

    # 途中で切れたまま「済み」になったチェーンを戻す（12-19 19:00 JST の BSC：一覧が 0 行で返り、180/1,227 行で済みになった）
    if not only_chain and state["current"] is None:
        for x in chains:
            d = state["done"].get(x["name"])
            if not (d and d.get("round") == state["round"] and x["chainId"]):
                continue
            fp = file_for(x)
            # 中継名が変わって（RELAY_NAMES に足した等）新しい名前のファイルが無い済みのチェーンは、初めから調べ直す
            if not fp.exists():
                del state["done"][x["name"]]
                state["current"], state["offset"] = x["name"], 0
                break
            if d.get("result") != "surveyed":
                continue
            try:
                doc0 = json.loads(fp.read_text()) if fp.exists() else {}
            except ValueError:
                doc0 = {}
            if doc0.get("chain") == x["name"] and (doc0.get("protocols_seen") or 0) > (doc0.get("protocols_total") or 0):
                del state["done"][x["name"]]
                state["current"], state["offset"] = x["name"], int(doc0["protocols_seen"])
                break
    # どのチェーンを進めるか
    done_now = {n for n, d in state["done"].items() if d.get("round") == state["round"]}
    if only_chain:
        c = next((x for x in chains if x["name"].lower() == only_chain.lower()), None)
        if c is None:
            raise SystemExit(f"unknown chain {only_chain}")
        if state["current"] != c["name"]:
            state["current"], state["offset"] = c["name"], 0
    else:
        c = next((x for x in chains if x["name"] == state["current"] and x["name"] not in done_now), None)
        list_only = 0
        while c is None:
            c = next((x for x in chains if x["name"] not in done_now), None)
            if c is None:                       # 一巡した → 再巡回（あいかわさん「再巡回は必須」）
                state["round"] += 1
                done_now = set()
                continue
            if not c["chainId"]:                # RPC で確かめられない：一覧だけ取り、理由を付けて済ませる
                rows, src = targets_for(c)
                for r in rows:
                    r["reason"] = c["reason"]
                file_for(c).write_text(json.dumps({
                    "chain": c["name"], "chain_id": None, "reason": c["reason"], "same_as": c.get("same_as"), "tvl": c.get("tvl"),
                    "round": state["round"], "list_source": src, "protocols_total": len(rows), "protocols_seen": len(rows),
                    "finished": True, "updated": int(time.time()), "protocols": rows}, indent=1, ensure_ascii=False))
                finish(c, c["reason"], len(rows))
                done_now.add(c["name"])
                list_only += 1
                c = None
                if list_only >= MAX_LIST_ONLY or time.time() - t0 > deadline / 3:
                    save_state()
                    write_index(out_dir, chains, protocols, state)
                    return {"chain": None, "list_only": list_only, "protocols_seen": 0, "protocols_total": 0,
                            "finished": True, "rpc": {}}
            else:
                state["current"], state["offset"] = c["name"], 0
    if not c["chainId"]:
        raise SystemExit(f"{c['name']} は RPC で確かめられない（{c['reason']}）")
    cid = c["chainId"]
    # 中継のチェーン名は chainId で引く（サーバーの config/public_rpcs.json。例：OP Mainnet → optimism）。URL は --rpcs のときだけ使う
    relay_name, urls = _pick_relay(c, rpcs, names)
    rpc = rpc_factory(relay_name, urls) if rpc_factory else Rpc(relay_name, urls if rpcs_path else None)
    protos, src = targets_for(c)
    chain_p = out_dir / f"{relay_name}.json"
    if state["offset"] > len(protos):
        # 一覧が、もう見た行数より短く返った（API の失敗）。済みにせず、位置もファイルもそのままにして次の回にやり直す
        save_state()
        return {"chain": c["name"], "list_only": None, "protocols_seen": state["offset"], "protocols_total": len(protos),
                "finished": False, "reason": "list_shrunk", "rpc": {}}
    prev = json.loads(chain_p.read_text()) if chain_p.exists() and state["offset"] else {"protocols": []}
    head, note = None, None
    try:
        got = rpc.call("eth_chainId", [])          # 名前で補った chainId が本物かを RPC で確かめる
        if got is not None and int(got, 16) != cid:
            note = f"chain_id_mismatch rpc={int(got, 16)} expected={cid}"
        else:
            head = int(rpc.call("eth_blockNumber", []), 16)
    except (RuntimeError, ValueError, TypeError) as e:
        note = str(e)[:160]
    results = prev["protocols"]
    off = state["offset"]
    if head is None:
        why = "chain_id_mismatch" if note and note.startswith("chain_id_mismatch") else "chain_unreachable"
        results = [{**{k: v for k, v in r.items() if k != "parts"}, "reason": why, "parts": r["parts"]} for r in protos]
        results.append({"slug": "*", "reason": why, "error": note})
        off = len(protos)
    else:
        batch = protos[off:off + max_protocols]
        parts = [p for r in batch for p in r["parts"] if p.get("module") and p.get("category") not in SKIP_CATEGORIES]
        pre = {}
        # 12-19 22:40 meta（P98）：with の出口は走っている仕事の終わりを待つので、遅い行があると systemd の 900 秒で殺され、
        # 結果も巡回の位置も書かれないまま同じ行で止まり続けた（20:16 JST から Arbitrum 137 行で 9 回続けて timeout）。
        # 出口で待たない（shutdown(wait=False, cancel_futures=True)）。アダプタの先読みにも締め切りの 1/3 を付ける。
        ex = ThreadPoolExecutor(workers)     # 先にアダプタを全部読み、共通のアドレスを数える
        try:
            futs = {p["id"]: ex.submit(adapter_addresses, p.get("module"), fetch) for p in parts}
            for pid, f in futs.items():
                try:
                    pre[pid] = f.result(timeout=max(1, deadline / 3 - (time.time() - t0)))
                except Exception:  # noqa: BLE001  時間切れ・読めないアダプタはアドレス無しとして survey_row に任せる
                    pass
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        seen = state.setdefault("addr_seen", {}).setdefault(c["name"], {})
        for addrs, _w in pre.values():
            for a in set(addrs):
                seen[a] = seen.get(a, 0) + 1
        # 2 つ以上のアダプタに出てきて、しかも decimals() が返る（＝トークン）ものだけを共通とみなす。
        # 12-18 Base の試し：Morpho Blue 本体（0xbbbb…ffcb）は Steakhouse・Gauntlet のアダプタにも出るので、数だけで外すと本体を読まなかった。
        tok = state.setdefault("is_token", {}).setdefault(c["name"], {})
        for a, n in seen.items():
            if n >= 2 and a not in tok:
                if time.time() - t0 > deadline / 2:
                    break
                try:
                    r = rpc.call("eth_call", [{"to": a, "data": "0x313ce567"}, "latest"])
                    tok[a] = bool(r) and len(r) == 66 and int(r, 16) <= 36
                except RuntimeError:
                    tok[a] = False
        shared = frozenset(a for a, n in seen.items() if n >= 2 and tok.get(a))
        ex = ThreadPoolExecutor(workers)
        try:
            futs = [ex.submit(survey_row, rpc, head, row, fetch, blocks, shared, pre) for row in batch]
            for i, (row, f) in enumerate(zip(batch, futs)):
                left = max(1, deadline - (time.time() - t0))
                try:
                    results.append(f.result(timeout=left))
                except FutureTimeout:
                    # 時間切れの行を「見た」ことにしない（12-19 19:15 JST の Arbitrum：60 行のうち Balancer・LFJ など 8 行が
                    # 理由の無い error のまま飛ばされた）。そこで止めて次の回にその行からやり直す。
                    # 回の最初の行が時間切れなら、その行だけ timeout と書いて進む（同じ行で止まり続けない）。
                    if i > 0:
                        for g in futs[i:]:
                            g.cancel()
                        break
                    results.append({**{k: v for k, v in row.items() if k != "parts"}, "reason": "error", "error": "timeout",
                                    "parts": row["parts"]})
                except Exception as e:  # noqa: BLE001
                    results.append({**{k: v for k, v in row.items() if k != "parts"}, "reason": "error", "error": str(e)[:160],
                                    "parts": row["parts"]})
                off += 1
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    finished = off >= len(protos)
    doc = {"chain": c["name"], "relay_chain": relay_name, "chain_id": cid, "id_source": c["id_source"], "tvl": c.get("tvl"),
           "round": state["round"], "list_source": src, "head": head, "blocks": blocks, "protocols_total": len(protos),
           "protocols_seen": off, "finished": finished, "updated": int(time.time()), "rpc": rpc.stats, "protocols": results}
    chain_p.write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    if finished:
        finish(c, "surveyed" if head is not None else results[-1]["reason"], len(protos))
    else:
        state["offset"] = off
    save_state()
    write_index(out_dir, chains, protocols, state)
    return doc


def write_index(out_dir, chains, protocols, state):
    """巡回の進みと網羅率（あいかわさんの「TVL で 98%・件数で 43%」と比べる数字）。DefiLlama の全チェーン（611）に対して数える。"""
    total_tvl = sum(c.get("tvl") or 0 for c in chains) or 1
    done = {n: d for n, d in state.get("done", {}).items() if d.get("round") == state["round"]}
    seen_protos, cand, by_reason, chain_rows = 0, 0, {}, []
    for f in sorted(out_dir.glob("*.json")):
        if f.name in ("state.json", "index.json"):
            continue
        d = json.loads(f.read_text())
        rows = d.get("protocols", [])
        seen_protos += len(rows)
        n_c = sum(1 for r in rows if r.get("earner_candidates"))
        cand += n_c
        for r in rows:
            by_reason[r.get("reason")] = by_reason.get(r.get("reason"), 0) + 1
        chain_rows.append({"chain": d.get("chain"), "seen": d.get("protocols_seen"), "total": d.get("protocols_total"),
                           "with_candidates": n_c, "finished": d.get("finished"), "round": d.get("round"),
                           "reason": d.get("reason"), "list_source": d.get("list_source")})
    kinds = {}
    for c in chains:
        k = c["reason"] or ("surveyable_" + (c["id_source"] or ""))
        kinds[k] = kinds.get(k, 0) + 1
    names = {c["name"] for c in chains}
    nxt = next((c["name"] for c in chains if c["name"] not in done), None)
    idx = {"updated": int(time.time()), "round": state["round"], "chains_total": len(chains), "chains_by_kind": kinds,
           "chains_surveyable": sum(1 for c in chains if c["chainId"]),
           "chains_done_this_round": len(done),
           "chains_done_by_result": {r: sum(1 for d in done.values() if d.get("result") == r) for r in {d.get("result") for d in done.values()}},
           "tvl_share_done": round(sum(c.get("tvl") or 0 for c in chains if c["name"] in done) / total_tvl, 4),
           "protocol_rows": seen_protos,
           "list_rows_total": sum(r["total"] or 0 for r in chain_rows), "list_rows_seen": sum(r["seen"] or 0 for r in chain_rows),
           "chains_listed": len(chain_rows),
           "llama_protocols_on_these_chains": sum(1 for p in protocols if any(ch in names for ch in p.get("chains") or [])),
           "protocols_with_candidates": cand, "by_reason": by_reason, "current": state.get("current"), "next_chain": nxt,
           "not_surveyable": [{"chain": c["name"], "reason": c["reason"], "tvl": c["tvl"]} for c in chains if not c["chainId"]],
           "chains": chain_rows}
    (out_dir / "index.json").write_text(json.dumps(idx, indent=1, ensure_ascii=False))
    return idx


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--rpcs", help="public_rpcs.json（手元で試すとき。無ければ中継の research レーン）")
    ap.add_argument("--chain", help="DefiLlama のチェーン名（例 Base）。省くと巡回の続き")
    ap.add_argument("--max-protocols", type=int, default=MAX_PROTOCOLS)
    ap.add_argument("--blocks", type=int, default=BLOCKS)
    a = ap.parse_args()
    d = step(a.root, a.rpcs, a.chain, a.max_protocols, a.blocks)
    print(json.dumps({k: d.get(k) for k in ("chain", "list_only", "protocols_seen", "protocols_total", "finished", "rpc")}, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(0)   # P98：打ち切った行の仕事（スレッド）の終わりを待たずに抜ける（結果と巡回の位置は書き終えている）
