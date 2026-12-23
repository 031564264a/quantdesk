"""偵察役のまとめ仕分け（12-18 16:10 オーナー指示「1 回あたり数千件」）。

読むだけ。RPC は呼ばない。wiki の status/rpc_answers/*.json の txs（サーバーが中継で取った受領書の要約）を
一度に読み、取引ごとに「送り主＋呼び出し先」（＝相手の側）の ERC20 の差し引きで仕分け、
(チェーン, 送り主, 呼び出し先) ごとに集計して Markdown の表を出す。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_classify.py [--since 2026-12-18] [--out notes/ledger/batch-....md]

取引の種類（相手の側＝from と to の合計の差し引き）:
  gain     : 増えたトークンだけ（減ったトークン無し）。片側の受け取り（one_sided）か、輪の差し引きがプラス
  loop_pos : 同じトークンが出て戻る輪の差し引き（輪のトークンが増えた。受領書では net のみなので、
             他の誰かが同じトークンで減っていて、相手の側は増えたもの）
  swap     : 増えたトークンと減ったトークンの両方（値段が要る。u_earner_verify に回す）
  pay      : 減ったトークンだけ
  （取引に付けた native は "native" という名前の減ったトークンとして数える）
  flat     : ERC20 の出入りが相手の側に無い
  fail     : status 0
判定（集計の行）:
  深掘り候補 : 成功 2 回以上、gain/loop_pos が過半、安定コインか WETH の差し引きがガスより大きそう
  値段待ち   : swap が多い → notes/earners を書いて u_earner_verify へ
  まねない   : 失敗が多い、pay/flat だけ
  まねない（公開の入口の利用者） : 呼び出し先が PUBLIC_ENTRY（notes で測って公開のルーター・入口と分かったもの、
             先頭 10 文字で照合）か、この回の答えで 5 者以上の送り主がそれぞれ 2 回以下しか呼ばない呼び出し先
             （notes/2026-12-18-1645-aikawa-research.md の提案。当たりの 6 割以上がこれ）
"""
import argparse
import atexit
import json
import os
import subprocess
import threading
import sys
from collections import defaultdict

# 値段の要らない（ほぼ 1 ドル）トークンと WETH の印。チェーン → {アドレス: (記号, 小数桁)}
KNOWN = {
    "base": {
        "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": ("USDC", 6),
        "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca": ("USDbC", 6),
        "0xfde4c96c8593536e31f229ea8f37b2ada2699bb2": ("USDT", 6),
        "0x4200000000000000000000000000000000000006": ("WETH", 18),
    },
    "optimism": {
        "0x0b2c639c533813f4aa9d7837caf62653d097ff85": ("USDC", 6),
        "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58": ("USDT", 6),
        "0x4200000000000000000000000000000000000006": ("WETH", 18),
    },
    "arbitrum": {
        "0xaf88d065e77c8cc2239327c5edb3a432268e5831": ("USDC", 6),
        "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": ("USDC.e", 6),
        "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": ("USDT", 6),
        "0x82af49447d8a07e3bd95bd0d56f35241523fbab1": ("WETH", 18),
    },
    "polygon": {
        "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359": ("USDC", 6),
        "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": ("USDC.e", 6),
        "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": ("USDT", 6),
        "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": ("WETH", 18),
    },
    "ethereum": {
        "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": ("USDC", 6),
        "0xdac17f958d2ee523a2206206994597c13d831ec7": ("USDT", 6),
        "0x6b175474e89094c44da98b954eedeac495271d0f": ("DAI", 18),
        "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": ("WETH", 18),
    },
    "bsc": {
        "0x55d398326f99059ff775485246999027b3197955": ("USDT", 18),
        "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d": ("USDC", 18),
        "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c": ("WBNB", 18),
    },
    "gnosis": {
        "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d": ("WXDAI", 18),
        "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83": ("USDC", 6),
        "0x6a023ccd1ff6f2045c3309768ead9e68f978f6e1": ("WETH", 18),
    },
}


# 測って公開の入口と分かった呼び出し先（先頭 10 文字）。出典：notes/2026-12-18-1525・1645-aikawa-research.md
PUBLIC_ENTRY = {
    "0x278d858f", "0x51c72848", "0x66a9893c", "0xe7595821", "0x29be31e7", "0xa24cef07",
    "0x753dffd7", "0x47f47288", "0xf09bef60", "0x1e129f94", "0xce55e2e5", "0xdc60c88b",
    "0xb300000b",  # 12-20 16:55 scout-pc：bsc の証拠の取引 3 件の送り主が 3 人別々（0xa9f6f30e・0x68f92957・0x556f88c7）、片方向の売買＝公開のルーター
    # 12-20 18:30 scout-pc：これまでの rpc_answers の受領書で、送り主がほぼ 1 人 1 回の公開の入口（送り主数/取引数）
    "0x4ff58f21",  # bsc 50/51（0x9bbd5112、USDT→WBNB の片方向）
    "0x2fba633d",  # bsc 21/31（0x4b3499cb、USDT→WBNB の片方向）
    "0xd9c500df",  # bsc 19/30（0x24856bc3＝Universal Router の execute）
    "0x2f68417a",  # bsc 13/14・ethereum 32/32（0xedad400c）
    "0xfed7802c",  # bsc 18/23（0x795338bf）
    "0xedf6066a",  # polygon 82/83（0x5c11d795＝v2 Router の fee-on-transfer の swap）
}
AUTO_PUBLIC_MIN_SENDERS = 5
AUTO_PUBLIC_MAX_EACH = 2


_CAT = {}                                                    # 作業フォルダ → 動かしたままの git cat-file --batch
_CAT_LOCK = threading.Lock()


def git_show(path):
    """wiki のファイルの中身。1 件ごとに git を起動すると 3,250 件で 1 分を超えるので、1 つの git cat-file --batch に続けて聞く（12-23）。
    無いファイルは今までどおり CalledProcessError。"""
    ref = f"origin/wiki:{path}"
    with _CAT_LOCK:
        here = os.getcwd()
        p = _CAT.get(here)
        if p is None or p.poll() is not None:
            p = _CAT[here] = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            atexit.register(p.kill)
        p.stdin.write(ref.encode() + b"\n")
        p.stdin.flush()
        head = p.stdout.readline().split()
        if len(head) != 3 or head[1] != b"blob":
            if len(head) == 3 and head[2].isdigit():         # フォルダなど。中身を読み捨てて次に備える
                p.stdout.read(int(head[2]) + 1)
            raise subprocess.CalledProcessError(128, ["git", "cat-file", "--batch", ref], stderr=b" ".join(head))
        size = int(head[2])
        out = p.stdout.read(size + 1)
    if len(out) != size + 1:
        raise subprocess.CalledProcessError(1, ["git", "cat-file", "--batch", ref], stderr="途中で切れた".encode())
    return out[:size]


def list_answers():
    out = subprocess.run(["git", "ls-tree", "--name-only", "origin/wiki", "status/rpc_answers/"],
                         capture_output=True, text=True, check=True).stdout.split()
    return [p for p in out if p.endswith(".json") and not p.endswith("index.json")]


def flows(t):
    """口座ごとの出入り（erc20_net に、WETH などのほどき・包み wrap_net を足して読む。12-22：足さないと
    「WETH が増えただけ」に見える取引の多くが、実はほどいて ETH で払っていた）。古い答えに wrap_net は無い。"""
    for part in ("erc20_net", "wrap_net"):
        yield from (t.get(part) or {}).items()


def classify_tx(t):
    if t.get("status") != 1:
        return "fail", {}
    actor = {(t.get("from") or "").lower(), (t.get("to") or "").lower()}
    net = defaultdict(int)
    others_neg = set()
    for addr, toks in flows(t):
        for tok, v in toks.items():
            v = int(v)
            if addr.lower() in actor:
                net[tok.lower()] += v
            elif v < 0:
                others_neg.add(tok.lower())
    net = {k: v for k, v in net.items() if v}
    # 取引に native を付けて払っているもの（12-22：fantom 0xd72f9af1 は 316 FTM を付けて USDC を買う利用者なのに
    # 「増えただけ」に見えていた）。bot が印に付ける塵（ガスの 3 倍と 0.0001 の大きいほう以下）は数えない
    paid = int(t.get("value_wei") or 0)
    if paid > max(3 * int(t.get("gas_cost_wei") or 0), 10 ** 14):
        net["native"] = -paid
    pos = [k for k, v in net.items() if v > 0]
    neg = [k for k, v in net.items() if v < 0]
    if pos and not neg:
        return ("loop_pos" if any(p in others_neg for p in pos) else "gain"), net
    if pos and neg:
        return "swap", net
    if neg:
        return "pay", net
    return "flat", net


def fmt_known(chain, tok, v):
    k = KNOWN.get(chain, {}).get(tok)
    if not k:
        return None
    sym, dec = k
    return sym, v / 10 ** dec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="", help="answered_at がこれ以降（文字列比較、例 2026-12-18）")
    ap.add_argument("--out", default="")
    ap.add_argument("--id-prefix", default="", help="答えのファイル名（id）がこれで始まるものだけ（例 scout-20261219-1815-cand）")
    a = ap.parse_args()

    groups = defaultdict(lambda: {"n": 0, "ok": 0, "kinds": defaultdict(int), "known": defaultdict(float),
                                  "other_pos": set(), "gas_wei": 0, "txs": [], "sel": defaultdict(int), "files": set()})
    n_tx = 0
    n_files = 0
    seen = set()
    for p in list_answers():
        if a.id_prefix and not p.rsplit("/", 1)[-1].startswith(a.id_prefix):
            continue
        try:
            d = json.loads(git_show(p))
        except Exception:
            continue
        if a.since and str(d.get("answered_at", "")) < a.since:
            continue
        txs = d.get("txs")
        if not isinstance(txs, list):
            continue
        n_files += 1
        chain = d.get("chain", "?")
        for t in txs:
            if not isinstance(t, dict) or not t.get("tx") or t.get("error"):
                continue
            if (chain, t["tx"]) in seen:
                continue
            seen.add((chain, t["tx"]))
            n_tx += 1
            kind, net = classify_tx(t)
            g = groups[(chain, (t.get("from") or "").lower(), (t.get("to") or "").lower())]
            g["n"] += 1
            g["files"].add(d.get("id", p))
            g["kinds"][kind] += 1
            g["sel"][t.get("selector") or "-"] += 1
            if kind != "fail":
                g["ok"] += 1
            g["gas_wei"] += int(t.get("gas_cost_wei") or 0)
            if len(g["txs"]) < 3:
                g["txs"].append(t["tx"])
            for tok, v in net.items():
                k = fmt_known(chain, tok, v)
                if k:
                    g["known"][k[0]] += k[1]
                elif v > 0:
                    g["other_pos"].add(tok)

    # 呼び出し先ごとの送り主の数と、各送り主の回数の最大
    callers = defaultdict(list)
    for (chain, frm, to), g in groups.items():
        callers[(chain, to)].append(g["n"])
    auto_public = {ct for ct, ns in callers.items()
                   if len(ns) >= AUTO_PUBLIC_MIN_SENDERS and max(ns) <= AUTO_PUBLIC_MAX_EACH}

    rows = []
    for (chain, frm, to), g in groups.items():
        k = g["kinds"]
        good = k["gain"] + k["loop_pos"]
        gas_eth = g["gas_wei"] / 1e18
        stable = sum(v for s, v in g["known"].items() if s.startswith(("USD", "DAI", "WXDAI")))
        weth = g["known"].get("WETH", 0.0)
        if to[:10] in PUBLIC_ENTRY or (chain, to) in auto_public:
            verdict = "まねない（公開の入口の利用者）"
        elif g["ok"] == 0 or k["fail"] > g["ok"]:
            verdict = "まねない（失敗が多い）"
        elif good * 2 > g["ok"] and (stable > 0.5 or weth > gas_eth) and g["ok"] >= 2:
            verdict = "深掘り候補"
        elif good * 2 > g["ok"] and g["other_pos"]:
            verdict = "値段待ち（未知トークンが増える）"
        elif k["swap"] * 2 >= g["ok"]:
            verdict = "値段待ち（swap）"
        elif stable < 0 or (weth < 0 and stable <= 0):
            verdict = "まねない（差し引きマイナス）"
        else:
            verdict = "まねない（増えない）"
        kinds = " ".join(f"{kk}{vv}" for kk, vv in sorted(k.items()) if vv)
        known = " ".join(f"{s}{v:+.4g}" for s, v in sorted(g["known"].items()))
        sel = max(g["sel"], key=g["sel"].get)
        rows.append((verdict, chain, frm, to, g["n"], kinds, known, f"{gas_eth:.3g}", sel, g["txs"][0]))

    order = {"深掘り候補": 0}
    rows.sort(key=lambda r: (order.get(r[0], 1 if r[0].startswith("値段") else 2), r[1], -r[4]))
    lines = [f"仕分けた取引 {n_tx} 件（答え {n_files} 件）、送り主×呼び出し先 {len(rows)} 組。",
             "",
             "| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join([r[0], r[1], r[2][:10], r[3][:10], str(r[4]), r[5], r[6] or "-", r[7], r[8], r[9][:18] + "…"]) + " |")
    text = "\n".join(lines) + "\n"
    summary = defaultdict(int)
    for r in rows:
        summary[r[0]] += 1
    text = "判定ごとの組数：" + "、".join(f"{k} {v}" for k, v in summary.items()) + "\n\n" + text
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    sys.stdout.write(text if not a.out else text[:3000])


if __name__ == "__main__":
    main()
