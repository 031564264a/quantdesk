"""fb_keeper_vlcvx_kick_eth：Convex の CVX のロック（CvxLockerV2）で、期限から 4 週間たっても引き出していない人を追い出した人に出る報酬。Ethereum。毎週木曜 00:00 UTC。paper。

作り手：稼ぎ手（earner-pc、2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：CvxLockerV2 0x72a19342e8F1838460eBFCCEf09F6585e32db86E の kickExpiredLocks(address) は誰でも呼べて、引き出し忘れの CVX は本人に返り、
  その 0.25% が呼んだ人に届く（kickRewardPerEpoch = 25、kickRewardEpochDelay = 4 を 12-23 に読んだ）。規約どおりの報酬で、元手も値段の読み取りも要らない。
まねた相手（調査役 scout、notes/earners/2026-12-23-ethereum-vlcvx-kick-0x44ea3219.md）：
  0x44ea321930b056ac91df6e4d9ee0787025d37ed4：0x81061bbbef3f0bfc1a80f04671c9fcc97e8860be3c5553cbd9f386da01f44e0c（ブロック 26,596,070、296.00 CVX）、
    0xcb4c7d77ee70d58a84dde5ca2571e7481b07e1d67b82566a041800481f8c045c（26,395,134、4.18 CVX）。
  ほかの 4 者は、報酬を同じ取引で WETH に替えている（0x7d2aa85526677352eef822227e1971ef5a0062e55209a25ded1793174d1fce50 で 0.2054 WETH）。
難しさ：毎回、木曜 00:00 UTC の最初のブロックで取り切られる。業者が作るブロックでは、得た額の 95〜99.8% が消えていた（作り手への支払いとみられる）。
  自前で作るブロックに当たった 6 週のうち 2 週だけ、普通の取引で 98% が残った。次のブロックに残っていたのは最大 12.8 CVX。
  今の送る係は「直前の eth_call の成功」を待つので、最初のブロックには入れない。この単位は、入れたら何が取れたか・残りがあるかを測る。
やること：
  1. ふだんは 1 時間に 1 回、次の木曜 00:00 UTC の時刻に進めた eth_call で、だれを追い出せて WETH がいくら残るかを試す（予行）。
  2. 木曜 00:00 UTC の前後だけ、1 回の中で細かく見る：時刻を過ぎた最初のブロックから、今の状態で本番と同じ取引を試算する。
  3. KickReward のログから、だれが・どのブロックで・いくら取ったか、そのブロックの作り手を記録する。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_vlcvx_kick_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

LOCKER = "0x72a19342e8f1838460ebfccef09f6585e32db86e"
CVX = "0x4e3fbd56cd56c3e72c1403e103b45db9da5b9d2b"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
CURVE = "0xb576491f1e6e5e62f1d8f26062ee822b40b0e0d4"       # Curve CVX/ETH（coins(0) = WETH、coins(1) = CVX、12-23 に 168 万 CVX）
PRICE_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"  # Uniswap v3 USDC/WETH 0.05%（ドル換算だけ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
WEEK = 7 * 86400                                           # 1970-01-01 は木曜なので、7 日の倍数が木曜 00:00 UTC
DELAY = 4 * WEEK
REWARD_BPS = 25
CVX_ETH_MIN = 0.0003                                       # 人を選ぶときの CVX の値段の下限の目安（12-23 は約 0.00059 ETH。純益は試算の WETH で数える）

LOCKS = {   # 期限（UTC の秒）→ 「住所（頭の 0x は省く）:CVX」。12-23 に調査役が lockedBalances・userLocks で読んだもののうち 20 CVX 以上
    1795651200: """
81945fadb05d5e95e2e045254866b1fe3d3b2466:37646 63817f136248b551529135697ae801c238742a6b:20000 c2043f783ef267327692e276ddb8c53ddc095234:15997
8c67dda8fce0e78b0e010e7353d9ace15697ec5a:15926 86fe350b4d9e439ad04591f28d9982acb80f8a79:4245 43374d5289509c7fc9673799f9eb95dd9afbebe8:3073
d0a9c2a0fd3930e7972f2bdea8db1649ae167170:2466 0bf281ee2a899004fbd564e819626a7fcaad273f:1995 2191df768ad71140f9f3e96c1e4407a4aa31d082:1594
c497a4a1655da235e69f6c32b7b8a2e59172f86d:1559 fedcaa011c9fc474d8cb063cef1b8d1772b40f28:1478 1ba3f6aabebcb3652f499f2a56b0170657a7b954:1427
52145c0335d6ded9a5d9302ca0c5486adfdddf63:1304 1b312389d9c342559672c381852ba7213f4284b1:1000 07e9cefb6ce69023b95dcf14504e700bb8177e16:980
3c45a596191679972024fce5a9fe3671306a6d80:750 befaf20b007c7efe9159663645c7b953f345481c:661 88d867f64811718da2bb1337b6030ecb0cebb5eb:623
6eaf25b1b3670dfc17690adfc001cc6da65c2293:606 a304816c9c78505714f24fc13222fe07ce0cc711:587 4fda9979a0719c003e664171a446d80feafde921:551
3bb57998ed7ae2e0115bc6026a90f00054353457:252 90815314fb9e7f015ab5845572fe5bcc0ba14669:160 bd7316ffbaca9fae4bc1fd110641fff5223f3eb1:138
ff7e6bbba37fa8595b9360e8ce24ce09c20243d8:103 cf2998f3896de6f2ffc32ff482bf110c99fbe95f:102 91055c178b03934db8596d5d710ae91985107db1:66
6da3f580d4703af17e26718b9ba26f409fdc9890:60 49a7962278cb1ef96693b339654d10598bc0238d:41 94792d19c9f9f6200a9df4a76858229421b9daef:31
b780e317989df08674a2d85295d177d05e5b16ed:28""",
    1796256000: """
36cd75f8d0dcb4574013568f7a560ee03a2fd195:114939 81945fadb05d5e95e2e045254866b1fe3d3b2466:101288 792110d7bab2273b0c084d4e5a6fddb9f8cd6673:42689
1aab2dbcfa3a34a61928c3e1b639926944941227:41412 ade7f9e2c809309547df9b4215b93f70d7759a87:21361 981263a754995789d16ad7cfb29d9b03e7e641b9:20006
278bf38b560386ea5407909f48e30d73c26727b8:6454 a2c9ff37cd8053a901fcfbfb0d8e053d1dc56532:4001 7fdaca2d1d17f8111ca50e71bdbc37a99cccfbcc:3342
5dcd83cf2dd90a4c7e1c189e74ec7dc072ad78e1:3305 ea6da25d4b18a48c5bdfa7b52e40e20e5ffd9ed8:3263 56c66a1b13e98141508895573e7eece490b022db:3000
2ccf479c762cfcf052a94ae67174efb78e4faa9c:2295 d9c3846f0534dcb787c9909e8ca691e31b2368d8:2105 4c492f976ae574295444b292eab630e02dc91d66:2000
dbe6993db924b4784bc18fbd19cf4c24bdd68a95:1386 3f1205f72252bce28f8e499f39de90690bc62be0:1199 58e2b4d76f66f2e71d1db865c4f4c8e9adcc13c0:996
3c45a596191679972024fce5a9fe3671306a6d80:750 2a4c7d66583b89e81229c3d42cb523a716df09af:734 4dc97041d9f37b3b89d793cbf9b8313f36266e15:733
5e2f90771e2ce5e7feb831ae4d34e058d02332d7:607 0dcb0fc0891d54ba982bddd7b67c5ca323c563f2:580 1b312389d9c342559672c381852ba7213f4284b1:500
77299cf68685b96a529d392c7d8edfc94cbdcc15:385 ff6faf21b2812ee1db1bf2c3f02a7fa7b8f6adc8:384 641dac75bcc5711f212419483930be85c6a65fe0:310
004537fcd9095489ebe38180a382341b962b501d:213 cce720585b1a4ec6dec1251cfce1570691c9ab74:195 bd7316ffbaca9fae4bc1fd110641fff5223f3eb1:125
3de48a996a5abd38f6c94c127d5439a29d56978c:109 df5f86b16d58c878ea655fd6e43453f0dc92c6b6:64 ff7e6bbba37fa8595b9360e8ce24ce09c20243d8:64
90a813cb677042693ed1a7e667e5eabe7a10c8a7:62 c932b6d92d92673c1cba7cdf82cb31af44e06830:60 49a7962278cb1ef96693b339654d10598bc0238d:38
d3c6cfc9dbe9d0c4f182f4cbc2ee3f8c43f863f0:33 27ee25a9f14bcfcb5ffed06bdd7573c2188aeb51:27""",
    1796860800: """
50ce8a72954904f9db182e5a7fbb43746df8d023:69401 6b1d199a470a9d6575ac3d8a266f3ff8f79783bd:39439 5e04f9ee037338b535659d61e9da5b2c942c084e:36204
cd46ec6b6c1214145cb968f33fdc0eab19196cfa:30000 3c1f89de9834b6c2f5a98e0bc2540439256656e5:22020 5d1d614e1996b00c4e390d77c5c3cf04f65527ff:11603
83ba980794a7c4a3f3d7c4401bf89695380164e0:6132 4feaa10b6a3dbe4081b0fb7a9cd4d20b67207133:5955 2afa03c49d2aebd524f13f6ab503a9923501e5de:4000
fedcaa011c9fc474d8cb063cef1b8d1772b40f28:3518 65877be34c0c3c3a317d97028fd91bd261410026:3417 4942bc0fe0441bb6e20088e7d432db2a0034f5f2:3168
dfe7772e8647cf105c15da6319efd64c8d4fb12d:2502 6bd48938b9f9dd02ee3d6dccd0379ddf0af22d38:1997 c2215286735efc6ee5b04bf98beb0c8a68e55b0b:1574
3c45a596191679972024fce5a9fe3671306a6d80:750 278bf38b560386ea5407909f48e30d73c26727b8:745 caa7eb561bd75d1a8d23234eb915bbcd3844ee23:349
2a4c7d66583b89e81229c3d42cb523a716df09af:345 25f4dc74bbe727c2bb416d88ca4ec5fab142c7ce:249 93f8e02c6cf992e262069d5f5bb9b80033a5ce77:229
664d47a3439c10e170b99d6fabe5e6642c52671e:193 15cb2e57b05e1cd8dd7c4a6ec4a5e5b4d7a56546:176 7ec6331188468269dc7c1cf6a84c972632178b1e:118
df5f86b16d58c878ea655fd6e43453f0dc92c6b6:45 5e2f90771e2ce5e7feb831ae4d34e058d02332d7:43 973e6791bcbad080ffa2c2c94259f44344c6d593:38
201447cd793cf2bc4c0c2fe85b1896914420c9bd:31 63b48a331667aeaf305514953e55a5a1c865edfd:30 161e6317b80e57bbe6f54f08ab632c280cc152a6:27""",
    1797465600: """
54b338e6cfd605dad2264b96b0a730fb2bdca9e4:500872 dba2cba9f62cf1ef07b3664ee1da3663c86c38d0:11000 cd46ec6b6c1214145cb968f33fdc0eab19196cfa:10001
869c8e08d96dfdfe26cc45298cf9dbe2006af206:10000 6c942de7a4abb37efe89a16a2b872d79b0e5a4ed:8289 50ce8a72954904f9db182e5a7fbb43746df8d023:8268
3e5041d44c9ad13f661bcb49bf37e44eca973c5d:7241 c40613c7a86000021cd575ea8608d3f6894b6f28:6408 300772d881e58a4eb2bb0844d5fc9b2e5476b31b:5000
03dafad72d0432f00c98ab5bdae9240b4ca3c4f3:4906 14b1b3ff91525dd00e8fb8ce000097ce7d1cb251:3937 660b669317631b12474fece072c76a9c5e6b9463:3900
1b8358524cd1938d7ecae33eb71f74fa23c2f7f0:3683 e7f834720bf4831fdc2c3b5c1aded05b7b14f7d9:3625 64fa779facbb000aa69d7dbbf479b6792de8e653:3594
d75b97a4cb8299e5d4e3475d7511c71dd7287561:3580 0332a09da45fbbe83703603357de15cc28a2a0e7:3462 39de8a1f786133f533d60bfd8d1e89cf443656e1:3000
17acbcc9f505e5590864df4826b000bcbed8b4ae:2911 788e72ac24344ce7b7725421f468a043866d6ccd:2905 2231b8855dac098dbb491b4961e7e2db29bb891c:2886
f81da366c19cf68fdf75e9cd06ee3b2aa4bbd44b:2773 7c61dd66048d6dbfcb94ec7bb08b41cccc8e2926:2576 161e6317b80e57bbe6f54f08ab632c280cc152a6:2522
08f0d56498004e507779d9f7b622b08ca9c9b00d:2359 2191df768ad71140f9f3e96c1e4407a4aa31d082:2140 5e04f9ee037338b535659d61e9da5b2c942c084e:2055
5b8b9dafbcfed72197e4aad143fba82fef5e1b4f:2034 03f3d6187556e8a0cb6b17cb627705d920c4efb6:1961 710d9cd20eae620191ecc705344f4700794b939e:1883
b8d9ad3883d6eea4736be2ee7b9df91f6aed4c69:1659 4ae01ced2d1c832ae9875f237491cfadace7fa4a:1657 fa9d539cbfd05303daa74c7fcb5b3977962b61cd:1566
18bcc24d6bf10ff2b7456715c72c4a914979480a:1518 b4415d57a7fae42d2f7074e3f9cbe161cba1bb7f:1501 80f61688fed8bfc71060f9838b014ca9255122db:1354
de98b8745b0a38e855d86cf33353305b135749db:1330 98d21924713d7524e8b0f882527ab0a26c6ac2ac:1322 2c36b0d5f35b7826f7e88ba9609711942baa4dfd:1291
93cd64469a9de3c93ed39ba090f6f1a22e45911e:1135 94833f2142dd656600f2d854c8cd936758a1015b:1076 86f2d48ab653d192ac8395d7a92439beb43337cb:1000
00c22425adaea33ddb2be12e23984c1a36dadc37:1000 ff710b5c529875ebace2aa5e604f07b265d44540:990 3c45a596191679972024fce5a9fe3671306a6d80:750
3f9343a5b2d1ccad06a07219b7d74e3cbff1b8cb:694 62661b101ca48734668669a9f1cb83c4889049f3:539 ad67310fd8e078bd153e5704325886620c33fde4:519
1b312389d9c342559672c381852ba7213f4284b1:500 47874ee03c47697aadb57771022a80bd30a2ec85:486 664d47a3439c10e170b99d6fabe5e6642c52671e:460
4b97960949cb029dd4182c0fc05e9ce7ee26f9a0:407 8293aff8bba73e7539d77be6eefaa3a49dd375f2:400 2eba8a8a1c30e396323a81613d135ecc22bcfba9:350
55e15858738fa2d4d5b63acde62b70e724ee7341:300 8b1578e0be0c17b47f4eb08a911260d795c43c12:295 78f49eaec870d6281f10e958b2b7aa1db74e42c8:277
78396b932029155c9dd0215dcfff98395bbbfb1f:255 330d2a845d2df4e329034d72719c7c53f9c1f87a:239 4942bc0fe0441bb6e20088e7d432db2a0034f5f2:202
39adfdcb86bc399ba88622c4eca311a526dae332:163 6a56e65b91e253c90c4ac818c5f6a176afb4a7c9:130 973e6791bcbad080ffa2c2c94259f44344c6d593:83
e018f1e828136a8d783934f3df2c3fb4b542bafb:83 67d92b30010c7d3251693de96fd6d57d485dcd67:81 e95a0cdc049dc3333615841f570b5b12ccc8f227:79
73940854a370b97f879bb8f35dede2909b9c4253:78 59f557e07a2868638520ab46ea530888f80c2582:57 93f8e02c6cf992e262069d5f5bb9b80033a5ce77:41
5e2f90771e2ce5e7feb831ae4d34e058d02332d7:31 dd6c8747da432596e50b39ad29b7c203c6803f90:31 04b6c1ea4da5d2af5edfdb96b31f327a9ae304fd:25
c89f54e7dee2d45ec11fca623cf7f772c6f34a19:24 8883be63ad0c2547b938450615be8cfde14e69df:22""",
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1d5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
MIN_NET_USD = 0.5
GAS_KICK, GAS_FIXED, GAS_FALLBACK = 230_000, 350_000, 6_000_000     # 人を選ぶときの目安（純益は eth_estimateGas で数える）
SIM_GAS = 16_000_000
REHEARSE_SEC = 3600                                        # 予行の間隔
PRE_SEC = 80                                               # 開く時刻のこの秒数前から、送る係への依頼（opens_at つき）を先に出す
PRE_N = (5, 3)                                             # 依頼する人数。5 人で 0.137 WETH、12 人でも 0.157（12-23 の試算）。1 回 1 ドルの上限に入れるため絞る
NEAR_SEC = 45                                              # 開く時刻のこの秒数前から、1 回の中で待つ
LIVE_SEC = 90                                              # 開いたあと、細かく見る長さ
POLL_SEC = 3
AFTER_SEC = 3 * 3600                                       # 開いたあと、取り残しと相手の記録を見る長さ
LOG_CHUNK = 900

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_KICK = "0x" + kec(b"KickReward(address,address,uint256)").hex()
S_KICK = sel("kick(address[],uint256)")
S_KICK1 = sel("kickExpiredLocks(address)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_SLOT0 = sel("slot0()")
REVERT_KIND = {
    "0x" + sel("NothingKicked()").hex(): ("no_opportunity", "NothingKicked"),
    "0x" + sel("NotEnough(uint256,uint256)").hex(): ("sim_negative", "NotEnough"),
    "0x" + sel("NotOwner()").hex(): ("sim_revert_route", "NotOwner"),
}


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


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if d[:10] == "0x08c379a0":
        try:
            return "sim_revert_protocol", "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "req:?"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def eth_call(tx, at=None, override=None):
    """at（秒）があれば、ブロックの時刻だけをそこへ進めて試す。"""
    extra = [override or {}, {"time": hex(int(at))}] if at else ([override] if override else [])
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + extra, 30)[2:])


def multicall(calls, at=None):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], eth_call({"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, at))[0]]


def eth_usd():
    p = int.from_bytes(eth_call({"to": PRICE_POOL, "data": "0x" + S_SLOT0.hex()})[:32], "big")
    p = 1e12 / (p / 2 ** 96) ** 2 if p else 0.0
    return p if 100 < p < 100_000 else 0.0


def locks_for(open_at):
    """open_at（木曜 00:00 UTC）に追い出せるようになる人 [(CVX, 住所)]（多い順）。前の週までの取り残しも入れる。"""
    out = {}
    for t, s in LOCKS.items():
        if t + DELAY <= open_at:
            for x in s.split():
                a, v = x.split(":")
                out["0x" + a] = out.get("0x" + a, 0) + int(v)
    return sorted(((v, a) for a, v in out.items()), reverse=True)


def next_open(now):
    return (int(now) // WEEK + 1) * WEEK


# ---------- 試算 ----------

def kick_data(who, min_out):
    """本番で送るのと同じ calldata。"""
    return S_KICK + encode(["address[]", "uint256"], [who, min_out])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((DRY_OWNER, LOCKER, CVX, WETH, CURVE))}}}


def alive(rows, at):
    """追い出せる人だけを残す（引き出した人・もう追い出された人は落とす）。"""
    out = []
    for i in range(0, len(rows), 40):
        part = rows[i:i + 40]
        out += [r for r, (ok, _) in zip(part, multicall([(LOCKER, S_KICK1 + pad(a)) for _, a in part], at)) if ok]
    return out


def attempt(rows, at, gas_price, usd):
    """追い出す人を選び、本番と同じ取引を試す。→ 行（net_usd など）。追い出せる人が居なければ None。"""
    per_kick = GAS_KICK * gas_price / 1e18                 # ETH
    live = alive(rows, at)
    who = [a for v, a in live if v * REWARD_BPS / 1e4 * CVX_ETH_MIN > per_kick]
    if not who:
        return {"can_kick": len(live), "n": 0, "net_usd": 0.0, "result": "no_opportunity"}
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + kick_data(who, 1).hex()}
    got = int.from_bytes(eth_call(dict(tx, gas=hex(SIM_GAS)), at, dry_override())[:32], "big")
    gas = GAS_FIXED + GAS_KICK * len(who)
    guess = 1
    if at is None:
        try:
            gas, guess = int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16), 0
        except Exception:  # noqa: BLE001
            pass
    cost = gas * gas_price / 1e18
    return {"can_kick": len(live), "n": len(who), "who": who, "weth": round(got / 1e18, 6), "gas": gas, "gas_guess": guess, "gas_usd": round(cost * usd, 4),
            "net_usd": round((got / 1e18 - cost) * usd, 4), "got": got, "cost": int(cost * 1e18), "result": "sim_ok"}


def min_out_for(got, cost):
    """本番の下限：試算の半分と、ガス代の 1.5 倍の大きい方。試算の額は超えない。"""
    return max(1, min(got, max(got // 2, cost * 3 // 2)))


def slim(row):
    return {k: v for k, v in row.items() if k not in ("who", "got", "cost")}


# ---------- 相手 ----------

def study(state, head, res):
    """KickReward のログ → 取った人・ブロック・作り手。先に試算でプラスを出していたか（won / lost / unknown）。"""
    state.setdefault("fwd", max(0, head - LOG_CHUNK))
    frm, to = state["fwd"], min(head, state["fwd"] + LOG_CHUNK - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"address": LOCKER, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_KICK]}], 30) or []
    except Exception as e:  # noqa: BLE001
        return fail(res, rpc_kind(e), "logs:" + str(e)[:120])
    state["fwd"] = to + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    by_tx = {}
    for lg in logs:
        k = (int(lg["blockNumber"], 16), int(lg["transactionIndex"], 16), lg["transactionHash"], "0x" + lg["topics"][1][-40:].lower())
        x = by_tx.setdefault(k, [0, 0])
        x[0] += 1
        x[1] += int(lg["data"], 16)
    for (blk, idx, tx, by), (n, cvx) in sorted(by_tx.items()):
        row = {"block": blk, "index": idx, "tx": tx, "by": by, "n": n, "cvx": round(cvx / 1e18, 3)}
        try:
            b = rpc("eth_getBlockByNumber", [hex(blk), False]) or {}
            t = int(b.get("timestamp", "0x0"), 16)
            row.update({"miner": b.get("miner"), "extra": bytes.fromhex(b.get("extraData", "0x")[2:]).decode("latin1")[:32], "sec_after_open": t - t // WEEK * WEEK})
        except Exception:  # noqa: BLE001
            pass
        first = state.get("first_plus_block")
        k = "won_race" if first and first < blk and blk - first < 1000 else "lost_race" if state.get("first_block", blk) < blk else "unknown"
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        row["race"] = k
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def pre_intents(state, res, nxt):
    """開く前に、時刻を進めた試算が通った依頼を出す（12-23 オーナー許可。送る時刻と最後の確認は送る係 live/ai_live.py の pre_open）。成績の positive には数えない。"""
    usd, gas_price = eth_usd(), int(rpc("eth_gasPrice", []), 16)
    live = alive(locks_for(nxt), nxt + 11)
    for n in PRE_N:
        who = [a for _, a in live[:n]]
        if not usd or not who:
            break
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + kick_data(who, 1).hex(), "gas": hex(SIM_GAS)}
        got = int.from_bytes(eth_call(tx, nxt + 11, dry_override())[:32], "big")
        cost = (GAS_FIXED + GAS_KICK * len(who)) * gas_price
        net = (got - cost) / 1e18 * usd
        if net < MIN_NET_USD:
            continue
        res.setdefault("intents", []).append({"chain": CHAIN, "opens_at": nxt, "why": f"vlCVX の期限切れの追い出し（開く前）{len(who)} 人 純益 {net:.2f} ドル",
                                              "data": "0x" + kick_data(who, min_out_for(got, cost)).hex()})
    state["pre"] = {"for": nxt, "t": round(time.time()), "n": len(res.get("intents") or [])}


def _step(state, res):
    t0 = time.time()
    res["sim_positive_now"] = 0
    opened, nxt = int(t0) // WEEK * WEEK, next_open(t0)
    # 依頼は回の終わりに送る係へ渡る。開く 30 秒前までは毎回出し直し、まだ出せていなければその後でも出す
    if nxt - t0 <= PRE_SEC and (nxt - t0 > 30 or not ((state.get("pre") or {}).get("for") == nxt and state["pre"]["n"])) and nxt - t0 > 3:
        pre_intents(state, res, nxt)
        res["pre"] = state["pre"]
        return
    if nxt - t0 <= NEAR_SEC:                                # もうすぐ開く：この回の中で待つ
        time.sleep(max(0.0, nxt - time.time()))
        opened, nxt = nxt, nxt + WEEK
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    after = time.time() - opened
    usd = eth_usd()
    if not usd:
        return fail(res, "price_unreliable")
    gas_price = int(rpc("eth_gasPrice", []), 16)
    if after < AFTER_SEC:
        rows, last = locks_for(opened), 0
        while True:                                        # 開いた直後は、新しいブロックごとに見る
            if head != last:
                last = head
                now_row = watch(state, res, rows, gas_price, usd, head)
                state["live_log"] = (state.get("live_log") or [])[-39:] + [{"block": head, "sec": round(time.time() - opened, 1), **slim(now_row)}]
            if time.time() - opened > LIVE_SEC or res.get("intents") or time.time() - t0 > LIVE_SEC + NEAR_SEC:
                break
            time.sleep(POLL_SEC)
            head = int(rpc("eth_blockNumber", []), 16)
    else:
        state["first_plus_block"] = None
        fail(res, "no_opportunity")
    if t0 - state.get("rehearse_t", 0) >= REHEARSE_SEC:
        state["rehearse_t"] = t0
        try:
            row = attempt(locks_for(nxt), nxt + 12, gas_price, usd)
            state["rehearsal"] = {"for": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(nxt)), "at_block": head, **slim(row)}
        except Exception as e:  # noqa: BLE001
            kind, name = classify_revert(e)
            fail(res, kind, "rehearsal:" + name)
            state["rehearsal"] = {"for": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(nxt)), "at_block": head, "result": name}
    study(state, head, res)
    res.update({"head": head, "eth_usd": round(usd, 2), "gwei": round(gas_price / 1e9, 4), "opens_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(nxt)),
                "opens_in_sec": int(nxt - time.time()), "rehearsal": state.get("rehearsal"), "pre": state.get("pre"), "live_log": (state.get("live_log") or [])[-5:],
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


def watch(state, res, rows, gas_price, usd, head):
    """開いたあと：今の状態で本番と同じ取引を試す。"""
    try:
        row = attempt(rows, None, gas_price, usd)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        fail(res, kind, name)
        return {"result": name}
    if row["result"] != "sim_ok":
        fail(res, "no_opportunity")
        return row
    res["opportunities"] += 1
    if row["net_usd"] < MIN_NET_USD:
        fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
        return row
    res["sim_positive_now"] = 1
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"vlCVX の期限切れの追い出し {row['n']} 人 純益 {row['net_usd']:.2f} ドル",
                                          "data": "0x" + kick_data(row["who"], min_out_for(row["got"], row["cost"])).hex()})
    if not state.get("first_plus_block"):                   # 同じ週の機会は 1 回だけ数える
        state["first_plus_block"] = head
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 6)
    return row


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# VlCvxKicker の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80637a4e4ecf116100585780637a4e4ecf146100e25780638da5cb5b146100f7578063923c1d6114610109578063d7b96d4e1461011c575f80fd5b8063099571931461007e5780633fc8cef3146100a45780637165485d146100cf575b5f80fd5b61009161008c366004610596565b61012f565b6040519081526020015b60405180910390f35b6003546100b7906001600160a01b031681565b6040516001600160a01b03909116815260200161009b565b6004546100b7906001600160a01b031681565b6100f56100f0366004610625565b6104d8565b005b5f546100b7906001600160a01b031681565b6002546100b7906001600160a01b031681565b6001546100b7906001600160a01b031681565b5f80546001600160a01b0316331461015a576040516330cd747160e01b815260040160405180910390fd5b5f5b838110156101f4576001546001600160a01b031663887c7dc58686848181106101875761018761064d565b905060200201602081019061019c9190610661565b6040516001600160e01b031960e084901b1681526001600160a01b0390911660048201526024015f604051808303815f87803b1580156101da575f80fd5b505af19250505080156101eb575060015b5060010161015c565b506002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561023b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061025f9190610681565b9050805f036102815760405163499e956b60e11b815260040160405180910390fd5b6002546004805460405163095ea7b360e01b81526001600160a01b0391821692810192909252602482018490529091169063095ea7b3906044016020604051808303815f875af11580156102d7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102fb9190610698565b61031857604051631fa04fcd60e11b815260040160405180910390fd5b60048054604051630b68372160e31b815260019281018390525f60248201526044810184905260648101929092526001600160a01b031690635b41b908906084016020604051808303815f875af1158015610375573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103999190610681565b506003546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa1580156103e0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104049190610681565b915082821080610412575081155b1561043e57604051638b29af5960e01b8152600481018390526024810184905260440160405180910390fd5b6003545f5460405163a9059cbb60e01b81526001600160a01b0391821660048201526024810185905291169063a9059cbb906044016020604051808303815f875af115801561048f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b39190610698565b6104d057604051631fa04fcd60e11b815260040160405180910390fd5b509392505050565b5f546001600160a01b03163314610502576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af1158015610551573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105759190610698565b61059257604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f805f604084860312156105a8575f80fd5b833567ffffffffffffffff808211156105bf575f80fd5b818601915086601f8301126105d2575f80fd5b8135818111156105e0575f80fd5b8760208260051b85010111156105f4575f80fd5b6020928301989097509590910135949350505050565b80356001600160a01b0381168114610620575f80fd5b919050565b5f8060408385031215610636575f80fd5b61063f8361060a565b946020939093013593505050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215610671575f80fd5b61067a8261060a565b9392505050565b5f60208284031215610691575f80fd5b5051919050565b5f602082840312156106a8575f80fd5b8151801515811461067a575f80fdfea26469706673582212202b23c7cde4cdd3437ae10392685597016f796c6dc9ea6b8585b31217733db08364736f6c63430008180033"
