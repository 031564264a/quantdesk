"""fb_liq_fluid_eth：Ethereum の Fluid（Instadapp）の金庫（T1 型）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner-pc（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ。形は fb_liq_fluid_base を写した。
12-25 builder-pc（Claude Opus 5.6）：自分の契約をやめ、共有の実行契約（live/shared/Executor.sol）に渡す手順を unit.py が組む形に書き直した。前後の数字は notes/fb/2026-12-25-1200-fluid-eth-shared.md。
まねた相手（notes/earners/2026-12-23-ethereum-fluid-liquidation-crash.md）：12-05 の 5,400 ブロック（約 18 時間）に T1 型の清算が 635 件・511 取引。
  契約 0xd1c6aca7ea7ed44e1873dafa054c28ceb690c7eb：0xf6164cabce92df46d2aab60302874e28f38fb712898803b9d5da0ba229d52ce4（ブロック 26559974、返済 358 万 USDC、+14.55 ETH、ガス 2.225 ETH）
  契約 0x3bf88fcc6ef008df2b2d2bafee3a529652bf5e68：0xcd7a72e086bfb7718ad29d299dbd4213bf105b6f5d991862f3c1a3fe6f364767（26559973、返済 153 万 USDC、+0.867 ETH、ガス 0.142 ETH）
  契約 0x4b80571de1654cb2c6cf1fbbe4ab9ef7b5aed76f：0x6cddc60e13d7afc50e94c90c08703be33fa237fca7ea633ecb8a840dd7df084b（26701043、静かな日。返済 0.4335 ETH。ガス 0.000374 ETH の後の手残りは 約 0.0003 ETH ＝ 約 0.47 ドル。
    ほかに 0.00706 ETH をほどいて使った。作り手への払いと見えるが未確認）
期待値：ふだんはほぼ 0。静かな日の 1 件（上の 26701043）は、値段だけ次のブロックのものにした 1 つ前のブロックの試算で +13.03 ドル（ガスの後、未実現）。ただし相手は割れたのと同じブロックで取った＝うちの形では勝てない見込み。
  値下がりの日の大きい窓は 1 回 約 7,000〜8,300 ドル（下の 2 件、未実現）だが、基本料 約 156〜275 gwei で、ガスの上限（live/limits.yaml）が今のままなら送れない。
うまくいっている印：replay_cum に positive が出る。race_cum.won_race が 1 以上。
だめな印：race_cum が lost_race だけ増える。reverts に同じ理由（どの手順か:断りの 4 バイト）がたまる。decide_sec が 6 秒を超える。
待っている出来事：値下がりの日と、値段の更新で割れた残り。最後に起きたのは 2026-12-25 00:11 JST（ブロック 26,701,043）。まとまって起きたのは 12-05（26,557,700〜26,563,099）。次の時刻は決まっていない。
一度きり：いいえ。
確かめたこと（12-24、公開 RPC。過去のブロックの状態での eth_call。**稼いだ額ではない**。notes/fb/2026-12-24-1040-fb_liq_fluid_eth.md）：
  ブロック 26559973 の終わり：WBTC/USDC の金庫 0x6f72895c… で 459,876 USDC を返す形が +8,329.64 ドル（次のブロックの基本料でガス 182.88 ドルを引いた後）。次のブロックで相手が取った。
  時刻の順に等間隔で選んだ 12 件の、1 つ前のブロック：黒字 2 件（+6,958.21・+0.12 ドル）。大きく儲かる窓は少ない。
落とし穴：
  - 金庫の借金の合計（slot 0 の 146〜209 ビット）が返す額より小さいと、桁あふれで断られる（blocked に残す）。自分で借りて合計を増やすことはしない。
  - 共有の実行契約は ETH を受け取れない。担保が ETH の金庫（11 個）は Uniswap の Universal Router に届けさせて WETH で受け取り、返す通貨が ETH の金庫（6 個）は 0x の Settler に WETH を渡して払わせる。
    どちらも同じ取引の中だけで、だれでも使える公開の入口。承認は渡さない。残り 94 個は直に清算する。
  - 金庫は頼んだ額より数 wei 少なく引き取ることがある。返す通貨が換金できないもの（GHO・USDe など）なら、100 万分の 1 までの端数は捨て、それより多く余れば取り消し（sUSDS だけは捨てずに owner へ送る手順にし、送る係の閉じ込めの確認に任せる）。
  - 金庫が一度に引き出せる担保には上限がある（FluidLiquidityError 11003）。大きい残りが何分も取られずにあるのは、多くがこれか、売ると損だから。小さい額を続けて試す。
fb_liq_fluid_base との違い：売り場は Uniswap v3 だけ。金庫が多い（T1 型 111）ので 40 個ずつに分けて見る。見積もりで赤字なら試算しない。大きい金庫から見る。取られた清算の再現は 1 回 4 件まで。
しくみ：vault.liquidate(debt, colPerDebt, to, absorb) は誰でも呼べる。to に 0x…dEaD を渡すと「取れる担保・返す額」を書いた取り消しになるので、
  全部の金庫をまとめて見られる。absorb = true は、金庫がすでに肩代わりした借金の分も含む。
やること：新しいブロックごとに全部の金庫を見る → 取れる額があれば大きさと売り道を選ぶ → 本番と同じ手順を eth_call（共有の契約を state override で仮の番地に置き、NoProfit に出る額を儲けとして読む）→ ガスを引いてプラスなら数える。
  依頼を出すのは、共有の契約の番地（RUNNER_CTX の executors）が分かる時だけ。
  取られた清算は、1 つ前のブロックの状態で再現し（replay）、先に見えていたか（race）を記録する。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_fluid_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

FACTORY = "0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"      # Uniswap v3 の QuoterV2
V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
PRICE_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"  # Uniswap v3 USDC/WETH 0.05%（ドルへの換算だけ。token0 = USDC）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DEAD = "0x000000000000000000000000000000000000dead"
# 共有の実行契約は ETH を受け取れないので、ETH が出入りする金庫だけ、だれでも使える公開の契約を同じ取引の中で通す（元手も承認も残さない）
WRAPPER = "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad"     # Uniswap の Universal Router。担保の ETH をここへ送らせ、WRAP_ETH で WETH にして受け取る
SETTLER = "0xd2666ef1f105e504034cf87af517a121c59f46f4"     # 0x の Settler（登録簿 0x00000000000004533Fe15556B1E086BB1A72cEae の ownerOf(2)）。WETH を ETH にして清算に払う
SETTLER_ALL = 1_000_000                                    # この版の BASIC の割合は 100 万が全部（12-25 に確かめた。1 万だと 1% しか動かない）
NATIVE = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
SELF_SKIP = ("0xa3931d71877c0e7a3148cb7eb4463524fec27fbd",)  # sUSDS：自分からの transferFrom で承認を見ない。端数を捨てず owner に送る（送る係が閉じ込めとして断る側）
CASH = {USDC: 6, USDT: 6, WETH: 18}                        # 借りる通貨＝利益の通貨。live/ai_live.py の換金できるお金に入っているものだけ
MIDS = (WETH, WBTC, USDC, USDT)                            # 2 段の道の中継
VENUES = {"uni": (100, 500, 3000)}                        # 売り場 → 手数料。Uniswap v3 だけ
EVIDENCE = ("0xf6164cabce92df46d2aab60302874e28f38fb712898803b9d5da0ba229d52ce4", 26559974)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c8"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"    # RUNTIME に埋めた owner
ZERO = "0x" + "0" * 40
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0                                         # これより小さい残りは試算しない
SHARES = (1.0, 0.5, 0.25, 0.1, 0.03, 0.01)                 # 取れる額のうち返す割合。売り場が浅いと小さい方が儲かる
GAS_FALLBACK, SIM_GAS = 900_000, 12_000_000
LIST_EVERY_SEC = 6 * 3600                                  # 金庫の一覧の読み直し
RESEND_BLOCKS = 3                                          # 約 36 秒（1 ブロック 12 秒）
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数
LOG_CHUNK, MIN_CHUNK = 1000, 100
REPLAY_MAX = 4                                             # 1 回に再現する、取られた清算の数（値下がりの日は 1 時間に数十件出る）
LOOK_CHUNK = 40                                            # 1 回の eth_call で見る金庫の数（重すぎて断られないように分ける）
SESSION = requests.Session()
POOL = ThreadPoolExecutor(max_workers=8)                    # 互いに待たなくてよい読み取りを同時に聞く（この中から POOL には出さない）
GAS_POOL = ThreadPoolExecutor(max_workers=3)
ROUTE_POOL = ThreadPoolExecutor(max_workers=4)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
E_NOPROFIT, E_STEP, E_TOKEN = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), sel("TokenFailed(address)")
S_LIQ = sel("liquidate(uint256,uint256,address,bool)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
RESULT = sel("FluidLiquidateResult(uint256,uint256)")
PANIC = bytes.fromhex("4e487b71")
LIMIT, LIMIT_CODE = sel("FluidLiquidityError(uint256)"), 11003      # 11003 ＝ 一度に引き出せる担保の上限
T_LIQ = "0x" + kec(b"LogLiquidate(address,uint256,uint256,address)").hex()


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


def why_of(e):
    """試算の取り消し → (理由コード, 値)。NoProfit なら ("profit", 儲け)。StepFailed は中へ順にほどき、値は「どの手順か＋いちばん中の 4 バイト」。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", int.from_bytes(d[4:36], "big")
    if not d:
        return ("sim_revert_protocol" if "revert" in str(e).lower() else rpc_kind(e)), ""
    where = []
    while d[:4] == E_STEP:
        i, d = decode(["uint256", "bytes"], d[4:])
        where.append(str(i))
    # 外の段（貸し手）まで清算と売却が通り、最後の返済だけで断られた ＝ 売った額が借りた額に足りない
    kind = "sim_revert_swap" if len(where) == 1 else "sim_revert_protocol"
    code = int.from_bytes(d[4:36], "big") if d[:4] == LIMIT else LIMIT_CODE
    return kind, ".".join(where) + ":" + d[:4].hex() + ("" if code == LIMIT_CODE else f"({code})")      # 12-27：上限（11003）以外の番号は別の理由。小さい額を試しても通らない


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def tag(b):
    return b if isinstance(b, str) else hex(b)


def multi(calls, block="latest"):
    """[(番地, bytes)] → [(通ったか, 戻り値)]。取り消しの中身も読める。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def list_vaults():
    """T1 型の金庫の一覧 [番地, 担保, 返す通貨, 担保の桁, 返す通貨の桁]。TYPE() を持つものは別の型（配合の持ち分を扱う）なので外す。"""
    n = int(rpc("eth_call", [{"to": FACTORY, "data": "0x" + sel("totalVaults()").hex()}, "latest"]), 16)
    r = multi([(FACTORY, sel("getVaultAddress(uint256)") + i.to_bytes(32, "big")) for i in range(1, n + 1)])
    al = ["0x" + b[-20:].hex() for ok, b in r if ok]
    types = multi([(a, sel("TYPE()")) for a in al])
    t1 = [a for a, (ok, b) in zip(al, types) if not (ok and len(b) >= 32)]
    out = []
    for a, (ok, b) in zip(t1, multi([(a, sel("constantsView()")) for a in t1])):
        if ok and len(b) >= 8 * 32:
            out.append([a, "0x" + b[4 * 32 + 12:5 * 32].hex(), "0x" + b[5 * 32 + 12:6 * 32].hex(), b[7 * 32 - 1], b[8 * 32 - 1]])
    return out, n


def ask(debt, absorb=True):
    return S_LIQ + encode(["uint256", "uint256", "address", "bool"], [debt, 0, DEAD, absorb])


def answer(b):
    """0x…dEaD あての試算の取り消し → (担保, 返す額)。取れるものが無いときは None。"""
    return decode(["uint256", "uint256"], b[4:68]) if b[:4] == RESULT and len(b) >= 68 else None


def look(vaults, block="latest"):
    """全部の金庫で、いま取れる (金庫の行, 担保, 返す額)。"""
    out, parts = [], [vaults[i:i + LOOK_CHUNK] for i in range(0, len(vaults), LOOK_CHUNK)]
    rows = [x for r in POOL.map(lambda p: multi([(v[0], ask(10 ** 30)) for v in p], block), parts) for x in r]
    for v, (_, b) in zip(vaults, rows):
        got = answer(b)
        if got and got[1]:
            out.append((v, got[0], got[1]))
    return out


def total_borrow(vault, block="latest"):
    """金庫の借金の合計（利息の倍率を掛ける前の数。返す額と比べるときは少し小さめに出る）。"""
    x = int(rpc("eth_getStorageAt", [vault, "0x0", tag(block)]), 16) >> 146 & (1 << 64) - 1
    return (x >> 8) << (x & 255)


def eth_price(block="latest"):
    raw = rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, tag(block)])
    return 1e12 / (int(raw[2:66], 16) / 2 ** 96) ** 2


# ---------- 大きさと売り道 ----------

def erc(t):
    return WETH if t == NATIVE else t


def load_pools(vaults):
    """使いそうな組のプールを 1 回で全部聞く → {"売り場-手数料-小さい番地-大きい番地": プール}。"""
    toks = sorted({erc(t) for v in vaults for t in v[1:3]} | set(MIDS))
    keys = [(n, f, a, b) for i, a in enumerate(toks) for b in toks[i + 1:] if {a, b} & set(MIDS) for n, fs in VENUES.items() for f in fs]
    out = {}
    for k in range(0, len(keys), 200):
        part = keys[k:k + 200]
        r = multi([(V3_FACTORY, sel("getPool(address,address,uint24)") + pad(a) + pad(b) + f.to_bytes(32, "big")) for _, f, a, b in part])
        for (n, f, a, b), (ok, d) in zip(part, r):
            if ok and int.from_bytes(d[-20:], "big"):
                out[f"{n}-{f}-{a}-{b}"] = "0x" + d[-20:].hex()
    return out


def pool_of(pools, n, f, a, b):
    return pools.get(f"{n}-{f}-{min(a, b)}-{max(a, b)}")


def paths(a, b, pools):
    """a → b の候補（プールがあるものだけ）。[(売り場, 手数料, 次の通貨), …] の並び。1 つの道は 1 つの売り場で通す（見積もりの契約が売り場ごとなので）。"""
    if a == b:
        return [()]
    out = []
    for n, fs in VENUES.items():
        out += [((n, f, b),) for f in fs if pool_of(pools, n, f, a, b)]
        out += [((n, f, m), (n, g, b)) for m in MIDS if m not in (a, b)
                for f in fs if pool_of(pools, n, f, a, m) for g in fs if pool_of(pools, n, g, m, b)]
    return out


def packed(a, path):
    out = bytes.fromhex(a[2:])
    for _, f, t in path:
        out += f.to_bytes(3, "big") + bytes.fromhex(t[2:])
    return out


def quote_best(pools, a, b, amounts, block="latest"):
    """額ごとに、いちばん多く受け取れる道 → [(受け取り, 道) か None]。"""
    if a == b:
        return [(x, ()) for x in amounts]
    ps = paths(a, b, pools)
    if not ps:
        return [None] * len(amounts)

    def ask_all(pairs):
        r = multi([(QUOTER, S_QUOTE + encode(["bytes", "uint256"], [packed(a, p), x])) for x, p in pairs], block)
        got = {}
        for (x, p), (ok, d) in zip(pairs, r):
            if ok and len(d) >= 32:
                got.setdefault(x, []).append((int.from_bytes(d[:32], "big"), p))
        return {x: sorted(g, reverse=True) for x, g in got.items()}

    # いちばん大きい額と小さい額だけ全部の道を聞き、間の額はその上位の道だけにする（呼び出しを 6 回 → 3 回）
    best, ends = {}, sorted({amounts[0], amounts[-1]})
    for got in POOL.map(lambda x: ask_all([(x, p) for p in ps]), ends):
        best.update(got)
    top = list(dict.fromkeys(p for x in ends for _, p in best.get(x, [])[:4])) or ps[:4]
    mid = [x for x in dict.fromkeys(amounts) if x not in ends]
    if mid:
        best.update(ask_all([(x, p) for x in mid for p in top]))
    return [best[x][0] if best.get(x) else None for x in amounts]


def quote_buy(pools, fl, debt, wants, block="latest"):
    """返す通貨を wants ずつ買う案 → [(渡す額, 届く額, 道) か None]。渡す額は逆向きの見積もりで決め、道は買う向きの見積もりで選ぶ
    （逆向きだけで選ぶと、買いたい通貨がほとんど無いプールに当たって取り消しになる。12-25 に GHO の金庫で見つけた）。"""
    back = quote_best(pools, debt, fl, wants, block)
    costs = [q[0] if q else 0 for q in back]
    if not any(costs):
        return [None] * len(wants)
    out = []
    for x, c, q in zip(wants, costs, quote_best(pools, fl, debt, [c or 1 for c in costs], block)):
        if not c or not q or not q[0]:
            out.append(None)
            continue
        part = min(1.0, x / q[0]) * 0.999      # 要る額より少しだけ少なく買う。余らせない
        out.append((int(c * part), int(q[0] * part), q[1]))
    return out


def hops(a, path, pools):
    """売り道 → [(プール, 渡す通貨, 受け取る通貨)]。"""
    out = []
    for n, f, t in path:
        out.append((pool_of(pools, n, f, a, t), a, t))
        a = t
    return out


def usd(tok, amt, eth_usd):
    return amt / 10 ** CASH[tok] * (eth_usd if tok == WETH else 1.0)


def debt_usd(v, amt, eth_usd):
    """返す額のだいたいのドル。小さい残りを外す目安だけ。分からない通貨は大きめに見て外さない。"""
    d = erc(v[2])
    x = amt / 10 ** v[4]
    if v[4] == 8:                              # WBTC・cbBTC など
        return x * eth_usd * 30
    return x * eth_usd if d == WETH or (x < 1 and d not in CASH) else x


def plan(state, v, avail, eth_usd, block="latest"):
    """大きさごとの案 → [(見込みの利益ドル, 借りる通貨, 借りる額, 入りの段, 出の段, 返す額)]。良い順。"""
    debt, col, pools = erc(v[2]), erc(v[1]), state["pools"]
    sizes = [int(avail * s) for s in SHARES]
    r = multi([(v[0], ask(x)) for x in sizes], block)
    got = [answer(b) for _, b in r]
    rows = [(x, g[0]) for x, g in zip(sizes, got) if g and g[1] and g[0]]
    if not rows:
        return []
    out = []
    for fl in ([debt] if debt in CASH else [USDC, WETH, USDT]):
        sell = ROUTE_POOL.submit(quote_best, pools, col, fl, [c for _, c in rows], block)
        out.append((fl, sell, None if fl == debt else ROUTE_POOL.submit(quote_buy, pools, fl, debt, [x for x, _ in rows], block)))
    plans = []
    for fl, sell, buy in out:
        for k, ((x, _), b) in enumerate(zip(rows, sell.result())):
            if not b:
                continue
            cost, share, rin = x, 1.0, []
            if buy:
                if not buy.result()[k]:
                    continue
                cost, got, path = buy.result()[k]
                share, rin = min(1.0, got / x), hops(fl, path, pools)      # 買えた分だけ返せて、担保もその割合で届く
            if cost > 0:
                plans.append((usd(fl, int(b[0] * share) - cost, eth_usd), fl, cost, rin, hops(col, b[1], pools), x))
    return sorted(plans, key=lambda o: -o[0])


def enc(sig, *args):
    """関数の書き方と引数 → calldata（引数に構造体の並びが無いものだけ）。"""
    return sel(sig) + encode(sig[sig.index("(") + 1:-1].split(","), list(args))


def sell(route, me):
    """段ごとに、持っている分の全部を次の通貨に替える手順（代金は呼び返しの中で契約が払う）。"""
    return [(p, p, a, 68, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, a < b, 1, SQRT_MIN if a < b else SQRT_MAX, b""]))
            for p, a, b in route]


def native_debt(v, amt, me):
    """返す通貨が ETH の金庫：WETH を Settler に渡し、同じ取引の中で ETH にして清算に払う。担保は金庫から契約へ直に届く。
    BASIC(残高を使う通貨, 残高の何割か, 呼ぶ先, 額を書く位置, 中身)。ほどくのは渡した額だけ（Settler に残っている他人の WETH には触らない）。
    金庫が返す余り（数 wei）は Settler に捨てる。余りが大きければ借りた分を返せず、全部取り消しになる。"""
    act = lambda tok, part, to, pos, data: sel("BASIC(address,uint256,address,uint256,bytes)") + encode(  # noqa: E731
        ["address", "uint256", "address", "uint256", "bytes"], [tok, part, to, pos, data])
    acts = [act(ZERO, 0, WETH, 0, enc("withdraw(uint256)", amt)),
            act(NATIVE, SETTLER_ALL, v[0], 4, S_LIQ + encode(["uint256", "uint256", "address", "bool"], [0, 0, me, True]))]
    return [(WETH, ZERO, ZERO, 0, enc("transfer(address,uint256)", SETTLER, amt)),
            (SETTLER, ZERO, ZERO, 0, sel("execute((address,address,uint256),bytes[],bytes32)") + encode(
                ["(address,address,uint256)", "bytes[]", "bytes32"], [(ZERO, ZERO, 0), acts, bytes(32)]))]


def run_data(v, p, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。me＝実行契約の番地。
    Morpho から fl を借りる → 返す通貨に替える → 手元の全部で清算 → 担保を fl に売る → 返す。残りが利益。"""
    _, fl, amt, rin, rout, owe = p
    debt, col = erc(v[2]), erc(v[1])
    st = sell(rin, me)
    if v[2] == NATIVE:
        st += native_debt(v, amt, me)           # 借りるのは必ず WETH（plan）なので、額は決まっている
    else:
        st += [(debt, ZERO, debt, 36, enc("approve(address,uint256)", v[0], 0)),
               (v[0], ZERO, debt, 4, S_LIQ + encode(["uint256", "uint256", "address", "bool"], [0, 0, WRAPPER if v[1] == NATIVE else me, True])),
               (debt, ZERO, ZERO, 0, enc("approve(address,uint256)", v[0], 0))]      # 金庫は数 wei 少なく引き取ることがある。承認を残さない
        if v[1] == NATIVE:                     # 0x0b ＝ WRAP_ETH(受け取り先, 2**255 ＝ 今ある全部)
            st.append((WRAPPER, ZERO, ZERO, 0, sel("execute(bytes,bytes[])") + encode(
                ["bytes", "bytes[]"], [b"\x0b", [encode(["address", "uint256"], [me, 1 << 255])]])))
        if debt not in CASH and debt not in SELF_SKIP:
            # 買った通貨の端数（100 万分の 1 まで）は捨て、換金できないものを残さない。自分への承認を上限に使い、それより多く余れば取り消し
            st += [(debt, ZERO, ZERO, 0, enc("approve(address,uint256)", me, owe // 10 ** 6)),
                   (debt, ZERO, debt, 68, enc("transferFrom(address,address,uint256)", me, DEAD, 0))]
    st += sell(rout, me)
    if col not in CASH:                        # 売れ残った担保があれば取り消し（自分への承認は 0。余りが 0 なら何も起きない）
        st.append((col, ZERO, col, 68, enc("transferFrom(address,address,uint256)", me, me, 0)))
    flash = (MORPHO, MORPHO, ZERO, 0, enc("flashLoan(address,uint256,bytes)", fl, amt, encode(["address", STEP + "[]"], [fl, st])))
    sweep = sorted(({debt, col} | {b for _, _, b in rin + rout}) - {fl})
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [[flash], fl, min_profit, sweep])


def simulate(v, p, eth_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。最低利益を届かない額にして呼び、NoProfit に出る額を儲けとして読む。ほかの取り消しは例外のまま。"""
    fl, amt = p[1:3]
    tx, over = {"from": DRY_OWNER, "to": DRY_ADDR, "gas": hex(SIM_GAS)}, {DRY_ADDR: {"code": RUNTIME}}
    est = GAS_POOL.submit(rpc, "eth_estimateGas", [dict(tx, data="0x" + run_data(v, p, 1).hex()), tag(block), over], 30)
    try:
        rpc("eth_call", [dict(tx, data="0x" + run_data(v, p, 2 ** 200).hex()), tag(block), over], 30)
        raise RuntimeError("届かない最低利益なのに取り消されなかった")
    except RpcError as e:
        kind, profit = why_of(e)
        if kind != "profit":
            raise
    row = {"vault": v[0], "flash": fl, "amount": amt, "profit_raw": profit, "profit_usd": round(usd(fl, profit, eth_usd), 4)}
    try:
        gas = int(est.result(), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / E18 * eth_usd
    row.update({"gas": gas, "gas_usd": round(cost, 4), "net_usd": round(row["profit_usd"] - cost, 4)})
    return row


def min_profit_for(row):
    """本番の最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方。見込みは超えない（1 以上）。"""
    p = row["profit_raw"]
    return max(1, min(p, max(p // 2, int(1.5 * row["gas_usd"] / max(row["profit_usd"], 1e-9) * p))))


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def best_of(state, res, v, avail, eth_usd, gas_price, block="latest"):
    """案を良い順に 3 つまで動かし、純益がいちばん大きいもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    why, best = "no_route", None
    plans = plan(state, v, avail, eth_usd, block)
    if plans and plans[0][0] <= 0:
        return None, "sim_negative"            # 見積もりでもう赤字。試算の呼び出しを使わない（値下がりの底ではほとんどがこれ）
    good, limited = [p for p in plans if p[0] > 0], False
    for part in (good[:3], good[3:6]):         # 引き出せる担保の上限に当たったときだけ、残りの（小さい）額も試す
        for p, f in [(p, POOL.submit(simulate, v, p, eth_usd, gas_price, block)) for p in part]:
            try:
                row = f.result()
            except RpcError as e:
                why, info = why_of(e)
                seen = res.setdefault("reverts", {})
                seen[info] = seen.get(info, 0) + 1
                if info.endswith(LIMIT.hex()):
                    limited = True
                    res["limit_hit"] = res.get("limit_hit", 0) + 1
                continue
            if best is None or row["net_usd"] > best[0]["net_usd"]:
                best = (row, p)
        if best or not limited:
            break
    return best or (None, why)


# ---------- 相手と見比べる ----------

def study(state, res, head, eth_usd):
    """取られた清算を読む。1 つ前のブロックの状態で再現し、先に見えていたかを残す。"""
    tip = head - 1
    state.setdefault("fwd", max(0, tip - 900))
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], 30) or []
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        fail(res, k, "logs:" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
    state["fwd"] = to + 1
    known = {v[0]: v for v in state["vaults"]}
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    done = 0
    for lg in logs:
        a, blk = lg["address"].lower(), int(lg["blockNumber"], 16)
        d = lg["data"][2:]
        if len(d) < 256:                       # 12-27：出来事の名前だけで集めるので、知らない契約の短いログも混ざる（前はここで落ち、この範囲の残りの清算が記録から消えた）
            rep["bad_log"] = rep.get("bad_log", 0) + 1
            continue
        row = {"block": blk, "tx": lg["transactionHash"], "vault": a[:10], "by": "0x" + d[24:32], "debt_raw": int(d[128:192], 16)}
        if a not in known:
            row["result"] = "other_type"       # 配合の持ち分を扱う型。この契約では取れない
        else:
            seen = [e for e in state.get("episodes", []) if e["vault"] == a and e["block"] < blk <= e.get("gone_block", blk) + 1]
            k = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
            cum[k] += 1
            row["race"] = k
            if k == "lost_race":
                fail(res, "race_lost")
            done += 1
            if done > REPLAY_MAX:              # 値下がりの日に、再現だけで次のブロックを逃さないように
                rep["not_replayed"] = rep.get("not_replayed", 0) + 1
                continue
            try:
                op = [o for o in look([known[a]], blk - 1)]
                if not op:
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ取れなかった
                else:
                    base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                    r, why = best_of(state, res, known[a], op[0][2], eth_usd, base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row.update({"net_usd": r["net_usd"], "gas": r["gas"]})
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。"""
    t0 = time.time()
    opens = look(state["vaults"])
    eps = state.setdefault("episodes", [])
    now = {v[0] for v, _, _ in opens}
    for e in eps:
        if "gone_block" not in e and e["vault"] not in now:
            e["gone_block"] = head
    eth_usd = res.get("eth_usd") or eth_price()
    res["eth_usd"] = round(eth_usd, 2)
    big = [(v, c, d) for v, c, d in opens if debt_usd(v, d, eth_usd) >= MIN_DEBT_USD]
    res.update({"head": head, "open_now": len(opens), "big_now": len(big)})
    blocked, positive = [], 0
    gas_price = None
    for v, _, d in sorted(big, key=lambda x: -debt_usd(x[0], x[2], eth_usd)):      # 大きい金庫から
        ask_gas = None if gas_price else POOL.submit(rpc, "eth_gasPrice", [])
        tot = total_borrow(v[0])
        room = min(d, tot * 98 // 100)         # 合計を超えて返そうとすると金庫が断る
        if debt_usd(v, room, eth_usd) < MIN_DEBT_USD:
            blocked.append({"vault": v[0], "debt_raw": str(d), "total_borrow_raw": str(tot)})
            continue
        gas_price = gas_price or int(ask_gas.result(), 16)
        res["opportunities"] += 1
        row, p = best_of(state, res, v, room, eth_usd, gas_price)
        if row is None:
            fail(res, p)
            continue
        res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        ep = next((e for e in eps if e["vault"] == v[0] and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            me = executor()
            if me:                             # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Fluid の清算 {v[0][:10]} 純益 {row['net_usd']:.2f} ドル",
                                                      "data": "0x" + run_data(v, p, min_profit_for(row), me).hex()})
            if ep and me:
                ep.update({"sent_net": row["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える。依頼を出せなかった間は「送った」と書かない（12-27：番地が届いたらすぐ 1 回目を出す）
            eps.append({"vault": v[0], "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"] if me else 0.0, "sent_block": head if me else 0})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not big:
        fail(res, "no_opportunity")
    elif len(blocked) == len(big):
        fail(res, "same_state")
    state["episodes"] = eps[-40:]
    res.update({"blocked": blocked[:5], "sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if "vaults" not in state or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        state["vaults"], state["n_all"] = list_vaults()
        state["pools"] = load_pools(state["vaults"])
        state["list_t"] = t0
    res.update({"vaults": len(state["vaults"]), "vaults_all": state["n_all"], "looks": 0})
    while True:
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents"):
            break                              # 依頼が出たら、すぐ送る係に渡す
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(0.5)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        study(state, res, head, res["eth_usd"])
    res.update({"race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner の所に DRY_OWNER を埋めたもの）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea2646970667358221220397233541ee774a73ac8b2e453c1083b02ba0fb3e65e45751e2af7b30b9b53b864736f6c63430008180033"
