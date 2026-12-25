"""fb_govexec_moonwell_multi：Moonwell（Base・Optimism）で、決まっている設定の変更（担保の掛け目の引き下げ）を自分で実行し、同じ取引の中で割れた口座を清算する。元手なし。paper。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
まねた相手（notes/earners/2026-12-25-governance-execute-and-liquidate.md。どれも TemporalGovernor.executeProposal と LiquidateBorrow が同じ取引）：
  base 0x6e5dd9be34921039f088c24ee617e29a12ebf47a：0xf0579b9d69c3712b5ddbdc91b033e98bf4ff3714702232d003d772258bbc2f55（ブロック 55297682）・0xaf696e5e771c1d8a55f9d6de3801dbb44b204976f0f6e48cc0cb9037d081561a（61365182）
  base 0x0000000000be226afde21672a5e4adc45692e69d：0xc9da09554a1dcddcbf913bb45b4bf1805e577476d0b8c89816c80e7273b969f0（67366683）
  base 0x0a0ceb7639c8d532634ba3177dc36abcbab797e5：0x6c730b87aa56451baeeb948ce622458c106655217df8b3ac643f4fb1ae2b0769（70401196）
  optimism 0x79d486fb4a2f0b7f9d8843251711b888cae6aca7：0x87e3d649c3343bb8f1ae86d8f84e0a4d0f875d3990d65014a143ee25cb1f9d12（160835922。USDC +4.246813）
期待値：Base は 60 日に 9 回の引き下げ、うち 7 回は実行と清算が同じ取引で、同じブロックの手残りの合計は 約 364 ドル（相手の額。粗利の 3〜6 割をガスに払った後。調査役 scout-pc の測定）。Base の直近 4 回で、開いて 0〜1 ブロックの返済額は 1,335.8・5,149.3・173.8・0.6 ドル。清算人の取り分は返済の 1 割より小さい。ガス代の前・いまの値段での見込みで、取れた額ではない。
  取れる見込みは低い：4 回とも、開いた最初のブロックで実行と清算が済んでいる。こちらは開く前に送れない（下の「正直な限界」）。
  相手は 0.014〜0.045 ETH のガスを払って先頭に入った（大きい 3 回）。過去のブロックでの再現は +268.39・+65.66・+23.68 USDC（ガス代の前。借り手は後から分かった人を渡した。取り合いは入っていない）。
うまくいっている印：予約が出ると pending に 1 件増え、rehearsal の result が sim_ok・usdc がプラス。borrowers が増えていく。
だめな印：予約があるのに rehearsal が rpc_denied・sim_revert のまま。掛け目が下がるのに at_risk が 0（借り手を知らない）。
待っている出来事：TemporalGovernor の次の予約（予約から 24 時間後に、だれでも実行できる）。最後に起きた実行は Base ブロック 70401196（2026-12-14 17:50 UTC）、Optimism ブロック 160835922。次の時刻は、予約が出るまで分からない。
一度きり：いいえ（Base は 60 日に 9 回）。
正直な限界：
  - 開く前の依頼（opens_at つき）も出すが、送る係の許可の表（live/ai_live.py の PRE_OPEN）にこの単位は無いので断られる。足すかはオーナーの判断。足されなければ、残り物しか取れない。
  - Base の古いログは中継で読めないことが多い。借り手は、前の引き下げで割れた人（SEED）と直近 30 日の Borrow から始めるので、それより前に借りたまま動いていない人を知らない。
  - 引き出すと native で届く担保（mWETH）は、共有の契約が受け取れないので選ばない。集中流動性の池（Uniswap v3・Slipstream）だけで換金する。
  - 借り手は Borrow のログから少しずつさかのぼって集める。集め終わるまでは知らない借り手がいる。
割り込みではない：未確定の取引は見ない。だれでも呼べる実行の関数を、開いた後に自分で呼ぶだけ。
やること（30 秒ごと、チェーンごと）：
  1. TemporalGovernor のログから予約を拾い、予約の取引の入力から実行に要る中身（VAA）を取り出す。
  2. Borrow のログを新しい側と古い側へ読み、借り手を集める。
  3. 予約があれば、時刻を開く時刻に進めた読みで、実行の前後の掛け目と値段を比べ、割れる口座を計算する。
  4. 本番と同じ取引（実行 → Morpho で USDC を借りる → 清算 → 引き出し → USDC へ → 返す）を eth_call で試す。開く前は予行だけで、成績に数えない。
  5. 開いた後もまだ実行できて、ガス後プラスなら依頼を出す。他人が実行したら、その取引と、こちらが用意できていたかを残す。
自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_govexec_moonwell_multi"
RELAY = "http://127.0.0.1:8545/paper/"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
WETH = "0x4200000000000000000000000000000000000006"
ZERO = "0x" + "0" * 40
# 番地は 12-25 に公開ノードで確かめた（getAllMarkets・underlying・proposalDelay が答える。Morpho の USDC：base 1.88 億・optimism 17.8 万）
CHAINS = {
    "base": {"comptroller": "0xfbb21d0380bee3312b33c4353c8936a0f13ef26c", "governor": "0x8b621804a7637b781e2bbd58e256a591f2df7d51",
             "morpho": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "usdc": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
             "v3": "0x33128a8fc17869897dce68ed026d694621f6fdfd",
             "cl": ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", "0xade65c38cd4849adba595a4323a8c7ddfe89716a",
                    "0xf8f2eb4940cfe7d13603dddd87f123820fc061ef", "0x9cb220581b91b0c83223012fe69688b92ad07a76"),
             "block_sec": 0.2, "log_chunk": 2_000, "back_sec": 30 * 86400, "native_out": ("0x628ff693426583d9a7fb391e54366292f509d457",)},
    "optimism": {"comptroller": "0xca889f40aae37fff165bccf69aef1e82b5c511b9", "governor": "0x17c9ba3fda7ec71ccfd75f978ef31e21927aff3d",
                 "morpho": "0xce95afbb8ea029495c66020883f87aae8864af92", "usdc": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
                 "v3": "0x1f98431c8ad98523631ae4a59f267346ea31f984", "cl": ("0xcc0bddb707055e04e497ab22a59c2af4391cd12f",),
                 "block_sec": 2, "log_chunk": 10_000, "back_sec": 200 * 86400, "native_out": ()},
}
V3_FEES = (100, 500, 3000, 10000)
CL_TICKS = (1, 10, 50, 100, 200, 2000)

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"   # 仮の置き場所（試算はいつもここ。本番の番地は依頼を作る時だけ使う）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"  # 仮の owner（eth_call の from に使うだけ）

E18 = 10 ** 18
CHAIN_BUDGET_SEC = 45         # 1 回・1 チェーンに使ってよい時間
SIM_MIN_SEC = 20
LOG_MIN = 500                 # ログの幅の下限。上限はチェーンごと（12-25 サーバーの初回：Base は 1 万ブロックだと 20 秒で返らず、1 回 81 秒かかった）
LOG_TIMEOUT = 10
GOV_BUDGET_SEC = 12
GOV_BACK_SEC = 26 * 3600      # 初回に予約を探す範囲（予約から開くまで 24 時間）
GOV_CHUNKS = 12
BACK_CHUNKS, BACK_BUDGET_SEC = 8, 6
MAX_BORROWERS = 20_000
ADDR_PER_CALL = 10            # 公開ノードは 1 回に 10 番地まで
READ_CHUNK = 100
MARKETS_TTL = 6 * 3600
FAR_SEC, NEAR_SEC = 1800, 300   # 予行の間：開くまで 1 時間より長い時・短い時。最後の 5 分は毎回
PRE_SEC = 80                  # 開くこの秒数前から、開く前の依頼も出す
KEEP_SEC = 6 * 3600           # 開いてからこの間、実行されたかを見る
WATCH_MAX = 400               # 開く直前と開いた後に読み直す人数の上限
TOP_USERS = 8                 # 1 人ずつ試算する人数
MAX_IN_ONE = 5                # 1 取引に入れる人数
ROUTES = 3
SIM_GAS = 9_000_000
GAS_EXEC, GAS_EACH = 1_000_000, 900_000     # 見積もりが使えない時のガス（実行の分・清算 1 件の分）
L1_FEE_USD = 0.02
MIN_REPAY_USD, MIN_NET_USD = 1.0, 0.05
INTENT_AGAIN_SEC = 10
MIN_SQRT, MAX_SQRT = 4295128740, 1461446703485210103287273052203988822378723970341

# 借り手の名簿の始まり（20 バイトの番地をつなげたもの）。上の証拠の引き下げの直後に清算された人（12-25 に公開ノードのログと受領書から）
SEED = {
    "base": "0037ff848adf939676b901f7497c2f45dce0f86e011e78b3d4e32aff787b013c3b34d06308a4482101d3749755dc9421aeff16ddc4356e946fcb1aae02e6f14e25ce1843200bff7e7a049495dac2f0b305ef4864b660ad2642861632eb149c3d48a7fdc80c902066aa24120a2abb3bfce958fef72248094a0efb3150b0626041fd06f636cd27911b87d1b95a121edbe2556aabaf874ad323c91567f653aba98d1a1051c39652c0ff81a819da4283871c3f076a3a1a73d5b9fe5b1937db4ebd03ba3937211786fb571b0450699c22333372ed4e4c80b536d8b148a3e121376f9ea9b75358f3ce6138edec1515998cf93021b4c834ff6e846dca66ba63795c521cc7d4bc6b23ba71b6449fe8f110bd3e43d37d670c283ffd0924386592b26e3fc51811a1a53bae80b38b4946e0269729de7195ca46224eaca316e2b6d5f89fc238290a63b03d0ef805a2fce52e228cbaf13e464fbb2ac5e20ed9773a751d972deb832c8f7f490bd7522ca4e2eeebbd79ae44d820f7137f08db2119cde42f2e1fbdedc54ef171461c85cebbda810a1b9da232ac14c4c2b0503f4e4298844b6ca4aee561d7f336d144b70522db6137f58ddb8a412748486ba7883af7185b08e10ff4a70b2d7f1b0df95d8e26d39a3ba98fc4e3cabdc13f073b311af8206248c3ab903d2f0c66740729c41c84d5379ff8dab21c3b52933e63c76cc72fa370e97f0836b5a64435288ed2dc42960e8c0ad3c5fd25b98336481118890594ae78462e002ae1a324f78136d6a59c5ad78b32770c08470a2e0bf47ec4ac0700f763dab40d07d79883624c47a75f607ffd6eaa6cc5e05e97b5163a8a54245075b9c961114b0794754160d0a3722783e4642751878e8cc0eeee4ce401b93937a074b46c4cb01a525c49bf83ce3a1aaf425ac1a463537db68c8bd752b92db4d63c87cda5fc6a8d4c8933ed51707aea553383d5fa876ac758e7e26ce910264de6a172985d190f34a2ce4b0241286f15b4b2ea148ba9ec7c66ccb8b147560ff0f6e568255afae84c1b4c527a682456535b9c0ef1cb6ed90d66816f0b94a79dcc6b879c078ea4cc27bbdb486fcaa4fa27e6cbe97a6ff6d6d4535a1a974668697d4ad7a337558250b17213e9962b40b219f2d7daf6ce83eb8fbde7abdd733034d9bf322ad7eb1789d7c0de1eedd5892bf673b9c9aae3804f69f1dc3bf1130aac4f092077697a42043913ea24f1486c3ec991b743d082c4699c7bb8096e2e7ff82b29630e1af3695722614acaeb7c113a70ea8df3bb9c33128c40460c028a13fc4f7f2da2134ed45cd96c38163df4413e6f2a236b558566910f086dd667bb0aa7be0f7b1cb1540d434c8849c4e03ca813956528478235ad56e427eab7028996f8a5a06f1680852878d76c45ff2cbc32ecaf89b552ca032601dc60c0c2e67278b6f4bf18d06997c5c575a9dd1a505f295063810de3b06e6b0d73998689c332d14a27e3457de1518d1d83535bb3e99e345a76ffcd3932f224b2af894cdcdd8364c96ba2a879dd460cb195e7df82ec437e4bb6ea744375a4efa4fea6ac4bfc8e449477b92b95a5ff36e118a635c90d2f1cf969f1f1f662b23daa198f2888eea760f28fedc2893bfe29b1daf17effe46dce81b9b081770969039b50196a75e0f3a1ed2c450e615ab1145c99bea1323d80f43dd9bb74ee31433f10a2b3156db96064cc4349781eb4fd20180f4a994963b4d2036f7277a501b24b01f559b59eb6982dfe1db4df220a3f96802e382fc97e293e7fe7c5cede26b88737dc26a6abe7dac92b9ed37a8919e463c207bad644f7feca96d642aafc17290e592ceca50c29bcc5741cb3c9983dd941c3e0b8f9cc570a1f2427be61575c6f483d32909ea63c2d69ba45abb96455c75cd88e4e20078595a92adbd2c35aa9dffc14d1c8f8c2dde5dabaa585acdbc7fec3db639e97f3ebcaef34444835c13cb7e5507f3ae9888272472b83cc90cc4f53e0d10d3bb3db1e29dd1da84945b955cd763667cd74543bd05c19386347441d3d3f6392ce8453cc4200c37b25fef3c8c90f544d1370e248d04b7023f7433554c9852ae2da8046933ed6d839d3282ca30a0742568ae92fba3eea76df363e0739d5a13f8509cb3d20adb435a8d6f2b48ffc70408bd8fea7af3db311158d1064824db2dab268d93a5dd90f2799176b6a879cd30abcc7d8e1409ed515a5db2631815d6498f80509cdb0f6ad4433b0815a8bdb6d5ec2ecc59eba2293a3e7d5eb2672fc268e93db96a528e4679e51fa7b00499a1697d8aa80f0c7de8cfc278c2e6e4ea2526dbf249c48565c5b6eecdf3ce5ab74996603c7e23e3a71fc99120458e57ae54724b107bb90dd24260cef0c52b4106f57b2a2e78ce2160a0cfefb69e13755c831b2a144d69f1deb4b407df8cf53861507c8302bb40b3e977f0b77ec121ab51bcd56d1f88ba045db9bbf4b4de9509fed66e83c42ec09b7a643f61e4adb33d4d7c472caedeb3b99964f0fa55b63fe9f6db2f20f02e52265ef3530e1ab97df0f664c6eaedce239353c03a1a2f7e43d6fa9966b2874debcff3cd51573b4633df5faa51f965e84ebdca0a18514fe960eefb40b2abefab8c9cd1298b3abb5cf3fae4b48a99b9356eb71ffa4a22bf68deac078236c382e30e7e715b30200",
    "optimism": "1623241a04947a3bd13cbf48f35d233ac35c1593288457ac35bbdf035845acb7f2a310bbf7a74c522f19458b33a04aa643572838d29ac18efc40f820545c1527618bd42071b60e2c4ffab702e150242b59cdc116f8048860f85b707a33899233eacc91b95ba9811dff37ca8639272d509dcadfe5bec4bff777c63861e5efe1e230c9626c6c197ab6adef57077bfee91193d9df2ac0bfe90191d40f23c773c0607c9dd0488b0bfb50913ed2594734e1bbb5861d0a83bad39f067ef72e354f2ea9d318eaad381a7f158a605c52948d9b1ec463dd15bec0e451b7758d1295474f0e5e85eb325cffb7a92577d31bdf81550797ac41f951b6eb32f302d919fb7e44274e06ca579e59edf20d62acbc689d5e72b8f72fedd7a3d282adc8b15a7bd8d3b4b73708bc839be2fd2e5b05b1d289daaf61b61535d8b0f9a9f5046799880bfdaa",
}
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
RUN_TYPES = [STEP_T, "address", "uint256", "address[]"]
S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_QUEUED = "0x" + kec(b"QueuedTransaction(address,address[],uint256[],bytes[])").hex()
T_EXECUTED = "0x" + kec(b"ExecutedTransaction(address,uint256,bytes)").hex()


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


def rpc(chain, method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def eth_call(chain, tx, at=None, override=None):
    """at を渡すと時刻だけ進めて読む（予行）。"""
    extra = [override or {}, {"time": hex(at)}] if at else ([override] if override else [])
    return bytes.fromhex(rpc(chain, "eth_call", [tx, "latest"] + extra, 30)[2:])


def read_many(chain, calls, at=None, n=READ_CHUNK):
    """まとめて読む。→ [bytes か None]"""
    out = []
    for i in range(0, len(calls), n):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + n]]])
        raw = eth_call(chain, {"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, at)
        out += [bytes(r) if ok else None for ok, r in decode(["(bool,bytes)[]"], raw)[0]]
    return out


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big") if b and len(b) >= 32 * i + 32 else 0


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    m = str(e).lower()
    if "range" in m or "too large" in m or "too many" in m or "response size" in m or "too complex" in m or "limit exceeded" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] == "0x" + E_STEP.hex():
        try:
            i, ret = decode(["uint256", "bytes"], bytes.fromhex(d[10:]))
            if ret[:4] == E_STEP:                 # 借りている間の手順の失敗。中の番号も出す
                return "sim_revert_protocol", f"step{i}.{decode(['uint256', 'bytes'], ret[4:])[0]}"
            return "sim_revert_protocol", f"step{i}"
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "StepFailed:?"
    if "out of gas" in str(e).lower():
        return "sim_too_heavy", "out_of_gas"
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

def find_vaa(raw):
    """予約の取引の入力から、executeProposal に渡す中身（Wormhole の署名つきの文。1 バイト目が版の 1）を取り出す。無ければ None。
    長さの語（32 バイト）のすぐ後ろにあり、署名の数 × 66 バイトの後に本文が続く、という形だけで探す。使えるかは、試しに呼んで確かめる。"""
    i = raw.find(b"\x01\x00\x00\x00")
    while i >= 0:
        size = int.from_bytes(raw[max(0, i - 32):i], "big") if i >= 32 else 0
        if i + 6 <= len(raw) and 6 + 66 * raw[i + 5] + 51 < size <= len(raw) - i and 1 <= raw[i + 5] <= 19:
            return raw[i:i + size]
        i = raw.find(b"\x01\x00\x00\x00", i + 1)
    return None


def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def lost_room(bals, before, after):
    """実行で減る借入の余裕（ドル）。bals＝{市場: 担保の額}、before・after＝{市場: (掛け目, 値段)}。"""
    return sum(usd(b, before[m][1]) * before[m][0] / 1e18 - usd(b, after[m][1]) * after[m][0] / 1e18 for m, b in bals.items())


def pick_pair(pos, close_factor, incentive, native_out):
    """借り手の建玉から（借入の市場, 担保の市場, 返す額, 返す額のドル）を選ぶ。担保は、引き出しが native で届く市場を外す。
    返す額は closeFactor まで、かつ取る担保（上乗せ込み）が、借り手の担保と市場の現金の小さい方の 98% を超えない額。"""
    debts = [p for p in pos if p["borrow"] and p["price"]]
    colls = [p for p in pos if p["coll"] and p["price"] and p["m"] not in native_out]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    take = lambda p: usd(min(p["coll"], p["cash"]), p["price"])  # noqa: E731
    c = max(colls, key=take)
    repay = min(d["borrow"] * close_factor // E18, int(take(c) * 0.98 * 1e18 / max(incentive, E18) * 1e36 / d["price"])) * 999 // 1000
    return {"m_debt": d["m"], "m_coll": c["m"], "repay": repay, "repay_usd": usd(repay, d["price"])} if repay > 0 else None




def swaps(me, path, amount=None):
    """path＝[(池, 渡す通貨, 受け取る通貨), ...]。最初の 1 つだけ amount を使える。"""
    out = []
    for i, (pool, a, b) in enumerate(path):
        fixed = amount if i == 0 else None
        zero = int(a, 16) < int(b, 16)
        data = cd("swap(address,bool,int256,uint160,bytes)", me, zero, fixed or 0, MIN_SQRT if zero else MAX_SQRT, b"")
        out.append((pool, pool, ZERO if fixed else a, 0 if fixed else 68, data))
    return out


def liq_steps(me, liq, usdc):
    """1 人分：（借入が USDC でなければ USDC → 借入の通貨）→ 承認 → 清算 → 引き出し → USDC へ。"""
    s = []
    if liq["debt"] == usdc:
        s += [(usdc, ZERO, ZERO, 0, cd("approve(address,uint256)", liq["m_debt"], liq["usdc_in"])),
              (liq["m_debt"], ZERO, ZERO, 0, cd("liquidateBorrow(address,uint256,address)", liq["user"], liq["usdc_in"], liq["m_coll"]))]
    else:
        s += swaps(me, liq["buy"], liq["usdc_in"])
        s += [(liq["debt"], ZERO, liq["debt"], 36, cd("approve(address,uint256)", liq["m_debt"], 0)),
              (liq["m_debt"], ZERO, liq["debt"], 36, cd("liquidateBorrow(address,uint256,address)", liq["user"], 0, liq["m_coll"]))]
    s.append((liq["m_coll"], ZERO, liq["m_coll"], 4, cd("redeem(uint256)", 0)))
    return s + swaps(me, liq["sell"], None)


def run_data(chain, vaa, liqs, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。決定の実行 → Morpho から USDC を 1 回だけ借りる →（中で）1 人ずつ清算 → 返す。"""
    c = CHAINS[chain]
    inner = [s for q in liqs for s in liq_steps(me, q, c["usdc"])]
    # 実行は Multicall3 を通して「失敗しても続ける」形で呼ぶ。同じブロックで先に実行した人がいても、残った口座の清算に進める
    # （Base のブロック 61365182 では、実行した人の次の取引も 約 28 ドル残した）。まだ開いていなければ清算が断られ、利益が無いので全部取り消し
    steps = [(MULTICALL3, ZERO, ZERO, 0, S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(c["governor"], cd("executeProposal(bytes)", vaa))]])),
             (c["morpho"], c["morpho"], ZERO, 0, cd("flashLoan(address,uint256,bytes)", c["usdc"], sum(q["usdc_in"] for q in liqs),
                                                     encode(["address", STEP_T], [c["usdc"], inner])))]
    left = sorted({a for q in liqs for a in (q["debt"], q["coll"], q["m_coll"])} - {c["usdc"]})
    return S_RUN + encode(RUN_TYPES, [steps, c["usdc"], min_profit, left])


def dry_override():
    return {DRY_ADDR: {"code": RUNTIME}}


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。届かなければ None（依頼を出さない）。"""
    low = cost * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def executor(chain):
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(chain)
    return a.lower() if a else None


# ---------- 読む ----------

def load_markets(chain, st, now):
    if st.get("markets") and now - st.get("markets_t", 0) < MARKETS_TTL:
        return
    c = CHAINS[chain]
    r = read_many(chain, [(c["comptroller"], cd("getAllMarkets()")), (c["comptroller"], cd("closeFactorMantissa()")),
                          (c["comptroller"], cd("liquidationIncentiveMantissa()")), (c["comptroller"], cd("oracle()")), (c["governor"], cd("proposalDelay()"))])
    if any(not x for x in r):
        raise ValueError("market_config_bad")
    ms = [m.lower() for m in decode(["address[]"], r[0])[0]]
    und = read_many(chain, [(m, cd("underlying()")) for m in ms])
    if not ms or any(not x for x in und):
        raise ValueError("market_config_bad")
    st.update({"markets": {m: word_addr(x) for m, x in zip(ms, und)}, "cf": word_int(r[1]), "inc": word_int(r[2]), "oracle": word_addr(r[3]),
               "delay": word_int(r[4]), "markets_t": now})


def logs(chain, addr, topics, frm, to):
    out = []
    addr = [addr] if isinstance(addr, str) else sorted(addr)
    for i in range(0, len(addr), ADDR_PER_CALL):
        out += rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addr[i:i + ADDR_PER_CALL], "topics": [topics]}], LOG_TIMEOUT) or []
    return sorted(out, key=lambda x: (int(x["blockNumber"], 16), int(x.get("logIndex", "0x0"), 16)))


def narrow(chain, st, key, e, res, what):
    """ログの読みの失敗。幅のせい（断り・時間切れ）なら次は半分にする。"""
    k = rpc_kind(e)
    fail(res, k, what + ":" + str(e)[:110])
    if k == "rpc_range" or "timed out" in str(e).lower():
        st[key] = max(LOG_MIN, st.get(key, CHAINS[chain]["log_chunk"]) // 2)


def widen(chain, st, key):
    """狭めた幅は、読めるたびに少しずつ戻す（一度断られただけで、さかのぼりが 10 倍遅いままにならないように）。"""
    top = CHAINS[chain]["log_chunk"]
    if st.get(key, top) < top:
        st[key] = min(top, st[key] * 5 // 4)


def add_queued(chain, st, lg, res):
    """予約 1 件：取引の入力から中身を取り出し、開く時刻（予約のブロックの時刻 + proposalDelay）を付けて覚える。"""
    tx = rpc(chain, "eth_getTransactionByHash", [lg["transactionHash"]])
    vaa = find_vaa(bytes.fromhex(((tx or {}).get("input") or "0x")[2:]))
    ts = int(rpc(chain, "eth_getBlockByNumber", [lg["blockNumber"], False])["timestamp"], 16)
    row = {"tx": lg["transactionHash"], "block": int(lg["blockNumber"], 16), "opens": ts + st["delay"], "vaa": vaa.hex() if vaa else None}
    if not vaa:
        fail(res, "no_payload", "予約の取引に中身が無い " + lg["transactionHash"])
    st.setdefault("pending", {})[lg["transactionHash"]] = row


def scan_gov(chain, st, head, res):
    c = CHAINS[chain]
    st.setdefault("gov", max(0, head - int(GOV_BACK_SEC / c["block_sec"])))
    t0 = time.time()
    for _ in range(GOV_CHUNKS):
        if time.time() - t0 > GOV_BUDGET_SEC:
            break
        frm, to = st["gov"], min(head, st["gov"] + st.get("gov_chunk", c["log_chunk"]) - 1)
        if frm > to:
            break
        try:
            got = logs(chain, c["governor"], [T_QUEUED, T_EXECUTED], frm, to)
            for lg in got:
                if lg["topics"][0] == T_QUEUED:
                    if lg["transactionHash"] not in st.get("pending", {}):
                        add_queued(chain, st, lg, res)
                else:
                    st["executed"] = (st.get("executed") or [])[-9:] + ([{"tx": lg["transactionHash"], "block": int(lg["blockNumber"], 16)}]
                                                                        if lg["transactionHash"] not in [x["tx"] for x in st.get("executed") or []] else [])
        except Exception as e:  # noqa: BLE001
            narrow(chain, st, "gov_chunk", e, res, "gov")
            break
        st["gov"] = to + 1
        widen(chain, st, "gov_chunk")


def borrowers_in(lgs):
    return {word_addr(bytes.fromhex(x["data"][2:66])): int(x["blockNumber"], 16) for x in lgs if len(x.get("data") or "") >= 66}


def scan_borrowers(chain, st, head, res):
    known, ms = st.setdefault("borrowers", {}), list(st["markets"])
    if not st.get("seeded"):                                # 前の引き下げで割れた人は、また割れることが多い。ログを読み終える前から見る
        st["seeded"] = 1
        for i in range(0, len(SEED[chain]), 40):
            known.setdefault("0x" + SEED[chain][i:i + 40], 0)
    st.setdefault("fwd", head)
    st.setdefault("back", st["fwd"])
    floor = max(0, st["fwd"] - int(CHAINS[chain]["back_sec"] / CHAINS[chain]["block_sec"]))
    t0 = time.time()
    for i in range(BACK_CHUNKS + 1):
        w = st.get("bor_chunk", CHAINS[chain]["log_chunk"])
        if i == 0:
            frm, to = st["fwd"], min(head, st["fwd"] + w - 1)
        else:
            frm, to = max(floor, st["back"] - w), st["back"] - 1
            if time.time() - t0 > BACK_BUDGET_SEC or to < floor or len(known) >= MAX_BORROWERS:
                break
        if frm > to:
            continue
        try:
            got = borrowers_in(logs(chain, ms, [T_BORROW], frm, to))
        except Exception as e:  # noqa: BLE001
            narrow(chain, st, "bor_chunk", e, res, "borrow")
            break
        widen(chain, st, "bor_chunk")
        for u, b in got.items():
            known[u] = max(b, known.get(u, 0))
        if i == 0:
            st["fwd"] = to + 1
        else:
            st["back"] = frm
    if len(known) > MAX_BORROWERS:
        st["borrowers"] = dict(sorted(known.items(), key=lambda x: -x[1])[:MAX_BORROWERS])
    st["back_left"] = max(0, st["back"] - floor)


def terms(chain, st, vaa=None, at=None):
    """市場ごとの（掛け目, 値段）。vaa を渡すと、同じ 1 回の読みの中で先に決定を実行してから読む。実行が断られたら例外。"""
    c, ms = CHAINS[chain], list(st["markets"])
    calls = [(c["governor"], cd("executeProposal(bytes)", vaa))] if vaa else []
    calls += [(c["comptroller"], cd("markets(address)", m)) for m in ms] + [(st["oracle"], cd("getUnderlyingPrice(address)", m)) for m in ms]
    r = read_many(chain, calls, at, len(calls))
    if vaa:
        if r[0] is None:
            raise RpcError({"message": "execution reverted: まだ実行できないか、もう実行された", "data": "0x"})
        r = r[1:]
    if any(not x for x in r[:len(ms)]):
        raise RpcError({"message": "市場の設定が読めない"})
    return {m: (word_int(r[i], 1), word_int(r[len(ms) + i])) for i, m in enumerate(ms)}


def at_risk(chain, st, before, after, users):
    """実行すると割れる借り手 [(足りなくなるドル, 借り手)]（大きい順）と、割れそうな人の一覧（減る余裕の 1.5 倍で割れる人まで。直前の読み直し用）。"""
    c = CHAINS[chain]
    cut = [m for m in before if after[m][0] * after[m][1] < before[m][0] * before[m][1]]
    if not cut or not users:
        return cut, [], []
    rates = {m: word_int(x) for m, x in zip(cut, read_many(chain, [(m, cd("exchangeRateStored()")) for m in cut]))}
    bal = read_many(chain, [(m, cd("balanceOf(address)", u)) for u in users for m in cut], n=400)
    held = {}
    for i, u in enumerate(users):
        b = {m: word_int(bal[i * len(cut) + j]) * rates[m] // E18 for j, m in enumerate(cut)}
        if any(b.values()):
            held[u] = b
    out, near = [], []
    for u, r in zip(held, read_many(chain, [(c["comptroller"], cd("getAccountLiquidity(address)", u)) for u in held], n=40)):
        if r and len(r) >= 96 and word_int(r) == 0:
            room = (word_int(r, 1) - word_int(r, 2)) / 1e18
            lost = lost_room(held[u], before, after)
            if lost * 1.5 > room:
                near.append((round(lost - room, 4), u))
            if lost > room:
                out.append((round(lost - room, 4), u))
    return cut, sorted(out, reverse=True), [u for _, u in sorted(near, reverse=True)[:WATCH_MAX]]


def positions(chain, st, users, after):
    ms = list(st["markets"])
    cash = [word_int(x) for x in read_many(chain, [(m, cd("getCash()")) for m in ms])]
    r = read_many(chain, [(m, cd("getAccountSnapshot(address)", u)) for u in users for m in ms])
    out = {}
    for i, u in enumerate(users):
        rows = []
        for j, m in enumerate(ms):
            x = r[i * len(ms) + j]
            if x and len(x) >= 128 and word_int(x) == 0 and (word_int(x, 1) or word_int(x, 2)):
                rows.append({"m": m, "coll": word_int(x, 1) * word_int(x, 3) // E18, "borrow": word_int(x, 2), "price": after[m][1], "cash": cash[j]})
        out[u] = rows
    return out


def pools(chain, a, b):
    """a と b の集中流動性の池を、b の残高の多い順に。"""
    c = CHAINS[chain]
    q = [(c["v3"], cd("getPool(address,address,uint24)", a, b, f)) for f in V3_FEES]
    q += [(f, cd("getPool(address,address,int24)", a, b, t)) for f in c["cl"] for t in CL_TICKS]
    ps = sorted({word_addr(x) for x in read_many(chain, q) if x and len(x) >= 32} - {ZERO})
    bal = [word_int(x) for x in read_many(chain, [(b, cd("balanceOf(address)", p)) for p in ps])] if ps else []
    return [p for _, p in sorted(zip(bal, ps), reverse=True) if _]


def routes(chain, a, b):
    """a → b の道。直の池を深い順に 2 つと、WETH を挟む道 1 つ。"""
    if a == b:
        return [[]]
    out = [[(p, a, b)] for p in pools(chain, a, b)[:2]]
    if WETH not in (a, b):
        x, y = pools(chain, a, WETH), pools(chain, WETH, b)
        if x and y:
            out.append([(x[0], a, WETH), (y[0], WETH, b)])
    return out[:ROUTES]


def simulate(chain, vaa, liqs, at=None):
    """本番と同じ手順を仮の番地で動かす。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。→ USDC の最小単位"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, vaa, liqs, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        eth_call(chain, tx, at, dry_override())
    except RpcError as e:
        if e.data[:10] == "0x" + E_NOPROFIT.hex():
            return int(e.data[10:74], 16)
        raise
    raise RpcError({"message": "execution reverted", "data": "0x"})      # 通るはずが無い（最低利益が大きすぎる）


def plan(chain, st, vaa, row, deadline, at=None, watch=None):
    """割れる人を選び、1 人ずつ試してから、プラスの人をまとめた形も試す。→ (USDC, [清算]) か None。row に経過を書く。
    watch：前の予行で見つけた、割れそうな人の一覧。渡すとこの人たちだけを読む（開く直前と開いた後は、全員を読む時間が無い）。"""
    c, usdc = CHAINS[chain], CHAINS[chain]["usdc"]
    before, after = terms(chain, st, None, at), terms(chain, st, vaa, at)
    cut, risk, row["watch"] = at_risk(chain, st, before, after, watch or list(st.get("borrowers", {})))
    row.update({"cut": [[m, before[m][0] / 1e18, after[m][0] / 1e18] for m in cut], "at_risk": len(risk), "borrowers": len(st.get("borrowers", {}))})
    if not cut or not risk:
        row["result"] = "no_cut" if not cut else "no_one_at_risk"
        return None
    deadline = max(deadline, time.time() + SIM_MIN_SEC)       # 借り手の読みが長引いても、試算の時間は残す
    pos, todo = positions(chain, st, [u for _, u in risk[:60]], after), []
    for u, p in pos.items():
        q = pick_pair(p, st["cf"], st["inc"], c["native_out"])
        if q and q["repay_usd"] >= MIN_REPAY_USD:
            todo.append({**q, "user": u, "debt": st["markets"][q["m_debt"]], "coll": st["markets"][q["m_coll"]]})
    todo.sort(key=lambda q: -q["repay_usd"])
    row.update({"liquidatable": len(todo), "repay_usd": round(sum(q["repay_usd"] for q in todo), 2)})
    good, why, cache = [], {}, {}
    for q in todo[:TOP_USERS]:
        for k in ((q["coll"], usdc), (usdc, q["debt"])):
            if k not in cache:
                cache[k] = routes(chain, *k)
        # USDC 以外の借入は、見込みの額の 97% で買う（買えた分だけ返す。返しすぎは清算の関数が断る）
        q["usdc_in"] = q["repay"] if q["debt"] == usdc else int(q["repay_usd"] * 0.97 * 1e6)
        best = None
        for sell in cache[(q["coll"], usdc)]:
            for buy in cache[(usdc, q["debt"])][:1 if best else 2]:
                if time.time() > deadline:
                    break
                one = {**q, "sell": sell, "buy": buy}
                try:
                    got = simulate(chain, vaa, [one], at)
                except Exception as e:  # noqa: BLE001
                    n = classify_revert(e)[1]
                    why[n] = why.get(n, 0) + 1
                    continue
                if got > 0 and (best is None or got > best[0]):
                    best = (got, one)
        if best:
            good.append(best)
    if why:
        row["reverts"] = why
    if not good:
        row["result"] = "no_profit"
        return None
    good.sort(key=lambda x: -x[0])
    top = (good[0][0], [good[0][1]])
    for n in sorted({min(len(good), MAX_IN_ONE), min(len(good), 2)} - {1}, reverse=True):
        if time.time() > deadline:
            break
        try:
            got = simulate(chain, vaa, [q for _, q in good[:n]], at)
        except Exception as e:  # noqa: BLE001
            row["combine"] = classify_revert(e)[1]
            continue
        if got > top[0]:
            top = (got, [q for _, q in good[:n]])
            break
    row.update({"result": "sim_ok", "usdc": round(top[0] / 1e6, 4), "users": [q["user"] for q in top[1]], "singles": [round(g / 1e6, 4) for g, _ in good]})
    return top


def cost_of(chain, st, vaa, liqs, at=None):
    """(ガス, ドル, 見積もりの出所)。値段は Moonwell のオラクル（WETH の市場）。取れなければドルは None。"""
    gas, src = GAS_EXEC + GAS_EACH * len(liqs), "fallback"
    if not at:
        try:
            tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, vaa, liqs, 1).hex(), "gas": hex(SIM_GAS)}
            gas, src = int(rpc(chain, "eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
        except Exception:  # noqa: BLE001
            pass
    m = next((m for m, u in st["markets"].items() if u == WETH), None)
    px = word_int(read_many(chain, [(st["oracle"], cd("getUnderlyingPrice(address)", m))])[0]) / 1e18 if m else 0
    if not 100 < px < 100_000:
        return gas, None, src
    return gas, gas * int(rpc(chain, "eth_gasPrice", []), 16) / 1e18 * px + L1_FEE_USD, src


def settle(st, p, res, block):
    """もう実行できない ＝ 他人が実行した。その取引と、こちらが先に用意できていたかを残す（1 回だけ）。"""
    ex = next((x for x in st.get("executed") or [] if x["block"] > p["block"]), None)
    ready = bool((p.get("rehearsal") or {}).get("result") == "sim_ok")
    kind = "won_race" if p.get("positive_block") and ex and p["positive_block"] < ex["block"] else "lost_race" if ready else "unknown"
    cum = st.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    cum[kind] += 1
    if kind == "lost_race":
        fail(res, "race_lost")
    st["done"] = (st.get("done") or [])[-9:] + [{"tx": p["tx"], "opens": p["opens"], "race": kind, "theirs": ex, "seen_block": block, "rehearsal": p.get("rehearsal")}]


def intent(chain, p, got, liqs, cost, why, opens=None):
    me, mp = executor(chain), min_profit_for(got, int(cost * 1e6) + 1)
    if not me or not mp:
        return None
    r = {"chain": chain, "why": why, "data": "0x" + run_data(chain, bytes.fromhex(p["vaa"]), liqs, mp, me).hex()}
    return {**r, "opens_at": opens} if opens else r


def work(chain, st, p, ts, block, now, deadline, res):
    """予約 1 件。続けて見るなら True、終わりなら False。"""
    if not p["vaa"] or ts > p["opens"] + KEEP_SEC:
        return ts <= p["opens"]
    vaa, left = bytes.fromhex(p["vaa"]), p["opens"] - ts
    if left > 0:                                            # 開く前：予行だけ。成績に数えない
        gap = FAR_SEC if left > 3600 else NEAR_SEC if left > NEAR_SEC else 0
        if now - p.get("t", 0) < gap:
            return True
        p["t"] = now
        row = {"t": int(now)}
        try:
            top = plan(chain, st, vaa, row, deadline, p["opens"] + 1, p.get("watch") if left <= NEAR_SEC else None)
            if left > NEAR_SEC:
                p["watch"] = row.get("watch")
            if top and left <= PRE_SEC:
                cost = cost_of(chain, st, vaa, top[1], p["opens"] + 1)[1]
                if cost is not None and top[0] / 1e6 - cost >= MIN_NET_USD:
                    it = intent(chain, p, top[0], top[1], cost, f"Moonwell の決定の実行と清算（開く前）純益 {top[0] / 1e6 - cost:.2f} ドル", p["opens"])
                    if it:
                        res.setdefault("intents", []).append(it)
        except Exception as e:  # noqa: BLE001
            row["kind"], row["result"] = classify_revert(e)
        row.pop("watch", None)
        p["rehearsal"] = row
        return True
    try:                                                    # 開いた後：まだ実行できるか
        eth_call(chain, {"from": DRY_OWNER, "to": CHAINS[chain]["governor"], "data": "0x" + cd("executeProposal(bytes)", vaa).hex(), "gas": hex(SIM_GAS)})
    except RpcError as e:
        if classify_revert(e)[0].startswith("rpc_"):
            raise
        settle(st, p, res, block)
        return False
    row = {"t": int(now)}
    top = plan(chain, st, vaa, row, deadline, None, p.get("watch"))
    row.pop("watch", None)
    p["live"] = row
    if not p.get("counted") and row.get("liquidatable"):
        p["counted"] = True
        res["opportunities"] += 1
    if not top:
        fail(res, "no_opportunity")
        return True
    gas, cost, src = cost_of(chain, st, vaa, top[1])
    if cost is None:
        fail(res, "price_unreliable")
        return True
    net = top[0] / 1e6 - cost
    row.update({"gas": gas, "gas_src": src, "gas_usd": round(cost, 4), "net_usd": round(net, 4)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return True
    res["sim_positive_now"] += 1
    if now - p.get("intent_t", 0) >= INTENT_AGAIN_SEC:
        it = intent(chain, p, top[0], top[1], cost, f"Moonwell の決定の実行と清算 {len(top[1])} 人 純益 {net:.2f} ドル")
        if it:
            p["intent_t"] = now
            res.setdefault("intents", []).append(it)
    if not p.get("positive_block"):                         # 同じ機会は 1 回だけ数える
        p["positive_block"] = block
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    return True


def step_chain(chain, st, res):
    now = time.time()
    deadline = now + CHAIN_BUDGET_SEC
    b = rpc(chain, "eth_getBlockByNumber", ["latest", False])
    block, ts = int(b["number"], 16), int(b["timestamp"], 16)
    load_markets(chain, st, now)
    scan_gov(chain, st, block, res)
    pend = st.setdefault("pending", {})
    hot = any(p["opens"] - ts <= NEAR_SEC for p in pend.values())
    if not hot:                                             # 開く直前は、借り手集めに時間を使わない
        scan_borrowers(chain, st, block, res)
    for k, p in list(pend.items()):
        try:
            if not work(chain, st, p, ts, block, now, deadline, res):
                pend.pop(k)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "work:" + str(e)[:120])
    if not pend:
        fail(res, "no_opportunity")
    return {"head": block, "markets": len(st["markets"]), "gov_left": max(0, block + 1 - st["gov"]), "borrowers": len(st.get("borrowers", {})),
            "back_left": st.get("back_left"), "pending": [{k: v for k, v in p.items() if k not in ("vaa", "watch")} | {"opens_in_sec": p["opens"] - ts, "vaa": bool(p["vaa"])} for p in pend.values()],
            "done": (st.get("done") or [])[-2:], "race_cum": st.get("race_cum"), "executor": executor(chain), "sec": round(time.time() - now, 2)}


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "sim_positive_now": 0, "chains": {}}
    for chain in CHAINS:
        try:
            res["chains"][chain] = step_chain(chain, state.setdefault(chain, {}), res)
        except Exception as e:  # noqa: BLE001
            fail(res, "market_config_bad" if str(e) == "market_config_bad" else rpc_kind(e))
            res["last_error"] = (chain + ": " + type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
