"""fb_liq_silo2_sonic：Sonic の Silo v2 の 6 組（3・8・9・20・28・36 番の借金のある側）の清算を、本番で送るのと同じ取引の eth_call で試算する単位。paper。

作り手：型 × チェーンの表を埋める役（8 番、Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。共有の実行契約（live/shared/Executor.sol）を使うので、この単位のデプロイ代は要らない。
表の行：「Silo V2 ＠ Sonic・預かり 1,298,562 ドル・単位 無し」。元の単位は bots/fb_liq_silo2_arb（Arbitrum）。
まねた相手（Sonic。12-24 に公開 RPC の受領書で読んだ）：契約 0x89d162b16540d73b124a234787e9fc2ff6d1332c
  0xdf98e5c9f11f669b0ca3da9d3093763d1eefe805a0e26572cef7e63eeb982fa8（ブロック 84388617、12-20 22:17 UTC）3 番の wS を 14,547 枚返して +363.68 wS（約 9.3 ドル）、ガス 0.0191 S（約 0.0005 ドル）・優先手数料ほぼ 0
  0xff648c7a84f4d40eb952198871a8b7b7c4ce256d995927b84767599fbb18c8d6（ブロック 84398185、12-21 03:23 UTC）3 番の stS を 208 枚返して +5.21 stS
  元のチェーンの勝者 0xa8fcef0f8959befccd10060df57e51fad3fb44cc も同じ番地で Sonic の 3 番を清算している（ブロック 83615354、stS 12,848 枚、上乗せ分 約 9.1 ドル）。
2 つの形：
  同じ通貨（same）：担保と借金がどちらも同じ silo の同じ通貨の口座。値段の係も売り場も要らず、利息だけで割れて、上乗せ（2.5〜8%）がそのまま残る。相手の 3 番の勝ちは全部これ。
  違う通貨：担保を Uniswap v3 と同じ形の池で売る。3・28 番と 36 番の stS は、値段の係が 2026-05-21 から更新を止めていて清算できない（dead_feed。係が動き出せば、たまった利息の分だけ一度に割れる）。
期待値：同じ通貨の形は 直近 約 9.3 か月（ブロック 65376801〜84554281）で 86 件・上乗せ分 計 約 78 ドル、直近 14 日で 約 14 ドル（9 件・1 件 0.01〜9.3 ドル）を 1〜2 者で分けている。**1 日 1 ドルほどが上限の、小さい市場**。
  違う通貨の形は 20 番だけで 9.3 か月に 2,312 件あるが、USDC の借金は残り 4,988 ドルで、相手（0x0094c5d6…・0xccd487e0…）が毎ブロック見ている。
勝てる見込み：**今の形（60 秒ごとに見て、割れてから送る）ではほぼ負ける**。同じ通貨の清算 16 件を過去のブロックで見ると、12 件は 1 ブロック前にはまだ割れておらず、割れたそのブロックで取られていた。10 ブロック以上開いていたのは 2 件で、どちらも上乗せ 0.06 ドル以下。
  0x89d162b1… は calldata の先頭近くに狙うブロックの番号を入れて、利息で割れる時刻に合わせて送っている。勝つには時刻に合わせて送る仕組みが要る（notes/fb/2026-12-24-tbc8-silo-fluid-dolomite.md の提案）。それまでは数を測るための paper。
うまくいっている印：due の hf が 1 を割った回に sim_positive_step が増える。markets の debt_usd_seen が debt_usd に近づく。
だめな印：last_takes に lost_race が並ぶのに opportunities が 0（借り手を知らない）。scan.back が進まない。candidates の why が NoProfit 以外で続く。
待っている出来事：3 番・20 番の同じ通貨の口座が利息で割れること（12-24 に健全度 1.005〜1.01 の人が 8 人）。最後に起きたのは 12-21 03:23 UTC。もう 1 つは stS の値段の係の再開。
一度きり：いいえ（利息で割れ続ける）。元手：要らない（wS・WETH・stS は Aave v3 のフラッシュローン、手数料 0.05%。USDC は Aave に現金が無いので、別の番号の silo から ERC-3156 で借りる）。
番地の確かめ：工場 0xa42001d6d2237d2c74108fe360403c4b796b7170 の idToSiloConfig → getSilos・getConfig を 12-24 に eth_call で読んだ。単位も毎回 getConfig と突き合わせ、違えば止まる。
本番までに要るもの：送る係（live/ai_live.py）の CASH に sonic が無い（wS・USDC・WETH を足すまで、閉じ込めを確かめられず 1 本も送られない）。Sonic のガス代の S も要る。
やること（60 秒ごと）：①借金の持ち分の移動のログで借り手を集める（新しい側と古い側）②全員の健全度と、線までの日数を出す ③hook.maxLiquidation が 0 でない人を、道ごと・大きさごとに試算 ④ガスの後プラスなら依頼 ⑤他人の清算と見比べる。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_silo2_sonic"
CHAIN = "sonic"
RELAY = "http://127.0.0.1:8545/paper/sonic"

AAVE = "0x5362dbb1e601abf3a4c14c22ffeda64042e5eaa3"        # Aave v3 の Pool（フラッシュローン）
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
WETH = "0x50c42deacd8fc9773493ed674b675be577f2634b"
STS = "0xe5da20f15420ad15de0fa650600afc998bbe3955"
P_WU = "0x324963c267c354c7660ce8ca3f5f167e05649970"   # wS/USDC（Shadow。12-24 の残高 wS 350 万・USDC 33,226）
P_WU2 = "0x5c4b7d607aaf7b5cde9f09b5f03cf3b5c923aeea"   # wS/USDC（SwapX。wS 11.1 万・USDC 6,383）
P_WE = "0xb6d9b069f6b96a507243d501d1a23b3fccfc85d3"   # wS/WETH（Shadow。wS 163 万・WETH 12.8）
P_UE = "0x6fb30f3fcb864d49cdff15061ed5c6adfee40b40"   # USDC/WETH（Shadow。USDC 22,620・WETH 35.5）
P_SW = "0xd760791b29e7894fb827a94ca433254bb5afb653"   # wS/stS（SwapX。wS 39 万・stS 18.1 万）
P_SW2 = "0xde861c8fc9ab78fe00490c5a38813d26e2d09c95"   # wS/stS（Shadow。wS 41.9 万・stS 798）
# 通貨 → (値段を聞く相手, 桁, 何の枚数で答えるか)。None なら Silo の値段の係がドルで答える。通貨の名前があれば convertToAssets の答えにその通貨の値段を掛ける
PRICE = {WS: ("0x7bd2a4820abf7f8708c0ce57a03e615956bf2f3a", 18, None), USDC: ("0x44bd4bfd2a361eaa7d905935cc59d8849639c77d", 6, None), WETH: ("0xed4399235f377afb48da005607a0f52ed7c3bc7f", 18, None), STS: (STS, 18, WS)}
CASH = {WS, USDC, WETH}
CASH_OUT = {STS: (P_SW, WS)}                    # 借金が換金の表に無い通貨の市場は、残りをこの池で替える
NATIVE = WS
# 番号と借金の通貨 → 番地の組（工場から読んだ。単位も毎回突き合わせる）。protected・own_protected は「貸し出さない担保」の持ち分、oc・od は担保・借金の値段の係（None = 基準の通貨）
# 12-27：担保と借金が違う通貨の道が空だった市場（stS を借りる 3・28・36 番）に、同じ市場の逆向きと同じ池の道を入れた（前は値段の係が動き出して割れても、必ず no_route になる形だった）
MARKETS = {
    "3:stS": {"silo": "0x396922ef30cf012973343f7174db850c7d265278", "coll_silo": "0x47d8490be37adc7af053322d6d779153689e13c1", "protected": "0xb2fca0e72df1b7f844e439668dc3a58646c7d65a", "own_protected": "0x01593f83b6fef5bd4bec73ba1de2536fd31f541a",
        "debt_tok": "0xf47be4aaa1a5dce379a801f712ac21a7bdf63d40", "hook": "0x1ca36d7a5806650b2daff7d365a61ac058107b14", "config": "0x78c246f67c8a6ce03a1d894d4cf68004bd55deea", "oc": None, "od": "0xbdc15b6aac4e7b4685a2d199bbfa8876730982f2",
        "asset": STS, "dd": 18, "coll": WS, "cd": 18, "routes": [[(P_SW, WS, STS)], [(P_SW2, WS, STS)]]},
    "3:wS": {"silo": "0x47d8490be37adc7af053322d6d779153689e13c1", "coll_silo": "0x396922ef30cf012973343f7174db850c7d265278", "protected": "0x01593f83b6fef5bd4bec73ba1de2536fd31f541a", "own_protected": "0xb2fca0e72df1b7f844e439668dc3a58646c7d65a",
        "debt_tok": "0xc5eb7e39637f1d894c0f710f6b9f35168e9fa331", "hook": "0x1ca36d7a5806650b2daff7d365a61ac058107b14", "config": "0x78c246f67c8a6ce03a1d894d4cf68004bd55deea", "oc": "0xbdc15b6aac4e7b4685a2d199bbfa8876730982f2", "od": None,
        "asset": WS, "dd": 18, "coll": STS, "cd": 18, "routes": [[(P_SW, STS, WS)], [(P_SW2, STS, WS)]]},
    "8:USDC": {"silo": "0x4e216c15697c1392fe59e1014b009505e05810df", "coll_silo": "0xe223c8e92aa91e966ca31d5c6590ff7167e25801", "protected": "0xd385ffd74588d01464c8a55e8031a8ecdee2567d", "own_protected": "0x4b65f19ccc4c387f7d649ea42fa70feeaf613925",
        "debt_tok": "0xb1d70d54ec3caafece8812111681d93a3c524875", "hook": "0xb01e62ba9bec9cfa24b2ee321392b8ce726d2a09", "config": "0x4915f6d3c9a7b20cedfc5d3854f2802f30311d13", "oc": "0x7bd2a4820abf7f8708c0ce57a03e615956bf2f3a", "od": "0x44bd4bfd2a361eaa7d905935cc59d8849639c77d",
        "asset": USDC, "dd": 6, "coll": WS, "cd": 18, "routes": [[(P_WU, WS, USDC)], [(P_WU2, WS, USDC)]]},
    "9:wS": {"silo": "0x4bfead9975a64545c3594090327ef6666c2f6164", "coll_silo": "0x427514a905fa6beaed9a36e308fcfa06ce54e95b", "protected": "0xad86c09db6751be5cec2f6fdbab3c3f2d7ba5e94", "own_protected": "0x703e6109b8dc31f14af6d038ee02d4f4348ee6ad",
        "debt_tok": "0x18db077a375881baef95c8bf1d9ee7cf43943737", "hook": "0x96eaf45bda24ff78c2a7b1c9dcf3f57d885aec8a", "config": "0x9603af53dc37f4bb6386f358a51a04fa8f599101", "oc": "0xed4399235f377afb48da005607a0f52ed7c3bc7f", "od": "0x7bd2a4820abf7f8708c0ce57a03e615956bf2f3a",
        "asset": WS, "dd": 18, "coll": WETH, "cd": 18, "routes": [[(P_WE, WETH, WS)], [(P_UE, WETH, USDC), (P_WU, USDC, WS)]]},
    "9:WETH": {"silo": "0x427514a905fa6beaed9a36e308fcfa06ce54e95b", "coll_silo": "0x4bfead9975a64545c3594090327ef6666c2f6164", "protected": "0x703e6109b8dc31f14af6d038ee02d4f4348ee6ad", "own_protected": "0xad86c09db6751be5cec2f6fdbab3c3f2d7ba5e94",
        "debt_tok": "0x55522ef8eb7cc1fb692703fa7e1e8d3ddc826e22", "hook": "0x96eaf45bda24ff78c2a7b1c9dcf3f57d885aec8a", "config": "0x9603af53dc37f4bb6386f358a51a04fa8f599101", "oc": "0x7bd2a4820abf7f8708c0ce57a03e615956bf2f3a", "od": "0xed4399235f377afb48da005607a0f52ed7c3bc7f",
        "asset": WETH, "dd": 18, "coll": WS, "cd": 18, "routes": [[(P_WE, WS, WETH)], [(P_WU, WS, USDC), (P_UE, USDC, WETH)]]},
    "20:wS": {"silo": "0xf55902de87bd80c6a35614b48d7f8b612a083c12", "coll_silo": "0x322e1d5384aa4ed66aeca770b95686271de61dc3", "protected": "0x0b960e953649269b4c895c593108fbc7f8b61a24", "own_protected": "0xaecd6cbf567ae7de05f7e32eb051525e9fcd9bc6",
        "debt_tok": "0xe5c066b23c7a97899646b0bbe69f3e8bc4b61c1c", "hook": "0x6aafd9dd424541885fd79c06fda96929cfd512f9", "config": "0x062a36bbe0306c2fd7aecdf25843291fbab96ad2", "oc": "0x688951ad1fafb55484fd4a3f867aaca88b0bfa4c", "od": "0x5da3510d19059394daf8a5c0f50b0f6abea9f4c5",
        "asset": WS, "dd": 18, "coll": USDC, "cd": 6, "routes": [[(P_WU, USDC, WS)], [(P_WU2, USDC, WS)]]},
    "20:USDC": {"silo": "0x322e1d5384aa4ed66aeca770b95686271de61dc3", "coll_silo": "0xf55902de87bd80c6a35614b48d7f8b612a083c12", "protected": "0xaecd6cbf567ae7de05f7e32eb051525e9fcd9bc6", "own_protected": "0x0b960e953649269b4c895c593108fbc7f8b61a24",
        "debt_tok": "0xbc4ef1b5453672a98073fbff216966f5039ad256", "hook": "0x6aafd9dd424541885fd79c06fda96929cfd512f9", "config": "0x062a36bbe0306c2fd7aecdf25843291fbab96ad2", "oc": "0x5da3510d19059394daf8a5c0f50b0f6abea9f4c5", "od": "0x688951ad1fafb55484fd4a3f867aaca88b0bfa4c",
        "asset": USDC, "dd": 6, "coll": WS, "cd": 18, "routes": [[(P_WU, WS, USDC)], [(P_WU2, WS, USDC)]]},
    "28:stS": {"silo": "0xf03c5b0ccbc4840aa2a0c896dc56ca79e75d1879", "coll_silo": "0x6c49b18333a1135e9a376560c07e6d1fd0350eaf", "protected": "0xbe00a77373804213f12678f47e9565e541368136", "own_protected": "0x3acf410436f9faac700459b6bde2cc8bfd9ba699",
        "debt_tok": "0x933a1ac3d4ac09487ecae2ec0b3f301b39123b64", "hook": "0xbccd52769d542bc28f17ee3e1ea26aafc82542cf", "config": "0xa3bf8b1ee377bbe6152a6885eaee8747dcbea35d", "oc": None, "od": "0x2cdac4d76e84e61d5954c46a92587426941a13f3",
        "asset": STS, "dd": 18, "coll": WS, "cd": 18, "routes": [[(P_SW, WS, STS)], [(P_SW2, WS, STS)]]},
    "28:wS": {"silo": "0x6c49b18333a1135e9a376560c07e6d1fd0350eaf", "coll_silo": "0xf03c5b0ccbc4840aa2a0c896dc56ca79e75d1879", "protected": "0x3acf410436f9faac700459b6bde2cc8bfd9ba699", "own_protected": "0xbe00a77373804213f12678f47e9565e541368136",
        "debt_tok": "0xc908e972afd709218e83c3644e68b14851198165", "hook": "0xbccd52769d542bc28f17ee3e1ea26aafc82542cf", "config": "0xa3bf8b1ee377bbe6152a6885eaee8747dcbea35d", "oc": "0x2cdac4d76e84e61d5954c46a92587426941a13f3", "od": None,
        "asset": WS, "dd": 18, "coll": STS, "cd": 18, "routes": [[(P_SW, STS, WS)], [(P_SW2, STS, WS)]]},
    "36:stS": {"silo": "0xd90545b06e7a6f9d2194d8f26e72c9b0d4e00d60", "coll_silo": "0x11ba70c0ebab7946ac84f0e6d79162b0cbb2693f", "protected": "0xad3ecc9bdd88757f8bfe41ac96e9a33c28a40fe5", "own_protected": "0x360fd93023467c095c509ec365d278d1ac8410b1",
        "debt_tok": "0x274f83ccf8952e77e49d2c4ed2bb1f4b8e77aa60", "hook": "0x4dade90e393e00cacbe23e38d62126fe3defd7bb", "config": "0xdace786cef546c258c67b3ef68aed91b887be0f0", "oc": "0x688951ad1fafb55484fd4a3f867aaca88b0bfa4c", "od": "0x4d7262786976917f0d7a83d6ef3089273e117cf7",
        "asset": STS, "dd": 18, "coll": USDC, "cd": 6, "routes": [[(P_WU, USDC, WS), (P_SW, WS, STS)]]},
    "36:USDC": {"silo": "0x11ba70c0ebab7946ac84f0e6d79162b0cbb2693f", "coll_silo": "0xd90545b06e7a6f9d2194d8f26e72c9b0d4e00d60", "protected": "0x360fd93023467c095c509ec365d278d1ac8410b1", "own_protected": "0xad3ecc9bdd88757f8bfe41ac96e9a33c28a40fe5",
        "debt_tok": "0x469aa25e89ca4378e5e99e775f34d3073628d047", "hook": "0x4dade90e393e00cacbe23e38d62126fe3defd7bb", "config": "0xdace786cef546c258c67b3ef68aed91b887be0f0", "oc": "0x4d7262786976917f0d7a83d6ef3089273e117cf7", "od": "0x688951ad1fafb55484fd4a3f867aaca88b0bfa4c",
        "asset": USDC, "dd": 6, "coll": STS, "cd": 18, "routes": [[(P_SW, STS, WS), (P_WU, WS, USDC)]]},
}
# 12-24 に借金の持ち分の移動のログから集めた人のうち、1 ドルより多い借金がある人
SEED_USERS = {
    "3:stS": (
        "0x00a1145ea6c7397e93a940d3b8d491d58ae2012b", "0x017ce2732ba5fac50a66f4492e6c6975429c288d", "0x02739dc2c98d893d43eb4286279cd13ef01220db", "0x0558284633e383f7dad328ce84c77a7b2fe4303b",
        "0x0672b0a0e70623fb498178376d2ca6dd653480d6", "0x11ea1af610e2b0050d4c24cb4fce879fa52d01ee", "0x1242a09776f6979b3d9a1c5c797fcef7e80cb659", "0x12b61ec60bac5438b56c9714de4bc8ea534f6bd7",
        "0x199aa8cfbbf7f1690ff873f9fe5ed2ddd21ccc0a", "0x1a0ed79a4742a1cbc7c2ea39bc33da9e26ee0501", "0x1dacc9f5218c3cdc04f6c6245bf3d3f87a1cfe4b", "0x1f0bf141fd80e5685016832eac5920f50aaa29fe",
        "0x1f105931be2d040e42c30dac9992cb0b80cb6728", "0x217acda0590147a9e1015aab869d3962fc21515c", "0x22a659a62c0ef38eef1f5cbcdfbc1ebe9e5e2658", "0x22f3c8d5d4e7248ce2eaed0eb71e9970d5769fb5",
        "0x277c1d7a4c4dd06733f19904d88c7f7fe3925b86", "0x3178aa92bf66355664c92684f1dcfe1857a873a3", "0x317be9031dc38acaf16762f95fdcc851e21fa226", "0x31a96efa6933b0c565306f11b2df594d75400eec",
        "0x36c32d4e1796e6515d9311d7d28e788b066816eb", "0x3a3d30d8f28d06c7c33c7b09d15329a2bc38ab3f", "0x3a62ca32fbcde63bc1ba3b2426f161aad072f309", "0x3cb9779d7756b9b251ecc1978d91034372697e2c",
        "0x3f553066977767e0e63e9f3c0db0a8942062d2ea", "0x409d33e9c6857d438ea579bfc9b705527cdd5976", "0x41117551e82bc1eeb196150c4f476158f7757aee", "0x429fd7d49d25858ca9069a85c9cd0509ee4a6a86",
        "0x4759e2ad5b209741d308f8ffefa533f447fcf598", "0x47630c744c4f9cc8be8da6af09d688cc43de2323", "0x476fb320e85363e84a47b41fcb1061f09b26fd70", "0x4a50b5e8bcc00748f78724f4550fb683324a1125",
        "0x4cd8b90c50184f56632c596b42567320dc1b177b", "0x4dea720da991bc85b78a894e073b8c7bb48a1386", "0x5701edf602b612be4a85a6782fe2bb92f54d064d", "0x5b80275fb36c863c9cd470ea1ef1a38267ee49a9",
        "0x5db447eb1b37232f1a8020f911b1ca626513de44", "0x66d2a5a9711448746c167b20ff4657ebbd829e10", "0x69e23912728d62bcd2640d96fbdf06767eb2d67e", "0x6b7e166b0d965a749ca65f252eb46d6fb05b1d84",
        "0x6c253b59923315e8ded25752545dbb7b1821fe34", "0x6c72b7c563aaa2a94f7dc787e0e750e035b0485e", "0x6e1f3ae98afabb2e3745e30dfd7b980c2902739f", "0x6f42ae75878a4574f71e549163f1ae10961d31ca",
        "0x7010e36ff2dfc5363ab2eef65285b54bf873289d", "0x72491343d49a17826fa144a871b3dca5cbbcb131", "0x74a68a719545f3d68dc1e6d8d216eeedf232a3fc", "0x7515c059ef668af3f1f37c1a51a31cd83cd72a85",
        "0x77c4bc64bc460395e302a53759d944c2f80c13b2", "0x788282e3d597b37ee85c65abdb1ae1253f9ae29c", "0x7e75853840fbe668e85dd684e7973563b91953f3", "0x7ef582b58946fa05b733215f1f76bbc5a103a382",
        "0x811002015ac45d551a3d962d8375a7b16dede6be", "0x8152d1a1ab22191189df93ea15dadd593d3f639b", "0x826c0c280291b3cfb5cd5a0ba4a602beac7bfb0c", "0x849e0ebcbb4cb8c794273060e0f0ab6a4cd59312",
        "0x8cfd6d77e5d698025bb04dfc3e02a09e657ce615", "0x918a8dad0fcedbbe409b1b64c8464184af8c70fa", "0x91f616b247d4b50e3e5a688e939787b57d2754a8", "0x95e1aa85b73202e8f511cf1aca6414aaf3abfbeb",
        "0x9b697b7c3da6b56689304e210e53be0db1164dd8", "0xa3a2055cac31fc31a2c4700f08d514ba57770f0a", "0xa5bafee2f503184c6ed1a93eb01dc4dcb10be8de", "0xa6445bfea1516232563c2fdf7fdf2c34dfc4903f",
        "0xa7c6ea7737c933966af13014d487aefc4ebf813b", "0xaace607a86e04b4088059aba88c1454e603ec026", "0xabbecf076fc7b8e0ce5aed532461f781aa9f4751", "0xafcb13589d55a739f4b0ccfe9b758686c7c03347",
        "0xb15339b9e03b3821b287b0e36b4755d2320022fe", "0xb18efd4a8359682be5bf513da64e87d82608a974", "0xb1f46fb39e95f3b573b2b1be3bfbb56b1d0372f6", "0xb5cda7504c4e5881ef6404fd6f45da7b1e79e821",
        "0xb777b10c83ba0790116e1039e568a2e8ff23da0d", "0xbb2423725112b373bb98782f59792c7da7bbd852", "0xbdf4dd47c18dff5f9d90887ab5014db7ed8cc4bb", "0xc3532066aef3427bb06436f418c351c17f977719",
        "0xc3d90e0b219ff09b0e09b43996f2b049d819c1ad", "0xc77d7c96b15008f1c7eacbe1e544bda4c20cc989", "0xcc16392e8a7786b5749875b296cb0894b7baa472", "0xccb82df2c1efeb28da46334afc69be3b941f049a",
        "0xce36599860c4a487dbd4df86411cf6bf8e73e3b1", "0xd4095c26221ddf438040f1db1c115f3aab0b253b", "0xd45507507c7a84e6f170005744543118339d28fb", "0xd863e7b2feabc6912769d5a90340fc6761dba68b",
        "0xd8e9c1b751736be7399659e4bb31e9b21b5560e7", "0xe0130d934d0e0412bfc56d97ff7483dbfa03ac06", "0xe11e9e091e612bad0c7ef9b8eea5e43093946088", "0xe21f52a6d87f0accef5db8426fb315080e062fd8",
        "0xe3921277177e0b9acd49f90d6d02a155d6b3a894", "0xe3f17011d2de5d767b9b4b1608594a5d99c2221d", "0xe76b6d281afbdccb412a2f6c932a102d670f8faf", "0xe813ab0e6c6aa7c7e7f8afca605c61aad94d44e4",
        "0xe866c83d5823a9b49eb657830a4530df9c0a5cfc", "0xeb5db29887f52f9166f9a613ee738a996b91f53e", "0xece2f544020dfd791e46243ca325682b5e162899", "0xf8b6bf50d3b9f3c172dae23b8d39106431241194",
        "0xf8d05938941b37f7efbb0507210ea6577d9b7a91", "0xfb1a89020d7b05e2613f786aab85e247f9199ba9", "0xfb8257207a81abaf4738db26f680545220e35ea6", "0xfc098de6969d1dbfca80a65ac7d94039b9f11876",
    ),
    "3:wS": (
        "0x10c9124939a543e5c2c3f1fdbb9b17c0848ee279", "0x15ed584ad88551fab1f0ff9152ba4787fdeab6f2", "0x1633090139689acf26bc44c7dc9c5f2d4e320526", "0x1773af7e356a4b61f7965a3f870bb0882430a446",
        "0x1869092a80cc0cb05d7bea7319f06fc4facf4a44", "0x238f04fb98b630a302fb0e304141e1336f256b8c", "0x24ba5b20c5c71519a66f7220b82576f18c39b091", "0x286a99726e1248747c19b8dc24f6d15a1151205b",
        "0x2c30cab8bc447773fe5fbc2a9a5a124da7482749", "0x34e2f3586331f63e04849d89ad1e5c3caf9dca57", "0x38c473ce48d3b8adc4471300992d637bb2f5a08c", "0x3ea494de9324ba09db6a1c80605ab8757d8dac50",
        "0x46ec3b933283a14a8f3c7e2d9a8086b4f592c3c6", "0x46f2c7f02335ed10bed74310adb04e849dad87f9", "0x4be474fc5ba51385902ee081e4fcfa3bc4a118c5", "0x548bcdb8699646543cfffa56add47c729b7701a1",
        "0x588856173dc1e70ee70aa851e07fdd5ad44bf562", "0x5e25a22e07ec63b5a7673e85117f2b51a380afa8", "0x627a85a348c81ec70ed9715e9561eeec3011b93c", "0x64393f214c4c582c07347ddb6e3a64a1f39cda6f",
        "0x65ea5fc7f489d183be044a46c519a3cb47828a58", "0x70ddf043d521aaea0ed98f39eac0183fdc9e3640", "0x72744e5a7320a9debd689b7219b3370e9d6b1d63", "0x72f4e8b893527e3884bb4ac5a28d5fc65172ec4a",
        "0x749e08eecb6009ae94888ba79cce3ebea81b40f3", "0x7ad21c2ebf28c0a4ba3ed0a59d63ec45846b3af2", "0x7f8c1963ac6df962903beffb662a0040605536ac", "0x826f7b161f80a526a1b00f3fa49da1627cee337c",
        "0x98d45a7bb59cf6a5dbe9abffc4c397d082adcc2f", "0x99a0710fa615dc5f8e5474589b4c28052902a2ef", "0xa4db42320e8d9509ffbcfa9db7d701339ddcf8bd", "0xa52f23bdcdf3094d124e93b75dd8e0c0fe8b945a",
        "0xa6d3466d1d88a9bcc541f296f6370015cb836899", "0xa997f11605425b9684748e256e3e9fb8453a3f99", "0xadd5271a92f6ba3fc8219278e4670bb15bdb0697", "0xb3b99ce1520910b19fa2d510a7b06d957c41662a",
        "0xb5cbcdd1b39e40c32ffcf39e769ee925a89ec0e0", "0xb8a95c6c1db7a3aef1745d18f43bc2bccb8ef0a9", "0xc530a6b1527b7f8af7f39386c978bb753048c1a7", "0xc9c57776873953006603ae8adfee12dcc85c18b3",
        "0xd01fd26019306d6919031f035635078b9c1b38a5", "0xd681525c451f678828085e84a5f81a474ddbaa4b", "0xdb5b4853ceabf6d8e08d73fddfa80f507ef9fba4", "0xdedcf5806c4968c6397eee97e68047bda339d0c1",
        "0xe3a09bc27fc4bd4134308cf3cfaa8f71e38c3735", "0xeffaf537c524dcd95164789077ca3c58f4554058", "0xf148e0bceff07cb3b46737fec772b08a7c947cfa", "0xf3cf49b9b713d8e9045fd10f579599aee9dc5266",
        "0xf47d3355465cca3108687e53cc4783c000293dde", "0xf7588adc6bf26ca9193246e2443e2cce89787987", "0xf8edff367b9b9dd7752184d031d6cc547569cc02", "0xff9c35acda4b136f71b1736b2bdfb5479f111c4a",
    ),
    "8:USDC": (
        "0x05bf260e17d259bbe2b97fd203ca42250696ca95",
    ),
    "9:wS": (
        "0x9807804c1452a07f41c6f2860019332ce4717b0e",
    ),
    "20:wS": (
        "0x2126a70755d0dcba07c686bee9878ded859ba446", "0x2b4a694dc834b8ffbdc0bf082854de2ed662bf17", "0x38b79573eb93dbf56e3240993d4fd7a6964da232", "0x6c98064cd84c09c827fb76e772dbb805f54aa564",
        "0x6e062761e1ed9ffc849badacba81c8b9984945d9", "0x99ba843a08440694855d7bd113a702e7168534e9", "0xaa34d20be3f9623ccf5bff53ef4dfa765c3f5dd5", "0xc9be1e9fb27ebe685aff995183772946dece4fc3",
        "0xdedcf5806c4968c6397eee97e68047bda339d0c1", "0xe96a4063449cab86bba951a511829a2bbf265a25", "0xfa0d2df8a5daa137fd95419fdf0bbc281479f591",
    ),
    "20:USDC": (
        "0x08dba7dfe06b7118d17837d2569196090cc712b8", "0x1b8b76c7528a9990e3ad435b41758de618a339de", "0x3e3aafb17504da7fae8d5c085b52f9f019fb9171", "0x4408e04e4d8aeb7edbc0bc0ae66028762fdf29e5",
        "0x5a04c84e05ff337cd1f0e5f26fd999a603aa1837", "0x69a012092f6090004ece34a6162785d4058082af", "0x97105cf9fe2a44295c000f2f6e1ca9ce1a3036af", "0xaa1435f09fd4211dd84107bf4fda9d37dc146006",
        "0xad2347b00700be36a5a485879944eccfa58c63f2", "0xb45c692d01442494b70a8c7e1d96905cc5d4cf3f", "0xcfe8ce9eece778b1f71555b56f7fcd68b17226a4", "0xd210ae3ea4bb169163f4e9876109a2c204ad3a87",
        "0xd6fd705ee0b31a9300d3e2154bcce777270cbb6f", "0xe3cbfb6738f0cfb8369d8c57f88a04b2ea993b3d", "0xe5ced32a74080bf59bc216d90e50284323283495",
    ),
    "28:wS": (
        "0x54a376c4f72b9d1c15f47a7346664d6f3ffd119a", "0xa7c6ea7737c933966af13014d487aefc4ebf813b",
    ),
}
# 市場 → ERC-3156 の貸し手。無い市場は Aave v3 から借りる
LENDERS = {"8:USDC": "0x322e1d5384aa4ed66aeca770b95686271de61dc3", "20:USDC": "0x4e216c15697c1392fe59e1014b009505e05810df",
           "36:USDC": "0x322e1d5384aa4ed66aeca770b95686271de61dc3"}      # Sonic の Aave は USDC の現金が 0（12-24）。20 番と 8 番の USDC の silo を互いの貸し手に使う
SEED_BLOCK = 84_554_280     # 新しい側はここから
SEED_BACK = 50_554_280      # 古い側はここから下へ
FIRST_BLOCK = 2_000_000     # 古い側の底。Silo v2 が Sonic に出た頃（2025 年 1 月ごろ）より前の見込み。正確な番号は未確認
FWD_CHUNKS, BACK_CHUNKS = 6, 12
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
LOG_CHUNK, MIN_CHUNK, LOG_LAG = 10_000, 100, 4
BACK_CHUNK, BACK_MIN = 50_000, 1000               # 古い側は広く読む（番地で絞るので数は少ない）
MC_CHUNK = 150
MAX_CANDIDATES = 4
MIN_DEBT_USD = 1.0           # これより小さい借金は見ない
MIN_NET_USD = 0.02
PAD_BPS = 10                 # 返す額の上限に足す余裕（0.1%）。読んだ額ちょうどだと、次の秒の利息で「全額に足りない」と取り消される
SIZES = ((1, 1), (1, 3), (1, 10))
GAS_FALLBACK, SIM_GAS = 1_600_000, 8_000_000
RESEND_SEC, RESEND_MAX = 30, 10      # 割れたままの人の依頼を出し直す間隔と回数の上限（送る係は 1 本送ると同じチェーンの残りの依頼を捨てるので、1 回だけだと 2 人目が送られない）
DRY_ADDR = "0x00000000000000000000000000000000000fb51b"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18 = 10 ** 18
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
STEP = "(address,address,address,uint256,bytes)"
Z = "0x" + "0" * 40


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return kec(sig.encode())[:4]


def call(sig, *args):
    ts = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(ts.split(","), list(args)) if ts else b"")


S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")
T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
T_LIQ = "0x3a84f64446e8eada995aa9da2ddbfcd9b5d5d650503b19f024096d04c05ef2a9"      # Silo v2 の清算の印
ERRORS = {sel(x): x.split("(")[0] for x in ("UserIsSolvent()", "FullLiquidationRequired()", "NoDebtToCover()", "NotEnoughLiquidity()", "TokenFailed(address)", "BadCaller()", "BadPos()")}
ERRORS[bytes.fromhex("05357ce0")] = "reward_hook_blocks"      # 報酬の係が清算を止めている市場（Ethereum の 181 番・Avalanche の 142 番で見た）
SESSION = requests.Session()


class RpcError(Exception):
    def __init__(self, err):
        super().__init__(json.dumps(err)[:300])
        self.err = err if isinstance(err, dict) else {"message": str(err)}


def rpc(method, params, timeout=20):
    """中継の接続切れだけ 1 回やり直す。"""
    for i in range(2):
        try:
            r = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers={"X-QD-Caller": NAME}, timeout=timeout)
            j = r.json()
            break
        except requests.ConnectionError:
            if i:
                raise
            time.sleep(1)
    if j.get("error"):
        raise RpcError(j["error"])
    return j.get("result")


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def addr(b, i=0):
    return "0x" + b[32 * i + 12:32 * i + 32].hex()


def multicall(calls):
    """[(番地, bytes)] → [bytes か None]。束ごと読めなければ例外（読めない人を「健全」と数えない）。"""
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        arg = [(a, True, d) for a, d in calls[i:i + MC_CHUNK]]
        r = rpc("eth_call", [{"to": MULTICALL3, "data": "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [arg]).hex()}, "latest"])
        out += [b if ok and b else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
    return out


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-4:] + [str(detail)[:160]]


def is_revert(e):
    err = e.err if isinstance(e, RpcError) else {}
    return err.get("code") == 3 or "revert" in str(err.get("message", "")).lower()


def rpc_kind(e):
    m = str(e).lower()
    return "rpc_range" if any(x in m for x in ("range", "block not found", "too many blocks", "limit exceeded")) else "rpc_denied"


def revert_of(e):
    """取り消しの中身 → (名前, NoProfit なら増えた額)。StepFailed は何重でもほどく。"""
    d = e.err.get("data")
    d = bytes.fromhex(d[2:]) if isinstance(d, str) and d.startswith("0x") else b""
    while d[:4] == E_STEP and len(d) >= 4 + 96:
        n = word(d[4:], 2)
        d = d[100:100 + n]
    if d[:4] == E_NOPROFIT:
        return "NoProfit", word(d[4:])
    return ERRORS.get(d[:4]) or ("0x" + d[:4].hex() if d else "revert_no_data"), None


# ---------- 借り手 ----------

def scan(state, head, res):
    """借金の持ち分を受け取った人・減らした人をその市場の借り手に足し、他人の清算を返す。断られた区間は飛ばさず、次の回に読み直す。"""
    by_debt, hooks = {m["debt_tok"]: k for k, m in MARKETS.items()}, {}
    for k, m in MARKETS.items():
        hooks.setdefault(m["hook"], []).append(k)
    state.setdefault("fwd", SEED_BLOCK + 1)
    state.setdefault("chunk", LOG_CHUNK)
    takes, last = [], head - LOG_LAG
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + state["chunk"] - 1, last)
        if to < frm:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": list(by_debt) + list(hooks), "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_TRANSFER, T_LIQ]]}], 30) or []
        except Exception as e:  # noqa: BLE001
            res["errors"] += 1
            k = rpc_kind(e)
            fail(res, k, f"logs:{e}")
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, state["chunk"] // 2)
            break
        for lg in logs:
            t, src = lg.get("topics") or [""], (lg.get("address") or "").lower()
            if t[0] == T_TRANSFER and src in by_debt:
                learn(state, by_debt, lg)
            elif t[0] == T_LIQ and src in hooks:
                takes.append({"markets": hooks[src], "block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "ids": ["0x" + x[-40:].lower() for x in t[1:]]})
        state["fwd"] = to + 1
    state.setdefault("back", SEED_BACK)
    state.setdefault("back_chunk", BACK_CHUNK)
    for _ in range(BACK_CHUNKS):                 # 古い側：借り手だけを集める
        to = state["back"]
        if to < FIRST_BLOCK or time.time() < state.get("back_rest", 0):
            break
        frm = max(FIRST_BLOCK, to - state["back_chunk"] + 1)
        try:
            logs = rpc("eth_getLogs", [{"address": list(by_debt), "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_TRANSFER]}], 30) or []
        except Exception as e:  # noqa: BLE001
            state["back_refused"] = state.get("back_refused", 0) + 1      # 古いログの断りはエラーに数えない。広すぎれば半分に、混んでいるだけなら次の回、それ以外は 10 分休む
            if rpc_kind(e) == "rpc_range" and state["back_chunk"] > BACK_MIN:
                state["back_chunk"] = max(BACK_MIN, state["back_chunk"] // 2)
            elif "no capacity" not in str(e):
                state["back_rest"] = time.time() + 600
            fail(res, "back_refused", f"back:{e}")
            break
        for lg in logs:
            learn(state, by_debt, lg)
        state["back"] = frm - 1
    return takes


def learn(state, by_debt, lg):
    us = state["users"][by_debt[lg["address"].lower()]]
    us += [u for u in dict.fromkeys("0x" + x[-40:].lower() for x in lg["topics"][1:3]) if u != Z and u not in us]


def races(state, takes):
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for x in takes:
        key = next((f"{k}:{a}" for k in x["markets"] for a in x["ids"] if a in state["users"][k]), None)
        mine = (state.get("open") or {}).get(key)
        r = "won_race" if mine and mine["block"] < x["block"] else "lost_race" if key else "unknown"
        cum[r] += 1
        state["takes"] = (state.get("takes") or [])[-19:] + [{**x, "key": key, "race": r}]
        (state.get("open") or {}).pop(key, None)


def markets(now):
    """番号 → その時の線・上乗せ・値段・年利。番地の組が前と違えば例外。値段が読めない（係が古い値を断る）市場は px が None。"""
    ks, calls = list(MARKETS), []
    for k in ks:
        m = MARKETS[k]
        one = lambda o, a, d: (o, call("quote(uint256,address)", 10 ** d, a)) if o else (m["silo"], call("asset()"))  # noqa: E731
        calls += [(m["config"], call("getConfig(address)", m["coll_silo"])), (m["config"], call("getConfig(address)", m["silo"])), one(m["oc"], m["coll"], m["cd"]), one(m["od"], m["asset"], m["dd"]),
                  (m["coll_silo"], call("convertToAssets(uint256,uint8)", 10 ** 24, 1)), (m["coll_silo"], call("convertToAssets(uint256,uint8)", 10 ** 24, 0)), (m["silo"], call("getDebtAssets()")),
                  (m["silo"], call("convertToAssets(uint256,uint8)", 10 ** 24, 1)), (m["silo"], call("convertToAssets(uint256,uint8)", 10 ** 24, 0))]
    r, out = multicall(calls), {}
    for i, k in enumerate(ks):
        c, d, qc, qd, s1, s0, tot, o1, o0 = r[9 * i:9 * i + 9]
        m = MARKETS[k]
        if any(b is None for b in (c, d, s1, s0, tot, o1, o0)) or len(c) < 32 * 17 or len(d) < 32 * 17:
            raise RuntimeError(f"market_config_bad：{k} が読めない")
        if addr(d, 6) != m["debt_tok"] or addr(c, 15) != m["hook"] or addr(c, 4) != m["protected"] or addr(d, 4) != m["own_protected"] or addr(c, 7) != (m["oc"] or Z) or addr(d, 7) != (m["od"] or Z):
            raise RuntimeError(f"market_config_bad：{k} の番地が変わった")
        vc, vd = (10 ** m["cd"] if not m["oc"] else word(qc) if qc else 0), (10 ** m["dd"] if not m["od"] else word(qd) if qd else 0)
        out[k] = {"lt": word(c, 11) / E18, "fee": word(c, 13) / E18, "irm": addr(d, 9), "px": (vc / 10 ** m["cd"]) / (vd / 10 ** m["dd"]) if vc and vd else None, "s1": word(s1), "s0": word(s0), "o1": word(o1), "o0": word(o0), "own_lt": word(d, 11) / E18, "total": word(tot) / 10 ** m["dd"]}
    for k, b in zip(ks, multicall([(out[k]["irm"], call("getCurrentInterestRate(address,uint256)", MARKETS[k]["silo"], int(now))) for k in ks])):
        out[k]["rate"] = word(b) / E18 if b else 0.0
    return out


def prices():
    """通貨 → 1 枚のドル。読めなければ例外（儲けの大小を決められないので出さない）。PRICE の 3 つ目がある通貨は「その通貨の何枚分か」を読んで掛ける。"""
    ts = list(PRICE)
    r = multicall([(PRICE[t][0], call("convertToAssets(uint256)", 10 ** PRICE[t][1]) if PRICE[t][2] else call("quote(uint256,address)", 10 ** PRICE[t][1], t)) for t in ts])
    if any(b is None or not word(b) for b in r):
        raise RuntimeError("price_unreliable")
    v = {t: word(b) / E18 for t, b in zip(ts, r)}
    return {t: x * (v[PRICE[t][2]] if PRICE[t][2] else 1) for t, x in v.items()}


def accounts(state, info, usd):
    """[(健全度か None, 借金ドル, 市場, 番地, 清算できる額（読めなければ None）, 担保と借金が同じ通貨か)]。健全度の低い順。1 = 清算の線。"""
    who = [(k, u) for k in MARKETS for u in state["users"][k]]
    ds = multicall([(MARKETS[k]["silo"], call("maxRepay(address)", u)) for k, u in who]) if who else []
    if any(b is None for b in ds):
        raise RuntimeError("account_unread")
    who = [(k, u, word(b)) for (k, u), b in zip(who, ds) if word(b) / 10 ** MARKETS[k]["dd"] * usd[MARKETS[k]["asset"]] >= MIN_DEBT_USD]
    bal = lambda x, u: (x, call("balanceOf(address)", u))  # noqa: E731
    r = multicall([c for k, u, _ in who for m in (MARKETS[k],) for c in ((m["config"], call("borrowerCollateralSilo(address)", u)), bal(m["coll_silo"], u), bal(m["protected"], u),
                                                                         bal(m["silo"], u), bal(m["own_protected"], u), (m["hook"], call("maxLiquidation(address)", u)))]) if who else []
    rows = []
    for i, (k, u, d) in enumerate(who):
        side, c, p, oc, op, liq = r[6 * i:6 * i + 6]
        if side is None or None in (c, p, oc, op):
            raise RuntimeError("account_unread")
        m, f = MARKETS[k], info[k]
        same = addr(side) == m["silo"]
        if same:                               # 同じ通貨の担保：値段の係は使われない
            hf = (word(oc) * f["o1"] + word(op) * f["o0"]) / 10 ** 24 * f["own_lt"] / d
        else:
            hf = (word(c) * f["s1"] + word(p) * f["s0"]) / 10 ** 24 * f["px"] * f["lt"] / d if f["px"] else None
        rows.append((hf, d / 10 ** m["dd"] * usd[m["asset"]], k, u, word(liq, 1) if liq and len(liq) >= 64 else None, same))
    return sorted(rows, key=lambda x: (x[0] is None, x[0] or 0, x[3]))


def due_days(hf, rate):
    """担保の値段が動かず、借金だけが年率 rate で増えるとき、線まで何日か。"""
    return None if hf is None else 0.0 if hf <= 1 else round(math.log(hf) / rate * 365, 1) if rate > 0 else None


# ---------- 試算 ----------

def hop_step(hop, me):
    """1 つの池で「今持っている全部」を売る手順。Uniswap v3 と同じ形の swap（Shadow・SwapX・Wagmi・Pharaoh・Blackhole）。払うのは呼び返しの中。"""
    pool, a, b = hop
    return (pool, pool, a, 68, sel("swap(address,bool,int256,uint160,bytes)") + encode(["address", "bool", "int256", "uint160", "bytes"], [me, a < b, 0, SQRT_MIN if a < b else SQRT_MAX, b""]))


def routes_of(k, same):
    """担保を売る道の一覧。同じ通貨の担保は売らなくてよい（道は空）。"""
    return [[]] if same else MARKETS[k]["routes"]


def flash_step(k, amount, params, me):
    """借りる手順。LENDERS にある市場は ERC-3156 の貸し手（ほかの番号の silo）から、それ以外は Aave v3 から。"""
    a, le = MARKETS[k]["asset"], LENDERS.get(k)
    if le:
        return (le, le, Z, 0, sel("flashLoan(address,address,uint256,bytes)") + encode(["address", "address", "uint256", "bytes"], [me, a, amount, params]))
    return (AAVE, AAVE, Z, 0, sel("flashLoanSimple(address,address,uint256,bytes,uint16)") + encode(["address", "address", "uint256", "bytes", "uint16"], [me, a, amount, params, 0]))


def run_data(k, user, amount, same, route, min_profit, me=DRY_ADDR):
    """共有の実行契約の run(...) の calldata。借りる → hook を承認 → 清算 → 担保を全部売る（→ 契約が元本と手数料の返済を承認する）→ 残りが換金の表に無い通貨なら替える。"""
    m = MARKETS[k]
    inner = [(m["asset"], Z, Z, 0, call("approve(address,uint256)", m["hook"], amount)),
             (m["hook"], Z, Z, 0, call("liquidationCall(address,address,address,uint256,bool)", m["asset"] if same else m["coll"], m["asset"], user, amount, False))]
    inner += [hop_step(h, me) for h in route]
    inner.append((m["asset"], Z, Z, 0, call("approve(address,uint256)", m["hook"], 0)))
    outer = [flash_step(k, amount, encode([STEP + "[]"], [inner]), me)]
    out = profit_token(k)
    if out != m["asset"]:
        outer.append(hop_step((CASH_OUT[m["asset"]][0], m["asset"], out), me))
    sweep = [x for x in dict.fromkeys([h[1] for h in route] + [m["asset"]]) if x != out]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [outer, out, min_profit, sweep])


def profit_token(k):
    a = MARKETS[k]["asset"]
    return CASH_OUT[a][1] if a in CASH_OUT else a


def simulate(k, user, amount, same, route):
    """本番と同じ形で動かす → (儲けの枚数か None, 理由)。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(k, user, amount, same, route, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30)
    except RpcError as e:
        if not is_revert(e):
            raise
        why, got = revert_of(e)
        return got, why
    raise RuntimeError("実行契約が置けていない（取り消しにならなかった）")


def gas_of(k, user, amount, same, route):
    try:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(k, user, amount, same, route, 1).hex()}
        return int(rpc("eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30), 16)
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK


def best_for(k, user, amount, same):
    """道と大きさの組のうち、いちばん利益の大きい (儲け, 額, 道の番号)。→ (best か None, 最後の理由)"""
    best, why = None, "no_route"
    for n, d in SIZES:
        amt = amount * n // d
        amt += amt * PAD_BPS // 10000 + 1
        here = 0
        for i, route in enumerate(routes_of(k, same)):
            p, why = simulate(k, user, amt, same, route)
            if p is None:
                continue
            here = max(here, p)
            if best is None or p > best[0]:
                best = (p, amt, i)
        if best and best[0] and here < best[0]:
            break                        # 小さくして減り始めたら終わり
    return best, why


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}, "candidates": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        m = str(e)
        fail(res, next((x for x in ("market_config_bad", "price_unreliable") if x in m), None) or ("sim_revert_protocol" if is_revert(e) else rpc_kind(e)), f"{type(e).__name__}:{e}")
        res["last_error"] = f"{type(e).__name__}: {e}"[:200]
    res["sec"] = round(time.time() - t0, 2)
    return res


def _step(state, res):
    now, users = time.time(), state.setdefault("users", {})
    for k in MARKETS:
        us = users.setdefault(k, [])
        us += [u for u in SEED_USERS.get(k, ()) if u not in us]
    head = int(rpc("eth_blockNumber", []), 16)
    races(state, scan(state, head, res))
    info, usd = markets(now), prices()
    rows = accounts(state, info, usd)
    broken = [x for x in rows if x[4]]
    opened = state.setdefault("open", {})
    for key in [key for key in opened if key not in {f"{x[2]}:{x[3]}" for x in rows if x[4] != 0}]:      # 12-27：清算できる額が読めなかった回（None）は、終わったことにしない
        opened.pop(key)
    if not broken:
        fail(res, "no_opportunity")
    gas_price = int(rpc("eth_gasPrice", []), 16)
    # 12-27：試算が落ちた人・黒字にならない人は後ろへ回す（取り消される大口が枠を埋めると、小さい人に順番が来なかった）
    tried = state["tried"] = {key: t for key, t in (state.get("tried") or {}).items() if key in {f"{x[2]}:{x[3]}" for x in broken}}
    for hf, debt, k, u, amount, same in sorted(broken, key=lambda x: (tried.get(f"{x[2]}:{x[3]}", 0), -x[1]))[:MAX_CANDIDATES]:
        if gas_price <= 0:                   # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "ガス単価が 0")
            break
        res["opportunities"] += 1
        m, key = MARKETS[k], f"{k}:{u}"
        unit, out = usd[m["asset"]] / 10 ** m["dd"], profit_token(k)
        gain = usd[out] / 10 ** PRICE[out][1]
        row = {"market": k, "user": u, "hf": hf and round(hf, 5), "debt_usd": round(debt, 2), "max_repay_usd": round(amount * unit, 2), "same": same}
        res["candidates"].append(row)
        best, why = best_for(k, u, amount, same)
        tried[key] = now
        if best is None:
            row["why"] = why
            fail(res, "no_route" if why == "no_route" else "sim_revert_protocol", f"{k}:{u[:10]}:{why}")
            continue
        gas = gas_of(k, u, best[1], same, routes_of(k, same)[best[2]]) if best[0] else GAS_FALLBACK
        gas_usd = gas * gas_price / E18 * usd[NATIVE]
        net = best[0] * gain - gas_usd
        row.update({"repay_usd": round(best[1] * unit, 2), "route": best[2], "profit_raw": best[0], "gas": gas, "gas_usd": round(gas_usd, 5), "net_usd": round(net, 4)})
        if net < MIN_NET_USD:
            fail(res, "sim_negative" if net <= 0 else "dust_skipped")
            continue
        tried.pop(key)
        res["sim_positive_now"] += 1
        ep = opened.get(key)
        if ep is None or (now - ep["sent_ts"] >= RESEND_SEC and ep["n"] < RESEND_MAX):
            me = executor()
            if me:                             # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない
                low = max(1, min(best[0], max(best[0] // 2, int(1.5 * gas_usd / gain) + 1)))
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Silo v2 {k} 番 {u[:10]} 純益 {net:.3f} ドル", "data": "0x" + run_data(k, u, best[1], same, routes_of(k, same)[best[2]], low, me).hex()})
            # 依頼の時刻と回数は、出した時だけ進める（12-27：前は番地が無い間も数えていて、10 回で尽きた）
            opened[key] = {"block": ep["block"] if ep else head, "sent_ts": now if me else 0, "n": (ep["n"] if ep else 0) + bool(me)}
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            res["positive"] += 1
            res["sim_positive_step"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    dead = [k for k, v in info.items() if v["px"] is None]
    res.update({"head": head, "borrowers": {k: len(v) for k, v in users.items()}, "with_debt": len(rows), "broken_now": len(broken), "dead_feed": dead,
                "markets": {k: {"debt_usd": round(v["total"] * usd[MARKETS[k]["asset"]], 2), "debt_usd_seen": round(sum(x[1] for x in rows if x[2] == k), 2), "rate": round(v["rate"], 4), "px": v["px"], "lt": v["lt"],
                                "fee": v["fee"]} for k, v in info.items()},
                "gas_gwei": round(gas_price / 1e9, 4), "native_usd": round(usd[NATIVE], 6),
                "due": [{"market": k, "user": u, "hf": h and round(h, 5), "debt_usd": round(d, 2), "days": due_days(h, info[k]["rate"])} for h, d, k, u, _, _ in rows[:8]],
                "scan": {"fwd": state["fwd"], "chunk": state["chunk"], "behind": max(0, head - state["fwd"]), "back": state["back"], "back_floor": FIRST_BLOCK, "back_refused": state.get("back_refused", 0)}, "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-3:]})


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
