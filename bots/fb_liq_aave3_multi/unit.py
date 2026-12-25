"""fb_liq_aave3_multi：Aave v3 型（本家・フォーク）の清算を、1 本のプログラムで全部の市場ぶん見張って試算する paper の単位（型のプログラムの 1 本目）。

作り手：earner/opus-5.6（2026-12-25）。実資金なし・送信なし・鍵なし。**live/ は無い＝依頼（intents）は出さない。**
オーナー決定 12-25「a にします」（型のプログラムは 1 本にまとめ、市場は表の行にする。型どうしは今までどおり別々・自己完結）「はい、清算の型を1つ試算用に作って」。
市場は同じフォルダの markets.json の行（チェーン・Pool・名前・まねた清算者）。足すときは行を足すだけ。

まねた相手：markets.json の 4 列目（その Pool の LiquidationCall で清算者に出た番地。サーバーの毎日の集計 status/markets.json の 12-15〜12-25）。
  動きの元：Sonic の 0x89d162b16540d73b124a234787e9fc2ff6d1332c（bots/fb_liq_aave3_sonic。手順・道・試算はこの単位の写し）。
  4 列目が空の行は、その市場を見ている単位（名前が同じ fb_liq_*）の先頭に相手が書いてある。

速く軽くするための形（1 市場 1 単位との違い）：
  1. 借り手を 4 つの組に分ける：割れそう（健全度 1.03 未満）は毎回、1.10 未満は 2 分、1.5 未満は 10 分、残りと小口は 60 分で 1 周。
  2. 同じチェーンの市場は 1 回の multicall でまとめて読む。ログも Pool の番地を並べて 1 回で読む（新しい側は 5 分ごと）。
  3. 借金の無い人は一覧から外す（次の Borrow のログで戻る）。
  4. 借り手の一覧はメモリに持ち、10 分ごとに 28 バイト／人に詰めて state に入れる（毎回の JSON の読み書きを軽くする）。
  5. 1 市場・1 チェーンの失敗は、ほかを止めない（チェーンごとに別のスレッド・別の持ち時間）。
**est_net_usd は誰にも先を越されなければの額で、勝率は入っていない。** 他人の清算は race_cum に数える：sim_first（清算より前のブロックで試算がプラスだった）・
lost_race（知っていた人をほかに取られた。sim_first も含む）・unknown（知らなかった人）。送信していないので won_race は無い。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。

うまくいっている印：chains の err が空、accounts が増える、back_left（さかのぼりの残り）が減る、清算が出た市場で sim_first が増える。
だめな印：同じチェーンの err が続く。race_cum の unknown が lost_race より多いまま（借り手の一覧が足りない）。cut（時間切れのチェーン）が続く。
未確認：サーバーの中継での 1 回の時間と CPU、さかのぼり終わりまでの日数、共有の契約がまだ無いチェーンでの本番の動き、売り場の無いチェーン（astr・bob・fantom・frax・kava・mode。
  道が見つからず sim_revert_route になる）、v2 型・Solidly 型・Curve の売り場（ルーターを確かめた所だけ使う。ほかは道に入らない＝利益を小さめに見る）。
"""
import base64
import json
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

import urllib3
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_multi"
RELAY = "http://127.0.0.1:8545/paper/"
TABLE = Path(__file__).resolve().parent / "markets.json"
ZERO = "0x" + "0" * 40
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DRY_ADDR = "0x00000000000000000000000000000000000fb1e7"    # 仮の置き場所（共有の契約がまだ無いチェーンでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e7"   # 仮の owner（eth_call の from に使うだけ）
BIG = 2 ** 200               # 試算の minProfit。必ず足りないので NoProfit(got, need) で取り消され、got が利益
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
V3_FEES, CL_TICKS = (100, 500, 2500, 3000, 10000), (1, 5, 10, 50, 100, 200, 2000)
SIM_GAS, GAS_FALLBACK = 6_000_000, 1_500_000

WORKERS = 8                  # 同時に見るチェーンの数
STEP_BUDGET_SEC = 24         # 1 回の持ち時間。過ぎたチェーンは次の回へ
CHAIN_BUDGET_SEC = 20        # 1 チェーンの持ち時間
SIM_BUDGET_SEC = 9           # そのうち試算に使う時間
TTL = 6 * 3600               # 市場の設定・道・借り先を覚えておく時間
TIERS = ((1.03, 0), (1.10, 120), (1.50, 600), (1e30, 3600))      # (健全度の上限, 1 周の秒)。0 は毎回
HOT_MIN_USD = 20.0           # これより小さい借金はいちばん遅い組
HOT_MAX = 300                # 毎回読む人数の上限（1 市場）
READ_MAX = 800               # 1 回に読む人数の上限（1 チェーン）
MC_CHUNK = 150
REBUCKET_SEC = 120
PACK_SEC = 600
MAX_BORROWERS = 20000        # 1 市場
LOG_SEC, LOG_LAG = 300, 2
FWD_CHUNKS, FWD_START = 6, 2000
CHUNK0, CHUNK_MIN, CHUNK_MAX = 5000, 125, 100_000
BACK_SEC = 120 * 86400       # さかのぼる長さ（約 120 日。それより前から動いていない人は見えない）
BACK_TIMEOUT = 8
MIN_DEBT_USD = 0.5
SKIP_DUST_SEC, SKIP_FAIL_SEC, SKIP_MAX_SEC = 6 * 3600, 25, 3600      # 試算が通らない人は 25 秒から倍々で間をあける（1 時間まで）
MAX_CANDIDATES = 3           # 1 チェーンで 1 回に試算する人数
MAX_ROUTES, TOP_ROUTES = 8, 2
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80))      # 返済額（借入に対する割合）
PROBE, PROBE2 = (1, 10), (1, 1)
REFINE = ((3, 2), (3, 4))
KEEP_SEC = 3600              # 清算できた人・試算の結果を、他人の清算と見比べるために覚えておく時間

HTTP = urllib3.PoolManager(maxsize=WORKERS + 2, retries=False)
MEM = {}                     # チェーン・市場ごとの重いもの（借り手の一覧・道・設定）。state には詰めたものだけ
LOCAL = threading.local()    # そのスレッドの持ち時間・呼び出しの数


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


def topic(sig):
    return "0x" + kec(sig.encode()).hex()


T_LIQ = topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
USER_TOPICS = {topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)"),
               topic("Borrow(address,address,address,uint256,uint256,uint256,uint16)")}      # topics[2] が借り手（onBehalfOf）
STEP = "(address,address,address,uint256,bytes)"      # 共有の実行契約の手順：to・cb・balToken・pos・data（live/shared/README.md）
S_RUN = sel("run(" + STEP + "[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES, S_ORACLE, S_UNIT = sel("getReservesList()"), sel("getPriceOracle()"), sel("BASE_CURRENCY_UNIT()")
S_PROVIDER_V3, S_PROVIDER_V2 = sel("ADDRESSES_PROVIDER()"), sel("getAddressesProvider()")
S_RDATA, S_USERCONF = sel("getReserveData(address)"), sel("getUserConfiguration(address)")
S_ACCOUNT, S_PRICE = sel("getUserAccountData(address)"), sel("getAssetPrice(address)")
S_DECIMALS, S_BALANCE = sel("decimals()"), sel("balanceOf(address)")
S_V3POOL, S_CLPOOL = sel("getPool(address,address,uint24)"), sel("getPool(address,address,int24)")
S_ALGPOOL, S_PAIR = sel("poolByPair(address,address)"), sel("getPair(address,address)")
E_NOPROFIT, E_STEP, E_ERROR = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), sel("Error(string)")


# ---------- 読み取り ----------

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


def rpc(chain, method, params, timeout=18):
    left = getattr(LOCAL, "until", time.time() + timeout) - time.time()
    if left <= 0.2:
        raise TimeoutError("timed out: このチェーンの持ち時間が終わった")
    LOCAL.calls = getattr(LOCAL, "calls", 0) + 1
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    head = {"X-QD-Caller": NAME, "content-type": "application/json"}
    r = HTTP.request("POST", RELAY + chain, body=body, headers=head, timeout=urllib3.Timeout(connect=2, read=min(timeout, left)))
    j = json.loads(r.data)
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(chain, to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx.update({"from": frm, "gas": hex(SIM_GAS)})
    return bytes.fromhex(rpc(chain, "eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def w(n):
    return n.to_bytes(32, "big")


def pad(a):
    return b"\0" * 12 + bytes.fromhex(a[2:])


def enc_try(calls):
    """tryAggregate(false, calls) の calldata。eth_abi と同じ結果を手で組む（読む人数が多いので、ここが CPU の大半になる）。"""
    heads, tails, off = [], [], 32 * len(calls)
    for to, d in calls:
        heads.append(w(off))
        t = pad(to) + w(64) + w(len(d)) + d + b"\0" * (-len(d) % 32)
        tails.append(t)
        off += len(t)
    return S_TRY + w(0) + w(64) + w(len(calls)) + b"".join(heads) + b"".join(tails)


def dec_try(b, n):
    """tryAggregate の返り → [(成否, 中身)]。"""
    num = lambda i: int.from_bytes(b[i:i + 32], "big")  # noqa: E731
    base = num(0) + 32
    if num(base - 32) != n:
        raise ValueError("multicall の数が合わない")
    out = []
    for i in range(n):
        p = base + num(base + 32 * i)
        q = p + num(p + 32)
        size = num(q)
        out.append((b[p + 31] == 1, b[q + 32:q + 32 + size]))
    return out


def multicall(chain, calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _part(chain, calls[i:i + MC_CHUNK])
    return out


def _part(chain, part):
    try:
        return dec_try(call(chain, MULTICALL3, enc_try(part)), len(part))
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("gas" in m or "revert" in m):      # 重すぎたら半分に割る
            h = len(part) // 2
            return _part(chain, part[:h]) + _part(chain, part[h:])
        raise


def num(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def adr(b, i=0):
    return "0x" + b[32 * i + 12:32 * i + 32].hex()


def rpc_kind(e):
    m = str(e).lower()
    if "timed out" in m or "timeout" in m or "connection" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    return "rpc_lag" if "not found" in m or "beyond" in m or "lag" in m else "rpc_denied"


# ---------- 試算する取引（bots/fb_liq_aave3_sonic の写し。共有の実行契約 live/shared/Executor.sol の run） ----------

def fn(sig, *args):
    return sel(sig) + encode(sig[sig.index("(") + 1:-1].split(","), list(args))


def swap_steps(tok, route, me):
    """tok を持っている分だけ全部、route の順に売る手順。hop = [呼ぶ先, 種類, 受け取る通貨]。種類：0＝Uniswap v3 型・Algebra 型、3＝v2 のルーター。"""
    st = []
    for to, kind, out in route:
        if kind == 0:
            z = int(tok, 16) < int(out, 16)
            st.append((to, to, tok, 68, fn("swap(address,bool,int256,uint160,bytes)", me, z, 0, SQRT_MIN if z else SQRT_MAX, b"")))
        else:
            st.append((tok, ZERO, tok, 36, fn("approve(address,uint256)", to, 0)))
            st.append((to, ZERO, tok, 4, fn("swapExactTokensForTokens(uint256,uint256,address[],address,uint256)", 0, 0, [tok, out], me, 2 ** 60)))
        tok = out
    return st


def run_data(pool, flash, coll, debt, user, amount, route, exit_, min_profit, me=DRY_ADDR, count=None):
    """run(...) の calldata。借りる → 清算 → 担保を全部売る → 返す → 残り（利益）を換金できるお金に換える。count を渡すと、その通貨の残りを数える。"""
    inner = [(debt, ZERO, ZERO, 0, fn("approve(address,uint256)", pool, amount)),
             (pool, ZERO, ZERO, 0, fn("liquidationCall(address,address,address,uint256,bool)", coll, debt, user, amount, False)),
             (debt, ZERO, ZERO, 0, fn("approve(address,uint256)", pool, 0))] + swap_steps(coll, route, me)
    kind, lender = flash[0], flash[1]
    if kind == "simple":
        d = fn("flashLoanSimple(address,address,uint256,bytes,uint16)", me, debt, amount, encode([STEP + "[]"], [inner]), 0)
    else:
        a0, a1 = (amount, 0) if flash[2] else (0, amount)
        d = fn("flash(address,uint256,uint256,bytes)", me, a0, a1, encode(["uint256", "uint256", STEP + "[]"], [a0, a1, inner]))
    steps = [(lender, lender, ZERO, 0, d)] + swap_steps(debt, exit_, me)
    paid = count or (exit_[-1][2] if exit_ else debt)
    sweep = [t for t in dict.fromkeys([coll, debt] + [h[2] for h in route] + [h[2] for h in exit_]) if t != paid]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [steps, paid, min_profit, sweep])


def classify(e):
    """試算の取り消し → (理由コード, 名前)。利益が読めた時は ("profit", 額)。"""
    d, path = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b"", []
    raw = d
    while d[:4] == E_STEP and len(path) < 6:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(i)
    if not path and d[:4] == E_NOPROFIT and len(d) >= 68:
        return "profit", num(d[4:])
    if not raw:
        return ("sim_revert_protocol", "revert_no_data") if "revert" in str(e).lower() else (rpc_kind(e), "rpc")
    name = "0x" + d[:4].hex() if d else "no_data"
    if d[:4] == E_ERROR:
        try:
            name = decode(["string"], d[4:])[0][:40]
        except Exception:  # noqa: BLE001
            pass
    swap = (len(path) >= 2 and path[1] >= 3) or (len(path) == 1 and path[0] >= 1)
    return ("sim_revert_swap" if swap else "sim_revert_protocol"), ".".join(map(str, path)) + ":" + name


def try_run(chain, data):
    try:
        call(chain, DRY_ADDR, data, frm=DRY_OWNER, override={DRY_ADDR: {"code": RUNTIME}})
        return "sim_unsupported", "no_revert"      # minProfit が BIG なので、ふつうは来ない。来たらそのノードは state override を無視している
    except TimeoutError:
        raise
    except Exception as e:  # noqa: BLE001
        return classify(e)


# ---------- 売り場 ----------

def pool_queries(cfg, a, b):
    ab = pad(a) + pad(b)
    q = [(f, S_V3POOL + ab + w(x), 0, None) for f, fees in cfg["v3"] for x in dict.fromkeys(V3_FEES + tuple(fees))]
    q += [(f, S_CLPOOL + ab + w(x), 0, None) for f, ticks in cfg["cl"] for x in dict.fromkeys(CL_TICKS + tuple(ticks))]
    q += [(f, S_ALGPOOL + ab, 0, None) for f in cfg["alg"]]
    return q + [(f, S_PAIR + ab, 3, router) for f, router in cfg["v2"]]


def direct_pools(chain, cfg, a, b):
    """a → b の直の売り場 [[呼ぶ先, 種類]]。b の残高が多い順。"""
    qs = pool_queries(cfg, a, b)
    out = []
    for (_, _, kind, router), (ok, ret) in zip(qs, multicall(chain, [(f, d) for f, d, _, _ in qs]) if qs else []):
        p = adr(ret) if ok and len(ret) >= 32 else ZERO
        if p != ZERO and p not in [o[2] for o in out]:
            out.append((router or p, kind, p))
    if out:
        bal = [num(r) if ok and len(r) >= 32 else 0 for ok, r in multicall(chain, [(b, S_BALANCE + pad(o[2])) for o in out])]
        out = [o for d, o in sorted(zip(bal, out), key=lambda x: -x[0]) if d > 0]
    return [[o[0], o[1]] for o in out]


def cached(cm, name, key, now, make):
    d = cm.setdefault(name, {})
    c = d.get(key)
    if not c or now - c[0] > TTL:
        c = d[key] = (now, make())
    return c[1]


def routes_for(chain, cfg, cm, a, b, now):
    """a → b の道の候補。直の売り場、中継の通貨 1 つ、少なければ 2 つ。"""
    if a == b:
        return [[]]

    def best(x, y):
        return cached(cm, "pools", (x, y), now, lambda: direct_pools(chain, cfg, x, y))

    def make():
        rs = [[[p[0], p[1], b]] for p in best(a, b)[:4]]
        mids = [m for m in cfg["mids"] if m not in (a, b)]
        rs += [[[*best(a, m)[0], m], [*best(m, b)[0], b]] for m in mids if best(a, m) and best(m, b)]
        if len(rs) < 3:
            rs += [[[*best(a, m)[0], m], [*best(m, n)[0], n], [*best(n, b)[0], b]]
                   for m in mids for n in mids if m != n and best(a, m) and best(m, n) and best(n, b)]
        return rs[:MAX_ROUTES]
    return cached(cm, "routes", (a, b), now, make)


def flashes_for(chain, cfg, cm, pool, debt, amount, route, exit_, now):
    """借り先の候補：Pool 自身の flashLoanSimple と、集中流動性のプールの flash（売る道で使うプールからは借りられない）。"""
    def make():
        ps = []
        for m in cfg["mids"]:
            if m != debt:
                qs = [q for q in pool_queries({**cfg, "alg": [], "v2": []}, debt, m)]
                ps += [(adr(r), int(debt, 16) < int(m, 16)) for ok, r in (multicall(chain, [(q[0], q[1]) for q in qs]) if qs else []) if ok and len(r) >= 32]
        ps = [p for p in dict.fromkeys(ps) if p[0] != ZERO]
        bal = [num(r) if ok and len(r) >= 32 else 0 for ok, r in multicall(chain, [(debt, S_BALANCE + pad(p)) for p, _ in ps])] if ps else []
        return [["v3", p, t0, d] for d, (p, t0) in sorted(zip(bal, ps), reverse=True) if d > 0][:6]
    used = {h[0] for h in route + exit_}
    return [["simple", pool]] + [f for f in cached(cm, "lenders", debt, now, make) if f[1] not in used and f[3] > amount][:1]


# ---------- 市場の設定と借り手 ----------

def scale(px, stables, unit):
    """オラクルの目盛りと、基準通貨のドル → (unit, base_usd)。BASE_CURRENCY_UNIT が無い・桁数を返す市場は、ステーブルの値段で決める。"""
    p = next((px[s] for s in stables if px.get(s)), 0)
    if not unit or unit <= 36:
        unit = 10 ** unit if unit and unit > 1 else (10 ** 8 if 5 * 10 ** 7 < p < 2 * 10 ** 8 else 10 ** 18)
    v = p / unit
    return unit, (1.0 if not v or 0.9 < v < 1.1 else 1.0 / v)


def staged(chain, setup, key, calls):
    """準備の読み取り。読めた分は setup に残すので、持ち時間が終わっても次の回は続きから読める（混むチェーンは 1 回 2〜5 秒かかる）。"""
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        if (key, i) not in setup:
            setup[key, i] = _part(chain, calls[i:i + MC_CHUNK])
        out += setup[key, i]
    return out


def load_markets(chain, cfg, pools, setup):
    """そのチェーンの Pool をまとめて：資産・オラクル・aToken／借入トークン・目盛り → {pool: 設定（読めない市場は None）}。"""
    ok32 = lambda x: x[0] and len(x[1]) >= 32  # noqa: E731
    r = staged(chain, setup, "head", [(p, s) for p in pools for s in (S_RESERVES, S_PROVIDER_V3, S_PROVIDER_V2)])
    mk = {}
    for i, p in enumerate(pools):
        prov = next((adr(x[1]) for x in r[3 * i + 1:3 * i + 3] if ok32(x) and num(x[1])), None)
        if r[3 * i][0] and prov:
            mk[p] = {"assets": [a.lower() for a in decode(["address[]"], r[3 * i][1])[0]], "prov": prov}
    for m, x in zip(mk.values(), staged(chain, setup, "oracle", [(m["prov"], S_ORACLE) for m in mk.values()])):
        m["oracle"] = adr(x[1]) if ok32(x) else ZERO
    mk = {p: m for p, m in mk.items() if m["oracle"] != ZERO}
    r = iter(staged(chain, setup, "data", [c for p, m in mk.items() for c in
                    [(m["oracle"], S_UNIT)] + [(p, S_RDATA + pad(a)) for a in m["assets"]] + [(a, S_DECIMALS) for a in m["assets"]]]))
    infos = {}
    for p, m in mk.items():
        u, data, decs, rs = next(r), [next(r) for _ in m["assets"]], [next(r) for _ in m["assets"]], {}
        for a, (okr, x), d in zip(m["assets"], data, decs):
            if not okr or not ok32(d) or len(x) < 32 * 11:
                continue
            v3 = num(x, 7) < 2 ** 16                          # v3 は 8 番目の語が資産の番号（小さい数）、v2 は aToken
            j = 8 if v3 else 7
            if adr(x, j) == ZERO:
                continue
            # v2 は清算の線（設定の 16〜31 ビット）が 0 の資産を担保に選ぶと必ず取り消される（Error 43）。v3 は eMode だけの担保があるので借り手の設定で見る
            rs[a] = {"toks": [adr(x, j), adr(x, j + 1), adr(x, j + 2)], "dec": num(d[1]),
                     "id": num(x, 7) if v3 else (num(x, 11) if len(x) >= 32 * 12 else None), "off": not v3 and (num(x) >> 16) & 0xFFFF == 0}
        if rs:
            infos[p] = {"reserves": rs, "oracle": m["oracle"], "unit": num(u[1]) if ok32(u) else 0, "base": 1.0}
    ts = cfg["stables"]
    r = iter(staged(chain, setup, "px", [(i["oracle"], S_PRICE + pad(t)) for i in infos.values() for t in ts]))
    for i in infos.values():
        px = {t: num(x[1]) if ok32(x) else 0 for t, x in [(t, next(r)) for t in ts]}
        i["unit"], i["base"] = scale(px, ts, i["unit"])
    return {p: infos.get(p) for p in pools}


def prices(chain, cfg, info):
    ts = list(dict.fromkeys(list(info["reserves"]) + [cfg["wnative"]] + cfg["stables"] + [c for c, _ in cfg["cash"]]))
    return {t: num(r) if ok and len(r) >= 32 else 0 for t, (ok, r) in zip(ts, multicall(chain, [(info["oracle"], S_PRICE + pad(t)) for t in ts]))}


REC = struct.Struct(">20sff")      # 借り手の番地・借金（ドル）・健全度（まだ読んでいない人は -1）


def pack(acct):
    return base64.b64encode(b"".join(REC.pack(bytes.fromhex(a[2:]), min(v[0], 1e30), min(v[1], 1e30)) for a, v in acct.items())).decode()


def unpack(s):
    return {"0x" + a.hex(): (d, h) for a, d, h in REC.iter_unpack(base64.b64decode(s or ""))}


def tier_of(v):
    if v[1] < 0:
        return -1                    # まだ読んでいない人
    return 3 if v[0] < HOT_MIN_USD else next(i for i, (hf, _) in enumerate(TIERS) if v[1] < hf)


def rebucket(mm, now):
    t = mm["tiers"] = {i: [] for i in (-1, 0, 1, 2, 3)}
    for a, v in mm["acct"].items():
        t[tier_of(v)].append(a)
    t[0].sort(key=lambda a: -mm["acct"][a][0])
    mm["bucket_t"] = now


def due(mm, now):
    """この回に読む人：割れそうな人は全員、まだ読んでいない人、残りは 1 周の時間に合わせて少しずつ。"""
    if now - mm.get("bucket_t", 0) > REBUCKET_SEC:
        rebucket(mm, now)
    t, dt = mm["tiers"], max(1.0, min(300.0, now - mm.get("read_t", now - INTERVAL_SEC)))
    mm["read_t"] = now
    skip = mm["skip"]
    out = [a for a in t[0] if skip.get(a, (0, 0))[0] <= now][:HOT_MAX]
    fresh, t[-1] = t[-1][:300], t[-1][300:]
    out += fresh
    for i in (1, 2, 3):
        n = min(len(t[i]), int(len(t[i]) * dt / TIERS[i][1]) + 1)
        at = mm["at"].get(i, 0) % max(1, len(t[i]))
        out += (t[i][at:] + t[i][:at])[:n]
        mm["at"][i] = at + n
    return [a for a in dict.fromkeys(out) if a in mm["acct"]]


def positions_of(chain, pool, info, user):
    rs, calls, idx = info["reserves"], [], []
    for a, r in rs.items():
        for k, t in enumerate(r["toks"]):
            if t != ZERO:
                calls.append((t, S_BALANCE + pad(user)))
                idx.append((a, k))
    res = multicall(chain, calls + [(pool, S_USERCONF + pad(user))])
    conf = num(res[-1][1]) if res[-1][0] and len(res[-1][1]) >= 32 else None
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v, r = num(ret) if ok and len(ret) >= 32 else 0, rs[a]
        p = pos.setdefault(a, {"asset": a, "dec": r["dec"], "coll": 0, "debt": 0})
        if k == 0 and (r["off"] or (conf is not None and r["id"] is not None and not conf >> (2 * r["id"] + 1) & 1)):
            v = 0                    # 担保として使われていない預け入れは清算できない
        p["coll" if k == 0 else "debt"] += v
    return [p for p in pos.values() if p["coll"] or p["debt"]]


def pick_pair(pos, usd, exclude=None):
    """(担保, 借入) をドルで最大のものから選ぶ。usd(資産, 量, 桁) → ドル。"""
    debts = [(usd(p["asset"], p["debt"], p["dec"]), p) for p in pos if p["debt"]]
    colls = [(usd(p["asset"], p["coll"], p["dec"]), p) for p in pos if p["coll"] and p["asset"] != exclude]
    debts, colls = [x for x in debts if x[0] > 0], [x for x in colls if x[0] > 0]
    if not debts or not colls:
        return None
    (du, d), (cu, c) = max(debts, key=lambda x: x[0]), max(colls, key=lambda x: x[0])
    return {"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"], "debt_usd": du, "coll_usd": cu}


def simulate(chain, cfg, cm, pool, user, pair, now, deadline, why):
    """本番と同じ形の取引を eth_call → 最良の {flash, route, amount, profit, exit, paid}（全部だめなら None）。"""
    coll, debt = pair["coll"], pair["debt"]
    routes = routes_for(chain, cfg, cm, coll, debt, now)
    exits = [[]] if debt in cfg["keep"] else [r for c, _ in cfg["cash"][:1] for r in routes_for(chain, cfg, cm, debt, c, now)][:2]
    if not routes or not exits:
        why.append(("sim_revert_route", "no_pool" if not routes else "no_cash_exit"))
        return None

    def attempt(route, n, d, ex=None):
        amount, ex, best = pair["amount"] * n // d, exits[0] if ex is None else ex, None
        for fl in flashes_for(chain, cfg, cm, pool, debt, amount, route, ex, now) if amount else []:
            if time.time() > deadline:
                break
            kind, got = try_run(chain, run_data(pool, fl, coll, debt, user, amount, route, ex, BIG))
            if kind != "profit":
                why.append((kind, got))
            elif got == 0:
                why.append(("sim_negative", "NoProfit"))
            elif best is None or got > best["profit"]:
                best = {"flash": fl, "route": route, "amount": amount, "profit": got, "exit": ex, "paid": ex[-1][2] if ex else debt}
            if best:
                break                # 1 つ目の借り先で通れば、2 つ目は試さない（手数料の差は 0.05% 前後）
        return best

    top_by = lambda g: g["profit"]  # noqa: E731
    got = [g for g in (attempt(r, *PROBE) for r in routes) if g] or [g for g in (attempt(r, *PROBE2) for r in routes) if g]
    if not got:
        return None
    for rt in [g["route"] for g in sorted(got, key=top_by, reverse=True)[:TOP_ROUTES]]:
        got += [g for g in (attempt(rt, *s) for s in SIZES if s != PROBE) if g]
    top = max(got, key=top_by)
    got += [g for g in (attempt(top["route"], n * top["amount"], d * pair["amount"]) for n, d in REFINE if n * top["amount"] <= d * pair["amount"]) if g]
    if len(exits) > 1:
        got += [g for g in [attempt(top["route"], top["amount"], pair["amount"], exits[1])] if g]
    top = max(got, key=top_by)
    if coll not in (top["paid"], debt):      # 担保が売れ残る取引は数えない（換金できないトークンを手元に残さない）
        kind, left = try_run(chain, run_data(pool, top["flash"], coll, debt, user, top["amount"], top["route"], top["exit"], BIG, count=coll))
        if kind != "profit" or left > 0:
            why.append(("sim_revert_swap", "leftover_collateral"))
            return None
    return top


# ---------- 1 チェーン ----------

def parse_logs(logs):
    """→ (借り手 {pool: set}, 清算 [{pool, block, tx, liquidator, user}])"""
    who, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        if len(t) >= 3 and t[0] in USER_TOPICS:
            who.setdefault(lg["address"].lower(), set()).add("0x" + t[2][-40:].lower())
        elif len(t) >= 4 and t[0] == T_LIQ and len(lg.get("data") or "") >= 2 + 192:
            liqs.append({"pool": lg["address"].lower(), "block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"),
                         "liquidator": "0x" + lg["data"][2 + 128 + 24:2 + 192].lower(), "user": "0x" + t[3][-40:].lower()})
            who.setdefault(liqs[-1]["pool"], set()).add(liqs[-1]["user"])
    return who, liqs


def add_users(cm, who):
    for pool, us in who.items():
        mm = cm["m"].get(pool)
        for u in us if mm else ():
            if u not in mm["acct"] and len(mm["acct"]) < MAX_BORROWERS:
                mm["acct"][u] = (0.0, -1.0)
                mm["tiers"].setdefault(-1, []).append(u)


def get_logs(chain, cm, frm, to, timeout):
    """topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。"""
    return rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": list(cm["m"])}], timeout) or []


def scan(chain, cm, out, now):
    """新しい側のログ（LOG_SEC ごと）と、古い側へのさかのぼり（1 回に 1 区間）。"""
    pos = cm["pos"]
    if now - cm.get("log_t", 0) >= LOG_SEC:
        tip = max(0, int(rpc(chain, "eth_blockNumber", []), 16) - LOG_LAG)
        if "fwd" not in pos:
            sec = 1.0
            try:                     # 1 ブロックの秒数から、さかのぼる下限を決める
                a, b = (int(rpc(chain, "eth_getBlockByNumber", [hex(x), False])["timestamp"], 16) for x in (tip, max(1, tip - 20000)))
                sec = max(0.02, (a - b) / min(20000, tip - 1))
            except (RpcError, TypeError, KeyError, ZeroDivisionError):
                pass
            pos.update(fwd=max(0, tip - FWD_START), back=max(0, tip - FWD_START), floor=max(0, int(tip - BACK_SEC / sec)), chunk=CHUNK0, bchunk=CHUNK0)
        for _ in range(FWD_CHUNKS):
            to = min(pos["fwd"] + pos["chunk"] - 1, tip)
            if pos["fwd"] > to:
                cm["log_t"] = now
                break
            try:
                who, liqs = parse_logs(get_logs(chain, cm, pos["fwd"], to, 10))
            except Exception as e:  # noqa: BLE001
                pos["chunk"] = max(CHUNK_MIN, pos["chunk"] // 2)
                if rpc_kind(e) == "rpc_range":
                    pos["fcap"] = pos["chunk"]      # 断られた幅には戻らない（混雑の時間切れだけなら、読めたら戻す）
                raise RuntimeError("logs_fwd " + rpc_kind(e) + ": " + str(e)[:100]) from None
            judge(cm, liqs, out)     # 一覧に足す前に見比べる（知っていた人か）
            add_users(cm, who)
            pos["fwd"], pos["chunk"] = to + 1, min(pos.get("fcap", CHUNK0), pos["chunk"] * 2)
    if pos.get("back", 0) > pos.get("floor", 0) and now >= cm.get("back_t", 0):
        frm = max(pos["floor"], pos["back"] - pos["bchunk"])
        t0 = time.time()
        try:
            add_users(cm, parse_logs(get_logs(chain, cm, frm, pos["back"] - 1, BACK_TIMEOUT))[0])
            pos["back"] = frm
            cm["back_ok"] = cm.get("back_ok", 0) + 1
            if cm["back_ok"] >= 3 and time.time() - t0 < 2:      # 3 回続けて速く読めたら、幅を倍にする
                pos["bchunk"], cm["back_ok"] = min(cm.get("cap", CHUNK_MAX), pos["bchunk"] * 2), 0
        except Exception as e:  # noqa: BLE001
            if pos["bchunk"] > CHUNK_MIN:
                pos["bchunk"] = max(CHUNK_MIN, pos["bchunk"] // 2)
                if rpc_kind(e) == "rpc_range":
                    cm["cap"] = pos["bchunk"]
            else:
                cm["back_t"] = now + 600
            cm["back_ok"], out["back_err"] = 0, str(e)[:80]


def judge(cm, liqs, out):
    """チェーンに載った他人の清算と見比べる。"""
    for q in liqs:
        mm = cm["m"].get(q["pool"])
        if not mm:
            continue
        seen = mm["seen"].get(q["user"])
        first = bool(seen and seen.get("net", 0) > 0 and seen["block"] < q["block"])
        known = mm["acct"].get(q["user"], (0, -1))[1] >= 0 or q["user"] in mm["gone"]
        for k in ["sim_first"] * first + ["lost_race" if first or known else "unknown"]:
            mm["race"][k] = mm["race"].get(k, 0) + 1
            out["race"][k] = out["race"].get(k, 0) + 1
        by = mm["by"]
        by[q["liquidator"]] = by.get(q["liquidator"], 0) + 1
        out["liqs"].append({"m": mm["name"], "user": q["user"], "block": q["block"], "tx": q["tx"], "by": q["liquidator"], "known": known,
                            "ours": {k: seen[k] for k in ("block", "net", "why") if k in seen} if seen else None})


def native_usd(chain, cfg, cm, info, px):
    """ガスの通貨の値段。その市場のオラクルに無ければ、同じチェーンの別の市場のオラクルで見る。無ければ 0。"""
    p = px.get(cfg["wnative"], 0) / info["unit"] * info["base"]
    if p > 0:
        return p
    for mm in cm["m"].values():
        i = mm.get("info")
        if i and i is not info and cfg["wnative"] in i["reserves"]:
            ok, r = multicall(chain, [(i["oracle"], S_PRICE + pad(cfg["wnative"]))])[0]
            if ok and len(r) >= 32 and num(r):
                return num(r) / i["unit"] * i["base"]
    return 0.0


def gas_price(chain):
    return int(rpc(chain, "eth_gasPrice", []), 16)


def try_user(chain, cfg, cm, pool, mm, user, now, deadline, out):
    """割れた 1 人の試算。→ 記録 {why, net, ...}"""
    info = mm["info"]
    px = prices(chain, cfg, info)
    usd = lambda t, amt, dec: amt / 10 ** dec * px.get(t, 0) / info["unit"] * info["base"]  # noqa: E731
    pos = positions_of(chain, pool, info, user)
    pair = pick_pair(pos, usd)
    if pair is None:
        return {"why": "price_unreliable", "dust": 1}
    if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
        return {"why": "dust_skipped", "dust": 1}
    out["opportunities"] += 1
    why = []
    best = simulate(chain, cfg, cm, pool, user, pair, now, deadline, why)
    alt = pick_pair(pos, usd, exclude=pair["coll"])
    if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"] and time.time() < deadline:      # 2 番目の担保の方が売り場が深いことがある
        b2 = simulate(chain, cfg, cm, pool, user, alt, now, deadline, why)
        if b2 and (best is None or usd_of(cfg, info, px, b2, pair) > usd_of(cfg, info, px, best, pair)):
            pair, best = alt, b2
    c = {"coll": pair["coll"], "debt": pair["debt"], "debt_usd": round(pair["debt_usd"], 2)}
    if best is None:
        kinds = [k for k, _ in why] or ["sim_revert_protocol"]
        top = max(set(kinds), key=kinds.count)
        if time.time() > deadline:
            top = "budget_cut"
        return {**c, "why": top, "detail": next((n for k, n in why if k == top), "")}
    nat = native_usd(chain, cfg, cm, info, px)
    if nat <= 0:
        return {**c, "why": "price_unreliable", "detail": "ガスの通貨の値段が無い"}
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(pool, best["flash"], pair["coll"], pair["debt"], user, best["amount"], best["route"], best["exit"], 1).hex()}
    try:
        gas = int(rpc(chain, "eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}]), 16)
    except Exception:  # noqa: BLE001
        gas = GAS_FALLBACK
    p_usd, cost = usd_of(cfg, info, px, best, pair), gas * gas_price(chain) / 1e18 * nat
    net = p_usd - cost
    return {**c, "why": "sim_ok" if net > 0 else "sim_negative", "net": round(net, 6), "profit_usd": round(p_usd, 6), "gas_usd": round(cost, 6),
            "flash": best["flash"][0], "hops": len(best["route"]), "amount": str(best["amount"])}


def usd_of(cfg, info, px, best, pair):
    t = best["paid"]
    dec = pair["debt_dec"] if t == pair["debt"] else dict(cfg["cash"]).get(t, 18)
    p = px.get(t, 0) / info["unit"] * info["base"] or (1.0 if t in cfg["stables"] else 0.0)
    return best["profit"] / 10 ** dec * p


def one_chain(chain, cfg, rows, st, now, until):
    """1 チェーンの 1 回。st = state のこのチェーンの分。→ 記録"""
    LOCAL.until, LOCAL.calls = min(until, time.time() + CHAIN_BUDGET_SEC), 0
    c0, t0 = time.thread_time(), time.time()
    out = {"opportunities": 0, "positive": 0, "est": 0.0, "fail": {}, "race": {}, "liqs": [], "cands": [], "read": 0, "err": ""}
    try:
        _one_chain(chain, cfg, rows, st, now, out)
    except Exception as e:  # noqa: BLE001
        out["err"] = (type(e).__name__ + ": " + str(e))[:140]
    out.update(cpu=(time.thread_time() - c0) * 1000, calls=LOCAL.calls, sec=round(time.time() - t0, 2))
    return out


def open_chain(chain, rows, st):
    """メモリに無ければ state から戻す。表の行が増えたら、その市場を足す（ログは最初から読み直す）。"""
    cm = MEM.get(chain)
    if cm and set(cm["m"]) == {r[1] for r in rows}:
        return cm
    had, saved = set(st.get("pools", ())), st.get("m", {})
    cm = {"m": {}, "pos": dict(st.get("pos", {})) if had == {r[1] for r in rows} else {}, "pack_t": time.time() - hash(chain) % PACK_SEC}
    for _, pool, name, _ in rows:
        s = saved.setdefault(pool, {})
        cm["m"][pool] = {"name": name, "acct": unpack(s.get("z")), "tiers": {}, "at": {}, "gone": {}, "skip": s.setdefault("skip", {}),
                         "seen": s.setdefault("seen", {}), "race": s.setdefault("race", {}), "by": s.setdefault("by", {})}
    MEM[chain] = cm
    return cm


def _one_chain(chain, cfg, rows, st, now, out):
    cm = open_chain(chain, rows, st)
    saved = st.setdefault("m", {})
    for pool, mm in cm["m"].items():      # runner は毎回 state を読み直すので、小さい記録は今の state の側につなぎ直す
        s = saved.setdefault(pool, {})
        for k in ("skip", "seen", "race", "by"):
            s[k] = mm[k]
    old = tuple(p for p, m in cm["m"].items() if now - m.get("info_t", 0) > TTL)
    if old and now >= cm.get("setup_t", 0):
        if cm.get("setup_for") != old:
            cm["setup"], cm["setup_for"] = {}, old
        try:
            for p, i in load_markets(chain, cfg, old, cm["setup"]).items():
                mm = cm["m"][p]
                mm["info"], mm["info_t"] = i or mm.get("info"), now if i else now - TTL + 600      # 読めない市場は 10 分後にやり直す
                if not i:
                    out["fail"]["market_config_bad"] = out["fail"].get("market_config_bad", 0) + 1
                    out["bad_market"] = mm["name"]
            cm["setup"], cm["setup_for"] = {}, None
        except Exception:
            if not any(m.get("info") for m in cm["m"].values()):
                raise                # まだ 1 つも読めていない。続きは次の回
            cm["setup_t"] = now + 300      # 前の設定で見張りを続ける
    ready = [(p, m) for p, m in cm["m"].items() if m.get("info")]
    ask = [(p, a) for p, m in ready for a in due(m, now)][:READ_MAX]
    bad = []
    try:
        res = multicall(chain, [(p, S_ACCOUNT + pad(a)) for p, a in ask]) if ask else []
    except Exception:
        for p, m in ready:
            m["bucket_t"] = 0            # 読めなかった人（まだ読んでいない人を含む）を次の回に入れ直す
        raise
    for (p, a), (ok, r) in zip(ask, res):
        mm = cm["m"][p]
        if not ok or len(r) < 192:
            continue
        debt, hf = num(r, 1) / mm["info"]["unit"] * mm["info"]["base"], num(r, 5) / 1e18
        if debt <= 0:
            if mm["acct"].pop(a, (0, -1))[1] >= 0:      # 借金の無い人は外す（次の Borrow のログで戻る）
                mm["gone"][a] = now      # 清算されて 0 になった人かもしれない。ログを読むまで「知っていた人」として覚えておく
            continue
        old, mm["acct"][a] = mm["acct"].get(a), (debt, min(hf, 1e30))
        if 0 < hf < 1:
            bad.append((debt, p, a, hf))
        if hf < TIERS[0][0] and debt >= HOT_MIN_USD and (not old or tier_of(old) != 0):
            mm["tiers"][0].append(a)
        if hf >= 1 and a in mm["skip"]:
            mm["skip"].pop(a)            # 健全に戻った → 次に割れたら、すぐ試す
    out["read"] = len(ask)
    sims(chain, cfg, cm, bad, now, out)
    try:
        scan(chain, cm, out, now)
    except Exception as e:  # noqa: BLE001
        out["err"] = str(e)[:140]
    if now - cm["pack_t"] > PACK_SEC and cm["pos"]:
        for pool, mm in cm["m"].items():
            saved[pool]["z"] = pack(mm["acct"])
        st.update(pos=dict(cm["pos"]), pools=list(cm["m"]))      # 一覧とログの位置は、いつも同じ時に入れる（片方だけ進むと、抜けができる）
        cm["pack_t"] = now
    near = [(v[1], v[0], m["name"], a) for _, m in ready for a in m["tiers"].get(0, ()) for v in [m["acct"].get(a)] if v and v[1] >= 1 and v[0] >= HOT_MIN_USD]
    out.update(acc=sum(len(m["acct"]) for m in cm["m"].values()), hot=sum(len(m["tiers"].get(0, ())) for m in cm["m"].values()), ready=len(ready),
               left=max(0, cm["pos"].get("back", 0) - cm["pos"].get("floor", 0)), near=min(near) if near else None)


def sims(chain, cfg, cm, bad, now, out):
    """割れた人を、借金の大きい順に試算する。"""
    for mm in cm["m"].values():
        for u in [u for u, t in mm["gone"].items() if now - t > KEEP_SEC]:
            mm["gone"].pop(u)
        for d in ("seen", "skip"):
            for u in [u for u, v in mm[d].items() if now - (v["t"] if d == "seen" else v[0]) > KEEP_SEC]:
                mm[d].pop(u)
    todo = [x for x in sorted(bad, reverse=True) if cm["m"][x[1]]["skip"].get(x[2], (0, 0))[0] <= now][:MAX_CANDIDATES]
    if not todo:
        return
    head, deadline = int(rpc(chain, "eth_blockNumber", []), 16), min(LOCAL.until - 1, time.time() + SIM_BUDGET_SEC)
    for _debt, pool, user, hf in todo:
        if time.time() > deadline:
            out["fail"]["budget_cut"] = out["fail"].get("budget_cut", 0) + 1
            break
        mm = cm["m"][pool]
        try:
            c = try_user(chain, cfg, cm, pool, mm, user, now, deadline, out)
        except Exception as e:  # noqa: BLE001
            c = {"why": rpc_kind(e), "detail": str(e)[:80]}
        net, n = c.get("net", 0), mm["skip"].get(user, (0, 0))[1]
        if net > 0:
            mm["skip"].pop(user, None)
            old = mm["seen"].get(user)
            if not old or not old.get("net", 0) > 0:      # 同じ借り手の同じ機会は 1 回だけ数える（健全に戻っても、覚えている間は数え直さない）
                mm["seen"][user] = {"t": int(now), "block": head, "net": net, "why": "sim_ok"}
                out["positive"] += 1
                out["est"] += net
            else:
                old["t"] = int(now)
        else:
            out["fail"][c["why"]] = out["fail"].get(c["why"], 0) + 1
            mm["skip"][user] = [now + (SKIP_DUST_SEC if c.get("dust") else min(SKIP_MAX_SEC, SKIP_FAIL_SEC * 2 ** min(n, 10))), n + 1]
            if not mm["seen"].get(user, {}).get("net", 0) > 0:
                mm["seen"][user] = {"t": int(now), "block": head, "why": c["why"]}
        out["cands"].append({"m": mm["name"], "user": user, "hf": round(hf, 5), "block": head, **c})


# ---------- 1 回 ----------

def table():
    m = TABLE.stat().st_mtime
    if MEM.get("_table_t") != m:
        MEM["_table"], MEM["_table_t"] = json.loads(TABLE.read_text(encoding="utf-8")), m
    return MEM["_table"]


def step(state: dict) -> dict:
    t0, c0, tb = time.time(), time.thread_time(), table()
    rows = {}
    for r in tb["markets"]:
        rows.setdefault(r[0], []).append(r)
    chains = sorted(rows)
    at = state.get("at", 0) % len(chains)
    chains = chains[at:] + chains[:at]      # 時間切れのとき、いつも同じチェーンが後回しにならないように回す
    sts, until = state.setdefault("c", {}), t0 + STEP_BUDGET_SEC
    ex, fs = ThreadPoolExecutor(WORKERS), {}
    for c in chains:
        fs[ex.submit(one_chain, c, tb["chains"][c], rows[c], sts.setdefault(c, {}), t0, until)] = c
    done, late = wait(fs, timeout=STEP_BUDGET_SEC + 6)
    for f in late:
        f.cancel()
    ex.shutdown(wait=True)                  # どの読み取りにも持ち時間があるので、ここで長くは待たない（同じ state を 2 つの回が触らないため）
    outs = {fs[f]: f.result() for f in fs if not f.cancelled()}
    state["at"] = at + max(1, len(chains) - sum(1 for f in fs if f.cancelled()) if late else 1)
    return report(state, tb, outs, len(chains), t0, c0)


def report(state, tb, outs, n_chains, t0, c0):
    fail, race, cands, liqs = {}, {}, [], []
    for o in outs.values():
        for k, v in o["fail"].items():
            fail[k] = fail.get(k, 0) + v
        cands += o["cands"]
        liqs += o["liqs"]
    for st in state["c"].values():
        for m in st.get("m", {}).values():
            for k, v in m.get("race", {}).items():
                race[k] = race.get(k, 0) + v
    state["last_liqs"] = (state.get("last_liqs", []) + liqs)[-12:]
    state["last_ok"] = (state.get("last_ok", []) + [c for c in cands if c.get("net", 0) > 0])[-8:]
    errs = {c: o["err"] for c, o in outs.items() if o["err"]}
    for e in errs.values():
        k = rpc_kind(e)
        fail[k] = fail.get(k, 0) + 1
    if not cands:
        fail["no_opportunity"] = 1
    pos = sum(o["positive"] for o in outs.values())
    near = sorted((o["near"], c) for c, o in outs.items() if o.get("near"))[:5]
    return {
        "opportunities": sum(o["opportunities"] for o in outs.values()), "est_net_usd": round(sum(o["est"] for o in outs.values()), 6),
        "positive": pos, "sim_positive_step": pos, "errors": len(errs), "fail_kind": fail,
        "markets": len(tb["markets"]), "markets_ready": sum(o.get("ready", 0) for o in outs.values()), "chains_n": n_chains, "cut": n_chains - len(outs),
        "accounts": sum(o.get("acc", 0) for o in outs.values()), "hot": sum(o.get("hot", 0) for o in outs.values()), "read": sum(o["read"] for o in outs.values()),
        "rpc_calls": sum(o["calls"] for o in outs.values()), "cpu_ms_all": round(sum(o["cpu"] for o in outs.values()) + (time.thread_time() - c0) * 1000, 1),
        "chains": {c: {"acc": o.get("acc"), "hot": o.get("hot"), "left": o.get("left"), "sec": o["sec"], "cpu": round(o["cpu"], 1), "n": o["calls"],
                       **({"err": o["err"][:90]} if o["err"] else {}), **({"back_err": o["back_err"][:60]} if o.get("back_err") else {}),
                       **({"bad": o["bad_market"]} if o.get("bad_market") else {})} for c, o in sorted(outs.items())},
        "race_cum": race, "third_party_liqs": len(liqs), "last_liqs": state["last_liqs"][-6:], "last_ok": state["last_ok"][-5:], "candidates": cands[:6],
        "nearest": [{"chain": c, "m": n[2], "user": n[3], "hf": round(n[0], 5), "debt_usd": round(n[1], 2)} for n, c in near],
        "sec": round(time.time() - t0, 2),
    }


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。fb_liq_aave3_sonic と同じ（tests が確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e781565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e71614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e7906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e716146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e783610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e783610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
