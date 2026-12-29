"""fb_liq_sio2_astr：Astar の SiO2（Aave v2 型の貸し借り）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。live/ は付けない（paper だけ）。
根拠：notes/coverage/type_by_chain.md の「Aave v2 型の清算」の「単位 無し」の行。まねた単位は bots/fb_liq_aave2_*（同じ型を別のチェーンへ）。
まねた相手（同じチェーン。直近 14 日 117 件・返済の合計 595 ドル。notes/ledger/astr-0x4df48b29.md）：0x3206e949…・0x1e43e741…・0x8b9cf4bb740c7f1518da2a3ba82204f26351302e
  0xb86911b5a5cd889b057e080147f53a276d8f96b867be0759f07e271cc28585cc（返済 39.48 → 担保 42.32 ドル、オラクルの値段）
期待値：1 件の残りは多くが 1 ASTR 前後（0.05 ドル未満）、見えた最大で 151.8 ASTR（約 0.55 ドル）。
うまくいっている印：nearest の 1 番目の健全度が 1 を割った回に opportunities と sim_positive_step が増える。race_cum に won_race が出る。
だめな印：last_takes に他人の清算が出たのに opportunities が 0（race_cum の lost_race だけが増える）。known（知っている借り手）が増えない。errors が毎回。
待っている出来事：ASTR・BTC の値動きで割れる口座。最後に起きた清算は 16028999（12-24 07:40 UTC）。
一度きり：いいえ
今の様子（12-24）：残りが 1 件 0.05 ドル未満なので live/ は付けない（paper で数だけ見る）。担保の nASTR・WBTC は、池の値段がオラクルより 8〜13% 低い。
しくみ：健全度が 1 未満の口座は、だれでも借金の半分までを代わりに返し、上乗せつきで担保を受け取れる（liquidationCall）。担保は預かり証の番地に残る現金の分しか受け取れない。
  1 取引：借金の通貨を借りる → 返して清算 → 担保を池で売る → 返す →（利益が現金でなければ）現金に替える。利益が最低額に届かなければ全部取り消し。
やること：借り手を読む → 割れていたら、担保・返済額・道を式で選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスの後プラスなら依頼（intents）を出す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_sio2_astr"
CHAIN = "astr"
RELAY = "http://127.0.0.1:8545/paper/astr"
MARKET = "Astar の SiO2"

POOL = "0x4df48b292c026f0340b60c582f58aa41e09ff0de"                 # LendingPool（12-24 に getReservesList・paused・オラクルを読んで確かめた）
WNATIVE = "0xaeaaf0e2c81af264101b9129c00f4440ccf0f720"              # ガス代の通貨をラップしたもの
USD_REF = ""                                                 # 空なら、オラクルの値段は USD_UNIT が 1 ドル
USD_UNIT = 10 ** 8
# 利益を残してよい通貨（ラップした native・WETH・USDC・USDT・DAI だけ）
CASH = (
    "0xaeaaf0e2c81af264101b9129c00f4440ccf0f720",  # WASTR
    "0x6a2d262d56735dba19dd70682b39f6be9a931d98",  # USDC
    "0x3795c36e7d12a8c252a20c5a7b455f7c57b60283",  # USDT
    "0x81ecac0d6be0550a00ff064a4f9dd2400585fe9c",  # WETH
    "0x6de33698e9e9b787e09d3bd7771ef63557e148bb",  # DAI
)
# 道の中継ぎ
MIDS = (
    "0xaeaaf0e2c81af264101b9129c00f4440ccf0f720",  # WASTR
    "0x6a2d262d56735dba19dd70682b39f6be9a931d98",  # USDC
)
# v2 型の DEX：(工場, ルーター, 手数料（100 万分率）)
V2 = (
    ("0xa9473608514457b4bf083f9045fa63ae5810a03e", "0xe915d2393a08a00c5a463053edd31bae2199b9e7", 3000),  # ArthSwap
)
# v3 型の DEX：(工場, getPool の 3 番目の型, 手数料か刻み)
V3 = (
)
# 借りる先（自分のプールの flashLoan はいつも候補に入る）
LENDERS = (
)
OWN_FLASH = "aave2"
L1_USD = 0.0
GAS_FALLBACK = 1200000
LOG_CHUNK = 10000
BACK_FLOOR = 16_000_000                                       # 古い Borrow をここまでさかのぼる（12-27：種を読む前の 12-22 05:30 UTC。種から起動までに借りた人も拾う。前はさかのぼらなかった）
# 借金のある口座（12-24 に読んだもの。0x を除いて続けて書く）。新しい借り手は Borrow のログで足す
SEEDS = (
    "0096445529dcc5f4779b2d19cd3f9bd926afb0c206dd52564b68dde77b4e9d4e0e5d325f9a86746d0a5c77cb55caf447420e1808d857ab02af6e15a10aac6fe840d4da1261f275562ae33d67ba6869ee"
    "0c2dfb74090a1aca1b3df3096c32f660913ec444100c2839a12fda269f07049bb324615816f0f44112d6db43c003c2054fc6e4063743c06e4a42aaf71350f912f00f09b8fbbfd71ac73a286c0cd814c6"
    "13fab80cd5b1cb123355cf9108532adf9acdf3ae1a0f6c6144270e53ad1cbf83c4c498b3ed64c9251ae94909005800da22e0eaa0e8f780329b7201fe1bf7e914da6dcd54905255de24c18d544387fb2c"
    "226638b77216223ab1f446b8b9bae9b465dcd656289a88952163e60e6cdf350d4777bc6f94ee74fe2ca93e7ad749cce50973c355ce4f3b7ea7f8e28c2d4a60397bdb8eb24ac22d0f0f6bbb226d63e650"
    "3214c284f678c238d2feb3db4cad19e8c1e33ee632e3df7bc12770fd56cf984ecfa50e4892ee00a334260c78845a1468e301bd49dd4b304e1f27ee9f347f802b782cbbc7afe2fcb65b08b13c318c504a"
    "3590e9fd31362c0f1a4df75ea638c528a24afa1136a16fba124765978fae7aabfc83b75d2cb84f7f3caf58f30dc00b7c0b687e5dcb790253fff350423ec3705d230cfc1f71e63ec8a97156971c5842eb"
    "3f8d1f4f2191717ac68c864127f22db2393ad2d7404e3caee6dd636cf4c812c11c761cd163b19397436f3549289105f0756874220d78ad9cf6e44c784711a2e8c4689b57def65a9e5fff88b1211872bd"
    "4a20fe464500ffee14ae46f4ca93cba25c933c504bbe0fd0bdec55e074c5e6ea9f4f627aff31e93a4e013bc8957f7deaa183a818495383bab8269adb4e608eee76812f19d5f4e3fe8eb1f2b1d7e47a2a"
    "4ffd0a59a26cb2aa76d403215e4cc2845c0539945782c61bac4d06249e2735389773585fa8ed75ee5c187c0a36bfd537a74c46d295e42d202f3739345d01c07701175b28591cd05135bf11c1a4f7e46c"
    "5d433b73ed2898e00e129ee87621af184bc002595f3fb3e30bbba5b93d73c99c398c3f9616b91bfa6036df4d883d1f401592620a4908c53b6d8b8d4f61f1963a7989330bc579430559a9ddcbd295fa91"
    "62274bfe1579c28420fbfa74ab0fcbfe9e03d1ed62b47b4458c760c67b49631265e6d10b6e59efcd661da4b08931ec3740825b2c5ac289efd5f187aa6dedac03850dc12f9f26cd32e15fa83959e35060"
    "6e8f169ec3783f76c7470a9374bc025698c95ae86ec10ee53adcac58967d66e0283dd2b21688bb597137310fe1311445164f6b4d57db33c0f4e29cea7b2b71a1e3536a21779a77227197994f75b69060"
    "7de84319633850bdabc557a1c61da9e926cb4ff08114c31cd93141dd6229553f622b85b06624957e81e2c4f63513e450c05326e4c7db47eeb35f270885ecf897ea3cf77adca27f45eef7ae8d34db96d1"
    "8936c15b41aa35a35c3660b50a82f16166bc98c08943e1e8b5810ab704c3035d96926dbd98404a518cf8e3d008adfe5d3e07da764280701e113fe4878e5aef578d6aefc0be4edb2be5c300e8207e1fef"
    "95f2196342551cf829ff9d9fa311caabdf55993b95fa59e85c431cda4ee612524e644c9dbff889009a0ce1b2c572ca66572d6dad44039615aa7bf0be9b4e53c0f8603dd55b129997f8dfcfc7dddbb8d6"
    "9d17b85899a4922fe464bfd1e858a5a4e87314e4a069f2204cab4862c861925ad40b113d158a5e2fa077b54582e5d05de3873b080ca9ed4b59acf015a28bb74c44d6ddcfd177a2aa6595f5822ed31626"
    "a5889d266d96b5df7dc6454b20e88c4b06f6b59ea675572caf1bc5a4656e9e918d2df0aeaddeb452ad2564b8c41e895b662226373345f48c864cc84fad485052b71f1c73ecee0e1c31551a1568c1afd1"
    "ad59b0238904d9d4141eab85150982d73caa4d1badc2a294ae1d08bd83b5817e498b41c48124bde9aeaf014cf88edc5d666077d7c017d19a44f74505af09bd99633424554ad0f475aa0ae0254164b898"
    "b108f1b1aaef8bff2d2bce5469631b9d250e44b7b29693e89500d138c7c22d83b5222307b03f3032b78eb4cea1dc564ffb8096e90e97fcdb8e073350b84bc54078e32733f7e421ae97e1c08ea1099b08"
    "c1409a0ed09a34113944a467debfb595baa2c5a2c39af4c637baf8dbc42c3330b8cb7e1448d91d2fc471b2791cbc9f28a3f4deab119fba766139e4b2c55c5324e893fe711fb02d32c94f756c7395005c"
    "c62d8e3eed91c03463352b7434670b1f4e6064b6c6302894cd030601d5e1f65c8f504c83d5361279c7434215de3fa81588ad562eb8ce2ebdd0c8af8dc779ceb0853fa7ab6a38c587c1cfc702e4603d9b"
    "c8a0d7233040f9495a8838b921f2c372b116d0bccb3d5e7eeb51962ad619b2b32a46b4c0b05a2bf2ce8a3b66c5509e7be0f65485f95b69159da870e4d2e88d060693442dbca1286ebe64aaa2d43ded72"
    "d7c9fa90edb7b40c34d6de1d09c750146ba2e8ebdf8a8fff245028e68f7146d926ca020b117ea835e07c6de6c1e8208ee5b7011a725fb12c17d48aa0e2d89e16d70efe88f34f75b632a2215fd76e3ceb"
    "e331fe752d896c07954a078706302087c2e15e9ce846d387c0abbb25e1d47e2cb7afd15044126da2ec420175e146f1b888d1d97683ed53be51ea0d20ec6d20be57762f28f820af4cce699004da705d2d"
    "f31db9d9b2b31c36822ccbc7a0a74b6be3477d5df3500f6f77d8895dee9b45a94c0424fc4b99356bf478d4567270a1c19060bb38339e23ad2be0ffbbf615a35f2e9ff98aba826c6e8d997a8741a94cd7"
    "fa19e6c35fbb62db52c26929d8a1babdd5afda01fd3ad8a799860b1a2e73e945940b66564670915fffda883aa131ecf14e750ab7b737371f3212fcf0"
)

# ---------- ここから下は、同じ型の単位で同じ ----------

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
ZERO, MAX, E18 = "0x" + "0" * 40, 2 ** 256 - 1, 10 ** 18
MIN_NET_USD = 0.02
MIN_DEBT_USD = 0.5                                           # これより小さい借金は試さない（塵）
SIM_GAS = 8_000_000
HOT_HF, HOT_MAX, SWEEP = 1.10, 300, 450                      # HOT_HF 未満は毎回、残りは 1 回 SWEEP 人ずつ順番に読む
MARKET_SEC, POOLS_SEC = 6 * 3600, 3 * 3600
SKIP_SEC, RESEND_SEC, ASK_MAX = 300, 30, 10                              # 取れなかった口座は 5 分休む（換金の値段は動くので長く休まない）
MAX_USERS, MAX_COMBOS, MAX_SIM, STEP_SEC = 6, 3, 6, 22
FRACTIONS = (1000, 700, 500, 350, 250, 180, 125, 90, 60, 45, 30, 20, 10)      # 返済額 ÷ 1 回の上限（千分率）。浅い池では一部だけが儲かる
LOG_LOOPS, BACK_LOOPS, MIN_CHUNK, LOG_LAG = 3, 3, 100, 2
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
CHUNK = 150
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint16)").hex()
E_NOPROFIT, E_STEP, E_STR = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), sel("Error(string)")


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        if isinstance(d, str) and "0x" in d:                 # 「Reverted 0x…」と返すノードがある
            d = d[d.index("0x"):]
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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "archive" in m or "personal token" in m or "pruned" in m:
        return "provider_archive"                            # 古いログを持たない提供元（単位の誤りではないので errors に数えない）
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m or "exceed" in m:
        return "rpc_range"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def adr(b, k=0):
    return "0x" + bytes(b[32 * k + 12:32 * k + 32]).hex()


def multi(calls):
    """[(番地, bytes)] → [戻り値。取り消し・空は b""]。"""
    out = []
    for k in range(0, len(calls), CHUNK):
        data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls[k:k + CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"], 30)
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def load_market(state, now):
    """資産ごとの番号・清算の線・上乗せ・預かり証・借金のトークン・桁。6 時間に 1 回。読めなかった資産は前の値のまま、10 分後に読み直す（12-27）。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_SEC:
        return
    head = multi([(POOL, sel("getReservesList()")), (POOL, sel("getAddressesProvider()")), (POOL, sel("paused()")), (POOL, sel("FLASHLOAN_PREMIUM_TOTAL()"))])
    if len(head[0]) < 64 or len(head[1]) < 32:
        raise ValueError("プールの資産かアドレスの表が読めない")
    assets = [a.lower() for a in decode(["address[]"], head[0])[0]]
    o = multi([(adr(head[1]), sel("getPriceOracle()"))])[0]
    if len(o) < 32:                                          # 12-27：空の番地を 6 時間持たない（次の回に読み直す）
        raise ValueError("オラクルの番地が読めない")
    r = multi([(POOL, sel("getReserveData(address)") + pad(a)) for a in assets] + [(a, sel("decimals()")) for a in assets])
    rs, old, at = {}, state.get("reserves") or {}, now
    for i, a in enumerate(assets):
        d, dec = r[i], r[len(assets) + i]
        if len(d) < 384 or len(dec) < 32:                    # 12-27：1 回読めないだけで、6 時間その資産が無いことにしない
            at = now - MARKET_SEC + 600
            if a in old:
                rs[a] = old[a]
            continue
        c = num(d)
        rs[a] = {"id": num(d, 11), "lt": c >> 16 & 0xFFFF, "bonus": c >> 32 & 0xFFFF, "active": c >> 56 & 1, "a": adr(d, 7), "s": adr(d, 8), "v": adr(d, 9), "dec": num(dec)}
    if not rs:
        raise ValueError("資産の設定が読めない")
    prem = num(head[3]) if len(head[3]) >= 32 else 9
    srcs = []
    for kind, who in LENDERS:                                # 借りる先と手数料（1 万分率）。自分のプールがいつも最後の候補
        fee = 0
        if kind == "aave3":
            x = multi([(who, sel("FLASHLOAN_PREMIUM_TOTAL()"))])[0]
            if len(x) < 32:
                continue
            fee = num(x)
        srcs.append([kind, who, fee, {}])
    srcs.append([OWN_FLASH, POOL, prem, {a: v["a"] for a, v in rs.items()}])
    for s in srcs:
        if s[0] == "aave3":
            for a, d in zip(rs, multi([(s[1], sel("getReserveData(address)") + pad(a)) for a in rs])):
                if len(d) >= 384 and adr(d, 8) != ZERO:
                    s[3][a] = adr(d, 8)
        elif s[0] == "morpho":
            s[3] = {a: s[1] for a in rs}
    state.update({"reserves": rs, "oracle": adr(o), "paused": len(head[2]) >= 32 and num(head[2]) != 0, "lenders": srcs, "market_t": at})


def load_prices(state):
    """→ {資産: 値段}・{資産: プールに残る現金}・1 ドルあたりの値段の単位・native のドル。読めなかった資産は holes に残す（本物の 0 と分ける。12-27）。"""
    rs = state["reserves"]
    q = [(state["oracle"], sel("getAssetPrice(address)") + pad(a)) for a in list(rs) + [WNATIVE]] + [(a, sel("balanceOf(address)") + pad(v["a"])) for a, v in rs.items()]
    got, n = multi(q), len(rs)
    r = [num(b) if len(b) >= 32 else 0 for b in got]
    state["holes"] = [a for i, a in enumerate(rs) if len(got[i]) < 32 or len(got[n + 1 + i]) < 32]
    px, cash = dict(zip(rs, r)), dict(zip(rs, r[n + 1:]))
    unit = px.get(USD_REF, 0) if USD_REF else USD_UNIT       # この値が 1 ドル
    nat = r[n] / unit if unit else 0
    return px, cash, unit, nat


def usd(state, px, unit, a, raw):
    return raw / 10 ** state["reserves"][a]["dec"] * px[a] / unit if unit else 0.0


def accounts(users):
    """[口座] → {口座: (健全度, 借金（オラクルの単位）)}。読めなかった口座だけ抜ける（12-27：前は借金の無い口座も抜けて、見分けられなかった）。"""
    out = {}
    for u, d in zip(users, multi([(POOL, sel("getUserAccountData(address)") + pad(u)) for u in users])):
        if len(d) >= 192:
            out[u] = (num(d, 5) / E18, num(d, 1))
    return out


def position(state, user):
    """→ {資産: 担保}（担保に使っているものだけ）・{資産: 借金}。"""
    rs = state["reserves"]
    q = [(POOL, sel("getUserConfiguration(address)") + pad(user))]
    for v in rs.values():
        q += [(v[k], sel("balanceOf(address)") + pad(user)) for k in ("a", "v", "s")]
    got, col, debt = multi(q), {}, {}
    r = [num(b) if len(b) >= 32 else 0 for b in got]
    for i, (a, v) in enumerate(rs.items()):
        c, d = r[1 + 3 * i], r[2 + 3 * i] + r[3 + 3 * i]
        if c and v["lt"] and r[0] >> (2 * v["id"] + 1) & 1:
            col[a] = c
        if d:
            debt[a] = d
    # 12-27：残高か、持っている資産の値段・現金に読めなかったものがあるか（案が無いときに、売れる担保が無い人と分ける）
    state["unread"] = any(len(b) < 32 for b in got) or any(a in state.get("holes", ()) for a in (*col, *debt))
    return col, debt


# ---------- 換金の道 ----------

def pools(state, a, b, now):
    """a と b の池 [[型, 池, ルーター, 手数料（100 万分率）, a の残り, b の残り]]。深い順に 4 つまで。"""
    key = "|".join(sorted((a, b)))
    c = state.setdefault("pools", {}).get(key)
    if not c or now - c[0] > POOLS_SEC:
        ab = pad(a) + pad(b)
        q = [("v2", rt, fee, f, sel("getPair(address,address)") + ab) for f, rt, fee in V2]
        q += [("v3", ZERO, fee if arg == "uint24" else 500, f, sel(f"getPool(address,address,{arg})") + ab + fee.to_bytes(32, "big")) for f, arg, fees in V3 for fee in fees]
        got = multi([(x[3], x[4]) for x in q])
        found = [(k, adr(r), rt, fee) for (k, rt, fee, _, _), r in zip(q, got) if len(r) >= 32 and adr(r) != ZERO]
        # 12-27：読めなかった池があれば、次の回に読み直す（3 時間「無い」とみなさない）
        c = state["pools"][key] = [now if all(len(r) >= 32 for r in got) else now - POOLS_SEC - 1, [list(x) for x in found], 0, a, []]
    if c[2] == now and c[3] == a:                            # 残りは 1 回の中では読み直さない
        return c[4]
    r = [num(x) if len(x) >= 32 else 0 for x in multi([(t, sel("balanceOf(address)") + pad(p[1])) for p in c[1] for t in (a, b)])] if c[1] else []
    out = [p + [r[2 * i], r[2 * i + 1]] for i, p in enumerate(c[1]) if r[2 * i] and r[2 * i + 1]]
    c[2:] = [now, a, sorted(out, key=lambda p: -p[5])[:4]]
    return c[4]


def routes(state, a, b, now):
    """a → b の道の候補 [[(売る通貨, 受け取る通貨, 池), ...]]。同じ通貨なら [[]]。"""
    if a == b:
        return [[]]
    out = [[(a, b, p)] for p in pools(state, a, b, now)]
    for m in MIDS:
        if m not in (a, b):
            first = pools(state, a, m, now)[:3]
            second = pools(state, m, b, now)[:3] if first else []
            out += [[(a, m, p), (m, b, q)] for p in first for q in second if p[1] != q[1]]
    return out


def out_of(state, px, route, x):
    """道で x 枚を売った見込み。v2 型は式のとおり、v3 型はオラクルの値段から手数料を引いた額（本当の額は試算で決まる）。"""
    for a, b, p in route:
        if p[0] == "v2":
            y = x * (10 ** 6 - p[3])
            x = y * p[5] // (p[4] * 10 ** 6 + y)
        else:
            rs = state["reserves"]
            if a not in rs or b not in rs or not px.get(a) or not px.get(b):
                x = x * p[5] // (p[4] + x)
            else:
                x = min(p[5] * 9 // 10, x * px[a] * 10 ** rs[b]["dec"] // (px[b] * 10 ** rs[a]["dec"]) * (10 ** 6 - p[3]) // 10 ** 6)
    return x


# ---------- 送る取引 ----------

def call(sig, types=(), args=()):
    return sel(sig) + encode(list(types), list(args))


def leg_steps(route, me):
    """手持ちの全部を道のとおりに売る手順。"""
    st = []
    for a, b, p in route:
        if p[0] == "v2":
            st += [(a, ZERO, a, 36, call("approve(address,uint256)", ["address", "uint256"], [p[2], 0])),
                   (p[2], ZERO, a, 4, call("swapExactTokensForTokens(uint256,uint256,address[],address,uint256)",
                                           ["uint256", "uint256", "address[]", "address", "uint256"], [0, 0, [a, b], me, MAX]))]
        else:                                                # 池に直接。払うのは呼び返しの中（共有の契約が払う）
            up = int(a, 16) < int(b, 16)
            st += [(p[1], p[1], a, 68, call("swap(address,bool,int256,uint160,bytes)", ["address", "bool", "int256", "uint160", "bytes"],
                                            [me, up, 0, SQRT_MIN if up else SQRT_MAX, b""]))]
    return st


def run_data(plan, min_profit, me=DRY_ADDR):
    """共有の実行契約の run(...) の calldata。本番で送るのと同じ形：借りる → 清算 → 担保を売る → 返す →（利益が現金でなければ）現金に替える。"""
    coll, debt, user, repay, src = plan["coll"], plan["debt"], plan["user"], plan["repay"], plan["src"]
    st = [(debt, ZERO, ZERO, 0, call("approve(address,uint256)", ["address", "uint256"], [POOL, repay])),
          (POOL, ZERO, ZERO, 0, call("liquidationCall(address,address,address,uint256,bool)", ["address", "address", "address", "uint256", "bool"],
                                     [coll, debt, user, repay, False]))]
    st += leg_steps(plan["route"], me)
    kind, who = src[0], src[1]
    if kind == "pair":                                       # v2 型の組から借りて、同じ通貨で手数料ごと返す
        back = repay * 10 ** 6 // (10 ** 6 - src[2] * 100) + 2
        st.append((debt, ZERO, ZERO, 0, call("transfer(address,uint256)", ["address", "uint256"], [who, back])))
    enc = encode([STEP + "[]"], [st])
    if kind == "aave2":
        d = call("flashLoan(address,address[],uint256[],uint256[],address,bytes,uint16)",
                 ["address", "address[]", "uint256[]", "uint256[]", "address", "bytes", "uint16"], [me, [debt], [repay], [0], me, enc, 0])
    elif kind == "aave2short":                               # 返し方の種類と代理の口座が無い形
        d = call("flashLoan(address,address[],uint256[],bytes,uint16)", ["address", "address[]", "uint256[]", "bytes", "uint16"], [me, [debt], [repay], enc, 0])
    elif kind == "aave3":
        d = call("flashLoanSimple(address,address,uint256,bytes,uint16)", ["address", "address", "uint256", "bytes", "uint16"], [me, debt, repay, enc, 0])
    elif kind == "morpho":
        d = call("flashLoan(address,uint256,bytes)", ["address", "uint256", "bytes"], [debt, repay, encode(["address", STEP + "[]"], [debt, st])])
    else:
        zero = int(debt, 16) < int(src[3], 16)
        d = call("swap(uint256,uint256,address,bytes)", ["uint256", "uint256", "address", "bytes"], [repay if zero else 0, 0 if zero else repay, me, enc])
    outer = [(who, who, ZERO, 0, d)] + leg_steps(plan["exit"], me)
    cash = plan["exit"][-1][1] if plan["exit"] else debt
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [outer, cash, min_profit, sorted({coll, debt} - {cash})])


def why_of(e):
    """試算の取り消し → (理由コード, 儲け, 細かい理由)。NoProfit に出る額が儲け。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:]), ""
    path = ""
    while d[:4] == E_STEP:                                   # 入れ子の「何番目の手順で落ちたか」をほどく
        i, d = decode(["uint256", "bytes"], d[4:])
        path += f"{i}."
    if path or d or "revert" in str(e).lower():
        try:
            txt = decode(["string"], d[4:])[0] if d[:4] == E_STR else d[:4].hex()
        except Exception:  # noqa: BLE001
            txt = d[:4].hex()
        # いちばん外（借りる手順）だけで落ちた＝中は全部通ったのに返せない＝換金が返済に足りない
        return "sim_revert_swap" if path == "0." else "sim_revert_protocol", None, f"{path}{txt}"[:60]
    return rpc_kind(e), None, "rpc"


def over():
    return {DRY_ADDR: {"code": RUNTIME}}


def simulate(plan, block="latest"):
    """案 1 つを本番と同じ形で動かす → (儲け（現金の通貨の量）, 理由コード, 細かい理由)。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(plan, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, block, over()], 30)
        return None, "sim_revert_protocol", "no_revert"
    except RpcError as e:
        kind, got, txt = why_of(e)
        return got, None if kind == "profit" else kind, txt


def gas_of(plan):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(plan, 1).hex()}
    try:
        g = int(rpc("eth_estimateGas", [tx, "latest", over()], 30), 16)
        if g > 200_000:                                      # Astar のノードは state override を見積もりに使わず、空の番地への送金の 約 6 万を返す
            return g, 0
    except Exception:  # noqa: BLE001
        pass
    return GAS_FALLBACK, 1                                   # 見積もれないノードでは多めの値


# ---------- 案 ----------

def sources(state, debt, amount, used, cash, now):
    """amount 枚を貸せる相手 [[型, 番地, 手数料（1 万分率）, 組の相手の通貨]]。安い順。道で使う池からは借りない。"""
    out, q = [], []
    for kind, who, fee, holders in state["lenders"]:
        if debt in holders:
            q.append((kind, who, fee, holders[debt]))
    r = multi([(debt, sel("balanceOf(address)") + pad(x[3])) for x in q])
    state["unread"] = state.get("unread") or any(len(b) < 32 for b in r)
    out += [[k, w, f, ZERO] for (k, w, f, _), b in zip(q, r) if len(b) >= 32 and num(b) >= amount]
    if not out:
        for m in MIDS:
            for p in pools(state, debt, m, now) if m != debt else ():
                if p[0] == "v2" and p[1] not in used and p[4] >= 3 * amount:
                    out.append(["pair", p[1], p[3] // 100 + 1, m])
    return sorted(out, key=lambda x: x[2])


def exits(state, px, debt, raw, now):
    """利益（借りた通貨）を現金に替える道のうち、いちばん残る見込みのもの。もう現金なら []。無ければ None。"""
    if debt in CASH:
        return []
    best = None
    for c in CASH:
        for rt in routes(state, debt, c, now):
            y = out_of(state, px, rt, raw) * px.get(c, 0) / 10 ** state["reserves"][c]["dec"] if c in state["reserves"] else 0
            if y > 0 and (best is None or y > best[0]):
                best = (y, rt)
    return best and best[1]


def plans(state, px, cash, unit, user, now):
    """儲けの見込みが大きい順の案。(担保, 借金) の組ごとに、返済額と道を式で選ぶ。"""
    col, debt = position(state, user)
    rs, combos, out = state["reserves"], [], []
    for d, dv in debt.items():
        for c, cv in col.items():
            if not px[c] or not px[d] or not cash.get(c) or rs[c]["bonus"] <= 10000 or not rs[c]["active"] or not rs[d]["active"]:
                continue
            # 1 回に返せるのは借金の半分まで。担保と、プールに残る担保の現金でも頭を打つ
            fit = min(cv, cash[c] * 999 // 1000) * px[c] * 10 ** rs[d]["dec"] * 10000 // (10 ** rs[c]["dec"] * px[d] * rs[c]["bonus"])
            top = min(dv // 2, fit * 9999 // 10000)
            v = usd(state, px, unit, d, top)
            if v * (rs[c]["bonus"] - 10000) / 10000 > MIN_NET_USD / 2 and top > 0:
                combos.append((v * (rs[c]["bonus"] - 10000), c, d, top))
    for _, c, d, top in sorted(combos, reverse=True)[:MAX_COMBOS]:
        rts, best = routes(state, c, d, now), []
        for f in FRACTIONS if c != d else (1000,):
            rep = top * f // 1000
            got = rep * px[d] * 10 ** rs[c]["dec"] * rs[c]["bonus"] // (10 ** rs[d]["dec"] * px[c] * 10000)
            best += [(out_of(state, px, rt, got) - rep, rep, i) for i, rt in enumerate(rts) if rep]
        best.sort(key=lambda x: -x[0])
        for g, rep, i in best[:MAX_SIM]:
            src = sources(state, d, rep, {p[1] for _, _, p in rts[i]}, cash, now)
            if src and (g > 0 or (g, rep, i) == best[0]):    # 見込みが全部マイナスでも、いちばんましな 1 つは本物で確かめる
                g -= rep * src[0][2] // 10000
                out.append({"user": user, "coll": c, "debt": d, "repay": rep, "route": rts[i], "src": src[0], "guess_usd": usd(state, px, unit, d, g)})
        if not best:
            out.append({"user": user, "coll": c, "debt": d, "route": None, "guess_usd": -1e9})
    return sorted(out, key=lambda p: -p["guess_usd"])


def best_of(state, px, cash, unit, nat, gas_price, user, now, deadline):
    """→ (いちばん残る案, 理由コード, 細かい理由)。no_combo（売れる担保が無い）は、全部読めて案が 1 つも無いときだけ（12-27）。"""
    ps = plans(state, px, cash, unit, user, now)
    best, second, why, txt = None, None, "sim_negative", "no_time" if ps else "no_combo"
    if not ps and state.get("unread"):
        why, txt = "price_unreliable", "unread"
    for p in ps[:MAX_SIM * 2]:
        if time.time() > deadline:
            break
        if p["route"] is None:
            why, txt = "sim_revert_route", "no_pool"
            continue
        p["exit"] = exits(state, px, p["debt"], max(1, int(p["repay"] * 0.03)), now)
        if p["exit"] is None:
            why, txt = "sim_revert_route", "no_exit"
            continue
        got, w, t = simulate(p)
        if got is None:
            why, txt = w, t
            continue
        c = p["exit"][-1][1] if p["exit"] else p["debt"]
        p.update({"profit_raw": got, "cash": c, "profit_usd": usd(state, px, unit, c, got)})
        if best is None or p["profit_usd"] > best["profit_usd"]:
            best, second = p, best
            continue
        if second is None or p["profit_usd"] > second["profit_usd"]:
            second = p
        if best["profit_usd"] > 0 and p["profit_usd"] < best["profit_usd"] / 2:
            break                                            # 見込みの順に見ているので、半分まで落ちたら残りは試さない
    for p in (best, second):                                 # 12-27：粗利の上位 2 つを、ガス代を引いた後で比べる（引く前でも負けている 2 番は見積もらない）
        if p is None or p is second and p["profit_usd"] <= best["net_usd"]:
            break
        gas, guess = gas_of(p) if p["profit_raw"] else (GAS_FALLBACK, 1)
        cost = gas * gas_price / E18 * nat + L1_USD
        p.update({"gas": gas, "gas_guess": guess, "gas_usd": cost, "net_usd": p["profit_usd"] - cost})
        best = p if p["net_usd"] > best["net_usd"] else best
    return best, why, txt


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(p):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    gas_raw = int(p["profit_raw"] * 1.5 * p["gas_usd"] / p["profit_usd"]) + 1 if p["profit_usd"] > 0 else p["profit_raw"]
    return max(1, min(max(p["profit_raw"] // 2, gas_raw), p["profit_raw"]))


def brief(p):
    return {"user": p["user"], "coll": p["coll"], "debt": p["debt"], "repay": str(p["repay"]), "src": p["src"][0], "route": [[x[2][0], x[2][1]] for x in p["route"]],
            "profit_usd": round(p["profit_usd"], 4), "gas": p["gas"], "gas_usd": round(p["gas_usd"], 5), "net_usd": round(p["net_usd"], 4)}


# ---------- 借り手を足す・相手と見比べる ----------

def read_logs(state, res, key, frm, to, topics):
    """1 区切りのログ。断られたら幅を半分にして None。続けて読めたら幅を戻す。"""
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL, "topics": [topics]}], 30) or []
    except Exception as e:  # noqa: BLE001
        kind = rpc_kind(e)
        fail(res, kind, key + ":" + str(e)[:120])
        if kind != "rpc_lag":
            state[key + "_chunk"], state[key + "_ok"] = max(MIN_CHUNK, state.get(key + "_chunk", LOG_CHUNK) // 2), 0
        return None
    state[key + "_ok"] = state.get(key + "_ok", 0) + 1
    if state[key + "_ok"] >= 10:
        state[key + "_chunk"], state[key + "_ok"] = min(LOG_CHUNK, state.get(key + "_chunk", LOG_CHUNK) * 2), 0
    return logs


def add(state, user):
    if user != ZERO and user not in state["known"]:
        state["known"][user] = 9.0
        state["fresh"] = (state.get("fresh") or [])[-200:] + [user]


def follow(state, res, head):
    """新しい側：借りた印で口座を足し、他人の清算で「先に見えていたか」を残す。古い側：BACK_FLOOR まで少しずつさかのぼる。"""
    tip = head - LOG_LAG
    state.setdefault("fwd", max(0, tip - 2 * LOG_CHUNK))
    state.setdefault("back", state["fwd"] - 1)
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rs = state["reserves"]
    for _ in range(LOG_LOOPS):
        frm, to = state["fwd"], min(tip, state["fwd"] + state.get("fwd_chunk", LOG_CHUNK) - 1)
        if frm > to:
            break
        logs = read_logs(state, res, "fwd", frm, to, [T_LIQ, T_BORROW])
        if logs is None:
            break
        state["fwd"] = to + 1
        for lg in logs:
            tp = lg.get("topics") or []
            if len(tp) == 4 and tp[0] == T_BORROW:
                add(state, "0x" + tp[2][-40:])
            elif len(tp) == 4 and tp[0] == T_LIQ:
                user, blk, d = "0x" + tp[3][-40:], int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
                debt, ep = "0x" + tp[2][-40:], (state.get("episodes") or {}).get(user)
                race = "unknown" if user not in state["known"] or blk <= state["first_block"] else "won_race" if ep and ep["block"] < blk else "lost_race"
                add(state, user)
                cum[race] += 1
                if race == "lost_race":
                    fail(res, "race_lost")
                state["takes"] = (state.get("takes") or [])[-19:] + [{"block": blk, "tx": lg["transactionHash"], "user": user, "by": adr(d, 2), "debt": debt,
                                                                       "repay": round(num(d) / 10 ** rs.get(debt, {"dec": 18})["dec"], 6), "race": race}]
    if state["back"] > BACK_FLOOR and time.time() > state.get("back_rest", 0):
        for _ in range(BACK_LOOPS):
            to, frm = state["back"], max(BACK_FLOOR, state["back"] - state.get("back_chunk", LOG_CHUNK) + 1)
            if to < frm:
                break
            logs = read_logs(state, res, "back", frm, to, [T_BORROW])
            if logs is None:
                if state.get("back_chunk", LOG_CHUNK) <= MIN_CHUNK:      # 12-27：遅れた提供元に断られた 1 回目は、まだ幅の記録が無い
                    state["back_rest"] = time.time() + 3600    # 古いログを断られ続けたら 1 時間休む
                break
            state["back"] = frm - 1
            for lg in logs:
                if len(lg.get("topics") or []) == 4:
                    add(state, "0x" + lg["topics"][2][-40:])
    res["log_behind"] = max(0, tip - state["fwd"] + 1)


# ---------- 1 回 ----------

def look(state, res, head, t0):
    """口座を読み、割れていれば試算して依頼を出す。"""
    known = state["known"]
    px, cash, unit, nat = load_prices(state)
    if not unit or not nat:
        fail(res, "price_unreliable", "ドルか native の値段が読めない")
        return
    names = list(known)
    hot = sorted((u for u in names if known[u] < HOT_HF), key=lambda u: known[u])[:HOT_MAX]
    at = state.get("sweep", 0) % max(1, len(names))
    todo = dict.fromkeys(hot + (state.pop("fresh", None) or []) + names[at:at + SWEEP])
    state["sweep"] = at + SWEEP if at + SWEEP < len(names) else 0
    acc = accounts(list(todo))
    for u in acc:                                            # 12-27：読めなかった人は前の値のまま（健全とも、終わったともみなさない）
        known[u] = round(min(acc[u][0], 9.0), 5) if acc[u][1] / unit >= MIN_DEBT_USD else 9.0
    near = sorted((h, u) for u, (h, d) in acc.items() if h >= 1 and d / unit >= 5)[:8]
    if near:
        state["nearest"] = [{"user": u, "hf": round(h, 5), "debt_usd": round(acc[u][1] / unit, 2)} for h, u in near]
    bad = {u: x for u, x in acc.items() if x[0] < 1 and x[1] / unit >= MIN_DEBT_USD}
    eps, skip = state.setdefault("episodes", {}), state.setdefault("skip", {})
    for u in [u for u in eps if u in acc and u not in bad and "gone" not in eps[u]]:
        eps[u]["gone"] = head
    for u in [u for u in eps if head - eps[u].get("gone", head) > 5000]:
        eps.pop(u)
    for u in [u for u in skip if skip[u] < t0]:
        skip.pop(u)
    res.update({"unhealthy": len(bad), "read": len(todo), "native_usd": nat})
    order = [u for u in sorted(bad, key=lambda u: -bad[u][1]) if u not in skip]
    if not order:
        fail(res, "no_opportunity")
        return
    gas_price, pos = int(rpc("eth_gasPrice", []), 16), 0
    if gas_price <= 0:                                       # 12-27：ガス単価 0 は読めていないのと同じ。費用 0 のまま黒字にも依頼にもしない
        fail(res, "price_unreliable", "ガス単価が 0")
        return
    for u in order[:MAX_USERS]:
        if time.time() - t0 > STEP_SEC:
            res["budget_cut"] = 1
            break
        p, why, txt = best_of(state, px, cash, unit, nat, gas_price, u, t0, t0 + STEP_SEC + 8)
        if p is None or p["net_usd"] < MIN_NET_USD:
            skip[u] = t0 + SKIP_SEC
            if p is None and txt == "no_time":               # 12-27：案はあるのに試す前に時間切れ。「無い」とも「赤字」とも数えない
                res["budget_cut"] = 1
            else:
                fail(res, "no_opportunity" if txt == "no_combo" and p is None else why if p is None else "sim_negative" if p["net_usd"] <= 0 else "dust_skipped")
            if p is None and txt != "no_combo":
                res["revert_detail"] = (res.get("revert_detail") or [])[-4:] + [f"{u[:10]} {txt}"]
            if p and (not res.get("candidate") or p["net_usd"] > res["candidate"]["net_usd"]):
                res["candidate"] = brief(p)
            if txt == "no_combo":                            # 売れる担保が無い口座（貸し倒れ）は長く休む
                skip[u] = t0 + 6 * 3600
            continue
        res["opportunities"] += 1
        pos += 1
        res["candidate"] = brief(p) if not res.get("candidate") or p["net_usd"] > res["candidate"]["net_usd"] else res["candidate"]
        ep = eps.get(u) if u in eps and "gone" not in eps[u] else None
        # 同じ機会は、儲けが 1 割以上増えるか RESEND_SEC たつまで出し直さない。出し直しは合わせて ASK_MAX 回まで（重なるとリバートのガス代になる）
        if ep is None or ep.get("n", 1) < ASK_MAX and (p["net_usd"] > 1.1 * ep["net_usd"] or t0 - ep["t"] >= RESEND_SEC):
            me = executor()
            if me:                                           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{MARKET} の清算 {u[:10]} 純益 {p['net_usd']:.3f} ドル",
                                                      "data": "0x" + run_data(p, min_profit_for(p), me).hex()})
            if ep:
                ep.update({"t": t0, "net_usd": p["net_usd"], "n": ep.get("n", 1) + 1})
        if ep is None:                                       # 続いている同じ機会は 1 回だけ数える
            eps[u] = {"block": head, "t": t0, "net_usd": p["net_usd"]}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + p["net_usd"], 4)
    res["sim_positive_now"] = pos


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if "known" not in state:
        state["known"] = {"0x" + SEEDS[i:i + 40]: 9.0 for i in range(0, len(SEEDS), 40)}
    try:
        load_market(state, t0)
    except ValueError as e:
        fail(res, "market_config_bad", e)
        res["errors"] += 1
        return
    if state["paused"]:
        fail(res, "market_paused")
    else:
        look(state, res, head, t0)
    if not res.get("intents"):
        follow(state, res, head)
    res.update({"head": head, "known": len(state["known"]), "hot": sum(h < HOT_HF for h in state["known"].values()), "nearest": state.get("nearest"),
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "scan": {k: state.get(k) for k in ("fwd", "back", "back_chunk")},
                "sec": round(time.time() - t0, 2)})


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
