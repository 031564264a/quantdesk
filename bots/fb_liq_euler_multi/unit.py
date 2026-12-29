"""fb_liq_euler_multi：Euler v2 の清算を 7 つのチェーンで 1 本にまとめて見る単位（avalanche・sonic・bsc・unichain・plasma・linea・berachain）。paper。

作り手：earner（Claude Opus 5.6、2026-12-24、型 × チェーンの表の「Euler v2 の清算」の「単位 無し」の行）。鍵なし・送信なし。
送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
まねた相手（元のチェーンの勝者。同じ手口を、単位の無いチェーンへ広げる。オーナー指示「まねた全 bot はすべて全チェーンに適用して」）：
  Base の 0xc64fd6… の型：取引 0x184bb6e1c473c96808fce4a5754de6b8ad46edad7151c062dc44cde61b808e0d（ブロック 71602192。借りる → EVC.batch で清算と返済 → 担保を引き出して売る → 返す）
  Unichain の 0x27c52abeea146737c72e699d0dacdc1cb9e29cec（ブロック 65677279、0xf13463ac9f3b2989c4cd23d1dba0d67984d1fb363348cb0fbc696bbd8a6bc27c）と
  0xe98daeb477745360ef87bfeae367201289ac57c0（ブロック 65676083、0x4fcdc31c95911eedfb8712fcd140ef5f347800637796284ef280c80381c97476、残り 約 6.5 ドル）。notes/earners/2026-12-24-unichain-euler-liquidation.md
期待値：小さい。12-24 の読みでは、動いている借金は 7 チェーンで 約 80 万ドル（ほかは凍った市場）。下の 3 件は、借金だけを増やして割れた状態を作り、
  公開ノードの本物の状態で動かした仮の試算（未実現。割引は割れてから 0% から広がるので、早く取るほど小さい）：
  Linea の mUSD の借り手 4,164 ドルが健全度 0.99 なら +41.7 ドル、Unichain の USDC の借り手 2,574 ドルが 0.985 なら +4.7 ドル（売り場が浅く 1/8 だけ）。
うまくいっている印：nearest の先頭が 1 を割った回に opportunities が増え、sim_positive_step が出る。
だめな印：takes に他人の清算が出たのに opportunities が 0（借り手を知らない）。chains のどれかに err が続く。
待っている出来事：Linea の mUSD の借り手（健全度 1.0114、年利 6.1%）が利息で割れる（約 2 か月）。値下がりの日（WBNB・ASTER・WETH の組）。最後に見えた実のある清算は 12-05。
  Unichain の sUSDC の借り手 13,639 ドル（1.0069、年利 26.8%）は 約 10 日で割れるが、sUSDC を作る窓口（PSM3）の中身が 約 1 ドルしか無く、返す分を用意できない（中身が戻れば取れる）。
  Plasma の 31,616 ドル（1.0010、担保 USDai）も、USDai の売り場が無い（Fluid のプールは取り消し、ほかは合計 約 650 ドル）。
一度きり：いいえ（借り手が入れ替わる限り続く）。
作らない所：担保が引き出せない市場（xUSD・sdeUSD・deUSD・splUSD・AUSD の一部など。金庫の現金 0 か、引き出しが止まっている）は、割れても数えない。notes/coverage/skip/7.md
しくみ：借り手の健全度を金庫（accountLiquidity）に聞く → 割れていたら checkLiquidation で量を聞く → 売り場ごとに本番と同じ手順を eth_call で動かし、
  ガスの後の純益がいちばん大きい形を選ぶ。最低利益に届かなければ取引の全部が取り消し（損はガス代だけ）。
  形は 3 つ：(1) 集中流動性のプールから借金の通貨を先に受け取り、その呼び返しの中で清算して担保で払う（貸し手いらず）、(2) 貸し手（Aave v3・Morpho）から借金の通貨を借りる、
  (3) 借金の通貨が ERC-4626 の持分（sUSDC）なら、中身を借りて作って返す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait as wait_any

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_euler_multi"
BASE_URL = "http://127.0.0.1:8545/paper/"
PRICE_URL = "https://coins.llama.fi/prices/current/"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
ZERO = "0x" + "0" * 40
V3, CL, ALG = ("uint24", (100, 500, 3000, 10000)), ("int24", (1, 5, 10, 50, 100, 200)), None
PCS = ("uint24", (100, 500, 2500, 10000))
# チェーン → 設定。12-24 に公開ノードの eth_call で番地を確かめた（EVC は金庫の EVC()、工場は getPool がプールを返した）
#   native＝ガス代の通貨の CoinGecko の名前、cash＝{換金できるお金: (桁, 値段の種類)}、mids＝売る時に挟む通貨、lenders＝[(種類, 番地)]、
#   facs＝{工場: (getPool の引数の型, 値)}（None は Algebra の poolByPair）、venues＝[(種類, 番地, 通貨 0, 通貨 1)]（fluid＝Fluid の DEX、wrap＝ERC-4626 の (持分, 中身)）
#   send＝送る係の CASH の表にあるチェーンだけ True（無いチェーンは閉じ込めを確かめられず送れないので、数えるだけ）
CHAINS = {
    "unichain": {"evc": "0x2a1176964f5d7cae5406b627bf6166664fe83c60", "native": "ethereum", "send": True,
                 "cash": {"0x4200000000000000000000000000000000000006": (18, "ethereum"), "0x078d782b760474a361dda0af3839290b0ef57ad6": (6, "usd")},
                 "mids": ("0x4200000000000000000000000000000000000006", "0x078d782b760474a361dda0af3839290b0ef57ad6"),
                 "lenders": [("morpho", "0x8f5ae9cddb9f68de460c77730b018ae7e04a140a")],
                 "facs": {"0x1f98400000000000000000000000000000000003": V3},
                 "venues": [("wrap", "0x14d9143becc348920b68d123687045db49a016c6", "0x14d9143becc348920b68d123687045db49a016c6", "0x078d782b760474a361dda0af3839290b0ef57ad6")]},
    "plasma": {"evc": "0x7bdbd0a7114aa42ca957f292145f6a931a345583", "native": "plasma", "send": False,
               "cash": {"0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb": (6, "usd"), "0x6100e367285b01f48d07953803a2d8dca5d19873": (18, "plasma")},
               "mids": ("0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb",),
               "lenders": [("aave", "0x925a2a7214ed92428b5b1b090f80b25700095e12")],
               "facs": {"0xcb2436774c3e191c85056d248ef4260ce5f27a9d": V3},
               "venues": [("fluid", "0x36a905dcd12c0201f884fafda71e63e9547975da", "0x0b2b2b2076d95dda7817e785989fe353fe955ef9", "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"),
                          ("fluid", "0xde632c3a214d5f14c1d8ddf0b92f8bcd188fee45", "0x0a1a1a107e45b7ced86833863f482bc5f4ed82ef", "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"),
                          ("fluid", "0x667701e51b4d1ca244f17c78f7ab8744b4c99f9b", "0x5d3a1ff2b6bab83b63cd9ad0787074081a52ef34", "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb")]},
    "linea": {"evc": "0xd8cecee9a04ea3d941a959f68fb4486f23271d09", "native": "ethereum", "send": True,
              "cash": {"0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f": (18, "ethereum"), "0x176211869ca2b568f2a7d4ee941e073a821ee1ff": (6, "usd"),
                       "0xa219439258ca9da29e9cc4ce5596924745e12b93": (6, "usd")},
              "mids": ("0x176211869ca2b568f2a7d4ee941e073a821ee1ff", "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"),
              "lenders": [("aave", "0xc47b8c00b0f69a36fa203ffeac0334874574a8ac")],
              "facs": {"0x31fafd4889fa1269f7a13a66ee0fb458f27d72a9": V3, "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865": PCS, "0xae334f70a7fc44fcc2df9e6a37bc032497cf80f1": CL},
              "venues": []},
    "bsc": {"evc": "0xb2e5a73cee08593d1a076a2ae7a6e02925a640ea", "native": "binancecoin", "send": True,
            "cash": {"0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c": (18, "binancecoin"), "0x55d398326f99059ff775485246999027b3197955": (18, "usd"),
                     "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d": (18, "usd")},
            "mids": ("0x55d398326f99059ff775485246999027b3197955", "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"),
            "lenders": [("morpho", "0x01b0bd309aa75547f7a37ad7b1219a898e67a83a"), ("aave", "0x6807dc923806fe8fd134338eabca509979a7e0cb")],
            "facs": {"0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865": PCS, "0xdb1d10011ad0ff90774d0c6bb92e5c5c8b4461f7": V3},
            "venues": []},
    "avalanche": {"evc": "0xddcbe30a761edd2e19bba930a977475265f36fa1", "native": "avalanche-2", "send": True,
                  "cash": {"0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7": (18, "avalanche-2"), "0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab": (18, "ethereum"),
                           "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e": (6, "usd"), "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7": (6, "usd")},
                  "mids": ("0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"),
                  "lenders": [("aave", "0x794a61358d6845594f94dc1db02a252b5b4814ad")],
                  "facs": {"0x740b1c1de25031c31ff4fc9a62f554a55cdc1bad": V3, "0xae6e5c62328ade73ceefd42228528b70c8157d0d": CL},
                  "venues": []},
    "berachain": {"evc": "0x45334608ece7b2775136bc847eb92b5d332806a9", "native": "berachain-bera", "send": True,
                  "cash": {"0x6969696969696969696969696969696969696969": (18, "berachain-bera"), "0x2f6f07cdcf3588944bf4c42ac74ff24bf56e7590": (18, "ethereum"),
                           "0x549943e04f40284185054145c6e4e9568c1d3241": (6, "usd")},
                  "mids": ("0x6969696969696969696969696969696969696969", "0x549943e04f40284185054145c6e4e9568c1d3241", "0xfcbd14dc51f0a4d49d5e53c2e0950e0bc26d0dce"),
                  "lenders": [], "facs": {"0xd84cbf0b02636e7f53db9e5e45a616e05d710990": V3}, "venues": []},
    "sonic": {"evc": "0x4860c903f6ad709c3eda46d3d502943f184d4315", "native": "sonic-3", "send": False,
              "cash": {"0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38": (18, "sonic-3"), "0x29219dd400f2bf60e5a23d13be72b486d4038894": (6, "usd"),
                       "0x50c42deacd8fc9773493ed674b675be577f2634b": (18, "ethereum")},
              "mids": ("0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38", "0x29219dd400f2bf60e5a23d13be72b486d4038894"),
              "lenders": [("aave", "0x5362dbb1e601abf3a4c14c22ffeda64042e5eaa3")],
              "facs": {"0xcb2436774c3e191c85056d248ef4260ce5f27a9d": V3, "0xcd2d0637c94fe77c2896bbcbb174ceffb08de6d7": CL, "0x8121a3f8c4176e9765deea0b95fa2bdfd3016794": ALG},
              "venues": []},
}
# 借り手の種 {チェーン: {借入の金庫: [口座]}}。12-24 に公開の索引で全口座を読み、金庫の現金が借金の 0.5% 以上・借金 20 ドル以上の人だけ。後はログで足す
SEEDS = {
    "unichain": {
        "0x1f3134c3f3f8add904b9635acbefc0ea0d0e1ffc": (
            "0x06973e62b1b0136e7e2ad93c27e989b014631eab", "0x1f105931be2d040e42c30dac9992cb0b80cb672a", "0x1f99cb9eceb503fdc5f54c39ed57d90d2dd8c424",
            "0x3f60008dfd0efc03f476d9b489d6c5b13b3ebf2e", "0x41e391414086efccaece16d2ca6680d8cc397ffd", "0x60583f22ada7b1352bb2faf694b3eaaf942696dc",
            "0x654de817b0440e9092ac6557c5e2d73fca8e1de3", "0x6805b97d7ab9d149224d8530f3f3dba416362267", "0x847863d9b9fead72ea0d0b0f87564b6d94dfd71a",
            "0x892e644f16ab53ecef2a47f34fe1b76960816420", "0x9edc7aeab1e2f79ee400c9ee9b27398bf5494131", "0x9f127b66b1620d97de98746c27e245612e40285e",
            "0xa592460ca42709c8ce12237d1bc8f446c511b45a", "0xc44b722297ac99171ceeea4c02ee6ccb36596904", "0xc88adcf707285614610ac50835bb8ba8c1e635f1",
            "0xf6478526feaf4c0a68cf7e7332d382cc1d2c18a5", "0xfb0287b2344678315afdea08f4d44f441eb361a4",
        ),
        "0x6eae95ee783e4d862867c4e0e4c3f4b95aa682ba": (
            "0x0785658986175a03658c03e5e9454fcce8b2c9b0", "0x102da0207ba3e1b18fcc826fde188a133e0d27d5", "0x29dba2518ca261fe21654312e9ad837efb29bd0a",
            "0x2bc2d445fe62335f2d095ff00a0288d05b384380", "0x34bcd3e82df46d516add888bdb92abac8d1d8102", "0x39c937dc6ec447caf3c148e848fddc55a62ab549",
            "0x492fd317c63a56cb9ae6004e1614ed5b66e9ae09", "0x4edb5dd988b78b40e1b38592a4761f694e05ef04", "0x5321d7296fe0e7cae533a090dcda6e00f0499df1",
            "0x5cdf607e6e887d83308faf156d20cbebc81197de", "0x67ae1b417837ead030771ef9b7b8e206d5b21190", "0x6ac34d23dac9e43e5a47eb16f83ed6b6ae2bef5b",
            "0x6ac34d23dac9e43e5a47eb16f83ed6b6ae2bef5d", "0x7952d32a08026cc1f384d3aaf6e7fd022f53d69a", "0x79614ed272ed72a0d472a25f20abcdab62c51716",
            "0x7cfed0b5dfef9b43cbad7ec77cada07b0b028916", "0xab37b0b63e6b94f8906bcba89c522e62e4c2e0d5", "0xb4269ff7c2fae58c23a87b7ac472fc721445a19b",
            "0xe674d3c41ae8d17ad5cfd45ff24dd1148a442caa", "0xe674d3c41ae8d17ad5cfd45ff24dd1148a442cab", "0xf4db2e9d49817ee4d1b89c214a0dd76b603f9c37",
        ),
        "0xe36da4ea4d07e54b1029ef26a896a656a3729f86": (
            "0x2934db3f518499a0d9989e9c4e1214d020f6b9d4", "0xe248b300b21d5d348b209701434bcdbc9e33fb17", "0xf76aca814f3c5a2055243bc3fb12838e7a67aae9",
        ),
        "0x5d2511c1ebc795f4394f7f659f693f8c15796485": (
            "0x51242c532f9f93b15f3d0e009ee50a364c0bd59b",
        ),
        "0x7650d7ae1981f2189d352b0ec743b9099d24086f": (
            "0x52f5e84f5ef47a9a0ee998856ec2ee5c27ea8496", "0x6ac34d23dac9e43e5a47eb16f83ed6b6ae2bef5e", "0x93333f74542523dc89e71ceb8ceba6bfd4ffac3e",
            "0xab8a67743325347aa53bcc66850f8f13df87e3ae", "0xf4db2e9d49817ee4d1b89c214a0dd76b603f9c35",
        ),
        "0x54ff502df96cd9b9585094eacd86aafce902d06a": (
            "0x5f7fea9f194a82a6dd6dd040179de4d45c18eb22",
        ),
        "0x218c9e961fc5f6c8280ba160365fabe8a53ec6e5": (
            "0x64a2ab112ab608a185a7358e7c3d3ce69d824ec1",
        ),
        "0xd49181c522ecdb265f0d9c175cf26fface64ead3": (
            "0x6ac34d23dac9e43e5a47eb16f83ed6b6ae2bef5c", "0x748ae05327befaf3b827a07ca4a5a41883c3be9c", "0x748ae05327befaf3b827a07ca4a5a41883c3be9f",
            "0xd89330b021e8991820ce0b73499f2c609fa58841", "0xf4db2e9d49817ee4d1b89c214a0dd76b603f9c32",
        ),
        "0x5adade21c703912547bfc8952fe1b52f09437e2a": (
            "0xe29b7303937fac8f7f24670c7cc08005ac14ebe8",
        ),
    },
    "plasma": {
        "0x9d86b4fc23d8438fc4aba58642dc35d5f64fe941": (
            "0x022094a81f18f13b0ee41904f5c945611ef80b05", "0xb86e9e404ba1ab4989b94219d3ce2f003d805bf0", "0xb88d384f518f6db86ed334fd8b2c068cb47dd6c2",
            "0xe01ce5d2a36ecb404db6b263bd0081a54b11f0a5", "0xea524ab8a1936c19daff0698c6115138f06f0022",
        ),
        "0x141a6f77ca186861bfb323b07012e80ef4e09041": (
            "0x0deb7bce0fd49dd84a14b0170312035c3ae28b5e", "0x0f46573a97a453749cacf3d9436a1e3806441015", "0x535139b3d06d7e620e1f02f025bf53eb568ac312",
            "0x6955a8dad869fb2a35b938e704728564df96c192", "0x6c4f5a1b92549cbbb0d9d91a3137b2690bef4bf4", "0x6df23871e9b551d1f905edbd7bed4efe0d74a8f7",
            "0x6e9702e45d6f5d554cfba7dbc3a8b0bd260c88af", "0x9bbaa56031120696f89ed08aaae2ed1a6b8db678", "0x9bbaa56031120696f89ed08aaae2ed1a6b8db679",
            "0x9bbaa56031120696f89ed08aaae2ed1a6b8db67a", "0x9bbaa56031120696f89ed08aaae2ed1a6b8db67b", "0x9bbaa56031120696f89ed08aaae2ed1a6b8db67e",
            "0x9bbaa56031120696f89ed08aaae2ed1a6b8db67f", "0x9edc7aeab1e2f79ee400c9ee9b27398bf5494131", "0xb519f15abb61c1ef1504fe072ba812974bc9ea4f",
            "0xb72a336e952a1725285e9b8d20e4e2bf67034483", "0xba55bdbf959df826da6c35487eb15fad2164662e", "0xbae8faa4518e69744e4d22fd09a5ca0279aef6fa",
            "0xbae8faa4518e69744e4d22fd09a5ca0279aef6fe", "0xbae8faa4518e69744e4d22fd09a5ca0279aef6ff", "0xde7a7af9915b3ea2e113a51a039eb41a15418678",
            "0xde7a7af9915b3ea2e113a51a039eb41a1541867b",
        ),
        "0xb5526491742fee67e9e0d0d8c619a95d422fd398": (
            "0x1597e4b7cf6d2877a1d690b6088668afdb045760",
        ),
        "0xaaed48157f1ed7d98d445c3fef719c89e8d1cae8": (
            "0x33506a6cf7b607c7d31ae3b23a05bd62d9849023",
        ),
        "0xaadea03f6d6f198bdc9229bd8113aced19031773": (
            "0x5321d7296fe0e7cae533a090dcda6e00f0499df1", "0x77f4a43ec39264df8b0c1b1317f455879c1828c1", "0xa7a3e2a75e0329fdcede26b95f42715d56ccd3be",
            "0xcea458ef8d2cb23a47443cce3eeb1f20492669c4", "0xe7cd2fa44cce16e70867338f7b9fd60ad3b9d4b4",
        ),
        "0x0a660b3cbd7df118501e7bb0f2d6ec5e5e583bf8": (
            "0x931a03299b137157585eabb48e1761d6537c2a34", "0xe9c3ba9c7009a82d78e081543461c88d4e7bd1c2", "0xf3a05b89b8f857a5ad6532c8e7c4584b0d80ddf0",
            "0xf3a05b89b8f857a5ad6532c8e7c4584b0d80ddf1",
        ),
        "0xf0a1bdf7e678144702fec359fa1a0eb50b0b8845": (
            "0xc38f209499824c022790af403121681c0d494216",
        ),
        "0xd3da8d58de01c99d9bb971ca284b89a2bb60798a": (
            "0xd7a2f2d2dde8880372a748e2ddfde2f8238d9d49",
        ),
    },
    "linea": {
        "0xa7ada0d422a8b5fa4a7947f2cb0ee2d32435647d": (
            "0x31613fa26f749dd32b27e78566184b287e753d77", "0x31653ec8df83ec463f852fbf273904d26ea7e9cf", "0x3a81e7c0397b6b7e2f688be82ea06083cad5aabc",
            "0x5111fa46b34a5a89e76d0dab7993c0c28292f3a4", "0x5dd5a6f0a881684f0ccf0c1e28ba1fb692b06a7d", "0x6cec16aa2f03a4d67578c4c2e03940afa65f5715",
            "0x8a9e29773b93d64ee6a3d7b72e2d426619728169", "0xa82648411bc9e0c4680c464caf25b6fb6859c77b", "0xcc432e95016a368cef2ec0a1aca76de8b876eb77",
            "0xd7a2f2d2dde8880372a748e2ddfde2f8238d9d49", "0xf5a19e3d11ba0776bfdf2377e4a6eeb27d1be125",
        ),
        "0x8955d7dcde9bd9694b64732ad28ff2113eb217b4": (
            "0x35ef9d2b4979d2fcf45fbab621d70374673914bc", "0x43752445a719150e427fadfc3a55e2a7f7c46ea5", "0x655eea9508e47758a0d10813d594e75b35d62d15",
            "0x77ab4ebc6b9ca98f8036190d410d4d890a54f36c", "0x96145887afd1b434d6c503f70d07a1f6c772d370", "0x9919ca7859700de82c92411a6afe6d46abb99af0",
            "0xbeeec5c88dc36a2c7fb1eefd45986850d28686a7", "0xc5890af3facba05b4c6ef82b2eb274feb3b75e8f",
        ),
        "0xa8a02e6a894a490d04b6cd480857a19477854968": (
            "0x3fa24e34c6331e5b90e26f69fba39247d468eaed", "0xebe129a93587293935804a6437e689c72c76d41d",
        ),
        "0xb135dcf653dafb5ddaa93f926d7000aa3222efee": (
            "0x40534e513df8277870b81e97b5107b3f39de4f14", "0x420ef173d58f9ac8bc6d37f3394056cdd6661f32", "0x711d59a21b72309cd83901c4890d83342e760d3e",
            "0xe923197d535143b85fa0652efcec63c47d852304",
        ),
        "0xf4712fc5e6483de9e1ff661d95dd686664327086": (
            "0x40534e513df8277870b81e97b5107b3f39de4f17",
        ),
        "0xfb6448b96637d90fcf2e4ad2c622a487d0496e6f": (
            "0xc4dcb599efc2c923fe09773c96150f5f3e8c4b9d", "0xc8de9d4b6d2a73c344443f8e07ba99ca69ac5d77", "0xcee5f4beb5d7b4c60d3c7bfdbf81dde0bf4eb405",
        ),
    },
    "bsc": {
        "0xf4940cde23c164f8ca8d536f3567337349b3208f": (
            "0x08e4164c948bafb3514bcc639dba6ce7977d7dc4", "0x08e4164c948bafb3514bcc639dba6ce7977d7dc5", "0x2484ae439894521f57fdc227e16999a636fb2fd0",
            "0x2484ae439894521f57fdc227e16999a636fb2fd6", "0x66672b3496f83f903cb2509ef6466a2f1877cafb", "0x8044fd1ad57bf09513d75ff9983429e97184d17e",
            "0x9b68c14e936104e9a7a24c712beecdc220002985", "0x9d4ed387a4740b2264b8268a8dfc0e3dc92a9df1", "0xa5a7d26853fbb42c5d3eba8982453f34130dfb97",
            "0xa69bd2a221051f20318def6b3966d1948c6b79b5", "0xfb6b384a64ba407ee964df70bf48a6ef993b1fd5", "0xff16e03168605c2c922779cfc9b35c70f152d3ea",
        ),
        "0x95c5fd8618c68d6156a739c1eab5aa7c807ff148": (
            "0x0e234e19534671eb70e57ac58dd58b484b0bd3b3", "0x17b70bb50d9bebcbfba635828892ec92afc7f844", "0x17b70bb50d9bebcbfba635828892ec92afc7f847",
            "0x1e9afe667ec57d3f79fef73e4a324801fc5c4dff", "0x22acae0bb0f68d09407b6ac2d6bdb27c429e3870", "0x22acae0bb0f68d09407b6ac2d6bdb27c429e3871",
            "0x22acae0bb0f68d09407b6ac2d6bdb27c429e3872", "0x2f95ccf21b6210923d2bc6d274ffc2b61b0027ad", "0x7e0c94ae693eccf836e61ba76092047ec302dc9c",
            "0xa402f52e57fa470866a77e8e39a2b2ed53401be0", "0xdd6f03e23d62ed130d0277f89b7e029b5430b0cb",
        ),
        "0xca522ecab584b5430adb946edee4224a63628362": (
            "0x0f7aac9bd938027d94f69625bbff5f354c8cd6eb", "0x95b69b68dfb1c7f7143074aa9eed24c332a7856e", "0xfce6f6e1126929dd5a79dd9653f6a5734844ebb0",
        ),
        "0x1ec4edf4fb939131dc1628ad61f24c2d3c60132b": (
            "0x48911df1de0a1217be20b5de5ed560af1222519d", "0xdab715735b86330f0bb92aefee40eb76f383f4ac",
        ),
        "0x107a441c473517a37b03dcd8024c5b63e3cc13df": (
            "0x737d5f02975318e35e830c23f8962727b9ac1fc9", "0xd58019819427e569d2c5930362d8984117dc0a90", "0xd58019819427e569d2c5930362d8984117dc0a96",
            "0xd58019819427e569d2c5930362d8984117dc0a97",
        ),
        "0x777c95b204e2ed3906885ef09f4531882587b52c": (
            "0xb6aa8bf311fa5ba828c806a25072bcc5cb9e1b01",
        ),
        "0xdf4bde3f4d501e447d899b35ad4d654b6346fd67": (
            "0xd1ce3f31015cdae7f1d533fed31b4e3596e9f9d2",
        ),
        "0xd98125a23faeb48180e33ca6eef8f128e07418d1": (
            "0xdce0addcac50219fcdf880fde579fd0969ba1851",
        ),
    },
    "avalanche": {
        "0xa9b21f76a3cd97f3e886bf299abc5f7ccca58d5f": (
            "0x0d699b8613f9ab02e6e69909d6cbaecacb4b89a8", "0x0d699b8613f9ab02e6e69909d6cbaecacb4b89a9", "0x0d699b8613f9ab02e6e69909d6cbaecacb4b89ab",
        ),
        "0xa45189636c04388adbb4d865100dd155e55682ec": (
            "0x1597e4b7cf6d2877a1d690b6088668afdb045764", "0x587ed0683581fe5bd127a3ce4450cfce7e00629e", "0x5ffab11640f42352685c1a35e12500ec983920ac",
            "0x5ffab11640f42352685c1a35e12500ec983920af", "0x7bd60f4ebf2d24f51a039949b11ac4067db05bec", "0x7f066476b75748fa454e98e4d294957d2d7fdcf3",
            "0x93d2f4f3a0445aa808c99cbd6ba05236a895379e", "0xabf4f56046d6d4b90d648cba5f889bddac121b3a", "0xc0ab0b985b9c8db2a0064e9db0093e259bbad633",
        ),
        "0x902714c7661697c873c76dec426b63b2593ecc0a": (
            "0x3fa24e34c6331e5b90e26f69fba39247d468eaed", "0x5590d742701c5dc9d773616722db08d5b50ff4d0", "0xf14d30299b5858958cc7ea8b56cf9f4e77adecb7",
        ),
        "0x6fc9b3a52944a577cd8971fd8fde0819001bc595": (
            "0x4e20120513961e41af208a791c405a7c37c524e7",
        ),
        "0xe1e549c965a4a0514d9bf80161d32924b8694822": (
            "0x7f066476b75748fa454e98e4d294957d2d7fdcf0", "0x811e8f6d80f38a2f0f8b606cb743a950638f0ad6", "0xa1fc03e69e031ae9682b6e1b2c9669a33de39b08",
        ),
        "0x37ca03ad51b8ff79aad35fadacba4cedf0c3e74e": (
            "0x930fa94c14166ea565f3a2a2baf789134863513d", "0xa1473037646bda8943b24447c26355bc8b6b90a9", "0xd7a2f2d2dde8880372a748e2ddfde2f8238d9d49",
            "0xf3a05b89b8f857a5ad6532c8e7c4584b0d80ddf0",
        ),
    },
    "berachain": {
        "0xcaa70d2aa873ef057980844e18d9a9560bdffcc0": (
            "0x000000725403664a9ed107ffe9d041f112438345", "0x0211296de036f3ceb315c9eace902a003e230cf4", "0x089b95152253b6af73e7f7267d749058d56ce230",
            "0x0cb8a1ab2755bf9cb4dc96b2895777cdd82a50c2", "0x0cb8a1ab2755bf9cb4dc96b2895777cdd82a50c4", "0x13f210c8baf5f5dbaff3e917e2e5a49e73bbaf14",
            "0x2880e457a71895396c53f273f8cbbbc5255b2e13", "0x48060ae30bd3b067e30f1ed054a044fa1a270868", "0x4c5558b6e05adc6798c9f8e7959f42ba7b0d0940",
            "0x55fd3cf79db9edd5b948b5864ceb25f9ca36d0a5", "0x5f7a8fb8cc29e795ba19191dd74d69a90cdadb88", "0x62d76bf057b4d5fe2509b6e95318057dbd6b4c26",
            "0x6ab59df010fc4b3d654d46eed343486ea66dbf39", "0x72c28ae64fc7f22c8780cc1c16295c34eddb26dd", "0x8765a7178a202ac18d5cdedbad74669ffba1ce9b",
            "0x8b3c1ea3f6242d00b4f3521b6f4d7d3c7db5401d", "0x8b3c1ea3f6242d00b4f3521b6f4d7d3c7db5401e", "0x8e01a67a5ef65e3858a677fef28ad73c2619bd85",
            "0x91ac14c7d856a9b786e25b2d505efcaf6b5cb181", "0x947d1516d2bf3050a62cfd73bdfa0c6b10b8be51", "0x9ca804aee27e05e6bb754330c46a818fd34cbcba",
            "0xaae415992e62228b30a1dd25842cbaca75f8de08", "0xb0a964a52f4fa6284c982500419495534b7f7bae", "0xbae5642ec964388995e92796ba15e7fd3ce63485",
            "0xbdc338f3ca019e6db3818d04d21660f685bb80e8", "0xc1e15cf4cfa24925ee91e1026a875154d3a3782c", "0xc50816c6b35c5c089ee7d0211c7f7a069e9ea1ad",
            "0xd5f50186c944add0f68b915d570dd0a17fd87d44", "0xe19ba29cdf7ac368b6f20511cb7b694882230cc2", "0xf69ea6646cf682262e84cd7c67133eac59cef07b",
            "0xfe7a365781a6ea479da3a75f0168389907241091",
        ),
        "0x1371dd58ce95ecd624340f072f97212a2661a280": (
            "0x49f8fe16c1094d4cb932fc878ab989fbf3c6946f", "0x7d5187bc7cedb5b38faf473f17c9adf6e6bcccda",
        ),
        "0xad9e5e2647efb9137b6b8d688d4906fa51476870": (
            "0xddd33f1649dc8dcc2cf727f51032902a399f6af5",
        ),
    },
    "sonic": {
        "0x8b3779350ac93eab1bea44f96167580c1ae6e846": (
            "0x5f5a6e0f769bbb9232d2f6eda84790296b288975", "0x82cfdff27cec8b15951c73c35db9d4a3913c02b9", "0x82cfdff27cec8b15951c73c35db9d4a3913c02ba",
            "0x82cfdff27cec8b15951c73c35db9d4a3913c02bb", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89140", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89141",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d89142", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89143", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89144",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d89145", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89146", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89147",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d89148", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89149", "0xc0693223e5b1a8a558bb7a5bd61baf8255d8914a",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d89152", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89154", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89155",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d89156", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89157", "0xc0693223e5b1a8a558bb7a5bd61baf8255d89158",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d89159", "0xc0693223e5b1a8a558bb7a5bd61baf8255d8915a", "0xc0693223e5b1a8a558bb7a5bd61baf8255d8915b",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d8915c", "0xc0693223e5b1a8a558bb7a5bd61baf8255d8915d", "0xc0693223e5b1a8a558bb7a5bd61baf8255d8915e",
            "0xc0693223e5b1a8a558bb7a5bd61baf8255d8915f", "0xd072e7f8077e227884f2bba4f7a72b60e4b3a456", "0xe072f384164c28fba5a174f25b5005a0fc8cf776",
        ),
        "0x3d9e5462a940684073eed7e4a13d19ae0dcd13bc": (
            "0x82cfdff27cec8b15951c73c35db9d4a3913c02bd",
        ),
        "0x4c0af5d6bcb10b3c05fb5f3a846999a3d87534c7": (
            "0x9ce6e6b60c894d1df9bc3d9d6cc969b79fb176b2",
        ),
    },
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18, MAX = 10 ** 18, 2 ** 256 - 1
MIN_NET_USD, MIN_DEBT_USD = 0.05, 20.0
HOT = 1.03                                # これ未満の人は毎回、ほかは FULL_EVERY_SEC ごとに読む
FULL_EVERY_SEC, INFO_TTL, PRICE_TTL, LOG_EVERY_SEC = 600, 6 * 3600, 300, 120
BACKOFF_SEC, FRESH_HF = 1800, 0.97        # 割れたまま利益の出ない人は間をあける。割れたばかり（割引が広がる途中）の人は毎回試す
MAX_CAND, MAX_POOLS, MAX_SIMS, RPC_GIVE_UP = 3, 3, 40, 3
SIZES = (1, 2, 4, 8, 32)                  # 返す量＝上限の 1/これ（売り場が浅いと全部は売れない）
SIM_GAS, GAS_FALLBACK, L1_USD = 8_000_000, 1_400_000, 0.002
LOG_CHUNK, MIN_CHUNK, LOG_LOOPS, LOG_LAG = 5000, 100, 4, 5
MC_CHUNK = 120
# 12-27：依頼が出たら、ほかのチェーンは GRACE_SEC だけ待って返す（前は 7 つが全部終わるまで待ち、1 つの中継の時間切れが全部の依頼を遅らせた）。
# 依頼が無い回に待つのも WAIT_SEC まで。間に合わないチェーンは裏で続け、次の回に受け取る（LATE_MAX_SEC より古い依頼は出さない）
WAIT_SEC, GRACE_SEC, LATE_MAX_SEC = 20, 0.5, 90
POOL, LATE = ThreadPoolExecutor(len(CHAINS)), {}      # LATE＝{チェーン: (始める前の run_t, 状態の写し, 動いている調べ)}
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_LIQUIDITY, S_CHECK = sel("accountLiquidity(address,bool)"), sel("checkLiquidation(address,address,address)")
S_COLLS, S_EVC, S_ASSET = sel("getCollaterals(address)"), sel("EVC()"), sel("asset()")
S_BAL, S_CONV, S_UOA = sel("balanceOf(address)"), sel("convertToAssets(uint256)"), sel("unitOfAccount()")
S_BATCH = sel("batch((address,address,uint256,bytes)[])")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
S_FLUID = sel("swapIn(bool,uint256,uint256,address)")
T_CTRL = "0x" + kec(b"ControllerStatus(address,address,bool)").hex()
T_LIQ = "0x" + kec(b"Liquidate(address,address,address,uint256,uint256)").hex()
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")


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
    for i in range(2):
        try:
            r = SESSION.post(BASE_URL + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
            break
        except requests.exceptions.ConnectionError:
            if i:
                raise
            time.sleep(0.2)      # 中継の接続切れは 1 回だけやり直す
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "beyond" in m or "head block" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m or "invalid_params" in m:
        return "rpc_range"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multi(chain, calls):
    """[(番地, bytes)] → [戻り値。取り消し・空は b""]。"""
    out = []
    for k in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[k:k + MC_CHUNK]]])
        raw = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"], 30)
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def num(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def adr(b):
    return "0x" + b[12:32].hex() if len(b) >= 32 else ZERO


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def call(sig, types=(), vals=()):
    return sel(sig) + encode(list(types), list(vals))


# ---------- 値段・金庫 ----------

def prices(now, state):
    """{CoinGecko の名前: ドル}。5 分おき。読めなければ前の値。"""
    c = state.get("px") or {}
    if c.get("v") and now - c["t"] < PRICE_TTL:
        return c["v"]
    ids = sorted({k for x in CHAINS.values() for k in [x["native"], *(v[1] for v in x["cash"].values())]} - {"usd"})
    try:
        j = SESSION.get(PRICE_URL + ",".join("coingecko:" + i for i in ids), timeout=10).json()["coins"]
        v = {i: float(j["coingecko:" + i]["price"]) for i in ids if "coingecko:" + i in j}
        if v:
            state["px"] = {"v": {**c.get("v", {}), **v}, "t": now}
    except Exception:  # noqa: BLE001
        pass
    return (state.get("px") or {}).get("v", {})


def usd(chain, token, raw, px):
    dec, kind = CHAINS[chain]["cash"][token]
    return raw / 10 ** dec * (1.0 if kind == "usd" else px.get(kind, 0.0))


def vault_info(chain, st, vaults, now):
    """金庫 → [資産, 数える通貨, 読んだ時刻]。この EVC の金庫でなければ資産は ZERO。"""
    info = st.setdefault("vaults", {})
    todo = [v for v in dict.fromkeys(vaults) if v not in info or now - info[v][2] > INFO_TTL]
    r = multi(chain, [(v, s) for v in todo for s in (S_EVC, S_ASSET, S_UOA)]) if todo else []
    for i, v in enumerate(todo):
        e, a, u = r[3 * i:3 * i + 3]
        info[v] = [adr(a) if adr(e) == CHAINS[chain]["evc"] else ZERO, adr(u), now]
    return info


def value_usd(chain, uoa, raw, px):
    """数える通貨での値打ち → ドル。数える通貨がドル（0x…0348）でも換金できるお金でもない時は None。"""
    if int(uoa, 16) == 840:
        return raw / 1e18
    return usd(chain, uoa, raw, px) if uoa in CHAINS[chain]["cash"] else None


def read(chain, st, now, px, every):
    """借り手を読む → [{user, vault, hf, usd}]。every でなければ、前に HOT 未満だった人だけ。"""
    acc = st["acc"]
    rows = list(acc.items()) if every else [(a, acc[a]) for a in st.get("hot", []) if a in acc]
    info = vault_info(chain, st, [v for _, v in rows], now)
    rows = [(a, v) for a, v in rows if info[v][0] != ZERO]
    out, dark = [], []
    for (a, v), b in zip(rows, multi(chain, [(v, S_LIQUIDITY + encode(["address", "bool"], [a, True])) for a, v in rows]) if rows else []):
        if len(b) < 64 or not num(b, 1):
            dark += [a] if len(b) < 64 else []
            continue                                  # 借金が無い・controller が違う・値段が読めない
        d = value_usd(chain, info[v][1], num(b, 1), px)
        out.append({"user": a, "vault": v, "hf": num(b) / num(b, 1), "usd": d})
    if every:
        was = set(st.get("hot", []))                  # 12-27：読めなかった回（値段が古いなど）に、見張っていた人を 10 分外さない
        st["hot"] = [p["user"] for p in out if 0 < p["hf"] < HOT and (p["usd"] is None or p["usd"] >= MIN_DEBT_USD)] + [a for a in dark if a in was]
    return [p for p in out if p["usd"] is None or p["usd"] >= MIN_DEBT_USD]


# ---------- 売り場 ----------

def pool_calls(chain, a, b):
    out = []
    for f, spec in CHAINS[chain]["facs"].items():
        if spec is None:
            out.append((f, call("poolByPair(address,address)", ["address", "address"], [a, b])))
        else:
            out += [(f, call(f"getPool(address,address,{spec[0]})", ["address", "address", spec[0]], [a, b, x])) for x in spec[1]]
    return out


def legs(chain, st, a, b, now):
    """a → b を 1 回で替える所。[[種類, 番地, a, b, 0→1 か]]。決めた売り場が先、あとは b の残高が多いプールの順。"""
    memo = st.setdefault("legs", {})
    c = memo.get(a + b)
    if c and now - c[0] < INFO_TTL:
        return c[1]
    out = []
    for kind, p, t0, t1 in CHAINS[chain]["venues"]:
        if {t0, t1} == {a, b}:
            out.append([kind, p, a, b, a == t0])
    ps = list(dict.fromkeys(adr(x) for x in multi(chain, pool_calls(chain, a, b))))
    ps = [p for p in ps if p != ZERO]
    bal = multi(chain, [(b, S_BAL + pad(p)) for p in ps]) if ps else []
    ranked = sorted(((num(x) if len(x) >= 32 else 0, p) for x, p in zip(bal, ps)), reverse=True)
    out += [["v3", p, a, b, int(a, 16) < int(b, 16)] for v, p in ranked if v][:MAX_POOLS]
    memo[a + b] = [now, out]
    return out


def routes(chain, st, a, b, now):
    """a → b の道（1 段か 2 段）。同じ通貨なら空の道 1 つ。"""
    if a == b:
        return [[]]
    out = [[x] for x in legs(chain, st, a, b, now)]
    for m in CHAINS[chain]["mids"]:
        if m not in (a, b):
            f = legs(chain, st, a, m, now)
            s = legs(chain, st, m, b, now) if f else []
            out += [[f[0], s[0]]] if f and s else []
    return out


# ---------- 手順（共有の実行契約に渡す形） ----------

def sell(leg, me):
    """leg[2] の残高の全部を leg[3] に替える手順。"""
    kind, p, a, b, z = leg
    if kind == "v3":
        return [(p, p, a, 68, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, z, 1, SQRT_MIN if z else SQRT_MAX, b""]))]
    if kind == "wrap" and z:                          # 持分 → 中身
        return [(p, ZERO, a, 4, call("redeem(uint256,address,address)", ["uint256", "address", "address"], [0, me, me]))]
    ap = (a, ZERO, a, 36, call("approve(address,uint256)", ["address", "uint256"], [p, 0]))
    if kind == "wrap":                                # 中身 → 持分
        return [ap, (p, ZERO, a, 4, call("deposit(uint256,address)", ["uint256", "address"], [0, me]))]
    return [ap, (p, ZERO, a, 36, S_FLUID + encode(["bool", "uint256", "uint256", "address"], [z, 0, 0, me]))]


def core(chain, q, repay, me):
    """借金の通貨 repay を持っている所から：清算して返し、担保を引き出す。"""
    evc, dv, cv, debt = CHAINS[chain]["evc"], q["vault"], q["coll"], q["debt"]
    item = lambda d: (dv, me, 0, d)  # noqa: E731
    batch = S_BATCH + encode(["(address,address,uint256,bytes)[]"], [[
        item(call("liquidate(address,address,uint256,uint256)", ["address", "address", "uint256", "uint256"], [q["user"], cv, repay, 0])),
        item(call("repay(uint256,address)", ["uint256", "address"], [MAX, me])),
        item(sel("disableController()"))]])
    return [(debt, ZERO, ZERO, 0, call("approve(address,uint256)", ["address", "uint256"], [dv, repay])),
            (evc, ZERO, ZERO, 0, call("enableController(address,address)", ["address", "address"], [me, dv])),
            (evc, ZERO, ZERO, 0, batch),
            (cv, ZERO, cv, 4, call("redeem(uint256,address,address)", ["uint256", "address", "address"], [0, me, me]))]


def loan(kind, lender, token, amount, steps, me):
    inner = encode([STEP + "[]"], [steps])
    if kind == "aave":
        return (lender, lender, ZERO, 0, call("flashLoanSimple(address,address,uint256,bytes,uint16)", ["address", "address", "uint256", "bytes", "uint16"], [me, token, amount, inner, 0]))
    return (lender, lender, ZERO, 0, call("flashLoan(address,uint256,bytes)", ["address", "uint256", "bytes"], [token, amount, encode(["address", STEP + "[]"], [token, steps])]))


def plan(chain, q, repay, form, me):
    """form＝{"how","route","lender","out"} → (手順, 利益の通貨, 残りを掃く通貨)。out＝残った通貨を現金に替える道。"""
    how, route, out = form["how"], form["route"], form["out"]
    if how == "pool":                                 # 最後のプールから借金の通貨を先に受け取る。払いは呼び返しの中で作る
        _, p, a, _, z = route[-1]
        inner = core(chain, q, repay, me) + [s for x in route[:-1] for s in sell(x, me)]
        steps = [(p, p, ZERO, 0, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, z, -repay, SQRT_MIN if z else SQRT_MAX, encode([STEP + "[]"], [inner])]))]
        left = a
    elif how == "loan":
        steps, left = [loan(*form["lender"], q["debt"], repay, core(chain, q, repay, me) + [s for x in route for s in sell(x, me)], me)], q["debt"]
    else:                                             # mint：担保の中身を借りて、借金の通貨（ERC-4626 の持分）をちょうど作る
        w, c = q["debt"], q["casset"]
        make = [(c, ZERO, ZERO, 0, call("approve(address,uint256)", ["address", "uint256"], [w, form["need"]])),
                (w, ZERO, ZERO, 0, call("mint(uint256,address)", ["uint256", "address"], [repay, me]))]
        steps, left = [loan(*form["lender"], c, form["need"], make + core(chain, q, repay, me), me)], c
    steps += [s for x in out for s in sell(x, me)]
    cash = out[-1][3] if out else left
    sweep = [t for t in dict.fromkeys([q["debt"], q["casset"], *(x[3] for x in route), *(x[3] for x in out)]) if t != cash]
    return steps, cash, sweep


def run_data(chain, q, repay, form, min_profit, me=DRY_ADDR, count=None):
    """本番で送るのと同じ calldata（共有の実行契約の run）。"""
    steps, cash, sweep = plan(chain, q, repay, form, me)
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [steps, count or cash, min_profit, sweep])       # count＝売れ残りを数える時だけ、その通貨


def to_cash(chain, st, token, now):
    """残った通貨を換金できるお金に替える道（もうお金なら空の道）。無ければ None。"""
    if token in CHAINS[chain]["cash"]:
        return []
    for m in (*CHAINS[chain]["mids"], *CHAINS[chain]["cash"]):
        if m in CHAINS[chain]["cash"]:
            r = legs(chain, st, token, m, now)
            if r:
                return [r[0]]
    return None


def forms(chain, st, q, now):
    """この清算の形の一覧。貸し手いらずの形が先。"""
    out, C, D = [], q["casset"], q["debt"]
    lenders = CHAINS[chain]["lenders"]
    for r in routes(chain, st, C, D, now):
        if r and r[-1][0] == "v3" and (len(r) == 1 or r[0][1] != r[1][1]):
            o = to_cash(chain, st, r[-1][2], now)
            if o is not None:
                out.append({"how": "pool", "route": r, "lender": None, "out": o})
        o = to_cash(chain, st, D, now)
        if o is not None and not any(x[0] == "wrap" and not x[4] for x in r):
            out += [{"how": "loan", "route": r, "lender": x, "out": o} for x in lenders]
    if any(k == "wrap" and t0 == D and t1 == C for k, _, t0, t1 in CHAINS[chain]["venues"]):
        o = to_cash(chain, st, C, now)
        if o is not None:
            out += [{"how": "mint", "route": [], "lender": x, "out": o} for x in lenders]
    return out


# ---------- 試算 ----------

def executor(chain):
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(chain)
    return a.lower() if a else None


def why_of(e):
    """試算の取り消し → (理由コード, 儲け。NoProfit なら額)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:])
    return ("sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)), None


def revert_name(e):
    """取り消しの中身 → 「手順の番号の並び:文か 4 バイト」。StepFailed を内側までほどく（12-25 paper-judge：割れた人が居ても取り消しの理由が残らなかった）。"""
    d, path = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b"", []
    while d[:4] == E_STEP and len(path) < 6:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(str(i))
    name = "0x" + d[:4].hex() if len(d) >= 4 else "no_data"
    if d[:4] == bytes.fromhex("08c379a0"):
        try:
            name = decode(["string"], d[4:])[0][:40]
        except Exception:  # noqa: BLE001
            pass
    return ".".join(path) + ":" + name


def simulate(chain, q, repay, form, count=None):
    """最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む → (儲け, 理由)。count＝その通貨がいくら残るかを読む。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, q, repay, form, 2 ** 200, count=count).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc(chain, "eth_call", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30)
        return None, "sim_revert_protocol"
    except RpcError as e:
        kind, got = why_of(e)
        if kind == "sim_revert_protocol":
            seen, k = q.setdefault("reverts", {}), form["how"] + " " + revert_name(e)
            seen[k] = seen.get(k, 0) + 1
        return (got, None) if kind == "profit" else (None, kind)


def best_form(chain, st, q, now, px):
    """形と大きさを選ぶ → ({form, repay, profit, cash, usd}, 理由の数)。"""
    best, kinds, sims = None, {}, 0
    fs = forms(chain, st, q, now)
    if not fs:
        return None, {"no_route": 1}
    for f in fs:
        for n in SIZES:
            rep = q["repay"] // n
            if not rep or sims >= MAX_SIMS:
                break
            if f["how"] == "mint":
                f = {**f, "need": num(multi(chain, [(q["debt"], call("previewMint(uint256)", ["uint256"], [rep]))])[0]) * 10001 // 10000 + 2}   # 端数の切り上げの分だけ多めに借りる（余りは中身のまま残る）
            sims += 1
            got, why = simulate(chain, q, rep, f)
            if got:
                _, cash, sweep = plan(chain, q, rep, f, DRY_ADDR)
                v = usd(chain, cash, got, px)
                if best is None or v > best["usd"]:
                    if any(simulate(chain, q, rep, f, t)[0] != 0 for t in sweep if t not in CHAINS[chain]["cash"]):
                        kinds["unsold"] = kinds.get("unsold", 0) + 1      # 売り場が尽きて、換金できない通貨が残る（閉じ込め）。この大きさは使わない
                        continue
                    best = {"form": f, "repay": rep, "profit": got, "cash": cash, "usd": v}
                elif v < best["usd"] and best["form"]["how"] == f["how"] and best["form"]["route"] == f["route"]:
                    break                             # 同じ道で小さくしても減るだけ
            else:
                kinds[why or "sim_negative"] = kinds.get(why or "sim_negative", 0) + 1
                if sum(n for k, n in kinds.items() if k.startswith("rpc_")) >= RPC_GIVE_UP:
                    return best, kinds                # 12-27：通信が落ちている間は残りを試さず、次の回に回す（休ませなくなった分、呼ぶ回数を増やさない）
    return best, kinds


def min_profit_for(profit, cost_usd, unit_usd):
    """本番の最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方。見込みは超えない。unit_usd＝最小単位 1 つのドル。"""
    return max(1, min(profit, max(profit // 2, int(cost_usd * 1.5 / unit_usd) + 1 if unit_usd else profit)))


def quotes(chain, st, p, now):
    """割れた人の担保ごとに、返せる量と受け取る量を聞く。引き出せない担保（金庫の現金が足りない）は外す → [{…}]（返せる量の多い順）。"""
    info = st["vaults"]
    raw = multi(chain, [(CHAINS[chain]["evc"], S_COLLS + pad(p["user"]))])[0]
    cs = [c.lower() for c in decode(["address[]"], raw)[0]] if len(raw) >= 64 else []
    if not cs:
        return [], "no_collateral"
    vault_info(chain, st, cs, now)
    r = multi(chain, [(p["vault"], S_CHECK + encode(["address"] * 3, [DRY_ADDR, p["user"], c])) for c in cs])
    ok = [(c, num(b), num(b, 1)) for c, b in zip(cs, r) if len(b) >= 64 and num(b) and num(b, 1) and info[c][0] != ZERO]
    if not ok:
        return [], "not_liquidatable"
    r = multi(chain, [x for c, _, y in ok for x in ((c, S_CONV + encode(["uint256"], [y])), (info[c][0], S_BAL + pad(c)))])
    out = []
    for i, (c, rep, y) in enumerate(ok):
        a, cash = r[2 * i], r[2 * i + 1]
        a, cash = num(a) if len(a) >= 32 else 0, num(cash) if len(cash) >= 32 else 0
        if a and cash:                                # 現金が足りない分だけ小さくする（0 なら引き出せない）
            out.append({**p, "coll": c, "casset": info[c][0], "debt": info[p["vault"]][0], "repay": rep if cash >= a else rep * cash // a * 99 // 100, "yield": a})
    return sorted(out, key=lambda q: -q["repay"]), None if out else "collateral_not_redeemable"


def evaluate(chain, st, res, p, now, px):
    """→ True＝プラス、False＝取れない、None＝通信の失敗や値段なしでまだ分からない（12-27：前は False と同じに 30 分休ませていた）。"""
    row = {"chain": chain, "user": p["user"], "vault": p["vault"][:10], "hf": round(p["hf"], 5), "debt_usd": p["usd"] and round(p["usd"], 2)}
    res["candidates"].append(row)
    qs, why = quotes(chain, st, p, now)
    if not qs or not qs[0]["repay"]:
        row["result"] = why or "collateral_not_redeemable"
        fail(res, row["result"])
        return False
    res["opportunities"] += 1
    best, kinds, q = None, {}, None
    for x in qs[:2]:
        b, k = best_form(chain, st, x, now, px)
        kinds.update(k)
        if b and (best is None or b["usd"] > best["usd"]):
            best, q = b, x
    if not best:
        row["result"] = max(kinds, key=kinds.get)
        # 何を売れず・どこで取り消されたか（12-25 paper-judge）
        row["tried"] = [{"coll": x["casset"], "debt": x["debt"], "repay": x["repay"], "reverts": dict(sorted(x.get("reverts", {}).items(), key=lambda t: -t[1])[:3])} for x in qs[:2]]
        fail(res, row["result"])
        return None if any(k.startswith("rpc_") for k in kinds) else False
    me = executor(chain)
    try:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(chain, q, best["repay"], best["form"], 1).hex()}
        gas = int(rpc(chain, "eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gas_price = int(rpc(chain, "eth_gasPrice", []), 16)
    cost = gas * gas_price / E18 * px.get(CHAINS[chain]["native"], 0.0) + L1_USD
    if not (gas_price and px.get(CHAINS[chain]["native"]) and usd(chain, best["cash"], 1, px)):      # 12-27：ガス単価 0・利益の通貨の値段なしも決めない
        row["result"] = "price_unreliable"
        fail(res, "price_unreliable")
        return None
    net = best["usd"] - cost
    row.update({"result": "sim_ok", "how": best["form"]["how"], "via": [x[1][:10] for x in best["form"]["route"]], "repay": best["repay"], "of": q["repay"], "profit": best["profit"],
                "cash": best["cash"][:10], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 4)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return False
    if p["vault"] not in SEEDS[chain]:                # ログで初めて見た金庫は番地を確かめていない（だれでも作れる）。数えるだけで、依頼は出さない（12-25 paper-judge）
        row["unchecked_vault"] = 1
    elif me and CHAINS[chain]["send"]:
        mp = min_profit_for(best["profit"], cost, usd(chain, best["cash"], 1, px))
        res.setdefault("intents", []).append({"chain": chain, "why": f"{chain} の Euler の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + run_data(chain, q, best["repay"], best["form"], mp, me).hex()})
    eps = st.setdefault("episodes", {})
    if p["user"] not in eps:                          # 同じ機会は 1 回だけ数える
        eps[p["user"]] = {"t": int(now), "block": res["heads"].get(chain), "net_usd": round(net, 4)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    return True


# ---------- ログ：借り手を足す・他人の清算と見比べる ----------

def scan(chain, st, res, head):
    tip = head - LOG_LAG
    st.setdefault("fwd", tip - 2000)
    if tip - st["fwd"] > 500_000:                     # 長く止まっていた時は、飛ばした数を残して先へ
        st["skipped"] = st.get("skipped", 0) + tip - 500_000 - st["fwd"]
        st["fwd"] = tip - 500_000
    addrs = [CHAINS[chain]["evc"], *sorted({*SEEDS[chain], *st["acc"].values()})]
    for _ in range(LOG_LOOPS):
        ch = st.get("chunk", LOG_CHUNK)
        frm, to = st["fwd"], min(tip, st["fwd"] + ch - 1)
        if frm > to:
            return
        try:
            logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addrs, "topics": [[T_CTRL, T_LIQ]]}], 20) or []
            # 12-27：この区間で初めて見た金庫は、同じ区間の清算だけもう一度読む（前は次の回まで一覧に入らず、その間の清算を見落とした）
            new = sorted({"0x" + lg["topics"][2][-40:].lower() for lg in logs if lg["topics"][0] == T_CTRL and len(lg["topics"]) >= 3 and num(bytes.fromhex(lg["data"][2:]))} - set(addrs))
            if new:
                logs += rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": new, "topics": [[T_LIQ]]}], 20) or []
                logs.sort(key=lambda lg: (int(lg["blockNumber"], 16), int(lg["logIndex"], 16)))
                addrs += new
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, f"{chain}:logs:" + str(e)[:110])
            if k != "rpc_lag":
                st["chunk"] = max(MIN_CHUNK, ch // 2)
            return
        for lg in logs:
            t, d = lg["topics"], bytes.fromhex(lg["data"][2:])
            if t[0] == T_CTRL and len(t) >= 3 and lg["address"].lower() == CHAINS[chain]["evc"]:
                a, v = "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower()
                if num(d):
                    st["acc"][a] = v
                    if a not in st.setdefault("hot", []):
                        st["hot"].append(a)
                elif st["acc"].get(a) == v:
                    del st["acc"][a]
            elif t[0] == T_LIQ and len(t) >= 3:
                judge(chain, st, res, lg, "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower(), num(d, 1))
        st["fwd"], st["chunk"] = to + 1, min(LOG_CHUNK, ch * 2 if to - frm + 1 == ch else ch)


def judge(chain, st, res, lg, by, user, repay):
    """先に依頼を出せる試算をしていた → won_race、見張っていたのに出せていなかった → lost_race、見張りの外 → unknown。"""
    b, e = int(lg["blockNumber"], 16), st.get("episodes", {}).get(user)
    r = "won_race" if e and (e.get("block") or MAX) < b else "lost_race" if user in st["acc"] else "unknown"
    cum = st.setdefault("race", {"won_race": 0, "lost_race": 0, "unknown": 0})
    cum[r] += 1
    if r == "lost_race":
        fail(res, "race_lost")
    st["takes"] = (st.get("takes") or [])[-7:] + [{"block": b, "tx": lg["transactionHash"], "by": by, "user": user, "vault": lg["address"].lower()[:10], "repay": repay, "race": r}]
    if e and (e.get("block") or 0) < b:               # 12-27：ログは 2 分おきに遅れて読む。記録より前の清算では、まだ続いている機会を消さない
        del st["episodes"][user]


def one_chain(chain, st, now, px):
    """1 つのチェーンの 1 回分。ほかのチェーンの失敗に巻き込まれないように、結果は別に持つ。"""
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "candidates": [], "heads": {}}
    try:
        if "acc" not in st:
            st["acc"] = {a: v for v, us in SEEDS[chain].items() for a in us}
        head = res["heads"][chain] = int(rpc(chain, "eth_blockNumber", []), 16)
        if now - st.get("log_t", 0) >= LOG_EVERY_SEC:
            st["log_t"] = now
            scan(chain, st, res, head)
        every = now - st.get("full_t", 0) >= FULL_EVERY_SEC
        rows = read(chain, st, now, px, every)
        if every:
            st["full_t"] = now
            st["near"] = [{"chain": chain, "user": p["user"], "vault": p["vault"][:10], "hf": round(p["hf"], 5), "debt_usd": p["usd"] and round(p["usd"], 1)}
                          for p in sorted((p for p in rows if p["hf"] >= 1), key=lambda p: p["hf"])[:3]]
            st["n"] = len(rows)
        bad, wait = [p for p in rows if p["hf"] < 1], st.setdefault("wait", {})
        for u in [u for u in wait if every and u not in {p["user"] for p in bad}]:
            del wait[u]
        for u in [u for u, e in st.get("episodes", {}).items() if now - e["t"] > 6 * 3600]:
            del st["episodes"][u]
        todo = [p for p in bad if now >= wait.get(p["user"], 0)]
        # 12-27：取れなかった人は列の後ろへ（割れたばかりの人は休まないので、取れない大口が枠の数だけ居ると、小さい人に順番が来なかった）
        tried = st["tried"] = {p["user"]: st["tried"][p["user"]] for p in bad if p["user"] in st.get("tried", {})}
        for p in sorted(todo, key=lambda p: (tried.get(p["user"], 0), -(p["usd"] or 0)))[:MAX_CAND]:
            try:
                good = evaluate(chain, st, res, p, now, px)
            except Exception as e:  # noqa: BLE001
                good = None if isinstance(e, (requests.exceptions.RequestException, RpcError)) else False
                fail(res, rpc_kind(e), f"{chain}:eval:" + str(e)[:110])
            if good:
                tried.pop(p["user"], None)
            else:
                tried[p["user"]] = now               # 12-29：通信の失敗でまだ分からない人（None）も列の後ろへ（休みは付けない。毎回失敗する 3 人が枠を占めていた）
                if good is False and p["hf"] < FRESH_HF:
                    wait[p["user"]] = now + BACKOFF_SEC
        st["bad"], st["err"] = len(bad), None
    except Exception as e:  # noqa: BLE001
        st["err"] = str(e)[:120]
        fail(res, rpc_kind(e), f"{chain}:" + str(e)[:120])
    res["end"] = time.time()
    return res


def collect(sts):
    """終わったチェーンの状態と結果を受け取る → [結果]。待つ間に別の runner が先へ進めたチェーンは、古い状態で上書きしない（12-27）。"""
    got = []
    for c in [c for c, x in LATE.items() if x[2].done()]:
        was, st, f = LATE.pop(c)
        r = f.result()
        if sts.get(c, {}).get("run_t") != was:
            continue
        sts[c] = st
        if time.time() - r["end"] > LATE_MAX_SEC:
            r.pop("intents", None)
        got.append(r)
    return got


def step(state: dict) -> dict:
    now = time.time()
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "candidates": [], "heads": {}}
    px = prices(now, state)
    sts = state.setdefault("chains", {})
    slow, got = set(LATE), collect(sts)               # 前の回に間に合わなかったチェーンは、この回も待たない
    had = {i["chain"] for r in got for i in r.get("intents", [])}      # 遅れて依頼が届いたチェーンは、同じ回に 2 つ目を出さない
    for c in CHAINS:
        st = sts.setdefault(c, {})
        if c not in LATE and c not in had:            # 写しの上で動かす（裏で続く間に runner が state を保存しても壊れない）
            mine = {**json.loads(json.dumps(st)), "run_t": now}
            LATE[c] = (st.get("run_t"), mine, POOL.submit(one_chain, c, mine, now, px))
    new, end = [x[2] for c, x in LATE.items() if c not in slow], time.time() + WAIT_SEC
    while True:                                       # 遅い 1 つのチェーンが、ほかを待たせない
        got += collect(sts)
        if any(r.get("intents") for r in got):
            end = min(end, time.time() + GRACE_SEC)
        rest = [f for f in new if not f.done()]
        if not rest or time.time() >= end:
            break
        wait_any(rest, end - time.time(), FIRST_COMPLETED)
    got += collect(sts)
    for r in got:
        for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step"):
            out[k] = round(out[k] + r[k], 4)
        for k, v in r["fail_kind"].items():
            out["fail_kind"][k] = out["fail_kind"].get(k, 0) + v
        out["candidates"] += r["candidates"]
        out["heads"].update(r["heads"])
        out["intents"] = out.get("intents", []) + r.get("intents", [])
        out["error_detail"] = (out.get("error_detail", []) + r.get("error_detail", []))[-10:]
    if not out["candidates"]:
        fail(out, "no_opportunity")
    out["chains"] = {c: {"n": s.get("n"), "bad": s.get("bad"), "err": s.get("err"), "fwd": s.get("fwd"), "chunk": s.get("chunk"), "race": s.get("race")} for c, s in sts.items()}
    out["nearest"] = sorted((x for s in sts.values() for x in s.get("near", [])), key=lambda x: x["hf"])[:8]
    out["last_takes"] = [{"chain": c, **t} for c, s in sts.items() for t in (s.get("takes") or [])[-2:]]
    out["late"] = sorted(LATE)                        # まだ終わっていないチェーン
    out["sec"] = round(time.time() - now, 2)
    return out


# live/shared/Executor.sol を solc 0.8.24 --optimize --optimize-runs 200 でコンパイルした実行後のコード（owner の所だけ DRY_OWNER）
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
