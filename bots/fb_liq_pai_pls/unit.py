"""fb_liq_pai_pls：PulseChain の PAI（Maker 型のステーブル）の、割れた口座の清算を始めて（報酬つき）、同じ取引で競売の担保を買い、池で売って返す。元手なし・1 取引。paper。

作り手：earner-fable-pc（2026-12-25）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
まねた相手（notes/earners/2026-12-25-pls-pai-maker-auction.md。受領書は 12-25 21:31 JST に公開 RPC で読んだ）：
  0x107ba5e1f72f59ab5a88b1142a2972b95f28b644：Dog.bark で清算を始め、報酬 15.67 PAI（0x54051a98419b7f4dc8cf7df639022d13675af8dadb9032299203f05d194f3a0b、ブロック 28309049）。
  0xf22646d6afec57f10c7aafbd4998322e4f5a254d（契約 0x479b58be399ab739a7a4315471ba08c4e4c39212）：次のブロックで Clipper.take。378,983.9 pDAI を 119,403,492 WPLS で売り、
    566.907 PAI を 84,327,297 WPLS で買って払い、+35,076,195 WPLS（1 WPLS 0.00000512 ドルで 約 180 ドル）。ガス 100,824 PLS（0xf0729681e96fa653589c3bba56899a4cc5b60916e538d5f03b9ec4d509507255、28309050）。
  違い：相手は始めるのと買うのを別の取引・別の口座でする。こちらは PAI を PAI/WPLS の池から先に借り、1 取引で両方をする。
期待値：1 回 約 100〜200 ドル（相手の実例は 1 件だけ読んだ）× 競売は全種類の合計で 37 回（Clipper の kicks。2025 年の開始から）＝ 月に 1〜2 回の見込み。勝率は不明。
うまくいっている印：nearest の drop_pct が毎回出る。rehearsal（割れたと仮定した予行）の result が sim_ok・profit_pls がプラス。
だめな印：rehearsal が sim_revert。kicks が増えたのに依頼が 0（race_cum の lost_race）。seen_debt_pct が小さいまま（借り手を知らない）。
待っている出来事：pDAI・HEX・eHEX の係の値段が 約 23% 下がる（いちばん大きい口座 0x7e086d06… の使用率は 12-25 21:41 で 0.76〜0.77）。最後に起きた日時とブロック：12-15 ごろ、28309049。次に起きうる時刻：不定。
一度きり：いいえ。
正直な限界：
  - 相手は次のブロックで取る（始めた人と買った人は同じ仲間とみられるが未確認）。こちらは 30 秒おきなので、始まった競売には遅れる見込み。勝てるのは、割れた口座を先に始めた時。
  - PAI の池は小さい（PAI 約 3,500 枚）。大きい競売は少しずつ買うのがいちばん残る（額は毎回計算で決める）。
  - 予行は「値段は今のまま・割れた線だけ動かす」。本当に値下がりした日の池の値段ではない。
  - 借り手の一覧はブロック 25,833,000〜27,233,000 が未読（公開ノードが返さなかった）。少しずつさかのぼって埋める。INC・WPLS・PLSX の担保は出入口の契約を確かめていないので扱わない。
やること（30 秒ごと）：
  1. 借り手の印（Frob）を読み足し、全員の借金・担保と、係の値段を読む。
  2. 開いている競売（要れば redo でやり直し）と、割れた口座（要れば poke で値段を更新）を、買う量を計算して本番と同じ取引で試算する。
     手順：池から PAI を借りる →（中で）poke・bark → PAI を Vat へ → take → 担保を引き出す → 売る → WPLS で池に返す。WPLS の増分が足りなければ取り消し。
  3. ガス後プラスなら依頼を出す。割れていない間は 30 分に 1 回の予行だけ。
割り込みはしない。未確定の取引は見ない。値段の係を自分で動かさない（poke は、係の今の値段を Vat に写すだけの公開の関数）。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_pai_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

VAT = "0x16ca93f2f65d5495c874109fff38d11d39850b67"
DOG = "0xaa89d1c41c12ebd230226907025472dbd687f1b8"
SPOT = "0x5113111a6b9dbeb84707c0d596cca11ae4ee8196"       # Spotter（poke・par・ilks）
PAI = "0xc40c58afff0a8908c392a752f4951eff381aa0b2"
PAI_JOIN = "0x3fa88872368b9bfea50c35b35fff55c425c8ac53"   # PAI を Vat の残高に入れる口
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"
PROFIT = WPLS                                             # 利益を数える通貨（ガスの通貨と同じ単位。送る係の「換金できるお金」）
PAI_PAIR = "0xeaaea0bad78d361d416609f7e203cdd6593b2621"   # PulseX の PAI/WPLS（token0 ＝ WPLS）。先に PAI を借りて、後で WPLS で払う
PLS_PIP = "0x947b8995679777abe117d6f1648d3456abe2b79a"    # WPLS のドルの値段の係（値段を読むだけ）
FACTORIES = (("0x1715a3e4a142d8b698131108995174f37aeba10d", "0x98bf93ebf5c380c0e6ae8e192a7e2ae08edacc02"),   # PulseX v1（工場, ルーター）
             ("0x29ea7545def87022badc76323f373ea1e707c523", "0x165c3410fc91ef562c50559f7d2289febed552d9"))   # PulseX v2
# 担保の種類：Clipper・担保の出入口・トークン・桁（12-25 に Dog.ilks・出入口の ilk()/gem()/dec() で確かめた）
ILKS = {"pDAI-A": {"clip": "0x733cf010d12332841f962a8aa4326d8d4dcc87fa", "join": "0x107b1a8de51092c98111f7094a559b7ea3bb1dc3", "gem": "0x6b175474e89094c44da98b954eedeac495271d0f", "dec": 18},
        "HEX-A": {"clip": "0xe6df6c6f0fb9089c7a29e4f7bd82def1705b119d", "join": "0x52e6bee2bfaf72df717fc333998975f05bf4e993", "gem": "0x2b591e99afe9f32eaa6214f7b7629768c40eeb39", "dec": 8},
        "eHEX-A": {"clip": "0xc29a8e0dd121f1f294c27ba6e9ff9670162ada8b", "join": "0xade2ab1b4f2294468608084ef9e4588b8328b787", "gem": "0x57fde0a71132198bbec939b98976993d8d89d225", "dec": 8}}
SEED = {"pDAI-A": ("0x05ef34eb1db5f9796ff6d6e4488009c1ca92ccab", "0x107ba5e1f72f59ab5a88b1142a2972b95f28b644", "0x7e086d06ebe6102a52e8145a8e35edd3616e9031", "0xace1ad4fe615644a3ffcfdc1c89936226804f3f9", "0xc71f80cdc82e99068e0d5032e35c01d581094498"), "HEX-A": ("0x7e086d06ebe6102a52e8145a8e35edd3616e9031",), "eHEX-A": ("0x7e086d06ebe6102a52e8145a8e35edd3616e9031",)}
GAP = (25_833_000, 27_233_000)       # 借り手の印を読めていないブロック（後ろから少しずつ埋める）
SCAN_FROM = 28_397_300
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MODELS = ("0x107ba5e1f72f59ab5a88b1142a2972b95f28b644", "0xf22646d6afec57f10c7aafbd4998322e4f5a254d")    # まねた相手

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"   # 仮の置き場所（試算はいつもここ。本番の番地は依頼を作る時だけ使う）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18, RAY = 10 ** 18, 10 ** 27
FEE_NUM, FEE_DEN = 9971, 10000       # PulseX の手数料 0.29%（相手の受領書の額と一致）
PARTS = 24                           # 買う量の候補の数
CHUNK = 5000                         # 1 回に読む印の幅
REHEARSE_EVERY_SEC = 1800
INTENT_AGAIN_SEC = 60
FAR = 10 ** 11                       # 期限（ルーター）
GAS_FALLBACK = 1_500_000
SIM_GAS = 8_000_000
MIN_NET_USD = 0.5
MAX_UINT = 2 ** 256 - 1

SESSION = requests.Session()
_SEL = {}


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    if sig not in _SEL:
        _SEL[sig] = kec(sig.encode())[:4]
    return _SEL[sig]


def cd(sig, *a):
    t = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(t.split(","), list(a)) if t else b"")


STEP_T = "(address,address,address,uint256,bytes)[]"
S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
RUN_TYPES = [STEP_T, "address", "uint256", "address[]"]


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


def read_many(calls):
    """まとめて読む。→ [bytes か None]"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, "latest"])
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    m = str(e).lower()
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。1 番目の手順の中で全部が起きるので、いつも protocol。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] == "0x" + E_STEP.hex():
        try:
            i, _ = decode(["uint256", "bytes"], bytes.fromhex(d[10:]))
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "StepFailed:?"
        return ("sim_revert_protocol" if i == 0 else "sim_revert_route"), f"step{i}"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def ilk32(name):
    return name.encode().ljust(32, b"\0")


def out_of(x, rin, rout):
    """PulseX の売り：x を入れて出る額。"""
    return x * FEE_NUM * rout // (rin * FEE_DEN + x * FEE_NUM) if rin and rout else 0


def in_for(y, rin, rout):
    """PulseX の買い：y を出すのに要る額（切り上げ）。出せない額なら None。"""
    return rin * y * FEE_DEN // ((rout - y) * FEE_NUM) + 1 if 0 < y < rout else None


def usage(urn, m, spot=None):
    """使用率＝借金 ÷ 借りてよい上限。1 を超えると割れている。"""
    cap = urn["ink"] * (spot or m["spot"])
    return urn["art"] * m["rate"] / cap if cap else 9.0


def bark_plan(urn, m):
    """Dog.bark が作る競売（額の上限 hole・端数 dust の決まりも同じに）。→ {tab, lot, reward} か None（作れない）。"""
    room = min(m["Hole"] - m["Dirt"], m["hole"] - m["dirt"])
    if room <= 0 or not urn["art"]:
        return None
    dart = min(urn["art"], room * E18 // m["rate"] // m["chop"])
    if urn["art"] > dart:
        if (urn["art"] - dart) * m["rate"] < m["dust"]:
            dart = urn["art"]
        elif dart * m["rate"] < m["dust"]:
            return None
    dink = urn["ink"] * dart // urn["art"]
    if not dart or not dink:
        return None
    tab = dart * m["rate"] * m["chop"] // E18
    return {"tab": tab, "lot": dink, "reward": reward(tab, m)}


def reward(tab, m):
    """始めた人・やり直した人への報酬（Vat の中の PAI、45 桁）。"""
    return m["tip"] + tab * m["chip"] // E18


def slices(tab, lot, price, chost, dec, fresh):
    """買える量の候補。Clipper は残りの借金が chost 未満になる買い方を断る（か量を変える）ので、それを避ける。
    fresh＝同じ取引で始めた競売（値段が動かない）だけ、全部を買い切る量も入れる。"""
    unit, full, got = 10 ** (18 - dec), min(lot, tab // price), set()
    for n in range(1, PARTS + 1):
        a = full * n // PARTS // unit * unit
        if a and (tab - a * price >= chost * 21 // 20 or (a == lot and a * price <= tab)):
            got.add(a)
    if fresh and unit == 1 and full:
        got.add(full)
    return sorted(got)


def best_slice(cands, price, tab, rew, pool, pai):
    """量ごとに「担保を売った WPLS − 借りた PAI の代金」を計算し、いちばん残るもの。→ {amt, x, due, est} か None。"""
    best = None
    for a in cands:
        owe = min(a * price, tab)
        x = max(1, -(-(owe - rew) // RAY))                    # 報酬の分は借りなくてよい
        due = in_for(x, pai["wpls"], pai["pai"])
        if due is None:
            continue
        est = out_of(a // 10 ** (18 - pool["dec"]), pool["gem"], pool["wpls"]) - due
        if best is None or est > best["est"]:
            best = {"amt": a, "x": x, "due": due, "est": est}
    return best


def steps_for(job, me):
    """job：{ilk, clip の番号 id, kind(bark/redo/take), urn, poke, amt, x, due, price, router}。池から PAI を借り、その中で全部をして WPLS で返す。"""
    c, i = ILKS[job["ilk"]], ilk32(job["ilk"])
    inner = []
    if job.get("poke"):
        inner.append((SPOT, ZERO, ZERO, 0, cd("poke(bytes32)", i)))
    if job["kind"] == "bark":
        inner.append((DOG, ZERO, ZERO, 0, cd("bark(bytes32,address,address)", i, job["urn"], me)))
    if job["kind"] == "redo":
        inner.append((c["clip"], ZERO, ZERO, 0, cd("redo(uint256,address)", job["id"], me)))
    inner += [(PAI, ZERO, ZERO, 0, cd("approve(address,uint256)", PAI_JOIN, job["x"])),
              (PAI_JOIN, ZERO, ZERO, 0, cd("join(address,uint256)", me, job["x"])),
              (VAT, ZERO, ZERO, 0, cd("hope(address)", c["clip"])),
              (c["clip"], ZERO, ZERO, 0, cd("take(uint256,uint256,uint256,address,bytes)", job["id"], job["amt"], job["price"], me, b"")),
              (VAT, ZERO, ZERO, 0, cd("nope(address)", c["clip"])),
              (c["join"], ZERO, ZERO, 0, cd("exit(address,uint256)", me, job["amt"] // 10 ** (18 - c["dec"]))),
              (c["gem"], ZERO, c["gem"], 36, cd("approve(address,uint256)", job["router"], 0)),
              (job["router"], ZERO, c["gem"], 4, cd("swapExactTokensForTokensSupportingFeeOnTransferTokens(uint256,uint256,address[],address,uint256)", 0, 0, [c["gem"], WPLS], me, FAR)),
              (WPLS, ZERO, ZERO, 0, cd("transfer(address,uint256)", PAI_PAIR, job["due"]))]
    return [(PAI_PAIR, PAI_PAIR, ZERO, 0, cd("swap(uint256,uint256,address,bytes)", 0, job["x"], me, encode([STEP_T], [inner])))]


def run_data(job, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。"""
    return S_RUN + encode(RUN_TYPES, [steps_for(job, me), PROFIT, min_profit, sorted((PAI, ILKS[job["ilk"]]["gem"]))])


def spot_slot(name):
    """Vat の ilks[ilk].spot の置き場所（ilks は 3 番目の表・spot は 3 つ目の値。12-25 に eth_getStorageAt で確かめた）。予行だけで使う。"""
    return "0x%064x" % (int.from_bytes(kec(ilk32(name) + (2).to_bytes(32, "big")), "big") + 2)


def dry_override(ilk=None, spot=None):
    """共有の契約を仮の番地に置く state override。spot を渡すと、その担保の「割れる線」だけを仮に動かす（予行）。"""
    ov = {DRY_ADDR: {"code": RUNTIME}}
    if spot:
        ov[VAT] = {"stateDiff": {spot_slot(ilk): "0x%064x" % spot}}
    return ov


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に届かなければ None（依頼を出さない）。"""
    low = cost * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 読む ----------

T_FROB = "0x" + kec(b"Frob(bytes32,address,address,address,int256,int256)").hex()
T_FORK = "0x" + kec(b"Fork(bytes32,address,address,int256,int256)").hex()


def note_urns(state, logs):
    names = {"0x" + ilk32(n).hex(): n for n in ILKS}
    for lg in logs:
        n = names.get(lg["topics"][1])
        if n:
            for t in lg["topics"][2:4] if lg["topics"][0] == T_FORK else lg["topics"][2:3]:
                a = "0x" + t[-40:]
                if a not in state["urns"][n]:
                    state["urns"][n].append(a)


def scan(state, head, res):
    """新しい借り手（前へ）と、読めていなかった区間（後ろへ）を 1 回に 1 区間ずつ。読めなければ進めない。"""
    lo, hi = state["fwd"] + 1, min(head, state["fwd"] + CHUNK)
    jobs = [("fwd", lo, hi)] if hi >= lo else []
    if state["back"] > GAP[0]:
        jobs.append(("back", max(GAP[0], state["back"] - CHUNK), state["back"] - 1))
    for k, a, b in jobs:
        try:
            logs = rpc("eth_getLogs", [{"address": VAT, "topics": [[T_FROB, T_FORK]], "fromBlock": hex(a), "toBlock": hex(b)}])
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_range", f"{k}:{e}")
            continue
        note_urns(state, logs)
        state[k] = b if k == "fwd" else a


def read_market(state):
    """種類ごとの線・値段・競売・借り手と、池の中身。→ {ilk: m}, PAI の池, WPLS のドル"""
    calls, lab = [], []

    def add(key, to, data):
        lab.append(key)
        calls.append((to, data))

    add(("Hole",), DOG, cd("Hole()"))
    add(("Dirt",), DOG, cd("Dirt()"))
    add(("par",), SPOT, cd("par()"))
    add(("pai",), PAI_PAIR, cd("getReserves()"))
    add(("usd",), PLS_PIP, cd("read()"))
    for n, c in ILKS.items():
        i = ilk32(n)
        add((n, "vat"), VAT, cd("ilks(bytes32)", i))
        add((n, "dog"), DOG, cd("ilks(bytes32)", i))
        add((n, "spot"), SPOT, cd("ilks(bytes32)", i))
        for s in ("tip", "chip", "buf", "chost", "kicks", "stopped", "list"):
            add((n, s), c["clip"], cd(s + "()"))
        for f, _ in FACTORIES:
            add((n, "pair", f), f, cd("getPair(address,address)", c["gem"], WPLS))
        for a in state["urns"][n]:
            add((n, "urn", a), VAT, cd("urns(bytes32,address)", i, a))
    got = dict(zip(lab, read_many(calls)))
    if any(got[(k,)] is None for k in ("Hole", "Dirt", "par", "pai", "usd")):
        raise RpcError({"message": "共通の値が読めない"})
    pai = {"wpls": word_int(got[("pai",)], 0), "pai": word_int(got[("pai",)], 1)}
    usd = word_int(got[("usd",)]) / E18
    more, lab2, out = [], [], {}
    for n, c in ILKS.items():
        if any(got[(n, s)] is None for s in ("vat", "dog", "spot", "tip", "chip", "buf", "chost", "kicks", "stopped", "list")):
            continue
        v, d, sp = got[(n, "vat")], got[(n, "dog")], got[(n, "spot")]
        out[n] = {"Art": word_int(v, 0), "rate": word_int(v, 1), "spot": word_int(v, 2), "dust": word_int(v, 4), "chop": word_int(d, 1), "hole": word_int(d, 2), "dirt": word_int(d, 3),
                  "Hole": word_int(got[("Hole",)]), "Dirt": word_int(got[("Dirt",)]), "mat": word_int(sp, 1), "active": list(decode(["uint256[]"], got[(n, "list")])[0]),
                  **{s: word_int(got[(n, s)]) for s in ("tip", "chip", "buf", "chost", "kicks", "stopped")},
                  "urns": [{"addr": a, "ink": word_int(got[(n, "urn", a)], 0), "art": word_int(got[(n, "urn", a)], 1)} for a in state["urns"][n] if got[(n, "urn", a)] and word_int(got[(n, "urn", a)], 1)]}
        more.append(("0x" + bytes(sp[12:32]).hex(), cd("read()")))
        lab2.append((n, "val"))
        for f, router in FACTORIES:
            p = got[(n, "pair", f)]
            if p and int.from_bytes(p, "big"):
                more.append(("0x" + p[12:32].hex(), cd("getReserves()")))
                lab2.append((n, "res", router))
        for x in out[n]["active"][:10]:
            more.append((c["clip"], cd("getStatus(uint256)", x)))
            lab2.append((n, "status", x))
    par = word_int(got[("par",)]) or RAY
    for key, r in zip(lab2, read_many(more) if more else []):
        m = out[key[0]]
        if r is None:
            continue
        if key[1] == "val":
            m["feed"] = word_int(r) * 10 ** 9 * RAY // par                  # Clipper・Spotter と同じ 27 桁の値段
            m["next_spot"] = m["feed"] * RAY // m["mat"]                    # poke した後の線
        elif key[1] == "res":
            g, w = word_int(r, 0), word_int(r, 1)                           # どの担保も番地が WPLS より小さい＝token0
            if w > m.get("pool", {}).get("wpls", 0):
                m["pool"] = {"gem": g, "wpls": w, "router": key[2], "dec": ILKS[key[0]]["dec"]}
        else:
            m.setdefault("sales", []).append({"id": key[2], "redo": bool(word_int(r, 0)), "price": word_int(r, 1), "lot": word_int(r, 2), "tab": word_int(r, 3)})
    return {n: m for n, m in out.items() if "feed" in m and "pool" in m}, pai, usd


def jobs_for(n, m, pai, force=None):
    """この担保で今できる仕事。force＝予行（この口座が割れたと仮定）。"""
    out, top = [], m["feed"] * m["buf"] // RAY
    if not force:
        for s in m.get("sales", []):
            fresh = s["redo"]
            b = best_slice(slices(s["tab"], s["lot"], top if fresh else s["price"], m["chost"], ILKS[n]["dec"], fresh), top if fresh else s["price"], s["tab"],
                           reward(s["tab"], m) if fresh and s["tab"] >= m["chost"] else 0, m["pool"], pai) if s["tab"] and s["lot"] and (top if fresh else s["price"]) else None
            if b:
                out.append({"ilk": n, "kind": "redo" if fresh else "take", "id": s["id"], "price": top if fresh else s["price"], "router": m["pool"]["router"], **b})
    line = min(m["spot"], m["next_spot"])
    for u in [force] if force else m["urns"]:
        if not force and usage(u, m, line) <= 1:
            continue
        p = bark_plan(u, m)
        b = best_slice(slices(p["tab"], p["lot"], top, m["chost"], ILKS[n]["dec"], True), top, p["tab"], p["reward"], m["pool"], pai) if p and top else None
        if b:
            out.append({"ilk": n, "kind": "bark", "id": m["kicks"] + 1, "urn": u["addr"], "poke": not force and usage(u, m) <= 1, "price": top, "router": m["pool"]["router"], **b})
    return out


def simulate(job, spot=None):
    """本番と同じ手順を仮の番地で動かす。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。→ WPLS の最小単位。取り消しは例外。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(job, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, "latest", dry_override(job["ilk"], spot)], 30)
    except RpcError as e:
        if e.data[:10] == "0x" + E_NOPROFIT.hex():
            return int(e.data[10:74], 16)
        raise
    raise RpcError({"message": "execution reverted", "data": "0x"})      # 通るはずが無い（最低利益が大きすぎる）


def gas_of(job, spot=None):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(job, 1).hex(), "gas": hex(SIM_GAS)}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override(job["ilk"], spot)]), 16), 0
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, 1


def rehearse(state, ms, pai, usd, now):
    """割れていない間の予行：いちばん大きい口座の「割れる線」だけを仮に動かし、手順が今の池で通るかを見る。依頼は出さない・成績に数えない。"""
    row = {"t": int(now)}
    cand = [(u["art"] * m["rate"], n, u) for n, m in ms.items() for u in m["urns"] if not m["stopped"]]
    if cand:
        _, n, u = max(cand, key=lambda x: x[0])
        m, spot = ms[n], None
        row.update({"ilk": n, "urn": u["addr"]})
        try:
            spot = u["art"] * m["rate"] // u["ink"] * 999 // 1000
            jobs = jobs_for(n, m, pai, force=u)
            if not jobs:
                row["result"] = "no_edge"
            else:
                got = simulate(jobs[0], spot)
                row.update({"result": "sim_ok", "profit_pls": got // E18, "usd": round(got / E18 * usd, 2), "est_pls": jobs[0]["est"] // E18, "buy_pai": jobs[0]["x"] // E18, "gas": gas_of(jobs[0], spot)[0]})
        except Exception as e:  # noqa: BLE001
            kind, name = classify_revert(e)
            row.update({"result": name, "kind": kind})
    state["rehearsal"], state["rehearse_t"] = row, now


def watch_kicks(state, ms, head, res):
    """競売が増えた：先にプラスを見ていた → won、見ていない → lost（自分が始めたかは番地では見ていない）。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    last = state.setdefault("kicks", {})
    for n, m in ms.items():
        for _ in range(min(5, m["kicks"] - last.get(n, m["kicks"]))):
            k = "won_race" if state.get("positive_block", {}).pop(n, None) else "lost_race"
            cum[k] += 1
            if k == "lost_race":
                fail(res, "race_lost")
            state["took"] = (state.get("took") or [])[-9:] + [{"ilk": n, "kind": k, "block": head}]
        last[n] = m["kicks"]
    res.update({"race_cum": cum, "took": (state.get("took") or [])[-3:], "kicks": dict(last)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    if "urns" not in state:
        state.update({"urns": {n: list(SEED.get(n, ())) for n in ILKS}, "fwd": SCAN_FROM, "back": GAP[1]})
    scan(state, head, res)
    ms, pai, usd = read_market(state)
    if len(ms) < len(ILKS):
        fail(res, "rpc_denied", "一部の担保が読めない")
    watch_kicks(state, ms, head, res)
    seen, total = sum(u["art"] * m["rate"] for m in ms.values() for u in m["urns"]), sum(m["Art"] * m["rate"] for m in ms.values())
    near = sorted(({"ilk": n, "urn": u["addr"], "debt_pai": round(u["art"] * m["rate"] / 1e45, 1), "drop_pct": round((1 - usage(u, m, m["next_spot"])) * 100, 2)}
                   for n, m in ms.items() for u in m["urns"]), key=lambda x: x["drop_pct"])
    res.update({"head": head, "sim_positive_now": 0, "executor": executor(), "nearest": near[:5], "seen_debt_pct": round(100 * seen / total, 1) if total else None,
                "auctions": sum(len(m["active"]) for m in ms.values()), "scan": {"fwd": state["fwd"], "back": state["back"]}, "n_urns": sum(map(len, state["urns"].values()))})
    jobs = sorted((j for n, m in ms.items() if m["stopped"] < 1 for j in jobs_for(n, m, pai)), key=lambda j: -j["est"])
    if not jobs:
        fail(res, "no_opportunity")
        if t0 - state.get("rehearse_t", 0) >= REHEARSE_EVERY_SEC:
            rehearse(state, ms, pai, usd, t0)
    gas_price = int(rpc("eth_gasPrice", []), 16) if jobs else 0
    for j in jobs[:3]:
        key = f"{j['ilk']}:{j.get('urn') or j['id']}"
        if key not in state.setdefault("seen_jobs", {}):          # 同じ機会は 1 回だけ数える
            state["seen_jobs"] = dict(list(state["seen_jobs"].items())[-50:] + [(key, {"block": head})])
            res["opportunities"] += 1
        row = {"job": key, "kind": j["kind"], "est_pls": j["est"] // E18}
        res.setdefault("candidates", []).append(row)
        if j["est"] <= 0:
            fail(res, "sim_negative")
            continue
        try:
            got = simulate(j)
        except Exception as e:  # noqa: BLE001
            kind, name = classify_revert(e)
            row.update({"result": name, "kind_fail": kind})
            fail(res, kind, name)
            continue
        gas, guess = gas_of(j)
        cost = gas * gas_price
        net = (got - cost) / E18 * usd
        row.update({"result": "sim_ok", "profit_pls": got // E18, "gas": gas, "gas_guess": guess, "net_usd": round(net, 4)})
        if net < MIN_NET_USD:
            fail(res, "sim_negative" if net <= 0 else "dust_skipped")
            continue
        res["sim_positive_now"] += 1
        w = state["seen_jobs"][key]
        # 本番の依頼。共有の契約がまだ無い間は、プラスを数えるだけで出さない。minProfit に届かなければ契約が取り消す
        me, mp = executor(), min_profit_for(got, cost)
        if me and mp and t0 - w.get("intent_t", 0) >= INTENT_AGAIN_SEC and "intents" not in res:
            w["intent_t"] = t0
            res["intents"] = [{"chain": CHAIN, "why": f"PAI の清算 {key[:20]} 純益 {net:.2f} ドル", "data": "0x" + run_data(j, mp, me).hex()}]
        state.setdefault("positive_block", {})[j["ilk"]] = head
        if not w.get("positive"):
            w["positive"] = head
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    res["rehearsal"] = state.get("rehearsal")
    res["sec"] = round(time.time() - t0, 2)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
