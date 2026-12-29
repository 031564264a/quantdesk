"""fb_keeper_powercity_pls：POWERCITY の 3 つの貸し借り（PulseChain、Liquity v1 型。Earn＝PXDC・Incprinter＝INCD・Flex＝HEXDC）の割れた Trove の清算を呼ぶと出る報酬。元手なし。paper。

作り手：earner のサブエージェント（Claude Opus 5.6、2026-12-24、型 × 全チェーンの表の Liquity 型の節）。鍵なし・送信なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
まねた相手（受領書を読んだもの。notes/earners/2026-12-24-pulsechain-pxdc-incd-liquidation.md）：
  0x04f5673d298c55e86d402fe895fa4f93d05f0348 の 0x3066852ae9c9342e0ec0c53355457bda40a86452c25ceaf9d6d4493ccacf9de1（PXDC、50 PXDC ＋ 3,339,139 PLSX）・
  0x3d881d02399080af1f54ebfd0e7ff407072f92768dd8a7e49aeb42d9c9bdfda0（INCD、50 INCD ＋ 44.458 INC）。隣の市場の単位は fb_keeper_liquidloans_pls。
期待値：1 件の報酬は 約 60 ドル（50 ステーブル ＋ 担保の 0.5%）。約 66 日に PXDC・INCD で 6 件、HEXDC は約 34 日に 1 件。勝者はその 8 割以上をガスに払うので、ふつうのガスでは取り負ける見込み
うまくいっている印：nearest が 3 市場とも出る。last_takes の gwei が基本料の数倍に下がる回が出る（競りがゆるむ）
だめな印：race_lost だけが並び、相手の gwei が基本料の数千倍のまま
待っている出来事：INC の 24% の値下がり（いちばん近い INCD の Trove 0x4fd52f2a は 144.9%）、HEX の 26% の値下がり（HEXDC の 148.8%）。最後に起きたのは PXDC・INCD が 2026-12-05
一度きり：いいえ（値下がりのたびに起きる）
しくみ：batchLiquidateTroves はだれでも呼べる。借金は Stability Pool か、ほかの借り手が引き受けるので、呼ぶ人は元手を出さない。値段・境目はプロトコルが自分で計算する。
やること：
  1. 全部の建玉を担保の割合の低い順に並べ、1 回の eth_call の中で batchLiquidateTroves に渡して、そのあとの状態を読む ＝ どれが割れているかが 1 回で分かる。
  2. 割れた建玉があれば、届くトークンを測り、共有の実行契約に渡す手順（清算 → 換金）を本番と同じ形で eth_call する。利益は 換金できるお金の増分 − ガス代。
  3. 共有の契約がこのチェーンに置かれていれば依頼を出す。清算のログから、だれがいつ取ったか（won / lost / unknown）を残す。
割り込みはしない。未確定の取引は見ない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_powercity_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

PROFIT, PROFIT_DEC, PROFIT_IS_USD = "0xa1077a294dde1b09bb078844df40758a5d0f9a27", 18, False      # WPLS
MIN_NET_USD, L1_USD = 0.05, 0.0
PRICE = ("v2", "0xe56043671df55de5cdf8459710433c10324de0ae", True, 18)      # PulseX v1 の WPLS/DAI
# 市場：（名前, TroveManager, 型, 担保, PriceFeed, 清算の境目 %, 桁, 届くトークン）。番地・桁は 12-24 に eth_call で読んだ。HEXDC の TroveManager は 8 桁で数える
MARKETS = (
    ("PXDC", "0x118b7cf595f6476a18538eaf4fbecbf594338b39", "v1", "0x95b303987a60c71504d99aa1b13b4da07b0790ab", "0x7ad207b5b49e695d605ba8103f3a0652b559a24e", 110, 18, ("0xeb6b7932da20c6d7b3a899d5887d86dfb09a6408", "0x95b303987a60c71504d99aa1b13b4da07b0790ab")),
    ("INCD", "0x248262ea52198643dd1512ce7a2c93b32a03e45f", "v1", "0x2fa878ab3f87cc1c9737fc071108f904c0b0c95d", "0xf03e136f1727ea3215e498e783ec2942aba8213c", 110, 18, ("0x144cd22aaa2a80fed0bb8b1deaddc51a53df1d50", "0x2fa878ab3f87cc1c9737fc071108f904c0b0c95d")),
    ("HEXDC", "0xc2d0720721d48ce85e20dc9e01b8449d7edd14ce", "v1", "0x2b591e99afe9f32eaa6214f7b7629768c40eeb39", "0x5f2529bc80bb9c0bd7c417ea78ce2cd6114b112c", 110, 8, ("0x1fe0319440a672526916c232eaee4808254bdb00", "0x2b591e99afe9f32eaa6214f7b7629768c40eeb39")),
)
PXR = "0x165c3410fc91ef562c50559f7d2289febed552d9"      # PulseX v2 の Router（factory() ＝ 0x29ea7545…c523）
SELLS = {
    "0xeb6b7932da20c6d7b3a899d5887d86dfb09a6408": (("v2r", PXR, ("0xeb6b7932da20c6d7b3a899d5887d86dfb09a6408", "0x95b303987a60c71504d99aa1b13b4da07b0790ab", PROFIT)),),
    "0x95b303987a60c71504d99aa1b13b4da07b0790ab": (("v2r", PXR, ("0x95b303987a60c71504d99aa1b13b4da07b0790ab", PROFIT)),),
    "0x144cd22aaa2a80fed0bb8b1deaddc51a53df1d50": (("v2r", PXR, ("0x144cd22aaa2a80fed0bb8b1deaddc51a53df1d50", "0xefd766ccb38eaf1dfd701853bfce31359239f305", PROFIT)),),
    "0x2fa878ab3f87cc1c9737fc071108f904c0b0c95d": (("v2r", PXR, ("0x2fa878ab3f87cc1c9737fc071108f904c0b0c95d", PROFIT)),),
    "0x1fe0319440a672526916c232eaee4808254bdb00": (("v2r", PXR, ("0x1fe0319440a672526916c232eaee4808254bdb00", "0x2b591e99afe9f32eaa6214f7b7629768c40eeb39", PROFIT)),),
    "0x2b591e99afe9f32eaa6214f7b7629768c40eeb39": (("v2r", PXR, ("0x2b591e99afe9f32eaa6214f7b7629768c40eeb39", PROFIT)),),
}
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DEAD = "0x000000000000000000000000000000000000dead"
ZERO = "0x" + "0" * 40
DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18 = 10 ** 18
SIM_GAS = 30_000_000
GAS_FIXED, GAS_TROVE = 700_000, 450_000                    # eth_estimateGas が使えないときの目安
MAX_BATCH = 10                                             # 1 取引に入れる建玉の数
MAX_TROVES = 400                                           # 1 市場で毎回試す建玉の上限（割れに近い順）
MAX_INTENTS = 3
IDS_TTL = 600                                              # 建玉の一覧と並びの読み直し
RESEND_SEC = 60                                            # 同じ中身の依頼は、この秒数たつか、ガス価格が 2 割下がるまで出し直さない
STUDY_SEC = 120
LOG_CHUNK = 900
WATCH_BLOCKS_SEC = 90
LIQUIDATED = 3                                             # getTroveStatus：closedByLiquidation（v1・v2 とも 3）
MIN_SQRT, MAX_SQRT = 4295128740, 1461446703485210103287273052203988822378723970341
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


def cd(sig, *a):
    t = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(t.split(","), list(a)) if t else b"")


S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
NOTHING = sel("NothingToLiquidate()")
T_LIQ = ["0x" + kec(("Liquidation(" + x + ")").encode()).hex() for x in (",".join(["uint256"] * 4), "address," + ",".join(["uint256"] * 4), ",".join(["uint256"] * 10))]


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def eth_call(tx, block="latest", override=None):
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []), 30)[2:])


def multicall(calls, block="latest"):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    ret = eth_call({"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, block)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], ret)[0]]


def num(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big") if len(b) >= 32 * i + 32 else 0


def native_usd():
    """ガスの通貨のドルの値段（設定の PRICE のプール）。取れなければ 0。"""
    kind, pool, native_is0, dec_other = PRICE
    b = eth_call({"to": pool, "data": "0x" + sel("slot0()" if kind == "v3" else "getReserves()").hex()})
    if kind == "v3":
        p = (num(b) / 2 ** 96) ** 2
    else:
        p = num(b, 1) / num(b) if num(b) else 0
    if not native_is0:
        p = 1 / p if p else 0
    p *= 10 ** (18 - dec_other)
    return p if 1e-7 < p < 1e6 else 0.0


# 建玉の呼び方は 2 種類：v2（番号）、v1（借り手の番地）
def c_count(m):
    return cd("getTroveIdsCount()" if m[2] == "v2" else "getTroveOwnersCount()")


def c_at(m, i):
    return cd("getTroveFromTroveIdsArray(uint256)" if m[2] == "v2" else "TroveOwners(uint256)", i)


def c_status(m, t):
    return cd("getTroveStatus(uint256)", int(t)) if m[2] == "v2" else cd("getTroveStatus(address)", t)


def c_icr(m, t, p):
    return cd("getCurrentICR(uint256,uint256)", int(t), p) if m[2] == "v2" else cd("getCurrentICR(address,uint256)", t, p)


def c_batch(m, ids):
    return cd("batchLiquidateTroves(uint256[])", [int(t) for t in ids]) if m[2] == "v2" else cd("batchLiquidateTroves(address[])", list(ids))


def load_ids(state, now):
    """全部の建玉を市場ごとに読み、担保の割合の低い順に並べる（リカバリーモードは低い順に渡さないと途中で止まる）。→ 読めなかった市場の名前（前の一覧のまま）"""
    if state.get("ids") and now - state.get("ids_t", 0) < IDS_TTL:
        return []
    head = multicall([(m[1], c_count(m)) for m in MARKETS] + [(m[4], cd("fetchPrice()")) for m in MARKETS] + [(m[4], cd("lastGoodPrice()")) for m in MARKETS])
    k = len(MARKETS)
    val = lambda r: num(r[1]) if r[0] and len(r[1]) >= 32 else None      # noqa: E731  12-27：失敗した呼び出しの中身（取り消しの理由の文）を、数として読まない
    counts = [n if n is not None and n <= 5000 else None for n in map(val, head[:k])]
    got = multicall([(m[1], c_at(m, i)) for m, n in zip(MARKETS, counts) for i in range(n or 0)]) if any(counts) else []
    old, ids, near, bad, j = state.get("ids") or [[] for _ in MARKETS], [], {}, [], 0
    price = [val(head[k + i]) or val(head[2 * k + i]) or 0 for i in range(k)]
    for i, (m, n) in enumerate(zip(MARKETS, counts)):      # 12-27：読めない市場は、前の一覧のまま 1 分後に読み直す（1 つ読めないだけで、全部の市場の見張りを止めない）
        part = got[j:j + (n or 0)]
        j += n or 0
        if n is None or None in map(val, part):
            bad.append(m[0])
        ids.append(old[i] if m[0] in bad else [str(num(b)) if m[2] == "v2" else "0x" + b[12:32].hex() for _, b in part])
    if len(bad) == k:
        raise ValueError("market_config_bad")
    icr = multicall([(m[1], c_icr(m, t, p)) for m, part, p in zip(MARKETS, ids, price) for t in part]) if any(ids) else []
    j, out = 0, []
    for m, part, p, was in zip(MARKETS, ids, price, old):
        at = {t: n for n, t in enumerate(was)}             # 12-27：割合が読めない建玉は 0（先頭）とみなさず、後ろへ。前の回の順のまま
        rows = sorted((0, val(r), t) if p and val(r) is not None else (1, at.get(t, len(at)), t) for t, r in zip(part, icr[j:j + len(part)]))
        j += len(part)
        out.append([t for *_, t in rows][:MAX_TROVES])
        low = rows[0][1] / 10 ** m[6] * 100 if rows and not rows[0][0] else None
        near[m[0]] = {"lowest_icr_pct": low and round(low, 2), "liquidated_below_pct": m[5], "price": p / 10 ** m[6], "troves": len(part)}
        if not p:
            near[m[0]]["price_unreadable"] = 1
    state["ids"], state["ids_t"], state["nearest"] = out, now - IDS_TTL + 60 if bad else now, near
    return bad


def find_broken(ids):
    """全部の建玉を各市場の batchLiquidateTroves に渡し、同じ eth_call の中で状態を読み直す。→ ([市場ごとの割れた建玉], [市場ごとの取り消しの名前])"""
    calls, dead = [], lambda r: r[0] and len(r[1]) >= 32 and num(r[1]) == LIQUIDATED
    for m, part in zip(MARKETS, ids):
        if len(part) > 1:                                  # 最後の 1 個は仕組みの上で清算できない
            calls += [(m[1], c_batch(m, part))] + [(m[1], c_status(m, t)) for t in part]
    ret, k, broken, why = multicall(calls) if calls else [], 0, [], []
    for m, part in zip(MARKETS, ids):
        if len(part) <= 1:
            broken.append([])
            why.append("")
            continue
        ok, b = ret[k]
        rows = ret[k + 1:k + 1 + len(part)]
        k += 1 + len(part)
        broken.append([t for t, r in zip(part, rows) if dead(r)] if ok else [])
        calm = ok or b[:4] == NOTHING or b"nothing to liquidate" in b
        why.append("" if calm else "0x" + b[:4].hex())
    if any(broken):                                        # 12-27：一覧が古いと、前から清算済みのものが混ざる。いまの状態も読み、いま割れたものだけ残す
        try:
            was = iter(multicall([(m[1], c_status(m, t)) for m, part in zip(MARKETS, broken) for t in part]))
            broken = [[t for t, r in zip(part, was) if not dead(r)] for part in broken]
        except Exception:  # noqa: BLE001
            pass                                           # 12-29：この読み直しが落ちても、割れたものの試算は止めない（取れるかは次の試算が決める）
    return broken, why


def rewards(i, ids):
    """清算を呼んだ人に届くもの（Multicall3 が受け取る額で測る）。→ {トークン: 増えた額}。残高が読めなければ None"""
    m = MARKETS[i]
    toks = [PROFIT] + [t for t in m[7] if t != PROFIT]
    bal = [(t, cd("balanceOf(address)", MULTICALL3)) for t in toks]
    r = multicall(bal + [(m[1], c_batch(m, ids))] + bal)
    n = len(toks)
    if not r[n][0]:
        return {}
    if not all(ok and len(b) >= 32 for ok, b in r[:n] + r[n + 1:]):      # 12-27：読めない残高を 0 とみなすと、届いたトークンの換金が手順から抜ける
        return None
    return {t: num(r[n + 1 + j][1]) - num(r[j][1]) for j, t in enumerate(toks)}


# ---------- 手順 ----------

def sell_steps(tok, me):
    """受け取ったトークンを PROFIT に替える手順。残高はどれも実行時に差し込む。"""
    out = []
    for op in SELLS[tok]:
        if op[0] == "unwrap":                              # 包みをほどく：withdraw(残高)
            out.append((op[1], ZERO, op[1], 4, cd("withdraw(uint256)", 0)))
        elif op[0] == "v3":                                # (プール, 売るトークン, token0 か)
            _, pool, t, is0 = op
            d = sel("swap(address,bool,int256,uint160,bytes)") + encode(["address", "bool", "int256", "uint160", "bytes"], [me, is0, 0, MIN_SQRT if is0 else MAX_SQRT, b""])
            out.append((pool, pool, t, 68, d))
        elif op[0] == "v2r":                               # (ルーター, 道)
            _, router, path = op
            out.append((path[0], ZERO, path[0], 36, cd("approve(address,uint256)", router, 0)))
            out.append((router, ZERO, path[0], 4, cd("swapExactTokensForTokens(uint256,uint256,address[],address,uint256)", 0, 0, list(path), me, 2 ** 40)))
        elif op[0] == "sync":                              # SyncSwap：先に送ってから swap。受け取り方 2 ＝ ラップした native のまま
            _, pool, t = op
            out.append((t, ZERO, t, 36, cd("transfer(address,uint256)", pool, 0)))
            out.append((pool, ZERO, ZERO, 0, sel("swap(bytes,address,address,bytes)") + encode(["bytes", "address", "address", "bytes"], [encode(["address", "address", "uint8"], [t, me, 2]), me, ZERO, b""])))
        elif op[0] == "drop":                              # 売り場の無いステーブル：手元に残さず捨てる（利益には数えない）
            out.append((op[1], ZERO, op[1], 36, cd("transfer(address,uint256)", DEAD, 0)))
    return out


def run_data(i, ids, toks, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。toks＝実際に届くトークン（PROFIT 以外）。"""
    m = MARKETS[i]
    steps = [(m[1], ZERO, ZERO, 0, c_batch(m, ids))]
    for t in toks:
        steps += sell_steps(t, me)
    sweep = sorted({s[2] for s in steps if s[2] != ZERO})      # 売り場が浅くて売り残した分は owner に戻す（契約に残さない。12-24 paper-judge）
    return S_RUN + encode(["(address,address,address,uint256,bytes)[]", "address", "uint256", "address[]"], [steps, PROFIT, min_profit, sweep])


def unit_usd(usd):
    """利益の通貨（PROFIT）1 枚のドルの値段。ガスの通貨と同じ値段なら usd。ステーブルなら、担保の係の値段を読む（1 ドルより高くは見ない）。取れなければ 0。"""
    if not PROFIT_IS_USD:
        return usd
    m = next(m for m in MARKETS if m[3] == PROFIT)         # 12-27：割れるのは値下がりの時だけ。1 ドルとみなすと純益が多く出て、最低利益がガス代の 1.5 倍に届かない
    ok, b = multicall([(m[4], cd("fetchPrice()"))])[0]
    return min(1.0, num(b) / 10 ** m[6]) if ok else 0.0


def simulate(i, ids, usd, gas_price, unit):
    """本番と同じ手順を動かす → (行, 理由)。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。"""
    got = rewards(i, ids)
    if got is None:
        return None, "rpc_denied"
    toks = [t for t in MARKETS[i][7] if t != PROFIT and got.get(t, 0) > 0]
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(i, ids, toks, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    over = {DRY_ADDR: {"code": RUNTIME}}
    try:
        eth_call(tx, "latest", over)
        return None, "sim_revert_protocol"
    except RpcError as e:
        d = bytes.fromhex(e.data[2:]) if e.data else b""
        if d[:4] != E_NOPROFIT:
            if d[:4] == E_STEP:
                return None, "sim_revert_protocol" if num(d[4:]) == 0 else "sim_revert_route"
            return None, "sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)
        profit = num(d[4:])
    gas, guess = GAS_FIXED + GAS_TROVE * len(ids), 1
    if profit:
        try:
            t2 = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(i, ids, toks, 1).hex()}
            gas, guess = int(rpc("eth_estimateGas", [t2, "latest", over], 30), 16), 0
        except Exception:  # noqa: BLE001
            pass
    cost = gas * gas_price / E18 * usd + L1_USD
    got_usd = profit / 10 ** PROFIT_DEC * unit
    return {"profit_raw": profit, "profit_usd": round(got_usd, 4), "gas": gas, "gas_guess": guess, "gas_usd": round(cost, 5), "net_usd": round(got_usd - cost, 4), "toks": toks,
            "rewards": {t[:10]: str(v) for t, v in got.items()}}, None


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(row, unit):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に届かないときは None（依頼を出さない）。unit＝利益の通貨 1 枚のドル。"""
    gas_raw = int(row["gas_usd"] * 1.5 / unit * 10 ** PROFIT_DEC) + 1
    return None if row["profit_raw"] < gas_raw else max(1, row["profit_raw"] // 2, gas_raw)


# ---------- 相手 ----------

def taken(m, keys, tx):
    """先に試算できていた建玉（keys）のうち、その取引で清算されたもの。TroveManager のログの印（v2 は番号、v1 は借り手）で、印の出ない作りなら送った中身で確かめる。分からなければ None。"""
    word = {k: "%064x" % int(k.split(":")[1], 0) for k in keys}
    try:
        logs = (rpc("eth_getTransactionReceipt", [tx], 30) or {}).get("logs") or []
        marks = {x["topics"][1][2:].lower() for x in logs if x["address"].lower() == m[1] and len(x.get("topics") or []) > 1}
        if marks:
            return [k for k in keys if word[k] in marks]
        sent = (rpc("eth_getTransactionByHash", [tx]) or {}).get("input") or ""
        return [k for k in keys if word[k] in sent.lower()] or None
    except Exception:  # noqa: BLE001
        return None


def study(state, head, now, res):
    """だれがいつ取ったか。その建玉を先に試算でプラスと出していた → won_race、見ていたのに先に取られた → lost_race、その間を見ていなかった・どの建玉か分からない → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    fwd = max(state.get("fwd", head - LOG_CHUNK), head - 20 * LOG_CHUNK)       # 長く止まっていた時は読み飛ばす
    owner = {m[1].lower(): i for i, m in enumerate(MARKETS)}
    for _ in range(4):
        to = min(head - 1, fwd + LOG_CHUNK - 1)
        if fwd > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": sorted(owner), "fromBlock": hex(max(0, fwd)), "toBlock": hex(to), "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            break
        fwd = to + 1
        for lg in logs:
            i, blk = owner.get(lg["address"].lower()), int(lg["blockNumber"], 16)
            if i is None:
                continue
            state["ids_t"] = 0                             # 一覧が変わった
            mine = [k for k, v in (state.get("open") or {}).items() if k.startswith(f"{i}:") and v["block"] < blk]
            watched = any(h < blk and now - t < WATCH_BLOCKS_SEC + STUDY_SEC for h, t in state.get("heads") or [])
            if mine:                                       # 12-27：同じ市場の別の建玉が取られたのを、勝ちと数えない
                mine = taken(MARKETS[i], mine, lg["transactionHash"])
            race = "unknown" if mine is None else "won_race" if mine else "lost_race" if watched else "unknown"
            cum[race] += 1
            if race == "lost_race":
                fail(res, "race_lost")
            row = {"market": MARKETS[i][0], "block": blk, "index": int(lg.get("transactionIndex") or "0x0", 16), "tx": lg["transactionHash"], "race": race,
                   "blocks_open": blk - min(state["open"][k]["block"] for k in mine) if mine else None}
            try:
                t = rpc("eth_getTransactionByHash", [lg["transactionHash"]]) or {}
                row["by"], row["gwei"] = t.get("from"), round(int(t.get("gasPrice") or "0x0", 16) / 1e9, 4)
            except Exception:  # noqa: BLE001
                pass
            state["takes"] = (state.get("takes") or [])[-19:] + [row]
    state["fwd"] = fwd


# ---------- 1 回 ----------

def ask(state, res, i, ids, row, unit, now, gas_price):
    """送る係への依頼。共有の契約がまだ無い間は、プラスを数えるだけで出さない。"""
    me, mp = executor(), min_profit_for(row, unit)
    key = f"{i}:" + ",".join(sorted(ids))
    old = (state.get("asked") or {}).get(key)
    if not me or mp is None or len(res.get("intents") or []) >= MAX_INTENTS or (old and now - old["t"] < RESEND_SEC and gas_price > old["g"] * 0.8):
        return
    state["asked"] = {**{k: v for k, v in (state.get("asked") or {}).items() if now - v["t"] < 3600}, key: {"t": now, "g": gas_price}}
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{MARKETS[i][0]} の建玉 {len(ids)} 個の清算 純益 {row['net_usd']:.2f} ドル",
                                          "data": "0x" + run_data(i, ids, row["toks"], mp, me).hex()})


def _step(state, res):
    t0 = time.time()
    res["sim_positive_now"] = 0
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        for name in load_ids(state, t0):
            fail(res, "rpc_denied", name + " の建玉の一覧が読めない（前の一覧で見る）")
    except ValueError as e:
        res["errors"] += 1
        fail(res, str(e), "建玉の一覧が読めない")
        if not state.get("ids"):
            return
    broken, why = find_broken(state["ids"])
    state["heads"] = (state.get("heads") or [])[-9:] + [[head, t0]]
    for m, w in zip(MARKETS, why):
        if w:
            fail(res, "sim_revert_protocol", f"{m[0]}:{w}")
    live = {f"{i}:{t}" for i, part in enumerate(broken) for t in part}
    # もう割れていないものは忘れる。ただし取られて消えたものは、相手の記録（study）が読むまで残す
    state["open"] = {k: v for k, v in (state.get("open") or {}).items() if k in live or t0 - v["seen"] < 2 * STUDY_SEC + 60}
    rows = []
    if live:
        usd, gas_price = native_usd(), int(rpc("eth_gasPrice", []), 16)
        res["native_usd"], unit = round(usd, 8), unit_usd(usd)
        for i, part in enumerate(broken):
            for j in range(0, len(part), MAX_BATCH):
                ids = part[j:j + MAX_BATCH]
                fresh = [t for t in ids if f"{i}:{t}" not in state["open"]]
                res["opportunities"] += len(fresh)
                row = {"market": MARKETS[i][0], "block": head, "n": len(ids), "ids": [t[:14] for t in ids]}
                rows.append(row)
                if not usd or not unit:
                    fail(res, "price_unreliable")
                    continue
                sim, w = simulate(i, ids, usd, gas_price, unit)
                if sim is None:
                    fail(res, w, MARKETS[i][0])
                    row["result"] = w
                    continue
                row.update({**sim, "result": "sim_ok"})
                if sim["net_usd"] < MIN_NET_USD:
                    fail(res, "sim_negative" if sim["net_usd"] <= 0 else "dust_skipped")
                    continue
                res["sim_positive_now"] += 1
                res.setdefault("offers", []).append((sim["net_usd"], i, ids, sim, unit, t0, gas_price))
                for t in ids:
                    state["open"].setdefault(f"{i}:{t}", {"block": head})["seen"] = t0
                if fresh:                                  # 同じ建玉の機会は 1 回だけ、新しい分の割合で数える
                    res["sim_positive_step"] += 1
                    res["positive"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + sim["net_usd"] * len(fresh) / len(ids), 6)
        state["seen"] = (state.get("seen") or [])[-19:] + rows
    else:
        fail(res, "no_opportunity")
    if live or t0 - state.get("study_t", 0) >= STUDY_SEC:
        state["study_t"] = t0
        study(state, head, t0, res)
    res.update({"head": head, "broken_now": len(live), "nearest": state.get("nearest"), "candidates": rows, "seen": (state.get("seen") or [])[-3:],
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "executor": executor(), "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    for _, *x in sorted(res.pop("offers", []), key=lambda x: -x[0]):      # 12-27：1 回 3 件までの枠を、市場の順ではなく純益の大きい順に使う。途中で通信が切れた回も、そこまでの分は出す
        ask(state, res, *x)
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
