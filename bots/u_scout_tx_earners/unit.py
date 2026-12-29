"""u_scout_tx_earners（runner の単位）：全取引を流し見て「小さくても繰り返し稼いでいる」相手を機械的に見つける。

なぜ（オーナー指示 2026-12-14 12:44「全て改善」、notes/sources/aikawa-hibiki.md）：
  記事の作者は約90チェーン・1日約1.8億取引を機械的に見て、稼いでいるウォレットを抜き出し、小口の一時的なエッジを広く拾っていた。
  quantdesk の scout は清算などのイベント別で、範囲も狭かった。これは「イベントの種類を決めずに」稼ぎを探す。
やり方：
  1. 各チェーンの最新ブロックから数ブロックを抜き取り、eth_getBlockReceipts で全取引の receipt を読む。
  2. 取引ごとに、送信者（tx.from）と呼び出し先（tx.to）を「相手の財布」とみなし、ERC20 Transfer の出入りを差し引き、
     DeFiLlama の価格で USD にして、ガス代（gasUsed × effectiveGasPrice ＋ l1Fee）を引く。ETH の内部送金は数えない（下限）。
  3. 純益が MIN_PROFIT_USD 以上の取引を (チェーン, 呼び出し先, 関数セレクタ) ごとに集め、24 時間の回数・合計・送信者数を数える。
  4. 2 回以上稼いでいるものを earners として成績表に出す → agents_ds/builder.py の harvest が notes/earners に書き、
     u_earner_verify が receipt で確かめ直し、DeepSeek がまねる根拠になる。
自己完結。読むだけで、取引は送らない。中継の research レーンと DeFiLlama の価格 API だけを使う。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from eth_abi import decode

INTERVAL_SEC = 120
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_scout_tx_earners"}
ETH = "coingecko:ethereum"
# 2026-12-14 15:20（オーナー「稼ぎ手とまねるデータが圧倒的に足りない」、あいかわさん：約90チェーン・1日約1.8億取引を機械的に見る）：
# 6 チェーン・5 分に 2 ブロック → 24 チェーンを順番に回し、2 分ごとに予算 50 秒の範囲で 1 チェーンあたり 3 ブロック。
# 中継のチェーン名: (DeFiLlama の名前, ネイティブ通貨の価格キー, 1 回に読むブロック数)
CHAINS = {
    "base": ("base", ETH, 3), "arbitrum": ("arbitrum", ETH, 3), "optimism": ("optimism", ETH, 3),
    "polygon": ("polygon", "coingecko:polygon-ecosystem-token", 3), "bsc": ("bsc", "coingecko:binancecoin", 3),
    "linea": ("linea", ETH, 3), "ethereum": ("ethereum", ETH, 1), "avalanche": ("avax", "coingecko:avalanche-2", 3),
    "gnosis": ("xdai", "coingecko:xdai", 3), "scroll": ("scroll", ETH, 3), "sonic": ("sonic", "coingecko:sonic-3", 3),
    "celo": ("celo", "coingecko:celo", 3), "mantle": ("mantle", "coingecko:mantle", 3), "blast": ("blast", ETH, 3),
    "mode": ("mode", ETH, 3), "unichain": ("unichain", ETH, 3), "soneium": ("soneium", ETH, 3), "ink": ("ink", ETH, 3),
    "hyperevm": ("hyperliquid", "coingecko:hyperliquid", 3), "berachain": ("berachain", "coingecko:berachain-bera", 3),
    "katana": ("katana", ETH, 3), "plasma": ("plasma", "coingecko:plasma", 3), "monad": ("monad", "coingecko:monad", 3),
    "fraxtal": ("fraxtal", "coingecko:frax-share", 3),
    # 15:50（オーナー「市場が少なすぎる。あいかわさん（約90チェーン）と比べて」）：24 → 53 チェーン
    "zksync": ("era", ETH, 3), "abstract": ("abstract", ETH, 3), "arbitrum-nova": ("arbitrum_nova", ETH, 3),
    "apechain": ("apechain", "coingecko:apecoin", 3), "aurora": ("aurora", ETH, 3), "bob": ("bob", ETH, 3),
    "boba": ("boba", ETH, 3), "cro": ("cronos", "coingecko:crypto-com-chain", 3), "fantom": ("fantom", "coingecko:fantom", 3),
    "flr": ("flare", "coingecko:flare-networks", 3), "fuse": ("fuse", "coingecko:fuse-network-token", 3), "hemi": ("hemi", ETH, 3),
    "imx": ("imx", "coingecko:immutable-x", 3), "kava": ("kava", "coingecko:kava", 3), "kaia-mainnet": ("kaia", "coingecko:kaia", 3),
    "manta": ("manta", ETH, 3), "metis": ("metis", "coingecko:metis-token", 3), "morph": ("morph", ETH, 3),
    "opbnb": ("op_bnb", "coingecko:binancecoin", 3), "ronin": ("ronin", "coingecko:ronin", 3), "sei": ("sei", "coingecko:sei-network", 3),
    "shape": ("shape", ETH, 3), "taiko": ("taiko", ETH, 3), "zircuit-mainnet": ("zircuit", ETH, 3),
    "story": ("story", "coingecko:story-2", 3), "xdc": ("xdc", "coingecko:xdce-crowd-sale", 3),
    "zetachain-mainnet": ("zeta", "coingecko:zetachain", 3), "megaeth": ("megaeth", ETH, 3), "robinhood": ("robinhood", ETH, 3),
    "abstract-unused": None,
}
CHAINS = {k: v for k, v in CHAINS.items() if v}
MIN_PROFIT_USD = 0.0001   # 12-16 14:10 オーナー指示「どんなに小さな利益でもコツコツ積み上げる」：0.5 ドル → ガス代を引いてプラスならすべて
MAX_PROFIT_USD = 2000       # 15:45：あいかわさん「小口」。1 取引 2,000 ドル超は価格の誤り・借入の取り違えのことがほとんど（検証で 11.9 万ドル→-50 ドル）
WINDOW = 86400
STEP_BUDGET_SEC = 100   # 12-18 15:45 オーナー指示「ブロック数も増やして」：50 → 100 秒（INTERVAL 120 秒より短く）
BACK_BLOCKS = 20   # 12-18 15:45 オーナー指示「ブロック数も増やして」：6 → 20
_OLD_BACK_BLOCKS = 6   # 12-18 15:35 オーナー指示「過去分も新しいものからさかのぼり続けて取引履歴を取得する」：各チェーン 1 回にさかのぼるブロック数
PARALLEL = 24   # 12-18 15:45：16 → 24
_OLD_PARALLEL = 16   # 12-18 15:25：チェーンを並べて読む数（チェーンごとに提供元が別。中継の残り枠は 98〜99%）
# 12-18 15:45 オーナー指示「すべて記録してくださいね wiki に」：見つけた当たり（稼いでいる取引）を 1 件残らず日付ごとのファイルに足していく
# （成績表の hits は 24 時間分の集計用。こちらは消さない）。読んだブロックの範囲も scan-<日付>.jsonl に残す。qd-sync が wiki の status/scout_tx_hits/ に写す。
FAIL_STREAK = 3     # 12-20 meta（P123）：0 ブロックの失敗がこの回数続いたチェーンを休ませる
COOL_SEC = 3600     # 休ませる長さ（明けたら 1 回試す）
COOLED = {}         # 休ませた回数（成績表に出す）
HITS_DIR = Path(__file__).resolve().parent / "hits"


def _jst_date(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t + 9 * 3600))


def record(new_hits, scans):
    try:
        HITS_DIR.mkdir(exist_ok=True)
        d = _jst_date(time.time())
        if new_hits:
            with open(HITS_DIR / f"{d}.jsonl", "a", encoding="utf-8") as f:
                for h in new_hits:
                    f.write(json.dumps(h, ensure_ascii=False) + "\n")
        if scans:
            with open(HITS_DIR / f"scan-{d}.jsonl", "a", encoding="utf-8") as f:
                for x in scans:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
    except OSError:
        pass


T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WRAPS = {"0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65": -1,      # Withdrawal(address,uint256)：ほどく
         "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c": 1}       # Deposit(address,uint256)：包む


def wrap_net(logs, wallet):
    """財布がほどいた（−）・包んだ（＋）ラップ native の量 {トークン: 量}（12-22、P130）。Transfer が出ないので別に数える。
    発行・焼却の Transfer も出すトークンは二重になるので数えない。"""
    dup, out = set(), {}
    for lg in logs:
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0] == T_TRANSFER and len(lg.get("data", "")) >= 66 and 0 in (int(tp[1], 16), int(tp[2], 16)):
            s = 1 if int(tp[1], 16) == 0 else -1
            dup.add((lg["address"].lower(), (tp[2] if s == 1 else tp[1])[-40:].lower(), s, int(lg["data"][:66], 16)))
    for lg in logs:
        tp = lg.get("topics") or []
        s = WRAPS.get(tp[0]) if len(tp) == 2 else None
        if not s or len(lg.get("data", "")) != 66 or "0x" + tp[1][-40:].lower() not in wallet:
            continue
        tok, amt = lg["address"].lower(), int(lg["data"], 16)
        if (tok, tp[1][-40:].lower(), s, amt) not in dup:
            out[tok] = out.get(tok, 0) + s * amt
    return out


def unwrapped_usd(wraps, pcache, lname, nat):
    """ほどいた額（ドル、包んだ分を引く。0 未満にしない）。同じ名前のイベントはステーキングなども出すので、値段が native とほぼ同じトークンだけ数える。"""
    usd = 0.0
    for tok, amt in wraps.items():
        p, dec, _ = pcache.get(f"{lname}:{tok}", (None, None, 0))
        if p and dec is not None and nat and abs(p / nat - 1) < 0.03:
            usd -= amt / 10 ** dec * p
    return max(0.0, usd)



def rpc(chain, method, params, timeout=30):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def prices(keys, cache):
    now = time.time()
    need = [k for k in keys if k not in cache or now - cache[k][2] > 3600]
    for i in range(0, len(need), 60):
        try:
            j = requests.get(LLAMA + ",".join(need[i:i + 60]), timeout=30).json().get("coins", {})
        except Exception:  # noqa: BLE001
            j = {}
        for k in need[i:i + 60]:
            v = j.get(k) or {}
            ok = (v.get("confidence") or 0) >= 0.9          # 15:45：信頼度の低い価格（薄いトークン）は使わない
            cache[k] = (v.get("price") if ok else None, v.get("decimals"), now)
    return cache


NULL_SKIPPED = {}   # 12-20 14:00 meta（P121）：null を返して読めなかったブロックの数（チェーンごと、プロセスの起動から）


def _rpc_nonnull(chain, method, params, timeout=30, tries=3):
    """12-20 14:00 meta（P121）：提供元が null（ブロック・受領書が無い）を返したら、間を置いて別の提供元に当たるまで最大 3 回。"""
    for i in range(tries):
        r = rpc(chain, method, params, timeout)
        if r is not None:
            return r
        time.sleep(0.3 * (i + 1))
    return None


def tx_profits(chain, block, lname, native_key, pcache):
    # 12-20 14:00 meta（P121）：前は null の受領書で 'NoneType' object is not iterable になり、そのチェーンの回が止まって
    # 過去分も同じブロックで足踏みした（12-20 の scan：ethereum 365 回中 361 回・base 288・optimism 260・ink 247・manta 198 回）。
    # null が続くブロックは飛ばして数える（NULL_SKIPPED）。
    blk = _rpc_nonnull(chain, "eth_getBlockByNumber", [hex(block), True])
    receipts = _rpc_nonnull(chain, "eth_getBlockReceipts", [hex(block)], 60) if blk is not None else None
    if blk is None or receipts is None:
        NULL_SKIPPED[chain] = NULL_SKIPPED.get(chain, 0) + 1
        return []
    txs = {t["hash"]: t for t in blk.get("transactions", []) if isinstance(t, dict)}
    flows_by_tx, tokens = {}, set()
    for r in receipts:
        t = txs.get(r.get("transactionHash"))
        if not t or not t.get("to") or int(r.get("status", "0x1"), 16) != 1:
            continue
        wallet = {t["from"].lower(), t["to"].lower()}
        flows = {}
        for lg in r.get("logs", []):
            tp = lg.get("topics") or []
            if len(tp) != 3 or tp[0] != T_TRANSFER or len(lg.get("data", "")) < 66:
                continue
            frm, to = "0x" + tp[1][-40:], "0x" + tp[2][-40:]
            if (to in wallet) == (frm in wallet):
                continue
            amt = decode(["uint256"], bytes.fromhex(lg["data"][2:66]))[0]
            tok = lg["address"].lower()
            flows[tok] = flows.get(tok, 0) + (amt if to in wallet else -amt)
            tokens.add(f"{lname}:{tok}")
        val = int(t.get("value") or "0x0", 16)
        # 15:45（P1・P12）：片側だけの入金（引き出し・借入・ブリッジの受け取り・請求）は「稼ぎ」ではない。
        # 出ていく物（トークンか、送った ETH）と入ってくるトークンの両方がある取引だけを数える（u_earner_verify の METHOD 2 と同じ考え）
        if not flows or not any(v > 0 for v in flows.values()) or not (any(v < 0 for v in flows.values()) or val > 0):
            continue
        flows["__eth_out__"] = -val
        flows["__wraps__"] = wrap_net(r.get("logs", []), wallet)
        tokens |= {f"{lname}:{tok}" for tok in flows["__wraps__"]}
        gas_wei = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16) + int(r.get("l1Fee") or "0x0", 16)
        flows_by_tx[r["transactionHash"]] = (t, flows, gas_wei)
    prices(list(tokens) + [native_key], pcache)
    nat = pcache.get(native_key, (None, None, 0))[0] or 0
    out = []
    if not nat:      # 12-27：ガス通貨の値段が無いと、ガス代 0 の黒字になる → この回は数えない
        return out
    bt = int(blk.get("timestamp") or "0x0", 16)
    for h, (t, flows, gas_wei) in flows_by_tx.items():
        usd, priced = 0.0, True
        eth_out = flows.pop("__eth_out__", 0)
        unwrap = unwrapped_usd(flows.pop("__wraps__", {}), pcache, lname, nat)
        usd += eth_out / 1e18 * nat
        for tok, amt in flows.items():
            p, dec, _ = pcache.get(f"{lname}:{tok}", (None, None, 0))
            if p is None or dec is None:
                if amt < 0:          # 値の分からないトークンを出している → 利益を過大に見る恐れ
                    priced = False
                continue
            usd += amt / 10 ** dec * p
        net = usd - gas_wei / 1e18 * nat
        if priced and MIN_PROFIT_USD <= net <= MAX_PROFIT_USD:
            out.append({"tx": h, "from": t["from"].lower(), "to": t["to"].lower(), "sel": (t.get("input") or "0x")[:10],
                        "net_usd": round(net, 4), "gas_usd": round(gas_wei / 1e18 * nat, 4), **({"bt": bt} if bt else {}),
                        # 12-22（P130）：ほどいた WETH を出金に数えた下限。ETH で払ったか利益を抜いたかは受領書では分からないので、当たりは消さずに両方残す
                        **({"net_low_usd": round(net - unwrap, 4)} if unwrap > 0 else {})})
    return out


def step(state):
    t0 = time.time()
    pcache = state.setdefault("prices", {})
    hits = state.setdefault("hits", [])
    seen_blocks = state.setdefault("seen", {})
    errors, scanned, found = 0, 0, 0
    errs = {}
    names = list(CHAINS)
    start = state.get("rr", 0) % len(names)
    order = names[start:] + names[:start]          # 毎回、前回の続きのチェーンから回す

    # 12-18 15:25 オーナー指示「前みたいにもっと多く取得するように」：前は 1 チェーンずつ順に読み、1 回（50 秒）で 1〜2 チェーン・
    # 約 45 ブロックしか読めていなかった（中継の 1 呼び出し約 400ms）。チェーンごとに別の提供元なので、チェーンを並べて読む。
    def one(chain):
        lname, native_key, nblocks = CHAINS[chain]
        out, n, err, last = [], 0, None, None
        back = back_blocks.get(chain)
        if time.time() - t0 > STEP_BUDGET_SEC:
            return chain, out, n, "skipped_budget", None, back
        if cool.get(chain, {}).get("until", 0) > time.time():
            return chain, out, n, "skipped_budget", None, back
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            for b in range(head - 2, head - 2 - nblocks, -1):   # 2 ブロック前（確定に近い）から
                if seen_blocks.get(chain) == b or time.time() - t0 > STEP_BUDGET_SEC:
                    continue
                out += [{**x, "block": b} for x in tx_profits(chain, b, lname, native_key, pcache)]
                n += 1
            last = head - 2
            # 過去分：前の回にさかのぼった所の 1 つ前から、新しい順に BACK_BLOCKS ずつ古いほうへ読み続ける（止まらない）
            if back is None:
                back = head - 2 - nblocks
            for _ in range(BACK_BLOCKS):
                if back <= 0 or time.time() - t0 > STEP_BUDGET_SEC:
                    break
                out += [{**x, "block": back, "past": True} for x in tx_profits(chain, back, lname, native_key, pcache)]
                n += 1
                back -= 1
        except Exception as e:  # noqa: BLE001
            err = str(e)[:160]
        return chain, out, n, err, last, back

    back_blocks = state.setdefault("back", {})
    # 12-20 16:00 meta（P123）：中継に提供元が無い（no capacity）・メソッドを断る等で毎回 0 ブロックのまま失敗するチェーンが 8 本
    # （aurora・kava・metis・ronin・sei・zetachain・blast・boba は 12-20 05:00〜06:45 UTC の 112 回中 112 回失敗）。
    # 0 ブロックの失敗が FAIL_STREAK 回続いたら COOL_SEC 休ませ、明けたら 1 回だけ試す（直っていれば戻る）。
    cool = state.setdefault("cool", {})
    new_hits, scans = [], []
    done_n = 0
    with ThreadPoolExecutor(max_workers=PARALLEL) as ex:
        for chain, out, n, err, last, back in ex.map(one, order):
            if back is not None:
                back_blocks[chain] = back
            if err == "skipped_budget":
                continue
            done_n += 1
            scanned += n
            for x in out:
                h = {"t": int(time.time()), "chain": chain, **x}
                hits.append(h)
                new_hits.append(h)
                found += 1
            scans.append({"t": int(time.time()), "chain": chain, "newest": last, "back_to": back, "blocks": n, "hits": len(out), "error": err})
            if err:
                errors += 1
                errs[chain] = err
            elif last is not None:
                seen_blocks[chain] = last
            c = cool.setdefault(chain, {"streak": 0, "until": 0})
            if err and n == 0:
                c["streak"] += 1
                if c["streak"] >= FAIL_STREAK:
                    c["until"] = int(time.time()) + COOL_SEC
                    COOLED[chain] = COOLED.get(chain, 0) + 1
            else:
                c["streak"], c["until"] = 0, 0
    record(new_hits, scans)
    state["rr"] = (start + max(1, done_n)) % len(names)
    state.setdefault("chain_hits", {})
    for h in hits[-found:] if found else []:
        state["chain_hits"][h["chain"]] = state["chain_hits"].get(h["chain"], 0) + 1
    now = int(time.time())
    # 12-20 meta（P111）：hits は下の [-20000:] で切るので len(hits) は 20,000 で張り付いていた。24 時間の本当の件数は 1 時間ごとの数で数える
    hh = state.setdefault("hit_hours", {})
    # 12-27：24 時間の数は、集めた時刻 t ではなく取引が成立した時刻（bt）で数える（過去にさかのぼって読んだ分が混ざっていた）
    for h in new_hits:
        if now - h.get("bt", h["t"]) <= WINDOW:
            hr = str(h.get("bt", h["t"]) // 3600)
            hh[hr] = hh.get(hr, 0) + 1
    for k in [k for k in hh if int(k) < now // 3600 - 24]:
        del hh[k]
    hits_24h_true = sum(v for k, v in hh.items() if int(k) > now // 3600 - 24)
    hits[:] = [h for h in hits if now - h.get("bt", h["t"]) <= WINDOW][-20000:]   # 12-18：過去分も足すので 5,000 → 20,000
    state["prices"] = {k: v for k, v in pcache.items() if now - v[2] <= 3600}
    groups = {}
    for h in hits:
        g = groups.setdefault((h["chain"], h["to"], h["sel"]), {"count": 0, "sum": 0.0, "senders": {}, "gas": 0.0, "txs": [], "by": {}})
        g["count"] += 1
        g["sum"] += h.get("net_low_usd", h["net_usd"])      # 並べ替えと推定利益は下限で（P130）
        g["gas"] += h["gas_usd"]
        g["senders"][h["from"]] = g["senders"].get(h["from"], 0) + 1
        g["txs"].append(h["tx"])
        g["by"][h["from"]] = g["by"].get(h["from"], 0.0) + h.get("net_low_usd", h["net_usd"])
    earners = []
    for (chain, to, s), g in sorted(groups.items(), key=lambda kv: -kv[1]["sum"]):
        # 12-16 14:10 オーナー指示「エッジは何度も現れない。すぐ真似をする」：2 回以上 → 1 回でも earners に出す
        top_sender = max(g["senders"].items(), key=lambda x: x[1])[0]
        earners.append({"chain": chain, "address": top_sender, "contract": to, "method": f"selector {s}（全取引の流し見で検出）",
                        "count_24h": g["count"], "est_profit_usd_24h": round(g["sum"], 2),
                        "gas_usd_avg": round(g["gas"] / g["count"], 4), "senders": len(g["senders"]),
                        # 12-27：送信者ごとの内訳（count_24h・est_profit_usd_24h は呼び出し先の合計）
                        "top_sender_count": g["senders"][top_sender], "top_sender_usd": round(g["by"][top_sender], 2),
                        "speed_race": "unknown", "evidence_tx": g["txs"][-5:]})
    return {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": errors, "blocks_scanned": scanned,
            "profitable_txs_found": found, "hits_24h": len(hits), "hits_24h_true": hits_24h_true, "hits_kept_cap": 20000, "earners": earners[:200], "errors_detail": errs,
            "null_skipped": dict(NULL_SKIPPED), "cooling": sorted(k for k, v in state.get("cool", {}).items() if v.get("until", 0) > now), "cooled": dict(COOLED), "chains": len(CHAINS), "past_from_block": dict(back_blocks), "past_hits_24h": sum(1 for h in hits if h.get("past")), "chain_hits_total": state.get("chain_hits", {}),
            "note": "サンプル：53 チェーンを 16 本並べて、2 分ごとに各チェーン 3 ブロック（予算 50 秒。12-18 15:25 から並列）。12-18 15:35 から、各チェーン 20 ブロックずつ過去へ（15:45 から。当たりはすべて wiki の status/scout_tx_hits/<日付>.jsonl に残す）さかのぼり続ける（past_from_block＝次に読む古いブロック）。利益＝送信者と呼び出し先の ERC20 出入り − ガス（ETH の内部送金は数えない）。"
                    "値の分からないトークンを出している取引は捨てる。1 回でもプラスなら earners に出す（12-16 14:10）。"}
