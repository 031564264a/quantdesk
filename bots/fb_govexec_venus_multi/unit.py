"""fb_govexec_venus_multi：Venus Core（zkSync・Arbitrum・Ethereum）で、決まっている設定の変更（清算の基準の引き下げ＝市場の畳み）を、開いた後に自分で実行し、
同じ取引の中で割れた口座を清算する。元手なし（v3 型の池の flash）。paper。

作り手：builder-pc（Claude Opus 5.6、2026-12-26）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
写し元：bots/fb_govexec_moonwell_multi（決定の実行 → 清算）・bots/fb_liq_venus_{zksync,arb,eth}（Venus の清算と売る道）。
まねた相手（notes/earners/2026-12-25-venus-zksync-threshold-to-zero.md。zkSync 2026-07-14、4 市場の基準が 0 になった時）：
  実行：取引 0xeb76dd3dd0a014d658e5fdd6c8714752e427d15cf429023833672bb1a171da90（ブロック 71165664）が 0xa1b56f19ca5e5b15ef29d38238930ce9f0235312 の execute(240) を呼んだ。開いてから 76 分後。
  清算：0x27bf0903fe4e0ddf1c03744d9b435ff0b0fb39f9（0x27e5d384239763bf8642c3f8ee294565f1c3f1f5866906a696c62c96cd2512f8。1,360.69 USDC.e を返し 約 26.5 ドル残した）・
    0x5ae15eabb65d8be11d368beb6ae843fa1b7d7ee5（0x4bd68bcf0962b6b313559d4cc107f9fc86db2b5c8ac438644084365f2f4b5824。+12.41 USDT）・0x8a7eed6e1afe84265a872fe3e22c8a0458939426。
  3 者で 361 件・約 100 分。実行と清算を同じ取引に入れた人は見つかっていない（この単位がするのは、2 つをつなげた形）。
期待値：1 回の畳みで 50〜500 ドル（ガスの前の見込み。推測）。根拠：zkSync の 1 つ前のブロックの再現で、いちばん大きい 3 人だけで +105.94 ドル。相手の 361 件の合計は 約 300〜450 ドルとみられる。
  予約が出るまでは 0。直近 14 日の利益も 0。予告の間に借り手が返して減るのがふつうなので、残っている借金（12-26：arbitrum 約 29 万・ethereum 約 56 万ドル、
  zksync は本当の借金 約 8.5 万ドル）がそのまま割れるわけではない。
うまくいっている印：last_proposal が増え、予約が出ると pending に 1 件・rehearsal に cut（下がる市場）と at_risk が出て、result が sim_ok。
だめな印：errors が毎回。予約があるのに rehearsal が無い・no_payload（中身のログが読めない）。cut があるのに users が少ない（借り手の名簿が足りない）。
待っている出来事：各チェーンの OmnichainGovernanceExecutor に届く、清算の基準を下げる予約（届いてから 48 時間後に、だれでも実行できる）。次の時刻は届くまで分からない。
  12-26 00:14 に、いま予約されているものは 3 チェーンとも 0 件。optimism と unichain はもう全市場の基準が 0（畳み済み）なので、同じ畳みが残りの 3 つに来るかを待つ。
一度きり：チェーンごとに数回まで（畳みは市場ごと・段階ごとに来る）。zkSync は 9 市場のうち 5 つが残っている。
間に合うか：前の予約（どちらも 2026-12-17 に開いた。中身は清算と無関係）は、開いてから arbitrum 85,692 秒・ethereum 85,668 秒（約 23.8 時間）後に実行された。zkSync の 240 番は 76 分後。
  ＝開いた瞬間の取り合いは、この 3 回では無かった。清算を伴う時に相手が待ってくれるかは未確認。
正直な限界：
  - 借り手は Borrow・LiquidateBorrow のログから少しずつさかのぼって集める。集め終わるまで（arbitrum は 1 日半ほどの見込み）は知らない借り手がいる。
  - 担保の合計が 100 ドル以下の口座は取らない（pick_liqs の説明）。wUSDM の担保のように引き出せないものは、試算が取り消しになるので選ばれない。
  - 換金は v3 型の池と SyncSwap（zksync）だけ。GM トークン（arbitrum）・sUSDS（ethereum）の担保には道が無いことがある（no_route と数える）。
  - 中継が state override の eth_call（番地にコードを置く形）を通すかは、3 チェーンとも公開ノードでしか確かめていない。
  - zksync は live/limits.yaml のガス価格の表に無い（1 回・1 日の金額の上限で守られる）。共有の実行契約が zksync にあるかは未確認。
割り込みではない：未確定の取引は見ない。だれでも呼べる実行の関数を、開いた後に自分で呼ぶだけ。
やること（30 秒ごと、チェーンごと）：
  1. lastProposalReceived() で新しい予約を拾い、受け取った時のログから中身（宛先と呼び出し）を取り出す。
  2. 借り手の名簿を、新しい側と古い側へ読む。
  3. 予約があれば、中身を先に実行した後の世界（1 回の eth_call の中だけ）で、割れる人と清算の儲けを試す。開く前は予行だけで、成績に数えない。
  4. 開いた後は、本番と同じ取引（execute → 借りる → 清算 → 引き出し → 売る → 返す）を試し、ガス後プラスなら依頼を出す。
  5. だれかが先に実行していたら記録し、3 時間は残りの清算を続ける。
自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_govexec_venus_multi"
RELAY = "http://127.0.0.1:8545/paper/"
ZERO = "0x" + "0" * 40
# 番地は 12-26 に公開ノードで確かめた。comptroller は既存の fb_liq_venus_* と同じ。gov は comptroller.owner()（タイムロック）→ admin() の答え。
# factories：(工場, 手数料の段)。cash：借りて返せる通貨（送る係の CASH にあるものだけ）＝途中に挟む通貨も兼ねる
CHAINS = {
    "zksync": {"comptroller": "0xdde4d098d9995b659724ae6d5e3fb9681ac941b1", "gov": "0xa1b56f19ca5e5b15ef29d38238930ce9f0235312",
               "multicall": "0xf9cda624fbc7e059355ce98a31693d299facd963", "weth": "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91",
               "cash": ("0x3355df6d4c9c3035724fd0e3914de96a5a83aaf4", "0x1d17cbcf0d6d143135ae902365d2e5e2a16538d4",
                        "0x493257fd37edb34451f62edf8d2a0c418852ba4c", "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91"),
               "factories": (("0x8fda5a7a8dca67bbcdd10f02fa0649a937215422", (100, 500, 3000, 10000)),
                             ("0x1bb72e0cbbea93c08f535fc7856e0338d7f7a8ab", (100, 500, 2500, 10000))),
               "sync": "0xf2dad89f2788a8cd54625c60b55cd3d2d0aca7cb", "log_chunk": 20_000, "back_blocks": 32_000_000, "l1_usd": 0.0},
    "arbitrum": {"comptroller": "0x317c1a5739f39046e20b08ac9beea3f10fd43326", "gov": "0xc1858cce6c28295efd3ee742795bda316d7c7526",
                 "multicall": "0xca11bde05977b3631167028862be2a173976ca11", "weth": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
                 "cash": ("0xaf88d065e77c8cc2239327c5edb3a432268e5831", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9",
                          "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"),
                 "factories": (("0x1f98431c8ad98523631ae4a59f267346ea31f984", (100, 500, 3000, 10000)),),
                 "sync": None, "log_chunk": 10_000, "back_blocks": 320_000_000, "l1_usd": 0.02},
    "ethereum": {"comptroller": "0x687a01ecf6d3907658f7a7c714749fac32336d1b", "gov": "0xd70ffb56e4763078b8b814c0b48938f35d83be0c",
                 "multicall": "0xca11bde05977b3631167028862be2a173976ca11", "weth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
                 "cash": ("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "0xdac17f958d2ee523a2206206994597c13d831ec7",
                          "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0x6b175474e89094c44da98b954eedeac495271d0f"),
                 "factories": (("0x1f98431c8ad98523631ae4a59f267346ea31f984", (100, 500, 3000, 10000)),),
                 "sync": None, "log_chunk": 10_000, "back_blocks": 8_000_000, "l1_usd": 0.0},
}
# 名簿の始まり（20 バイトの番地をつなげたもの）。zksync は 2026-07-14 の後に清算された 99 人、ほかは既存の fb_liq_venus_* の名簿
SEED = {
    "zksync": "02582dd9981cf86cf77a35593496394083f610e5038c9de7902ae71da851684a6eef67c1fbf6097006478c27c23e73c40757216a620339fd8788ecca082dbaa38d0321803e4c498e4e92b020c11cb5b909a6606c269b6c9880e65041ff230c20e2146bd90dc5e90e62dc4bf248857604ecd72a44086506b3101c3b3e34a2437a65a40db043c9fc0a544d84ce10d163564784748c64a64fe8f3a23dfcd22442871328ca749574f573a811a20f6592728e0574b17e13be30910561ebbfa6755f8af06a6b4c56b90fc314654b04812f65aff4f690cfd0860fb6b84c92ba1546ed274503ec87d3f3d31858c0185f5acea5901b125a5b32aefb13e95669abc1fd5d8d4149c2a71b304ce02d0a46367e073a5bcd690ab8192428c91dd4133e3afb719157980c94c5a3c0a4fa6b580521d574bdfaec95a08ae97befad753d5581c6439521f9c2e94c31904ef075bd61316e15e0d7c9734223f94abc0ccd2e0d5a4f6f3bf89086dd5797996327c72c4b8e097684bf0c14693b3c8ee4be8e08cb2a757cca22e46c4aab252fda8cfdb02d91aed1c72bad3b9c90eada76ef55ff70d3818a74a39865c32dd85f6f1740d513466e5c82491c5b7778705b942e6fc8f80faff8f53e45389b3189718fe5f2866436d144b70522db6137f58ddb8a412748486ba78837264bafda44534a729e5190731794523af0a9c941838c50094ce2bb71fb68c47197ab3eda1e7d9641acd5245724421f8ae822f2b0c52c51610ee5a74202b5ce852076a0a4b6e47b1eee8368a5e28e61454def0cca5303ac69013810fe7b4d60a8605d5547400da4c778655e7e8b4c72557289321dff098d48630766935b5a53c3dc07554dffd2c3f244f2284a4fbaccf1b987338252223fce34fc02a98c93434b1a5f1f92c852dca40ab1aaa1b74e7bee7c0eef50dd6fcc6fb827aaf92358710d94230168e8c1ef5255ba61aa23d11859d219771201fc8a85c8e9e953c700a6c08965e34d2dae7abcfeae081488acf855826f7459236341ee817f0478ee7832cd6f2e7f56305347e3781959482161b540a4887c1bb8687957b2ec90c520ffe23656b2b347a085ce8ae3ab085b369d5b09145bfdd372ea1053558a1459e5880f5ca3cecc394448804e482c17ec0c7434686bfaee5e3f3b2d3e118feb730bf0ae620f6ddeb49f3fca61a41369a3624b203b794151566f9902feca061462f25d0944a1b512a1d77e4dede57f72ffc8ef25698507132dcd2790ccba43f86170a6d93cfae06c6fb651cdd003a7eba1998e9c77d9ee0eca102e867001ea6a2c7bcf12654641e5bd47c616c8a08f8771afec92815dbf3dec8f8f7043ff6a2e1f1cbcbb7207d02c941d5f2784f104e9371ef3f62fc25a997245686ae7abfb240bc3551289e2176f01567055734970d712dbdcd6d90f3a6d766b9c015e2de8fa79ee88ed9a5b58438001392c172eb428bb118ae47a1b4fb2518a7d8a2156f312c11c6a5ffb674c727ad53bba1004e46dd456316912d55dbc5d311a037cfd91e5f136a3673b36f956c1dae93c7d7e27517df220262a4c9ca1fa9b7224bc6f7f4572a892cc825519f883a0fcc728f78d0c3daafaa2fcd1691f85808af9911b875192f3f8334fed02ecae664f038b161e58c6486a31f95d508b0dbdadb856b6594b906705264e02eed0a830b69be997c264f4b853c191c4fd52e265fa8ed9667afdcb0d9b8a187a29de94e72661ccba700450d24c0fb78ce65f4a71b9d09ab227f9d530f545a75fcf0c13c5d360f09c6084a4a51a0c741abe305cc4771edec7daffe371b071a59160000c32f21c15611400667a2ea3f21d9a14ac262c4bdbafa37bd5be6ad57d5119d81276ad95b3ab9c70732f345542c8ac6b30d44d8955036f3ab4c7567c2ffdca6bf2a0c6a56b00d160a7427e72b69b6eb6e99f1f5fcd3a3ba6a47be5e08d6280c9b8043f76dd8dcf3c0256e557498a59922ef770f4b918f5334a1bb83f66419341e82bc30efcb801cabc41695cfb12227a729c450b87265fea9f2c2d1ebce7128b9478bcc14d55a46ec540e456fcf93263c069d60c9cdceb46976216d8a0871afcf3760a13c531a8abe66506295e23a0fd8f0ce1730c8d153fc6ec6220399aaa4444c6c866392a52db6160dd08c863b4ba2173e84d9549fcb7ef09caecaca99714cf9631ec83ca364ac4b21276258ae0d3520e64d9d210ae3ea4bb169163f4e9876109a2c204ad3a87d30a0b15dc529a8a6b76d8df191e86ab5e39fe4dd3d6399ca2834d54de7570b2440ed5d35df687a2d5fc10af36af1b0dfe01b5be8d7f889c3c1a03e5d8e2eb4d03913b3dcf7e5cad56cdf3d13e465baadc1c5a3d2173d6bcc0d6a62b7e94c00f88ddbae8dc1df2305e9c94b8bb0fae86603a147e4a6fa161e38dc0a28be5e8c804a7a7dcb3154d082de3007be49f4ca879cad2b68a336c841f5e13f95ec5ba1be551c9fe09ca5a536add5fec27929e8fa6a73f4ee7eac06df8679dd6e3e837f05d95a917c6c7b40aeeac50e12d9a2f827a571d12d253ada5f02de84bf1e25b3486b90b46cf0a828ea1c068a951c2c930f6a6f520455135f69ce093d3f72d33c2a1b72a39f7547ccb53d4e8f5edc5e6001cd6a82ac6b330e1f8559f2c79bfddf8220fd19f2f424ee5898b6c49f8816b998a4c62efcbc0af619924f8b56f07d3d5f93457533efd041d2a5200a82cca718fcdc42103f9f75135cccc1b219b73c7c034534699dd5f986efa4969022b9758e88f848fc25f0449028f3ee6a5fbf1eaf4b68f24d5cf0531f68f05fc4a06f27ac7",
    "arbitrum": "031ab247467c3aa3bb03599ca1d93232e39c88ac07192168e6941f900ba9ef2ef1a628b0c1be002521ca53a9e918aa7b874425fba6a42c78cef617ce38228480ebecf28f209764123a9599a07c672c365bfdebfaa92ef8c1b5415ba1f4c4efa71c6981ee9056b4284f59176d8bf467837011283652fd8d3cbec4722cb8903a46b0434421da87ee683cd3a284c43f432a0d3722d23d82860e1ce9e90815d0e71dcb89c15887bb291c57074f56b45faadd30d1a5f1eb2b5ef9eb8d1d7c7ede7cf7d2cdad81d6d94b1d",
    "ethereum": "0c7f20b370dc0cbb8fee56a7e8e1de0d80ddd4d62167bc3d84785b299de271e4573af4088486f17e22203e23c0ecec265b19a7173b095f91a9b0ab103be4787aab570d0c5a879c60bd7fe4d38e3e8f0347c0fd967ebb81d3c4d5f1c558759900e9f4112976102eb71c3580265e08785f0659bb4119e041e789dd0afd201ed8210aa4f822b0a28c7f8f486f6facd4b4c3fdfd8d0f72399f6dea9828d249653407ca5b804f1b954d9b04b8c9096e69864d717191dfecf8037a65f077022d4266083f2934ae359dd838",
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1e6"   # 仮の置き場所（試算はいつもここ。本番の番地は依頼を作る時だけ使う）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"  # 仮の owner

E18 = 10 ** 18
CHAIN_BUDGET_SEC = 45         # 1 回・1 チェーンに使ってよい時間
SIM_MIN_SEC = 20              # 読みが長引いても、試算に残す時間
LOG_MIN, LOG_LAG, LOG_TIMEOUT = 100, 2, 10
FWD_CHUNKS, BACK_CHUNKS, BACK_BUDGET_SEC = 3, 6, 5
MAX_BORROWERS = 20_000
READ_CHUNK, LIQ_CHUNK = 100, 25
MARKETS_TTL = 6 * 3600
ROUTES_TTL = 3600
ID_BACK = 20                  # 初回に見直す予約の番号の数
FAR_SEC, NEAR_SEC = 1800, 300 # 予行の間：開くまで 1 時間より長い時・短い時
IDLE_SEC = 600                # 開いた後、割れる人がいない予約を見直す間
KEEP_SEC = 3 * 3600           # だれかが実行した後も、この間は残りを取りに行く（zkSync は 約 100 分続いた）
NEAR_USD = 200.0              # 実行の後の余裕がこれより小さい人は、割れていなくても見続ける
WATCH_MAX, TOP_USERS, MAX_IN_ONE, ROUTES, MAX_INTENTS = 400, 10, 4, 6, 3
SIM_GAS, READ_GAS = 12_000_000, 25_000_000
GAS_EXEC, GAS_EACH = 1_000_000, 900_000     # 見積もりが使えない時のガス
MIN_REPAY_USD, MIN_NET_USD = 5.0, 0.05
ASK_GAP, ASK_MAX = 60, 10     # 同じ顔ぶれの依頼を出し直す間（秒）と、回数の上限
HUGE = 2 ** 200
MIN_SQRT, MAX_SQRT = 4295128740, 1461446703485210103287273052203988822378723970341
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
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
T_RECEIVED = "0x" + kec(b"ProposalReceived(uint256,address[],uint256[],string[],bytes[],uint8)").hex()
QUEUED, EXECUTED = 1, 2       # state(id) の答え（12-26 に確かめた。0 は取り下げ）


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


def eth_call(chain, tx, override=None):
    return bytes.fromhex(rpc(chain, "eth_call", [tx, "latest"] + ([override] if override else []), 30)[2:])


def many_data(calls):
    return "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])).hex()


def read_many(chain, calls, n=READ_CHUNK):
    """まとめて読む。→ [bytes か None]"""
    out = []
    for i in range(0, len(calls), n):
        raw = eth_call(chain, {"to": CHAINS[chain]["multicall"], "data": many_data(calls[i:i + n]), "gas": hex(READ_GAS)})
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


def reason(d):
    """共有の契約の取り消しの中身 → 短い名前（step 外.中:理由の 4 バイト）。"""
    where = []
    while d[:4] == E_STEP:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            break
        where.append(str(i))
    return ("step" + ".".join(where) + ":" if where else "") + ("0x" + d[:4].hex() if d else "no_data")


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def commands(targets, sigs, datas):
    """予約の中身 → [(宛先, 呼び出し)]。タイムロックと同じ組み立て（名前が空なら data をそのまま）。"""
    return [(t.lower(), sel(s) + bytes(d) if s else bytes(d)) for t, s, d in zip(targets, sigs, datas)]


def usd(amount, price):
    """Venus のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def pick_liqs(user, pos, cash_tokens, close_factor, incentive, min_coll):
    """借り手の建玉から清算の候補を出す（最大 2 つ）。pos：[{m, asset, coll, borrow, price, cash}]。
    担保の合計が min_coll（100 ドル）以下の口座は liquidateBorrow が断られるので出さない。口座ごとの liquidateAccount は、返す額が実行の瞬間の借金とぴったり
    同じでないと断られる（多ければ TooMuchRepay）ので作っていない。zkSync の実行の 1,000 ブロック後で、その形の返済は 13 人・合計 約 250 ドル（12-26 に数えた）。"""
    debts = [p for p in pos if p["borrow"] and p["price"]]
    colls = [p for p in pos if p["coll"] and p["price"]]
    ok = [p for p in debts if p["asset"] in cash_tokens]
    if not ok or not colls:
        return []
    inc = max(incentive, E18) / 1e18
    total, take = sum(usd(p["coll"], p["price"]) for p in colls), lambda p: usd(min(p["coll"], p["cash"]), p["price"])
    d = max(ok, key=lambda p: usd(p["borrow"], p["price"]))
    big = max(colls, key=take)
    if total <= min_coll:
        return []
    pairs = [(d, big)]
    same = [p for p in ok if p["coll"]]                       # 同じ通貨の担保は売らずに返せる（急落の日の勝者の形。fb_liq_venus_eth）
    if same:
        s = max(same, key=lambda p: min(usd(p["borrow"], p["price"]) / 2, take(p)))
        if (s["m"], s["m"]) != (d["m"], big["m"]):
            pairs.append((s, s))
    out = []
    for a, c in pairs:
        repay = min(a["borrow"] * close_factor // E18, int(take(c) / inc * 0.98 * 1e36 / a["price"])) * 999 // 1000
        if repay > 0:
            out.append({"user": user, "m_debt": a["m"], "debt": a["asset"], "m_coll": c["m"], "coll": c["asset"],
                        "repay": repay, "repay_usd": usd(repay, a["price"]), "price": a["price"]})
    return out


def swap_steps(me, path):
    """path＝[(種類, 池, 渡す通貨, 受け取る通貨, 預かり口)]。量はいつも、その時に持っている分の全部。"""
    out = []
    for kind, pool, a, b, vault in path:
        if kind == "v3":
            up = int(a, 16) < int(b, 16)
            out.append((pool, pool, a, 68, cd("swap(address,bool,int256,uint160,bytes)", me, up, 0, MIN_SQRT if up else MAX_SQRT, b"")))
        else:                                                 # SyncSwap：預かり口へ送る → 池の分として預ける → 替える（2 ＝ ラップしたままの ERC20 で受け取る）
            out += [(a, ZERO, a, 36, cd("transfer(address,uint256)", vault, 0)), (vault, ZERO, ZERO, 0, cd("deposit(address,address)", a, pool)),
                    (pool, ZERO, ZERO, 0, cd("swap(bytes,address,address,bytes)", encode(["address", "address", "uint8"], [a, me, 2]), me, ZERO, b""))]
    return out


def run_data(chain, pid, liqs, flash, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。liqs は借金の通貨が同じものだけ。flash＝(池, 借りる通貨が token0 か)。
    決定の実行（pid が None なら入れない）→ 池の flash で借りる →（中で）1 人ずつ 承認・清算・引き出し・売る → 契約が元本と手数料を返す。"""
    c, debt, inner = CHAINS[chain], liqs[0]["debt"], []
    for q in liqs:
        inner += [(debt, ZERO, ZERO, 0, cd("approve(address,uint256)", q["m_debt"], q["repay"])),
                  (q["m_debt"], ZERO, ZERO, 0, cd("liquidateBorrow(address,uint256,address)", q["user"], q["repay"], q["m_coll"])),
                  (q["m_coll"], ZERO, q["m_coll"], 4, cd("redeem(uint256)", 0))] + swap_steps(me, q["path"])
    total = sum(q["repay"] for q in liqs)
    amt = (total, 0) if flash[1] else (0, total)
    steps = [(flash[0], flash[0], ZERO, 0, cd("flash(address,uint256,uint256,bytes)", me, *amt, encode(["uint256", "uint256", STEP_T], [*amt, inner])))]
    if pid is not None:                                       # 失敗しても続ける形で呼ぶ。同じブロックで先に実行した人がいても、清算に進める
        steps.insert(0, (c["multicall"], ZERO, ZERO, 0, bytes.fromhex(many_data([(c["gov"], cd("execute(uint256)", pid))])[2:])))
    left = sorted({x for q in liqs for x in (q["coll"], q["m_coll"], *(h[3] for h in q["path"]))} - {debt})
    return S_RUN + encode(RUN_TYPES, [steps, debt, min_profit, left])


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。届かなければ None（依頼を出さない）。"""
    low = cost * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def executor(chain):
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(chain)
    return a.lower() if a else None


# ---------- 決定の後の世界で動かす ----------

def world(chain, p, mode, calls, first=True, gas=READ_GAS):
    """決定が実行された後の状態で calls を順に呼ぶ（1 回の eth_call の中。本物の状態は変わらない）。→ [(通ったか, 戻り)]
    pre：開く前。タイムロックの番地に「まとめて呼ぶだけのもの」を仮に置き、予約の中身をそのまま先に呼ぶ。時刻は進めない（進めると値段の係が古いと断る）。
    open：開いた後。execute を先に呼ぶ（first=False なら入れない＝本番の取引がその中で自分で呼ぶ）。done：もう実行された。"""
    who = p["timelock"] if mode == "pre" else DRY_OWNER
    head = [(t, bytes.fromhex(d)) for t, d in p["cmds"]] if mode == "pre" else [(CHAINS[chain]["gov"], cd("execute(uint256)", p["id"]))] if mode == "open" and first else []
    code = RUNTIME.replace(DRY_OWNER[2:], who[2:])
    tx = {"from": ZERO[:-2] + "e1", "to": who, "data": many_data(head + calls), "gas": hex(gas)}
    got = decode(["(bool,bytes)[]"], eth_call(chain, tx, {who: {"code": MULTI}, DRY_ADDR: {"code": code}}))[0]
    for i in range(len(head)):
        if not got[i][0]:
            raise RpcError({"message": f"execution reverted: 決定の {i} 番目が通らない " + reason(bytes(got[i][1])), "data": "0x"})
    return [(ok, bytes(r)) for ok, r in got[len(head):]]


def simulate(chain, p, mode, liqs, flash):
    """本番と同じ取引を仮の番地で動かす。最低利益を届かない額にして呼び、NoProfit に出る額を儲けとして読む。→ (儲け か None, 理由)"""
    data = run_data(chain, p["id"] if mode == "open" else None, liqs, flash, HUGE)
    ok, r = world(chain, p, mode, [(DRY_ADDR, data)], first=False, gas=SIM_GAS + (0 if mode != "pre" else 8_000_000))[0]
    if not ok and r[:4] == E_NOPROFIT:
        return word_int(r[4:]), "ok"
    return None, reason(r)


# ---------- 読む ----------

def load_markets(chain, st, now):
    if st.get("markets") and now - st.get("markets_t", 0) < MARKETS_TTL:
        return
    k = CHAINS[chain]["comptroller"]
    r = read_many(chain, [(k, cd(s)) for s in ("getAllMarkets()", "closeFactorMantissa()", "liquidationIncentiveMantissa()", "minLiquidatableCollateral()", "oracle()")])
    if any(not x for x in r):
        raise ValueError("market_config_bad")
    ms = [m.lower() for m in decode(["address[]"], r[0])[0]]
    und = read_many(chain, [(m, cd("underlying()")) for m in ms])
    if not ms or any(not x for x in und):
        raise ValueError("market_config_bad")
    st.update({"markets": {m: word_addr(x) for m, x in zip(ms, und)}, "cf": word_int(r[1]), "inc": word_int(r[2]), "min_coll": word_int(r[3]) / 1e18,
               "oracle": word_addr(r[4]), "markets_t": now})


def logs(chain, addr, topics, frm, to):
    return rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addr, "topics": topics}], LOG_TIMEOUT) or []


def narrow(chain, st, e, res, what):
    """ログの読みの失敗。幅のせい（断り・時間切れ）なら次は半分にする。"""
    k = rpc_kind(e)
    fail(res, k, what + ":" + str(e)[:110])
    if k == "rpc_range" or "timed out" in str(e).lower():
        st["chunk"] = max(LOG_MIN, st.get("chunk", CHAINS[chain]["log_chunk"]) // 2)


def borrowers_in(lgs):
    out = set()
    for x in lgs:
        t = x.get("topics") or []
        i = 1 if t and t[0] == T_BORROW else 2 if t and t[0] == T_LIQ else 0
        if i and len(t) > i:
            out.add("0x" + t[i][-40:].lower())
    return out


def scan_borrowers(chain, st, head, res):
    """借り手の名簿。新しい側は毎回、古い側は持ち時間の中で少しずつさかのぼる。"""
    known, ms, top = st.setdefault("borrowers", {}), list(st["markets"]), head - LOG_LAG
    if not st.get("seeded"):
        st["seeded"] = 1
        for i in range(0, len(SEED[chain]), 40):
            known["0x" + SEED[chain][i:i + 40]] = 1
    st.setdefault("fwd", top)
    st.setdefault("back", st["fwd"])
    st.setdefault("floor", max(0, st["fwd"] - CHAINS[chain]["back_blocks"]))
    t0 = time.time()
    for i in range(FWD_CHUNKS + BACK_CHUNKS):
        w, fwd = st.get("chunk", CHAINS[chain]["log_chunk"]), i < FWD_CHUNKS
        if fwd:
            frm, to = st["fwd"] + 1, min(top, st["fwd"] + w)
        else:
            frm, to = max(st["floor"], st["back"] - w), st["back"]
            if time.time() - t0 > BACK_BUDGET_SEC or st["back"] <= st["floor"] or len(known) >= MAX_BORROWERS:
                break
        if frm > to:
            continue
        try:
            got = borrowers_in(logs(chain, ms, [[T_BORROW, T_LIQ]], frm, to))
        except Exception as e:  # noqa: BLE001
            narrow(chain, st, e, res, "borrow")
            break
        st["chunk"] = min(CHAINS[chain]["log_chunk"], max(w, w * 5 // 4))      # 狭めた幅は、読めるたびに少しずつ戻す
        for a in got:
            if len(known) < MAX_BORROWERS:
                known[a] = 1
        st["fwd" if fwd else "back"] = to if fwd else frm


def block_near(chain, head, ts, want):
    """時刻 want に近いブロックを、2 点の間をならして探す（最大 6 回）。"""
    t = lambda n: int(rpc(chain, "eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)  # noqa: E731
    hi, hi_t = head, ts
    lo = max(1, head - 5000)
    lo_t = t(lo)
    n = lo
    for _ in range(6):
        n = min(head, max(1, hi - int((hi_t - want) * (hi - lo) / max(1, hi_t - lo_t))))
        got = t(n)
        if abs(got - want) <= 120 or n in (lo, hi):
            break
        lo, lo_t = n, got
    return n


def add_proposal(chain, st, pid, eta, kind, head, ts):
    """予約 1 件：受け取った時のログから中身（宛先と呼び出し）を取り出して覚える。"""
    g = CHAINS[chain]["gov"]
    lock = word_addr(read_many(chain, [(g, cd("proposalTimelocks(uint256)", kind))])[0])
    delay = word_int(read_many(chain, [(lock, cd("delay()"))])[0])
    n, w = block_near(chain, head, ts, eta - delay), CHAINS[chain]["log_chunk"] // 2
    got = logs(chain, g, [T_RECEIVED, "0x" + pid.to_bytes(32, "big").hex()], max(0, n - w), min(head, n + w))
    if not got:
        raise ValueError(f"予約 {pid} の中身のログが見つからない")
    t, _, s, d, _ = decode(["address[]", "uint256[]", "string[]", "bytes[]", "uint8"], bytes.fromhex(got[0]["data"][2:]))
    st.setdefault("pending", {})[str(pid)] = {"id": pid, "eta": eta, "timelock": lock, "cmds": [[a, x.hex()] for a, x in commands(t, s, d)], "tx": got[0].get("transactionHash")}


def scan_gov(chain, st, head, ts, res):
    """新しい予約を拾う。読めなかった番号は次の回にまた試す。"""
    g = CHAINS[chain]["gov"]
    last = word_int(read_many(chain, [(g, cd("lastProposalReceived()"))])[0])
    todo = st.setdefault("todo", [])
    todo += list(range(st.get("last", max(0, last - ID_BACK)) + 1, last + 1))
    st["last"] = max(last, st.get("last", 0))
    if not todo:
        return
    r = read_many(chain, [(g, cd(s, i)) for i in todo for s in ("proposals(uint256)", "state(uint256)")])
    keep = []
    for j, i in enumerate(todo):
        a, s = r[2 * j], r[2 * j + 1]
        if not a or word_int(a) != i or not s or word_int(s) != QUEUED:
            continue                                          # 別のチェーンの番号・もう実行された・取り下げ
        try:
            add_proposal(chain, st, i, word_int(a, 1), word_int(a, 4), head, ts)
        except Exception as e:  # noqa: BLE001
            keep.append(i)
            fail(res, "no_payload" if isinstance(e, ValueError) else rpc_kind(e), f"proposal {i}:" + str(e)[:100])
    st["todo"] = keep


def terms(chain, st, p, mode):
    """市場ごとの清算の基準（markets() の 3 つ目の語。2 つ目は借りられる率なので見ない）を、決定の前と後で。→ (下がった市場, 前, 後)"""
    ms, k = list(st["markets"]), CHAINS[chain]["comptroller"]
    calls = [(k, cd("markets(address)", m)) for m in ms]
    old = {m: word_int(x, 2) for m, x in zip(ms, read_many(chain, calls))}
    new = {m: word_int(r, 2) for m, (ok, r) in zip(ms, world(chain, p, mode, calls)) if ok}
    return [m for m in ms if new.get(m, old[m]) < old[m]], old, new


def at_risk(chain, st, p, mode, users, stop):
    """決定の後に割れている人 [(足りないドル, 借り手)]（大きい順）・見続ける人・読めなかった人数。"""
    k = CHAINS[chain]["comptroller"]
    now = read_many(chain, [(k, cd("getAccountLiquidity(address)", u)) for u in users])
    # どちらも 0 ＝ 空の口座。決定の前からもう割れている人は、決定と関係ない（fb_liq_venus_* の持ち場・引き出せない不良債権）ので、実行されるまでは数えない
    live = [u for u, r in zip(users, now) if r and (word_int(r, 1) or (mode == "done" and word_int(r, 2)))]
    risk, near, left = [], [], 0
    for i in range(0, len(live), LIQ_CHUNK):
        part = live[i:i + LIQ_CHUNK]
        if time.time() > stop:
            left += len(part)
            continue
        for u, (ok, r) in zip(part, world(chain, p, mode, [(k, cd("getAccountLiquidity(address)", u)) for u in part])):
            if not ok or len(r) < 96:
                left += 1
                continue
            room, short = word_int(r, 1) / 1e18, word_int(r, 2) / 1e18
            if short > 0:
                risk.append((round(short, 4), u))
            if short > 0 or room < NEAR_USD:
                near.append((room - short, u))
    return sorted(risk, reverse=True), [u for _, u in sorted(near)[:WATCH_MAX]], left


def prices(chain, st):
    ms = list(st["markets"])
    return {m: word_int(x) for m, x in zip(ms, read_many(chain, [(st["oracle"], cd("getUnderlyingPrice(address)", m)) for m in ms]))}


def positions(chain, st, users, px):
    k, ms = CHAINS[chain]["comptroller"], list(st["markets"])
    cash = {m: word_int(x) for m, x in zip(ms, read_many(chain, [(m, cd("getCash()")) for m in ms]))}
    inn = {u: [m.lower() for m in decode(["address[]"], r)[0]] if r else [] for u, r in zip(users, read_many(chain, [(k, cd("getAssetsIn(address)", u)) for u in users]))}
    ask = [(u, m) for u in users for m in inn[u] if m in st["markets"]]
    out = {u: [] for u in users}
    for (u, m), x in zip(ask, read_many(chain, [(m, cd("getAccountSnapshot(address)", u)) for u, m in ask])):
        if x and len(x) >= 128 and word_int(x) == 0 and (word_int(x, 1) or word_int(x, 2)):
            out[u].append({"m": m, "asset": st["markets"][m], "coll": word_int(x, 1) * word_int(x, 3) // E18, "borrow": word_int(x, 2), "price": px[m], "cash": cash[m]})
    return out


def pools(chain, st, pairs, now):
    """通貨の組ごとの池 [(種類, 池, 預かり口, 手数料, {通貨: 池にある量})]。ROUTES_TTL の間は覚えたものを使う。"""
    c, memo = CHAINS[chain], st.setdefault("pools", {})
    key = lambda a, b: "|".join(sorted((a, b)))  # noqa: E731
    todo = sorted({key(a, b) for a, b in pairs if a != b and now - memo.get(key(a, b), {"t": 0})["t"] > ROUTES_TTL})
    if not todo:
        return memo
    ask = [(k, "v3", f, fee) for k in todo for f, fees in c["factories"] for fee in fees] + ([(k, "sync", c["sync"], 2000) for k in todo] if c["sync"] else [])
    r = read_many(chain, [(f, cd("getPool(address,address,uint24)", *k.split("|"), fee) if kind == "v3" else cd("getPool(address,address)", *k.split("|"))) for k, kind, f, fee in ask])
    got = [(k, kind, word_addr(x), fee) for (k, kind, _, fee), x in zip(ask, r) if x and word_int(x)]
    more = []
    for k, kind, pool, _ in got:
        a, b = k.split("|")
        more += [(pool, cd("getReserves()")), (pool, cd("vault()"))] if kind == "sync" else [(a, cd("balanceOf(address)", pool)), (b, cd("balanceOf(address)", pool))]
    z = read_many(chain, more)
    for k in todo:
        memo[k] = {"t": now, "p": []}
    for i, (k, kind, pool, fee) in enumerate(got):
        a, b = k.split("|")                                   # 番地の小さい順＝池の token0・token1 の順（key で並べてある）
        x, y = (word_int(z[2 * i]), word_int(z[2 * i], 1)) if kind == "sync" else (word_int(z[2 * i]), word_int(z[2 * i + 1]))
        memo[k]["p"].append([kind, pool, word_addr(z[2 * i + 1]) if kind == "sync" else ZERO, fee, {a: x, b: y}])
    return memo


def routes(chain, st, a, b, px, now):
    """a → b の道を、いちばん浅い所にあるドルの大きい順に。直・1 つ挟む・2 つ挟む（WETH とドルの通貨）。"""
    if a == b:
        return [[]]
    c = CHAINS[chain]
    mids = [x for x in c["cash"] if x not in (a, b)]
    ways = [(a, b)] + [(a, x, b) for x in mids] + [(a, c["weth"], x, b) for x in mids if x != c["weth"] and c["weth"] not in (a, b)]
    memo = pools(chain, st, [h for w in ways for h in zip(w, w[1:])], now)
    val = {st["markets"][m]: p for m, p in px.items()}

    def legs(x, y, n):
        ps = [(usd(p[4][y], val.get(y, 0)), (p[0], p[1], x, y, p[2])) for p in memo["|".join(sorted((x, y)))]["p"]]
        return sorted((q for q in ps if q[0] > 100), reverse=True)[:n]

    out = []
    for w in ways:
        done = [(float("inf"), [])]
        for h in zip(w, w[1:]):
            done = [(min(d, v), path + [leg]) for d, path in done for v, leg in legs(*h, 3 if len(w) == 2 else 2)]
        out += done
    out = [(d, path) for d, path in out if len({h[1] for h in path}) == len(path)]
    return [path for _, path in sorted(out, key=lambda q: (-q[0], len(q[1])))[:ROUTES]]


def flash_pool(chain, st, debt, need, used, now):
    """need を借りられて、売る道（used）と重ならない v3 型の池のうち、手数料のいちばん安いもの。→ (池, debt が token0 か) か None"""
    memo = pools(chain, st, [(debt, x) for x in CHAINS[chain]["cash"]], now)
    ok = []
    for k, v in memo.items():
        if debt in k.split("|"):
            ok += [(p[3], -p[4][debt], p[1], k.split("|")[0] == debt) for p in v["p"] if p[0] == "v3" and p[4][debt] > need * 101 // 100 and p[1] not in used]
    return min(ok)[2:] if ok else None


# ---------- 選んで試す ----------

def plan(chain, st, p, mode, row, deadline, users):
    """割れる人を選び、1 人ずつ道を変えて試し、同じ通貨の借金ごとにまとめた形も試す。→ [(儲けのドル, 儲け, [清算], flash)]（大きい順）。row に経過を書く。"""
    now = time.time()
    if mode != "done":
        cut, old, new = terms(chain, st, p, mode)
        row["cut"] = [[m, old[m] / 1e18, new[m] / 1e18] for m in cut][:12]
    risk, p["watch"], left = at_risk(chain, st, p, mode, users, deadline - SIM_MIN_SEC)
    row.update({"at_risk": len(risk), "short_usd": round(sum(x for x, _ in risk), 2), "users": len(users), "unread": left})
    if not risk:
        row["result"] = "no_one_at_risk"
        return []
    deadline = max(deadline, time.time() + SIM_MIN_SEC)
    px, cash = prices(chain, st), CHAINS[chain]["cash"]
    todo = []
    for u, pos in positions(chain, st, [u for _, u in risk[:60]], px).items():
        qs = [q for q in pick_liqs(u, pos, cash, st["cf"], st["inc"], st["min_coll"]) if q["repay_usd"] >= MIN_REPAY_USD]
        if qs:
            todo.append(qs)
    todo.sort(key=lambda qs: -qs[0]["repay_usd"])
    row.update({"liquidatable": len(todo), "repay_usd": round(sum(qs[0]["repay_usd"] for qs in todo), 2)})
    good, why, wins = [], {}, {}
    for qs in todo[:TOP_USERS]:
        best = None
        for q in qs:
            pair = q["coll"] + q["debt"]
            ways = routes(chain, st, q["coll"], q["debt"], px, now)
            if pair in wins:                                  # 前の人で勝った道を先に、次の道は 1 つだけ
                ways = [wins[pair]] + [w for w in ways if w != wins[pair]][:1]
            if not ways:
                why["no_route"] = why.get("no_route", 0) + 1
            for path in ways:
                if time.time() > deadline:
                    break
                one = {**q, "path": path}
                fl = flash_pool(chain, st, q["debt"], q["repay"], {h[1] for h in path}, now)
                got, r = simulate(chain, p, mode, [one], fl) if fl else (None, "no_flash")
                if got is None:
                    why[r] = why.get(r, 0) + 1
                elif got > 0 and (best is None or usd(got, q["price"]) > best[0]):
                    best = (usd(got, q["price"]), got, [one], fl)
                    wins[pair] = path
        if best:
            good.append(best)
    row["singles"] = [round(g[0], 4) for g in sorted(good, key=lambda g: -g[0])]
    if why:
        row["reverts"] = why
    if not good:
        row["result"] = "no_profit"
        return []
    out = []
    for debt in {g[2][0]["debt"] for g in good}:
        same = sorted((g for g in good if g[2][0]["debt"] == debt), key=lambda g: -g[0])
        top = same[0]
        for n in sorted({min(len(same), MAX_IN_ONE), min(len(same), 2)} - {1}, reverse=True):
            if time.time() > deadline:
                break
            liqs = [g[2][0] for g in same[:n]]
            fl = flash_pool(chain, st, debt, sum(q["repay"] for q in liqs), {h[1] for q in liqs for h in q["path"]}, now)
            got, r = simulate(chain, p, mode, liqs, fl) if fl else (None, "no_flash")
            if got is not None and usd(got, liqs[0]["price"]) > top[0]:
                top = (usd(got, liqs[0]["price"]), got, liqs, fl)
                break
            row["combine"] = r
        out.append(top)
    out.sort(key=lambda g: -g[0])
    row.update({"result": "sim_ok", "usd": round(sum(g[0] for g in out), 4), "picked": [[q["user"] for q in g[2]] for g in out]})
    return out


def cost_of(chain, st, p, mode, g):
    """(ガス, ドル, 見積もりの出所)。値段は Venus のオラクル（WETH の市場）。取れなければドルは None。"""
    gas, src = (GAS_EXEC if mode == "open" else 0) + GAS_EACH * len(g[2]), "fallback"
    try:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, p["id"] if mode == "open" else None, g[2], g[3], 1).hex(), "gas": hex(SIM_GAS)}
        gas, src = int(rpc(chain, "eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}]), 16), "estimate"
    except Exception:  # noqa: BLE001
        pass
    m = next((m for m, u in st["markets"].items() if u == CHAINS[chain]["weth"]), None)
    px = word_int(read_many(chain, [(st["oracle"], cd("getUnderlyingPrice(address)", m))])[0]) / 1e18 if m else 0
    if not 100 < px < 100_000:
        return gas, None, src
    return gas, gas * int(rpc(chain, "eth_gasPrice", []), 16) / 1e18 * px + CHAINS[chain]["l1_usd"], src


def settle(st, p, res, block, ts):
    """他人が実行した。こちらが先に出せていたかを残す（1 回だけ）。"""
    ready = (p.get("rehearsal") or {}).get("result") == "sim_ok"
    kind = "won_race" if p.get("positive_block") else "lost_race" if ready else "unknown"
    cum = st.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    cum[kind] += 1
    if kind == "lost_race":
        fail(res, "race_lost")
    p.update({"done_ts": ts, "done_block": block, "race": kind})
    st["done"] = (st.get("done") or [])[-9:] + [{"id": p["id"], "eta": p["eta"], "race": kind, "seen_block": block, "late_sec": ts - p["eta"]}]


def work(chain, st, p, ts, block, now, deadline, res):
    """予約 1 件。続けて見るなら True、終わりなら False。"""
    g, everyone = CHAINS[chain]["gov"], list(st.get("borrowers", {}))
    state = word_int(read_many(chain, [(g, cd("state(uint256)", p["id"]))])[0])
    if state not in (QUEUED, EXECUTED):
        return False                                          # 取り下げ
    if state == EXECUTED and "done_ts" not in p:
        settle(st, p, res, block, ts)
    mode = "done" if state == EXECUTED else "open" if ts >= p["eta"] else "pre"
    if mode == "done" and ts > p["done_ts"] + KEEP_SEC:
        return False
    left = p["eta"] - ts
    if mode == "pre":
        gap = FAR_SEC if left > 3600 else NEAR_SEC
    else:
        gap = 0 if (p.get("live") or {}).get("liquidatable") else IDLE_SEC      # 清算と関係ない予約は、開いてから 1 日近く置かれることがある。毎回は読まない
    if now - p.get("t", 0) < gap and p.get("last_mode") == mode:
        return True
    full = mode == "pre" or p.get("last_mode") is None or now - p.get("full_t", 0) > IDLE_SEC      # ときどき全員を読み直す
    users = everyone if full or not p.get("watch") else p["watch"]
    row = {"t": int(now), "mode": mode}
    p.update({"t": now, "last_mode": mode})
    try:
        tops = plan(chain, st, p, mode, row, deadline, users)
    finally:
        p["rehearsal" if mode == "pre" else "live"] = row
    if full:
        p["full_t"] = now
    if mode == "pre":
        return True                                           # 開く前は予行だけ。成績に数えない
    if row.get("liquidatable") and not p.get("counted"):
        p["counted"] = True
        res["opportunities"] += 1
    if not tops:
        fail(res, "no_opportunity" if not row.get("liquidatable") else "sim_negative")
        return True
    row["net"] = []
    for top in tops[:MAX_INTENTS]:
        gas, cost, src = cost_of(chain, st, p, mode, top)
        if cost is None:
            fail(res, "price_unreliable")
            continue
        net = top[0] - cost
        row["net"].append({"usd": round(top[0], 4), "gas": gas, "gas_src": src, "gas_usd": round(cost, 4), "net_usd": round(net, 4), "users": len(top[2])})
        if net < MIN_NET_USD:
            fail(res, "sim_negative" if net <= 0 else "dust_skipped")
            continue
        res["sim_positive_now"] += 1
        p.setdefault("positive_block", block)
        key = ",".join(sorted(q["user"] + q["m_coll"][:8] for q in top[2]))
        seen = p.setdefault("asked", {}).setdefault(key, {"n": 0, "t": 0, "repay": 0})
        repay = sum(q["repay"] for q in top[2])
        if seen["repay"] != repay and (not seen["repay"] or abs(repay - seen["repay"]) > seen["repay"] // 20):      # 新しい機会（額が変わった）だけを数える
            seen.update({"n": 0, "t": 0, "repay": repay})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        me, mp = executor(chain), min_profit_for(top[1], int(cost * 1e36 / top[2][0]["price"]) + 1)
        if me and mp and seen["n"] < ASK_MAX and now - seen["t"] >= ASK_GAP:
            seen.update({"n": seen["n"] + 1, "t": now})
            res.setdefault("intents", []).append({"chain": chain, "why": f"Venus の決定 {p['id']} と清算 {len(top[2])} 人 純益 {net:.2f} ドル",
                                                  "data": "0x" + run_data(chain, p["id"] if mode == "open" else None, top[2], top[3], mp, me).hex()})
    return True


def step_chain(chain, st, res):
    now = time.time()
    b = rpc(chain, "eth_getBlockByNumber", ["latest", False])
    block, ts = int(b["number"], 16), int(b["timestamp"], 16)
    load_markets(chain, st, now)
    scan_gov(chain, st, block, ts, res)
    pend = st.setdefault("pending", {})
    if not any(p["eta"] - ts <= NEAR_SEC and any((p.get(x) or {}).get("liquidatable") for x in ("rehearsal", "live")) for p in pend.values()):       # 割れる人がいる間は、名簿集めに時間を使わない
        scan_borrowers(chain, st, block, res)
    for k, p in list(pend.items()):
        try:
            if not work(chain, st, p, ts, block, now, now + CHAIN_BUDGET_SEC, res):
                pend.pop(k)
        except Exception as e:  # noqa: BLE001
            fail(res, "sim_revert_protocol" if "revert" in str(e).lower() else rpc_kind(e), f"work {k}:" + str(e)[:120])
    if not pend:
        fail(res, "no_opportunity")
    return {"head": block, "markets": len(st["markets"]), "last_proposal": st.get("last"), "borrowers": len(st.get("borrowers", {})), "back_left": max(0, st.get("back", 0) - st.get("floor", 0)),
            "pending": [{"id": p["id"], "opens_in_sec": p["eta"] - ts, "cmds": len(p["cmds"]), "watch": len(p.get("watch") or []), "rehearsal": p.get("rehearsal"), "live": p.get("live")}
                        for p in pend.values()],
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
# contracts/Multi.sol（まとめて呼ぶだけのもの。試算の時だけ仮に置く）の実行後バイトコード
MULTI = "0x608060405234801561000f575f80fd5b5060043610610029575f3560e01c8063bce38bd71461002d575b5f80fd5b61004061003b3660046101d1565b610056565b60405161004d9190610256565b60405180910390f35b60608167ffffffffffffffff81111561007157610071610302565b6040519080825280602002602001820160405280156100b657816020015b604080518082019091525f81526060602082015281526020019060019003908161008f5790505b5090505f5b828110156101c9578383828181106100d5576100d5610316565b90506020028101906100e7919061032a565b6100f5906020810190610348565b6001600160a01b031684848381811061011057610110610316565b9050602002810190610122919061032a565b610130906020810190610375565b60405161013e9291906103bf565b5f604051808303815f865af19150503d805f8114610177576040519150601f19603f3d011682016040523d82523d5f602084013e61017c565b606091505b5083838151811061018f5761018f610316565b60200260200101515f018484815181106101ab576101ab610316565b602090810291909101810151019190915290151590526001016100bb565b509392505050565b5f805f604084860312156101e3575f80fd5b833580151581146101f2575f80fd5b9250602084013567ffffffffffffffff8082111561020e575f80fd5b818601915086601f830112610221575f80fd5b81358181111561022f575f80fd5b8760208260051b8501011115610243575f80fd5b6020830194508093505050509250925092565b5f60208083018184528085518083526040925060408601915060408160051b8701018488015f5b838110156102f457888303603f19018552815180511515845287015187840187905280518785018190525f5b818110156102c5578281018a01518682016060015289016102a9565b505f85820160609081019190915296890196601f909101601f191690940190930192509086019060010161027d565b509098975050505050505050565b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f8235603e1983360301811261033e575f80fd5b9190910192915050565b5f60208284031215610358575f80fd5b81356001600160a01b038116811461036e575f80fd5b9392505050565b5f808335601e1984360301811261038a575f80fd5b83018035915067ffffffffffffffff8211156103a4575f80fd5b6020019150368190038213156103b8575f80fd5b9250929050565b818382375f910190815291905056fea2646970667358221220c9af3ea9f2dd32b207c5fd4940616769c60b4f1a01251fa0036e37ed85d8286d64736f6c63430008180033"
