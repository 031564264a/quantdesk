"""u_liq_missed（runner の単位）：他者が取った清算を全部数え、「取れたはずの金額」と「必要な速さ」を測る。

なぜ（notes/2026-12-14-1230-why-profit-zero.md の A）：
  清算 bot は自分が先に見つけたものしか記録しないので、利益 0 が「機会が無い」のか「遅くて負けている」のかを区別できない。
  この単位は清算のログ（Aave v3 の LiquidationCall、Morpho Blue の Liquidate）をすべて読み、1 件ごとに
    - ボーナス（受け取った担保の価値 − 返済額、清算したブロックの価格）と、清算者が払ったガス代（receipt）
    - 何秒前から清算できる状態だったか（そのブロックの 1 ブロック前・12 秒前・60 秒前・300 秒前の健全性）
  を記録する。60 秒以上前から清算できたものは「数分おきに見て回る bot でも取れた可能性がある」機会。
  逆に 1 ブロック前に健全だったものは、価格更新の直後に同じブロックで取られた「速さ勝負」の機会。
まねる相手：notes/2026-12-13-2045-dune-liquidation-market-map.md（Morpho Base・Aave Polygon・Arbitrum の清算者）。
自己完結。読むだけで、取引は送らない。
12-31：12-26 02:10 から止まっていたので、runner ではなく tools/observe_liq.py（約 6 分おき・別のプロセス・中継の research の列）が動かす。
runner からは動かさない（ENABLED = False。二重に数えないため）。

成績表：
  opportunities / est_net_usd / positive … この回に新しく見つけた「60 秒以上前から取れた・ガス後プラス」の件数と純益（累計される）
  latest.summary_24h … 直近 24 時間のチェーン・プロトコル別の件数、ボーナス・純益の合計、速さの内訳、上位の清算者
"""
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 120
ENABLED = False
RELAY = "http://127.0.0.1:8545/paper/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_liq_missed"}
STEP_BUDGET_SEC = 50
MAX_EVENTS_PER_SOURCE = 6      # 1 回で詳しく調べる清算の数（残りは件数とボーナスだけ。上乗せの大きい件は後の回に見る）
LATER_USD = 0.5                # 後の回に見る件の、上乗せの下限（ドル）
OFFSETS_SEC = [0, 12, 60, 300]  # 0 = 1 ブロック前
WINDOW = 86400
KEEP, MAX_KEEP = WINDOW, 6000        # 1 件ずつの記録を持っておく時間（秒）と件数

SOURCES = [   # 15:50（オーナー「4 市場は少なすぎる。あいかわさんと比べて」）：4 → Aave 系 27 市場＋Morpho 2（bots/liq_paper_aave/markets.json で確かめ済みのアドレス）
    {"id": "morpho_base", "chain": "base", "kind": "morpho", "addr": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "native": "0x4200000000000000000000000000000000000006", "aave_pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5"},
    {"id": "morpho_ethereum", "chain": "ethereum", "kind": "morpho", "addr": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", "aave_pool": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"},
    {"id": "aave_ethereum", "chain": "ethereum", "kind": "aave", "addr": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "aave_arbitrum", "chain": "arbitrum", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1"},
    {"id": "aave_base", "chain": "base", "kind": "aave", "addr": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_optimism", "chain": "optimism", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_polygon", "chain": "polygon", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"},
    {"id": "aave_avalanche", "chain": "avalanche", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7"},
    {"id": "aave_bsc", "chain": "bsc", "kind": "aave", "addr": "0x6807dc923806fE8Fd134338EABCA509979a7e0cB", "native": "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"},
    {"id": "aave_gnosis", "chain": "gnosis", "kind": "aave", "addr": "0xb50201558B00496A145fE76f7424749556E326D8", "native": "0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d"},
    {"id": "aave_scroll", "chain": "scroll", "kind": "aave", "addr": "0x11fCfe756c05AD438e312a7fd934381537D3cFfe", "native": "0x5300000000000000000000000000000000000004"},
    {"id": "aave_zksync", "chain": "zksync", "kind": "aave", "addr": "0x78e30497a3c7527d953c6B1E3541b021A98Ac43c", "native": "0x5AEa5775959fBC2557Cc8789bC1bf90A239D9a91"},
    {"id": "aave_sonic", "chain": "sonic", "kind": "aave", "addr": "0x5362dBb1e601abF3a4c14c22ffEdA64042E5eAA3", "native": "0x039e2fB66102314Ce7b64Ce5Ce3E5183bc94aD38"},
    {"id": "aave_celo", "chain": "celo", "kind": "aave", "addr": "0x3E59A31363E2ad014dcbc521c4a0d5757d9f3402", "native": "0x471EcE3750Da237f93B8E339c536989b8978a438"},
    {"id": "aave_linea", "chain": "linea", "kind": "aave", "addr": "0xc47b8C00b0f69a36fa203Ffeac0334874574a8Ac", "native": "0xe5D7C2a44FfDDf6b295A15c148167daaAf5Cf34f"},
    {"id": "aave_mantle", "chain": "mantle", "kind": "aave", "addr": "0x458F293454fE0d67EC0655f3672301301DD51422", "native": "0x78c1b0C915c4FAA5FffA6CAbf0219DA63d7f4cb8"},
    {"id": "aave_metis", "chain": "metis", "kind": "aave", "addr": "0x90df02551bB792286e8D4f13E0e357b4Bf1D6a57", "native": "0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000"},
    {"id": "aave_soneium", "chain": "soneium", "kind": "aave", "addr": "0xDd3d7A7d03D9fD9ef45f3E587287922eF65CA38B", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_plasma", "chain": "plasma", "kind": "aave", "addr": "0x925a2A7214Ed92428B5b1B090F80b25700095e12", "native": "0x6100E367285b01F48D07953803A2d8dCA5D19873"},
    {"id": "aave_ink", "chain": "ink", "kind": "aave", "addr": "0x2816cf15F6d2A220E789aA011D5EE4eB6c47FEbA", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "ethereum_lido", "chain": "ethereum", "kind": "aave", "addr": "0x4e033931ad43597d96D6bcc25c280717730B58B1", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "ethereum_etherfi", "chain": "ethereum", "kind": "aave", "addr": "0x0AA97c284e98396202b6A04024F5E2c65026F3c0", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "ethereum_horizon", "chain": "ethereum", "kind": "aave", "addr": "0xAe05Cd22df81871bc7cC2a04BeCfb516bFe332C8", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "spark_ethereum", "chain": "ethereum", "kind": "aave", "addr": "0xC13e21B648A5Ee794902342038FF3aDAB66BE987", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "spark_gnosis", "chain": "gnosis", "kind": "aave", "addr": "0x2Dae5307c5E3FD1CF5A72Cb6F698f915860607e0", "native": "0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d"},
    {"id": "zerolend_zksync", "chain": "zksync", "kind": "aave", "addr": "0x4d9429246EA989C9CeE203B43F6d1C7D83e3B8F8", "native": "0x5AEa5775959fBC2557Cc8789bC1bf90A239D9a91"},
    {"id": "zerolend_linea", "chain": "linea", "kind": "aave", "addr": "0x2f9bB73a8e98793e26Cb2F6C4ad037BDf1C6B269", "native": "0xe5D7C2a44FfDDf6b295A15c148167daaAf5Cf34f"},
    {"id": "zerolend_base", "chain": "base", "kind": "aave", "addr": "0x766f21277087E18967c1b10bF602d8Fe56d0c671", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "zerolend_ethereum_lrt", "chain": "ethereum", "kind": "aave", "addr": "0x3BC3D34C32cc98bf098D832364Df8A222bBaB4c0", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    # 12-16 06:40 Opus（懸念 3「旧世代の市場が表に出ない」）：Aave v2（旧世代。DefiLlama で TVL 1.1 億ドル、30 日の清算 11 万ドル、うち Avalanche 4 万）。
    # アドレス：eth_defi の aave_v2/constants（Ethereum・Polygon）、aave/protocol-v2。v2 の神託は ETH 建てのことがあるので価格は DefiLlama で見る（kind aave2）。
    # LiquidationCall のイベントは v3 と同じ形。初回に getReservesList が読めなければ、その市場は使わない（アドレスの確認）。
    {"id": "aave2_ethereum", "chain": "ethereum", "kind": "aave2", "addr": "0x7d2768dE32b0b80b7a3454c06BdAc94A69DDc7A9", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "aave2_polygon", "chain": "polygon", "kind": "aave2", "addr": "0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf", "native": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"},
    # 12-16 07:45 オーナー指示「Arbitrum・Ethereum・HyperEVM に絞る」：この 3 つで測っていなかった市場を足す。
    # HyperLend（Aave v3.2 フォーク）Pool：hyperevmscan の名札「HyperLend: Pool」。DefiLlama で TVL 2.4 億ドル・貸出 1.3 億ドル（11-27）。
    #   Dune 9244865：90 日で清算 328 回・ボーナス約 23.5 万ドル、清算者 57（notes/earners/hyperevm-0x7a0ea1f7.md）。中継は公開 RPC 1 本（rps 1）。
    # Morpho Arbitrum：docs.morpho.org の Addresses（Arbitrum の Morpho）。価格は Aave Arbitrum の神託。
    # HypurrFi は運営終了の情報があり（TVL 329 万ドル）、足さない。初回に getReservesList / 読めなければ使わない（verify）。
    {"id": "hyperlend_hyperevm", "chain": "hyperevm", "kind": "aave", "addr": "0x00A89d7a5A02160f20150EbEA7a2b5E4879A1A8b", "native": "0x5555555555555555555555555555555555555555", "verify": True},
    {"id": "morpho_arbitrum", "chain": "arbitrum", "kind": "morpho", "addr": "0x6c247b1F6182318877311737BaC0844bAa518F5e", "native": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", "aave_pool": "0x794a61358D6845594F94dc1DB02A252b5b4814aD"},
    {"id": "aave2_avalanche", "chain": "avalanche", "kind": "aave2", "addr": "0x4F01AeD16D97E3aB5ab2B501154DC9bb0F1A5A2C", "native": "0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7"},
]


def kec(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


T_AAVE = "0x" + kec("LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_MORPHO = "0x" + kec("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()

# ---------- 12-16 14:20 オーナー指示：プロトコルのイベントから稼ぎ手を探す（アドレスを決め打ちしない） ----------
# 清算イベントの署名だけで、各チェーンの全契約から清算を拾う（eth_getLogs に address を付けない）。出した契約＝市場として表に足す。
# イベント自体が手口の証明。利益もイベントの値（受け取った担保 − 返済）から出す。
T_COMP2 = "0x" + kec("LiquidateBorrow(address,address,uint256,address,uint256)").hex()      # Compound v2 とフォーク（Venus・Moonwell など）。cToken が出す
T_COMET_BUY = "0x" + kec("BuyCollateral(address,address,uint256,uint256)").hex()            # Compound v3（Comet）：担保の割引買い＝清算の利益
T_EULER = "0x" + kec("Liquidate(address,address,address,uint256,uint256)").hex()            # Euler v2（EVK の vault が出す）
FAMILY = {T_AAVE: "aave_auto", T_MORPHO: "morpho_auto", T_COMP2: "comp2", T_COMET_BUY: "comet", T_EULER: "euler"}
DISCOVER_CHAINS = ["ethereum", "arbitrum", "hyperevm", "base", "optimism", "polygon", "bsc", "avalanche", "gnosis", "scroll", "linea",
                   "mantle", "sonic", "celo", "zksync", "ink", "unichain", "soneium", "plasma", "berachain", "mode", "blast", "metis",
                   "fantom", "sei", "katana", "worldchain", "flr", "robinhood", "tko-mainnet", "manta", "moonbeam", "kava", "core",
                   "frax", "zircuit-mainnet", "megaeth", "monad", "abstract", "corn", "hemi", "bob", "lisk", "swellchain", "data",
                   # 12-31：上の flr・frax・tko-mainnet・data（Story）は中継の名前。前は flare・fraxtal・taiko・story と書いていて、口があるのに一度も読めていなかった。
                   # 下は、預かり資産が大きいのに一覧に無かったチェーン（中継の口の一覧 config/public_rpcs.json にあり、値段が引けるもの）
                   "arc", "stable", "okb", "anubi", "pharos", "cro", "morph", "pls", "mezo", "plume-mainnet", "etlk", "kaia-mainnet",
                   "citrea", "xdc"]
DISCOVER_PER_STEP = 4            # 1 回に見るチェーンの数（順番に回す）
RECENT = 9000                    # 古い所が読めない時に読む、いちばん新しいブロックの数（鍵なしの口の多くは最新の 10,000 ブロックだけ）
# 12-31：番地で読むチェーン。Base は、番地なしのログを答える鍵なしの口が 2 つ（幅 2,000 と 1,024）だけで、本番の見張りと取り合って「返事なし」になり、穴が 1 日 12 時間を
# 超えた。契約の番地をつければ、速くて幅の広い口が 1 回で答える（1 回 10 個まで・45,000 ブロックまで通ると確かめた）。
# comet は Compound v3 の市場、comp2 は Moonwell の Comptroller（getAllMarkets を 1 日 1 回読む）。ほかは、前に見つけた契約（state["auto"]）を足す。
BY_ADDR = {"base": {"comet": ["0xb125e6687d4313864e53df431d5425969c15eb2f", "0x46e6b214b524310239732d51387075e0e70970bf", "0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf",
                              "0x784efeb622244d2348d4f2522f8860b96fbece89", "0x2c776041ccfe903071af44aa147368a9c8eea518"],
                    "comp2": "0xfbb21d0380bee3312b33c4353c8936a0f13ef26c"}}
ADDR_EACH, ADDR_WIDE, NEW_BLOCKS, NEW_SEC = 10, 45000, 1000, 20      # NEW_*：新しい契約を探す、番地なしの読み（ブロック数・かけてよい秒）
NATIVE_CG = {"ethereum": "coingecko:ethereum", "polygon": "coingecko:polygon-ecosystem-token", "bsc": "coingecko:binancecoin",
             "avalanche": "coingecko:avalanche-2", "gnosis": "coingecko:xdai", "celo": "coingecko:celo", "mantle": "coingecko:mantle",
             "sonic": "coingecko:sonic-3", "fantom": "coingecko:fantom", "hyperevm": "coingecko:hyperliquid", "metis": "coingecko:metis-token",
             "berachain": "coingecko:berachain-bera", "sei": "coingecko:sei-network", "flr": "coingecko:flare-networks",
             "moonbeam": "coingecko:moonbeam", "kava": "coingecko:kava", "core": "coingecko:coredaoorg", "data": "coingecko:story-2",
             "plasma": "coingecko:plasma", "monad": "coingecko:monad",
             # 12-31：無いと ETH の値段でガス代を数え、利益がマイナスに見える
             "frax": "coingecko:frax-share", "arc": "coingecko:usd-coin", "stable": "coingecko:tether", "okb": "coingecko:okb",
             "anubi": "coingecko:dai", "pharos": "coingecko:pharos-network", "cro": "coingecko:crypto-com-chain", "pls": "coingecko:pulsechain",
             "mezo": "coingecko:bitcoin", "corn": "coingecko:bitcoin", "citrea": "coingecko:bitcoin", "plume-mainnet": "coingecko:plume",
             "etlk": "coingecko:tezos", "kaia-mainnet": "coingecko:kaia", "xdc": "coingecko:xdce-crowd-sale"}
BONUS_SANE = 0.5   # 受け取った担保が返済の 1.5 倍を超える清算は価格の誤り（12-16 Ethereum の純益 263 万ドルなど）として利益に数えない


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=25).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def call(chain, to, data, block="latest"):
    tag = hex(block) if isinstance(block, int) else block
    ret = rpc(chain, "eth_call", [{"to": to, "data": "0x" + data.hex()}, tag])
    return bytes.fromhex(ret[2:])


def span(cur, key, latest, bs, most, blocks=None):
    """次に読むログの範囲 (始め, 終わり)。初回は 30 分前から、回りが遅れても most 秒より古い分は飛ばす。
    終わりは先頭の 3 秒ぶん手前：口ごとに先頭が数秒ずれていて、先頭ちょうどまで聞くと、遅れた口が「まだ無い」と断る（続きは次の回に読む）。
    先頭が、読み終わった所より 1 分を超えて手前なら、止まった口に当たっている：読まない（何日も前の分を、いまの分として数えてしまう）。"""
    frm = max(cur.get(key, latest - int(1800 / bs)), latest - int(most / bs))
    if frm - latest > 60 / bs:
        raise RuntimeError(f"先頭が、読み終わった所より {frm - latest} ブロック手前（止まった口）")
    to = latest - max(2, int(3 / bs))
    return frm, min(to, frm + blocks) if blocks else to


def block_sec(chain, cache):
    """チェーンのブロック間隔（秒）を 1 日 1 回、直近 1,000 ブロックの時刻から測る。"""
    k = f"bt:{chain}"
    hit = cache.get(k)
    if hit and time.time() - hit[1] < 86400:
        return hit[0]
    head = int(rpc(chain, "eth_blockNumber", []), 16) - 5       # 口ごとに先頭が少しずれる：いちばん新しい番号は、別の口ではまだ空の返事になる（12-31 X Layer・Story）
    t1 = int(rpc(chain, "eth_getBlockByNumber", [hex(head), False])["timestamp"], 16)
    t0 = int(rpc(chain, "eth_getBlockByNumber", [hex(head - 1000), False])["timestamp"], 16)
    v = max(0.05, (t1 - t0) / 1000)
    cache[k] = (v, time.time())
    return v


def get_logs(chain, addr, topic, frm, to, depth=0, until=None):
    """until（時刻）を過ぎたら、続きは聞かずにあきらめる（12-31：探索の 1 回が 330 秒を超えて殺され、その回に読んだ分が全部消えていた）。"""
    f = {"topics": [topic], "fromBlock": hex(frm), "toBlock": hex(to)}
    if addr:
        f["address"] = addr          # addr が None なら、その署名のイベントをチェーンの全契約から（12-16 署名での探索）
    if until and time.time() > until:
        raise RuntimeError("時間切れ（続きは次の回に読む）")
    try:
        for k in range(4):
            try:
                return rpc(chain, "eth_getLogs", [f])
            except RuntimeError as e:    # 12-31：中継の研究用の列が一時いっぱい → 2 秒待って聞き直す（3 回まで）
                if k == 3 or not until or "no capacity" not in str(e) or time.time() + 2 > until:
                    raise
                time.sleep(2)
    except RuntimeError as e:
        if to - frm >= 20 and depth < 7 and any(w in str(e).lower() for w in ("range", "limit", "too many", "block", "large")):
            mid = (frm + to) // 2
            return get_logs(chain, addr, topic, frm, mid, depth + 1, until) + get_logs(chain, addr, topic, mid + 1, to, depth + 1, until)
        raise


# ---------- 価格・小さな読み出し（state に覚える） ----------
def decimals(chain, token, cache):
    k = f"{chain}:{token.lower()}"
    if k not in cache:
        cache[k] = decode(["uint8"], call(chain, token, sel("decimals()")))[0]
    return cache[k]


def aave_oracle(chain, pool, cache):
    k = f"oracle:{chain}:{pool.lower()}"
    if k not in cache:
        prov = "0x" + call(chain, pool, sel("ADDRESSES_PROVIDER()"))[-20:].hex()
        cache[k] = "0x" + call(chain, prov, sel("getPriceOracle()"))[-20:].hex()
    return cache[k]


def aave_price(chain, oracle, asset, block):
    """Aave の価格（USD、8 桁）。"""
    return decode(["uint256"], call(chain, oracle, sel("getAssetPrice(address)") + encode(["address"], [asset]), block))[0] / 1e8


LLAMA_CHAIN = {"hyperevm": "hyperliquid", "flr": "flare", "tko-mainnet": "taiko", "data": "story", "plume-mainnet": "plume_mainnet",
               "zircuit-mainnet": "zircuit"}   # DefiLlama のチェーン名が中継と違うもの（ほかは中継の名前のままで引ける。12-31 に 1 つずつ確かめた）


def llama_usd(chain, token, cache):
    chain = LLAMA_CHAIN.get(chain, chain)
    k = f"usd:{chain}:{token.lower()}"
    hit = cache.get(k)
    if hit and time.time() - hit[1] < 3600:
        return hit[0]
    j = requests.get(LLAMA + f"{chain}:{token}", timeout=20).json()
    px = (j.get("coins", {}).get(f"{chain}:{token}") or {}).get("price")
    if px is None:
        j = requests.get(LLAMA + f"{chain}:{token.lower()}", timeout=20).json()
        px = (j.get("coins", {}).get(f"{chain}:{token.lower()}") or {}).get("price")
    cache[k] = (px, time.time())
    return px


def gas_usd(chain, tx, native_usd, want_receipt=False):
    r = rpc(chain, "eth_getTransactionReceipt", [tx])
    wei = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16)
    wei += int(r.get("l1Fee") or "0x0", 16)   # OP Stack（Base）の L1 分
    if want_receipt:
        return wei / 1e18 * native_usd, r.get("from", "").lower(), r
    return wei / 1e18 * native_usd, r.get("from", "").lower()


# ---------- 健全性（何秒前から清算できたか） ----------
def aave_unhealthy(chain, pool, user, block):
    hf = decode(["uint256"] * 6, call(chain, pool, sel("getUserAccountData(address)") + encode(["address"], [user]), block)[:192])[5]
    return hf < 10 ** 18


def morpho_params(chain, morpho, mid, cache):
    k = f"mp:{chain}:{mid}"
    if k not in cache:
        loan, coll, oracle, _irm, lltv = decode(["address", "address", "address", "address", "uint256"],
                                               call(chain, morpho, sel("idToMarketParams(bytes32)") + bytes.fromhex(mid[2:]))[:160])
        cache[k] = [loan, coll, oracle, lltv]
    return cache[k]


def morpho_unhealthy(chain, morpho, mid, user, block, cache):
    _loan, _coll, oracle, lltv = morpho_params(chain, morpho, mid, cache)
    pos = decode(["uint256", "uint128", "uint128"], call(chain, morpho, sel("position(bytes32,address)") +
                                                          bytes.fromhex(mid[2:]) + encode(["address"], [user]), block)[:96])
    mk = decode(["uint128"] * 6, call(chain, morpho, sel("market(bytes32)") + bytes.fromhex(mid[2:]), block)[:192])
    price = decode(["uint256"], call(chain, oracle, sel("price()"), block))[0]
    borrow_shares, collateral = pos[1], pos[2]
    if borrow_shares == 0:
        return False
    tba, tbs = mk[2], mk[3]
    borrowed = (borrow_shares * (tba + 1) + (tbs + 10 ** 6) - 1) // (tbs + 10 ** 6)   # Morpho の toAssetsUp（仮想株込み）
    max_borrow = collateral * price // 10 ** 36 * lltv // 10 ** 18
    return borrowed > max_borrow


def visible_bucket(check, block, block_sec):
    """清算ブロックの何秒前から清算できたか。check(block) が True＝清算できる状態。"""
    last = None
    for s in OFFSETS_SEC:
        b = block - max(1, int(round(s / block_sec)))
        try:
            if not check(b):
                break
        except Exception:  # noqa: BLE001  古いブロックの状態を返さないノード（archive でない）
            return (f">={last}s" if last is not None else "unknown"), last
        last = s
    if last is None:
        return "same_block", None          # 1 ブロック前は健全 → 価格更新の直後に同じブロックで取られた
    if last == OFFSETS_SEC[-1]:
        return f">{last}s", last
    return f"{last}s+", last


# ---------- 1 件の清算を読む ----------
def read_aave(src, lg, cache):
    chain, pool = src["chain"], src["addr"]
    t = lg["topics"]
    coll, debt, user = "0x" + t[1][-40:], "0x" + t[2][-40:], "0x" + t[3][-40:]
    debt_amt, coll_amt, liquidator, _ = decode(["uint256", "uint256", "address", "bool"], bytes.fromhex(lg["data"][2:])[:128])
    b = int(lg["blockNumber"], 16)
    orc = aave_oracle(chain, pool, cache)
    coll_usd = coll_amt / 10 ** decimals(chain, coll, cache) * aave_price(chain, orc, coll, b)
    debt_usd = debt_amt / 10 ** decimals(chain, debt, cache) * aave_price(chain, orc, debt, b)
    native = aave_price(chain, orc, src["native"], b) if src.get("native") else 0.0
    return {"user": user.lower(), "liquidator": liquidator.lower(), "bonus_usd": coll_usd - debt_usd,
            "debt_usd": debt_usd, "native_usd": native, "bad_debt": False,
            "coll": coll.lower(), "debt": debt.lower(), "debt_amt": str(debt_amt),
            "check": lambda blk: aave_unhealthy(chain, pool, user, blk)}


def read_aave2(src, lg, cache):
    """Aave v2：イベントは v3 と同じ。価格は DefiLlama（今の価格。清算したブロックの価格ではないので目安）。"""
    chain, pool = src["chain"], src["addr"]
    t = lg["topics"]
    coll, debt, user = "0x" + t[1][-40:], "0x" + t[2][-40:], "0x" + t[3][-40:]
    debt_amt, coll_amt, liquidator, _ = decode(["uint256", "uint256", "address", "bool"], bytes.fromhex(lg["data"][2:])[:128])
    cu, du, nu = llama_usd(chain, coll, cache), llama_usd(chain, debt, cache), llama_usd(chain, src["native"], cache)
    if cu is None or du is None or nu is None:
        raise ValueError("price_unreliable")
    coll_usd = coll_amt / 10 ** decimals(chain, coll, cache) * cu
    debt_usd = debt_amt / 10 ** decimals(chain, debt, cache) * du
    return {"user": user.lower(), "liquidator": liquidator.lower(), "bonus_usd": coll_usd - debt_usd,
            "debt_usd": debt_usd, "native_usd": nu, "bad_debt": False,
            "coll": coll.lower(), "debt": debt.lower(), "debt_amt": str(debt_amt),
            "check": lambda blk: aave_unhealthy(chain, pool, user, blk)}


def read_morpho(src, lg, cache):
    chain, morpho = src["chain"], src["addr"]
    t = lg["topics"]
    mid, caller, borrower = t[1].lower(), "0x" + t[2][-40:], "0x" + t[3][-40:]
    repaid, _, seized, bad, _ = decode(["uint256"] * 5, bytes.fromhex(lg["data"][2:])[:160])
    b = int(lg["blockNumber"], 16)
    loan, _coll, oracle, _lltv = morpho_params(chain, morpho, mid, cache)
    price = decode(["uint256"], call(chain, oracle, sel("price()"), b))[0]
    bonus_raw = seized * price // 10 ** 36 - repaid
    loan_usd = llama_usd(chain, loan, cache) or 0.0
    ldec = decimals(chain, loan, cache)
    orc = aave_oracle(chain, src["aave_pool"], cache)
    native = aave_price(chain, orc, src["native"], b)
    return {"user": borrower.lower(), "liquidator": caller.lower(), "bonus_usd": bonus_raw / 10 ** ldec * loan_usd,
            "debt_usd": repaid / 10 ** ldec * loan_usd, "native_usd": native, "bad_debt": bad > 0, "priced": loan_usd > 0,
            "check": lambda blk: morpho_unhealthy(chain, morpho, mid, borrower, blk, cache)}


def native_usd(chain, cache):
    k = f"native:{chain}"
    hit = cache.get(k)
    if hit and time.time() - hit[1] < 3600:
        return hit[0]
    try:
        j = requests.get(LLAMA + NATIVE_CG.get(chain, "coingecko:ethereum"), timeout=20).json()
        px = (j.get("coins", {}).get(NATIVE_CG.get(chain, "coingecko:ethereum")) or {}).get("price")
    except Exception:  # noqa: BLE001
        px = None
    cache[k] = (px, time.time())
    return px


def addr_call(chain, to, sig, block="latest"):
    return "0x" + call(chain, to, sel(sig), block)[-20:].hex()


def read_aave_auto(src, lg, cache):
    """署名で見つけた Aave 系（v3 とフォーク）。神託が読めれば清算したブロックの価格、読めなければ DefiLlama（今の価格）。"""
    try:
        r = read_aave(src, lg, cache)
        r["native_usd"] = r["native_usd"] if r["native_usd"] > 0 else (native_usd(src["chain"], cache) or 0)
        return r
    except Exception:  # noqa: BLE001  神託が読めないフォーク → DefiLlama の価格で
        pass
    chain, pool = src["chain"], src["addr"]
    t = lg["topics"]
    coll, debt, user = "0x" + t[1][-40:], "0x" + t[2][-40:], "0x" + t[3][-40:]
    debt_amt, coll_amt, liquidator, _ = decode(["uint256", "uint256", "address", "bool"], bytes.fromhex(lg["data"][2:])[:128])
    cu, du = llama_usd(chain, coll, cache), llama_usd(chain, debt, cache)
    if cu is None or du is None:
        raise ValueError("price_unreliable")
    coll_usd = coll_amt / 10 ** decimals(chain, coll, cache) * cu
    debt_usd = debt_amt / 10 ** decimals(chain, debt, cache) * du
    return {"user": user.lower(), "liquidator": liquidator.lower(), "bonus_usd": coll_usd - debt_usd, "debt_usd": debt_usd,
            "native_usd": native_usd(chain, cache) or 0, "bad_debt": False, "coll": coll.lower(), "debt": debt.lower(),
            "debt_amt": str(debt_amt), "check": lambda blk: aave_unhealthy(chain, pool, user, blk)}


def read_morpho_auto(src, lg, cache):
    """署名で見つけた Morpho（チェーンごとにアドレスが違う）。ガス代の換算は DefiLlama の価格。"""
    chain, morpho = src["chain"], src["addr"]
    t = lg["topics"]
    mid, caller, borrower = t[1].lower(), "0x" + t[2][-40:], "0x" + t[3][-40:]
    repaid, _, seized, bad, _ = decode(["uint256"] * 5, bytes.fromhex(lg["data"][2:])[:160])
    b = int(lg["blockNumber"], 16)
    loan, _coll, oracle, _lltv = morpho_params(chain, morpho, mid, cache)
    price = decode(["uint256"], call(chain, oracle, sel("price()"), b))[0]
    loan_usd = llama_usd(chain, loan, cache) or 0.0
    ldec = decimals(chain, loan, cache)
    return {"user": borrower.lower(), "liquidator": caller.lower(),
            "bonus_usd": (seized * price // 10 ** 36 - repaid) / 10 ** ldec * loan_usd, "debt_usd": repaid / 10 ** ldec * loan_usd,
            "native_usd": native_usd(chain, cache) or 0, "bad_debt": bad > 0, "priced": loan_usd > 0,
            "coll": _coll.lower(), "debt": loan.lower(), "debt_amt": str(repaid), "market_id": mid,
            "check": lambda blk: morpho_unhealthy(chain, morpho, mid, borrower, blk, cache)}


def ctoken_underlying(chain, ctoken, cache):
    k = f"und:{chain}:{ctoken.lower()}"
    if k not in cache:
        try:
            cache[k] = addr_call(chain, ctoken, "underlying()")
        except Exception:  # noqa: BLE001
            cache[k] = None          # cETH 型（ネイティブ通貨）
    return cache[k]


def read_comp2(src, lg, cache):
    """Compound v2 とフォーク：LiquidateBorrow（返済した cToken が出す）。担保＝seizeTokens × 担保 cToken の exchangeRate。"""
    chain, ctoken = src["chain"], src["addr"]
    liquidator, borrower, repay, c_coll, seize = decode(["address", "address", "uint256", "address", "uint256"], bytes.fromhex(lg["data"][2:])[:160])
    b = int(lg["blockNumber"], 16)
    nat = native_usd(chain, cache) or 0
    def px(ct):
        u = ctoken_underlying(chain, ct, cache)
        return (u, 18, nat) if u is None else (u, decimals(chain, u, cache), llama_usd(chain, u, cache))
    du, ddec, dpx = px(ctoken)
    cu, cdec, cpx = px(c_coll)
    if dpx is None or cpx is None:
        raise ValueError("price_unreliable")
    rate = decode(["uint256"], call(chain, c_coll, sel("exchangeRateStored()"), b))[0]
    coll_amt = seize * rate // 10 ** 18
    comp = cache.get(f"comp:{chain}:{ctoken}") or addr_call(chain, ctoken, "comptroller()")
    cache[f"comp:{chain}:{ctoken}"] = comp
    def unhealthy(blk):
        r = decode(["uint256"] * 3, call(chain, comp, sel("getAccountLiquidity(address)") + encode(["address"], [borrower]), blk)[:96])
        return r[2] > 0
    return {"user": borrower.lower(), "liquidator": liquidator.lower(),
            "bonus_usd": coll_amt / 10 ** cdec * cpx - repay / 10 ** ddec * dpx, "debt_usd": repay / 10 ** ddec * dpx,
            "native_usd": nat, "bad_debt": False, "coll": (cu or "native"), "debt": (du or "native"), "debt_amt": str(repay),
            "c_coll": c_coll.lower(), "check": unhealthy}


def read_comet(src, lg, cache):
    """Compound v3：BuyCollateral（買い手が base を払って割引の担保を受け取る）。利益＝担保の価値 − 払った base。健全性は無い（清算後の買い取り）。"""
    chain, comet = src["chain"], src["addr"]
    t = lg["topics"]
    buyer, asset = "0x" + t[1][-40:], "0x" + t[2][-40:]
    base_amt, coll_amt = decode(["uint256", "uint256"], bytes.fromhex(lg["data"][2:])[:64])
    base = cache.get(f"base:{chain}:{comet}") or addr_call(chain, comet, "baseToken()")
    cache[f"base:{chain}:{comet}"] = base
    bpx, cpx = llama_usd(chain, base, cache), llama_usd(chain, asset, cache)
    if bpx is None or cpx is None:
        raise ValueError("price_unreliable")
    pay = base_amt / 10 ** decimals(chain, base, cache) * bpx
    return {"user": "", "liquidator": buyer.lower(), "bonus_usd": coll_amt / 10 ** decimals(chain, asset, cache) * cpx - pay,
            "debt_usd": pay, "native_usd": native_usd(chain, cache) or 0, "bad_debt": False, "coll": asset.lower(),
            "debt": base.lower(), "debt_amt": str(base_amt), "check": None}


def read_euler(src, lg, cache):
    """Euler v2：Liquidate（借りた側の vault が出す）。担保＝yieldBalance（担保 vault の持ち分）を資産に換算。"""
    chain, vault = src["chain"], src["addr"]
    t = lg["topics"]
    liquidator, violator = "0x" + t[1][-40:], "0x" + t[2][-40:]
    coll_vault, repay, yb = decode(["address", "uint256", "uint256"], bytes.fromhex(lg["data"][2:])[:96])
    b = int(lg["blockNumber"], 16)
    dasset = cache.get(f"asset:{chain}:{vault}") or addr_call(chain, vault, "asset()")
    casset = cache.get(f"asset:{chain}:{coll_vault}") or addr_call(chain, coll_vault, "asset()")
    cache[f"asset:{chain}:{vault}"], cache[f"asset:{chain}:{coll_vault}"] = dasset, casset
    camt = decode(["uint256"], call(chain, coll_vault, sel("convertToAssets(uint256)") + encode(["uint256"], [yb]), b))[0]
    dpx, cpx = llama_usd(chain, dasset, cache), llama_usd(chain, casset, cache)
    if dpx is None or cpx is None:
        raise ValueError("price_unreliable")
    debt_usd = repay / 10 ** decimals(chain, dasset, cache) * dpx
    return {"user": violator.lower(), "liquidator": liquidator.lower(),
            "bonus_usd": camt / 10 ** decimals(chain, casset, cache) * cpx - debt_usd, "debt_usd": debt_usd,
            "native_usd": native_usd(chain, cache) or 0, "bad_debt": False, "coll": casset.lower(), "debt": dasset.lower(),
            "debt_amt": str(repay), "check": None}


READERS = {"aave": read_aave, "aave2": read_aave2, "morpho": read_morpho, "aave_auto": read_aave_auto,
           "morpho_auto": read_morpho_auto, "comp2": read_comp2, "comet": read_comet, "euler": read_euler}


# ---------- 12-16 14:20：受領書から換金ルートを読む（何を借り、どのプールで何をいくら売ったか） ----------
T_SWAPS = {
    "0x" + kec("Swap(address,address,int256,int256,uint160,uint128,int24)").hex(): "v3",                       # Uniswap V3・Aerodrome CL ほか
    "0x" + kec("Swap(address,address,int256,int256,uint160,uint128,int24,uint128,uint128)").hex(): "v3",       # Pancake V3
    "0x" + kec("Swap(address,uint256,uint256,uint256,uint256,address)").hex(): "v2",                           # Uniswap V2 型
    "0x" + kec("Swap(address,address,uint256,uint256,uint256,uint256)").hex(): "solidly",                     # Aerodrome・Velodrome v2
    "0x" + kec("Swap(bytes32,address,address,uint256,uint256)").hex(): "balancer",                             # Balancer V2 Vault
    "0x" + kec("TokenExchange(address,int128,uint256,int128,uint256)").hex(): "curve",
    "0x" + kec("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)").hex(): "v4",                # Uniswap V4 PoolManager
}
T_FLASH = {
    "0x" + kec("FlashLoan(address,address,address,uint256,uint8,uint256,uint16)").hex(): "aave_v3",
    "0x" + kec("FlashLoan(address,address,uint256,uint256)").hex(): "balancer",
    "0x" + kec("FlashLoan(address,address,uint256)").hex(): "morpho",
    "0x" + kec("Flash(address,address,uint256,uint256,uint256,uint256)").hex(): "uniswap_v3",
}
T_TRANSFER = "0x" + kec("Transfer(address,address,uint256)").hex()


def cashout(receipt, tx_to):
    """受領書から：借りた元（フラッシュローン）、スワップの順番（プール・種類・入れたトークンと量・出たトークンと量）、
    清算した側（送信者と呼び出し先）に最後に残ったトークンと量。量はトークンの最小単位（decimals を掛ける前）の文字列。"""
    logs = receipt.get("logs", [])
    transfers = []
    for lg in logs:
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0] == T_TRANSFER and len(lg.get("data", "")) >= 66:
            transfers.append((int(lg["logIndex"], 16), lg["address"].lower(), "0x" + tp[1][-40:], "0x" + tp[2][-40:],
                              int(lg["data"][2:66], 16)))
    flash, swaps = [], []
    for lg in logs:
        tp = lg.get("topics") or []
        if not tp:
            continue
        if tp[0] in T_FLASH:
            flash.append({"by": T_FLASH[tp[0]], "lender": lg["address"].lower()})
        elif tp[0] in T_SWAPS:
            kind = T_SWAPS[tp[0]]
            pool = lg["address"].lower()
            li = int(lg["logIndex"], 16)
            if kind == "balancer":
                tin, tout = "0x" + tp[2][-40:], "0x" + tp[3][-40:]
                ain, aout = decode(["uint256", "uint256"], bytes.fromhex(lg["data"][2:])[:64])
                swaps.append({"pool": tp[1][:18], "kind": kind, "in": tin, "in_amt": str(ain), "out": tout, "out_amt": str(aout)})
                continue
            # プールへの送金＝入れたトークン、プールからの送金＝出たトークン（その Swap より前後の近い送金）
            ins = [x for x in transfers if x[3] == pool and abs(x[0] - li) <= 6]
            outs = [x for x in transfers if x[2] == pool and abs(x[0] - li) <= 6]
            sw = {"pool": pool, "kind": kind}
            if ins:
                sw.update({"in": ins[-1][1], "in_amt": str(ins[-1][4])})
            if outs:
                sw.update({"out": outs[0][1], "out_amt": str(outs[0][4])})
            swaps.append(sw)
    me = {receipt.get("from", "").lower(), (tx_to or "").lower()}
    left = {}
    for _, tok, frm, to, amt in transfers:
        if to in me and frm not in me:
            left[tok] = left.get(tok, 0) + amt
        elif frm in me and to not in me:
            left[tok] = left.get(tok, 0) - amt
    return {"contract": (tx_to or "").lower(), "flash": flash, "swaps": swaps[:8],
            "kept": {k: str(v) for k, v in left.items() if v > 0}, "paid": paid_out(logs, transfers, me)}


def paid_out(logs, transfers, me):
    """12-24 meta（P198）：最後に利益を別の番地（受け取り専用の口）へ渡した分。{トークン: 量}。
    見本：Sei の 0x64982256… は契約に 0.34 ドルしか残らないが、最後に 19,051 WSEI（約 581 ドル）を 0xe24529a5… へ送っている。
    数えるのは、最後のスワップ・フラッシュローン・清算などの記録より後に自分から出て、受け手がこの取引で何も送らず、記録も出さないものだけ
    （返済先・プール・貸し手・燃やす番地は入らない）。"""
    emit = {lg["address"].lower() for lg in logs}
    senders = {x[2] for x in transfers}
    last = max([int(lg["logIndex"], 16) for lg in logs if (lg.get("topics") or [""])[0] != T_TRANSFER], default=-1)
    out = {}
    for li, tok, frm, to, amt in transfers:
        if li > last and frm in me and to not in me and to not in emit and to not in senders and int(to, 16) > 0xffff:
            out[tok] = out.get(tok, 0) + amt
    return {k: str(v) for k, v in out.items()}


# ---------- まとめ ----------
def self_funded(e):
    """12-20（P110・要因 2）：受領書でフラッシュローンもスワップも無い清算＝手持ちの資金で返済して担保を持ったまま。
    利益はまだ確定しておらず（担保を売っていない）、フラッシュローンの bot ではまねられない。受領書が無ければ None。"""
    r = e.get("route")
    if not r:
        return None
    return not (r.get("flash") or r.get("swaps"))


def kept_usd(chain, route, cache):
    """12-20（要因 2）：清算した側に実際に残ったトークン（受領書の kept）と、受け取り専用の口へ渡した分（paid）の USD。値段・桁が読めなければ None。"""
    tot = 0.0
    for tok, amt in list((route.get("kept") or {}).items())[:4] + list((route.get("paid") or {}).items())[:4]:
        px = llama_usd(chain, tok, cache)
        if px is None:
            return None
        tot += int(amt) / 10 ** decimals(chain, tok, cache) * px
    return round(tot, 4)


BUILDER_PAY_CHAINS = ("ethereum", "bsc")   # ブロックの作り手に直接払って順番を買う競りがあるチェーン


def builder_pay_usd(chain, tx, block, px):
    """12-22：清算の取引の中で、ブロックの作り手（miner）へ直接送った native の USD。ガス代にもログにも出ない。
    見本：0xb4decef7…（Ethereum）は見込み 1,479 ドルのうち 1,530 ドルを払い、手元はほぼ 0。読めなければ None。"""
    miner = (rpc(chain, "eth_getBlockByNumber", [hex(block), False]).get("miner") or "").lower()
    top = rpc(chain, "debug_traceTransaction", [tx, {"tracer": "callTracer"}])
    if not miner or not top:
        return None
    wei, stack = 0, [top]
    while stack:
        c = stack.pop()
        if c.get("error"):
            continue   # 取り消された呼び出しの送金は起きていない
        if c.get("type") not in ("DELEGATECALL", "CALLCODE") and (c.get("to") or "").lower() == miner:
            wei += int(c.get("value") or "0x0", 16)
        stack += c.get("calls") or []
    return round(wei / 1e18 * px, 4)


def same_tx(e, events):
    """同じ取引の別の清算（ログの番号が違う）。"""
    return [x for x in events if x.get("tx") == e.get("tx") and x.get("chain") == e.get("chain") and x.get("log_index") != e.get("log_index")]


def take_builder_pay(e, cache, events=()):
    """見込みの純益から作り手への支払いを引く（1 件 1 回）。読めないときは引かず、builder_pay_usd を None にして残す。"""
    if e.get("chain") not in BUILDER_PAY_CHAINS or "builder_pay_usd" in e or (e.get("net_usd") or 0) < 1:
        return
    if any(x.get("builder_pay_usd") is not None for x in same_tx(e, events)):
        e["builder_pay_usd"] = 0.0      # 12-27：直接の支払いは 1 取引に 1 回だけ引く
        return
    e["builder_pay_usd"] = None
    try:
        px = native_usd(e["chain"], cache)
        pay = builder_pay_usd(e["chain"], e["tx"], e["block"], px) if px else None
    except Exception:  # noqa: BLE001
        return
    if pay is not None:
        e["builder_pay_usd"] = pay
        e["net_usd"] = round(e["net_usd"] - pay, 4)
        e["slow"] = bool(e.get("slow")) and e["net_usd"] > 0


T_BID = "0x94e79da376f3bc5202c947c2466a329832d3e9af2f4e094a18c160868453273c"      # SolverTxResult(solver, from, control ／ bidToken, bid, executed, success, result)


def take_bid(e, cache, events=()):
    """12-31：値段の更新と清算の権利を一緒に売る競り（Chainlink SVR。受け口は Atlas）の落札額を、見込みの純益から引く（1 件 1 回）。
    ガス代にも通貨の移動の記録にも出ない。見本：Base の 0xcfc9146a…（12-31 05:37 JST）は、見込み 5,390 ドルのうち 3.19 ETH（約 4,976 ドル）を払っていた。
    読めなければ引かずに、次の回にもう一度読む（3 回まで）。"""
    if "bid_usd" in e or (e.get("net_usd") or 0) < 1 or e.get("bid_tries", 0) >= 3:
        return
    if any(x.get("bid_usd") is not None for x in same_tx(e, events)):
        e["bid_usd"] = 0.0      # 落札額は 1 取引に 1 回だけ引く
        return
    e["bid_tries"] = e.get("bid_tries", 0) + 1
    px, wei = native_usd(e["chain"], cache), 0
    logs = rpc(e["chain"], "eth_getTransactionReceipt", [e["tx"]]).get("logs") or []
    if not px:
        return
    for lg in logs:
        if (lg.get("topics") or [""])[0] == T_BID:
            token, bid, _ran, won = (int(lg["data"][2:][i:i + 64] or "0", 16) for i in (0, 64, 128, 192))
            wei += bid if won and not token else 0      # native で払う落札だけ
    e["bid_usd"] = round(wei / 1e18 * px, 4)
    if wei:
        e["net_usd"] = round(e["net_usd"] - e["bid_usd"], 4)
        e["slow"] = bool(e.get("slow")) and e["net_usd"] > 0


def unrealized(e):
    """12-20（要因 2）：見込みの純益に比べて、清算した側に残った額が 2 割にも満たない（オラクルの値段と実際の値段が違う等）。
    見本：BSC の aave_auto_bsc_0xe29a55 は見込み 10,854 ドルで、残ったのは WBNB 0.0016（約 1 ドル）。"""
    k = e.get("kept_usd")
    return k is not None and (e.get("net_usd") or 0) > 5 and k < 0.2 * e["net_usd"]


def cash_gate(e, block_sec, cache):
    """12-24（P198 の続き）：Compound v2 型は、担保の市場に現金が無いと引き出せない。割れてはいても、60 秒前の現金が返済額の 2 割に満たなければ
    「長く残っていた」とは数えない（bucket を cash_wait にする）。
    見本：Sei の 0x64982256…・0xa223870d…は、割れたまま現金 22・1 最小単位で待っていて、1 万 USDT0 の預け入れと同じブロックの次の順番で取られた。"""
    if e.get("kind") != "comp2" or not e.get("slow") or not e.get("c_coll") or "cash_before_usd" in e:
        return
    chain, u = e["chain"], ctoken_underlying(e["chain"], e["c_coll"], cache)
    px = (native_usd(chain, cache) or 0) if u is None else llama_usd(chain, u, cache)
    if px is None:
        return
    raw = call(chain, e["c_coll"], sel("getCash()"), e["block"] - max(1, int(round(60 / block_sec))))
    cash = int.from_bytes(raw[:32], "big") / 10 ** (18 if u is None else decimals(chain, u, cache)) * px
    e["cash_before_usd"] = round(cash, 4)
    if cash < 0.2 * (e.get("debt_usd") or 0):
        e["slow"], e["bucket"] = False, "cash_wait"


def unpriced(e):
    """12-26（earner-pc）：残ったトークンに市場の値段が無い清算。見込みの純益は貸し借りの値段の係の値だけで、本当に売れる額ではない。
    見本：Base の Morpho の 0xf76e76e3…（自作のトークン 94,050 枚が残り、8,557,868 ドルと数えていた。売り場の交換は 約 20 億 wei＝ほぼ 0）。
    5 ドル以下はそのまま数える（値段の読み落としで小口を消さない）。"""
    r = e.get("route") or {}
    return "kept_usd" in e and e["kept_usd"] is None and bool(r.get("kept") or r.get("paid")) and (e.get("net_usd") or 0) > 5


def catchable(e):
    return bool(e.get("slow")) and not self_funded(e) and not unrealized(e) and not unpriced(e)


OPEN12 = (">=12s", "12s+", ">=60s", "60s+", ">=300s", ">300s")      # 12 秒以上、取れる状態が続いた


def open12(e):
    """12-31：12 秒以上取れる状態が続き、ガスの後で黒字だった件（元手が要る・換金されていない・値段が無い件は除く）。
    いまの bot は気づいてからブロックに入るまで 1〜8 秒なので、60 秒ではなくこちらが「自分にも取れたはず」に近い。"""
    return e.get("bucket") in OPEN12 and (e.get("net_usd") or 0) > 0 and not self_funded(e) and not unrealized(e) and not unpriced(e)


def summarize(events, now):
    out = {}
    seen_g = {}
    for e in events:
        if now - e["t"] > WINDOW:
            continue
        # 12-20（P110・要因 2）：同じ清算（チェーン・取引・ログの番号）を 2 つの市場の読み手が読んだら、最初の 1 つだけ数える
        g = (e.get("chain"), e.get("tx"), e.get("log_index"))
        if e.get("tx") and seen_g.setdefault(g, e["src"]) != e["src"]:
            continue
        s = out.setdefault(e["src"], {"chain": e.get("chain"), "kind": e.get("kind"), "addr": e.get("addr"), "price_suspect": 0, "count": 0, "bonus_usd": 0.0, "net_usd": 0.0, "net_pos_usd": 0.0, "bad_debt": 0,
                                      "speed": {}, "slow_catchable": 0, "slow_catchable_net_usd": 0.0,
                                      "liquidators": {}, "max_net_usd": 0.0, "detailed": 0})
        s["count"] += 1
        s["bad_debt"] += 1 if e.get("bad_debt") else 0
        s["price_suspect"] += 1 if e.get("price_suspect") else 0
        if e.get("bonus_usd") is not None:
            s["bonus_usd"] += e["bonus_usd"]
        if unpriced(e):                                       # 利益には足さず、件数と額を別の欄に残す
            s["unpriced"] = s.get("unpriced", 0) + 1
            s["unpriced_net_usd"] = round(s.get("unpriced_net_usd", 0.0) + e["net_usd"], 2)
            s["detailed"] += 1
        elif e.get("net_usd") is not None:
            s["detailed"] += 1
            s["net_usd"] += e["net_usd"]
            s["net_pos_usd"] += max(0.0, e["net_usd"])
            s["max_net_usd"] = max(s["max_net_usd"], e["net_usd"])
        s["speed"][e.get("bucket", "not_checked")] = s["speed"].get(e.get("bucket", "not_checked"), 0) + 1
        if e.get("slow") and self_funded(e):
            s["slow_self_funded"] = s.get("slow_self_funded", 0) + 1
            s["slow_self_funded_net_usd"] = s.get("slow_self_funded_net_usd", 0.0) + (e.get("net_usd") or 0.0)
        elif e.get("slow") and unrealized(e):
            s["slow_unrealized"] = s.get("slow_unrealized", 0) + 1
            s["slow_unrealized_net_usd"] = s.get("slow_unrealized_net_usd", 0.0) + (e.get("net_usd") or 0.0)
        elif e.get("slow") and not unpriced(e):
            s["slow_catchable"] += 1
            s["slow_catchable_net_usd"] += e.get("net_usd") or 0.0
        if open12(e):
            s["open12"] = s.get("open12", 0) + 1
            s["open12_net_usd"] = round(s.get("open12_net_usd", 0.0) + e["net_usd"], 4)
        lq = e.get("liquidator", "?")
        s["liquidators"][lq] = s["liquidators"].get(lq, 0) + 1
    for src, s in out.items():
        for k in ("bonus_usd", "net_usd", "net_pos_usd", "slow_catchable_net_usd", "max_net_usd", "slow_self_funded_net_usd", "slow_unrealized_net_usd"):
            if k in s:
                s[k] = round(s[k], 2)
        # 12-16 06:30 Opus（市場の表）：清算者の数と「遅くても取れた割合」。狙う市場＝清算者が少ない・遅い市場（あいかわさん：競争なしの歩留まり 66%）
        s["n_liquidators"] = len(s["liquidators"])
        checked = sum(v for k, v in s["speed"].items() if k not in ("not_checked", "unknown"))
        s["speed_known"] = checked
        slow = sum(v for k, v in s["speed"].items() if k in (">300s", "60s+", ">=60s"))
        s["slow_share"] = round(slow / checked, 2) if checked else None
        ev, txs = [], set()
        for e in events:   # 証拠は取引ごとに 1 つ（前は同じ取引の 2 つの清算が 2 件に並んでいた）
            if e["src"] == src and now - e["t"] <= WINDOW and (e.get("net_usd") or 0) > 0 and e.get("tx") not in txs:
                ev.append(e)
                txs.add(e.get("tx"))
        ev.sort(key=lambda e: (not catchable(e), -(e.get("net_usd") or 0)))
        s["evidence"] = [{k: e.get(k) for k in ("tx", "block", "liquidator", "sender", "user", "coll", "debt", "debt_amt", "net_usd",
                                                 "bucket", "market_id", "c_coll", "route")} | {"self_funded": self_funded(e), "kept_usd": e.get("kept_usd"), "unrealized": unrealized(e), "unpriced": unpriced(e),
                                                                      "builder_pay_usd": e.get("builder_pay_usd")}
                         for e in ev[:3]]
        # 12-16 14:20：上位の清算者ごとの換金ルートの見本（受領書から。借りた元・スワップのプールと種類・残ったトークン）
        rt = [e for e in events if e["src"] == src and now - e["t"] <= WINDOW and e.get("route")]
        s["routes"] = {}
        for e in rt:
            r = s["routes"].setdefault(e.get("liquidator", "?"), {"n": 0, "contract": e["route"].get("contract"),
                                                                    "selector": e["route"].get("selector"), "flash": {}, "pools": {}, "examples": []})
            r["n"] += 1
            for f in e["route"].get("flash") or []:
                r["flash"][f["by"]] = r["flash"].get(f["by"], 0) + 1
            for sw in e["route"].get("swaps") or []:
                k = f"{sw.get('kind')}:{sw.get('pool')}"
                r["pools"][k] = r["pools"].get(k, 0) + 1
            if len(r["examples"]) < 2:
                r["examples"].append({"tx": e["tx"], "net_usd": e.get("net_usd"), **e["route"]})
        top = sorted(s["liquidators"].items(), key=lambda x: -x[1])[:5]
        s["top_liquidators"] = [{"addr": a, "count": c, "share": round(c / s["count"], 2)} for a, c in top]
        del s["liquidators"]
    return out


def fill(ev, r):
    """読み手が答えた額と相手を記録に写す。価格の誤りらしい額（上乗せが返済の 5 割超）なら False。"""
    sane = r["debt_usd"] <= 0 or r["bonus_usd"] <= BONUS_SANE * r["debt_usd"] + 1
    ev.update({"user": r["user"], "liquidator": r["liquidator"], "bonus_usd": round(r["bonus_usd"], 4) if sane else None,
               "debt_usd": round(r["debt_usd"], 2), "bad_debt": r["bad_debt"], "price_suspect": not sane})
    for k in ("coll", "debt", "debt_amt", "market_id", "c_coll"):   # 再現テスト（直前のブロックで自分の契約でも取れたか）に使う
        if k in r:
            ev[k] = r[k]
    return sane


def read_log(src, lg, cache):
    return READERS.get(src["kind"], read_morpho)({**src, "aave_pool": src.get("aave_pool", src["addr"])}, lg, cache)


def put_off(ev, lg):
    """後の回に見る（later）ために、ログを記録に付けておく。1 件 2 回まで。"""
    if ev.get("late_tries", 0) < 2:
        ev["lg"] = {k: lg[k] for k in ("topics", "data", "blockNumber", "transactionHash", "address") if k in lg}


def process(src, logs, latest, t0, cache, events, cnt, seen):
    """1 つの市場の清算ログを読み、events に足す。cnt は回の集計（errors・opps・net・pos）。
    12-31：前は新しい順の 6 件だけを詳しく見ていて、761 件のうち 166 件しか測れていなかった。いまは全部の上乗せを先に読み、大きい順に詳しく見る。
    見きれなかった件・読めなかった件は、次からの回の余った時間に見る。"""
    todo = []
    for lg in sorted(logs, key=lambda x: -int(x["blockNumber"], 16)):
        key = (lg["transactionHash"], lg.get("logIndex"))
        if key in seen:
            continue
        seen.add(key)
        b = int(lg["blockNumber"], 16)
        ev = {"src": src["id"], "chain": src["chain"], "kind": src["kind"], "addr": src["addr"].lower(),
              "t": int(time.time() - (latest - b) * src["block_sec"]), "block": b, "tx": lg["transactionHash"],
              "log_index": lg.get("logIndex")}
        events.append(ev)
        if time.time() - t0 >= STEP_BUDGET_SEC:
            put_off(ev, lg)
            continue
        try:
            r = read_log(src, lg, cache)
            todo.append((ev, r, fill(ev, r), lg))
        except Exception as e:  # noqa: BLE001
            cnt["errors"] += 1
            cnt["errs"][src["id"]] = str(e)[:160]
            put_off(ev, lg)
    todo.sort(key=lambda x: -(x[1]["bonus_usd"] if x[2] else 0.0))      # 上乗せの大きい順（同じなら新しい順）
    for i, (ev, r, sane, lg) in enumerate(todo):
        if i >= MAX_EVENTS_PER_SOURCE or time.time() - t0 >= STEP_BUDGET_SEC:
            if sane and r["bonus_usd"] >= LATER_USD:
                put_off(ev, lg)
            continue
        try:
            look(src, ev, r, sane, cache, events, cnt)
        except Exception as e:  # noqa: BLE001
            cnt["errors"] += 1
            cnt["errs"][src["id"]] = str(e)[:160]
            put_off(ev, lg)


def look(src, ev, r, sane, cache, events, cnt):
    """1 件を詳しく見る：ガス代・換金の道・清算した側に残った額・何秒前から清算できたか。"""
    npx = r["native_usd"] or native_usd(src["chain"], cache) or 0
    g, sender, rc = gas_usd(src["chain"], ev["tx"], npx, True)
    # 12-27：ガス代は 1 取引に 1 回だけ引く（同じ取引の 2 件目以降は 0）
    if any("gas_usd" in x and x.get("net_usd") is not None for x in same_tx(ev, events)):
        g, ev["gas_shared"] = 0.0, True
    ev["gas_usd"] = round(g, 4)
    ev["sender"] = sender
    try:
        tx = rpc(src["chain"], "eth_getTransactionByHash", [ev["tx"]])
        ev["route"] = cashout(rc, tx.get("to"))
        ev["route"]["selector"] = (tx.get("input") or "0x")[:10]
    except Exception:  # noqa: BLE001
        pass
    if ev.get("route"):
        try:
            ev["kept_usd"] = kept_usd(src["chain"], ev["route"], cache)
        except Exception:  # noqa: BLE001
            pass
    # 12-27：ガス通貨か借入の値段が無い回は、費用 0 や純益 0 として数えない
    if not npx or r.get("priced") is False:
        ev["no_price"], ev["bonus_usd"] = True, ev["bonus_usd"] if r.get("priced") is not False else None
    elif sane:
        ev["net_usd"] = round(r["bonus_usd"] - g, 4)
        take_builder_pay(ev, cache, events)
        if r.get("check"):
            ev["bucket"], vis = visible_bucket(r["check"], ev["block"], src["block_sec"])
        else:
            ev["bucket"], vis = "no_health_check", None
        ev["slow"] = vis is not None and vis >= 60 and ev["net_usd"] > 0
        try:
            cash_gate(ev, src["block_sec"], cache)
        except Exception:  # noqa: BLE001  読めなければ今までどおり（cash_before_usd が無いので次の回に見直す）
            pass
        if catchable(ev):
            cnt["opps"] += 1
            cnt["net"] += ev["net_usd"]
        if ev["net_usd"] > 0:
            cnt["pos"] += 1


def later(state, t0, cache, events, cnt):
    """12-31：前の回に見きれなかった件・読めなかった件を、余った時間に見る。上乗せの大きい順（額がまだ分からない件が先）。"""
    known = {x["id"]: x for x in SOURCES}
    for ev in sorted((e for e in events if e.get("lg")), key=lambda e: -(e["bonus_usd"] if e.get("bonus_usd") is not None else 1e18)):
        if time.time() - t0 >= STEP_BUDGET_SEC:
            return
        lg, ev["late_tries"] = ev.pop("lg"), ev.get("late_tries", 0) + 1
        try:
            src = {**(known.get(ev["src"]) or {"id": ev["src"], "chain": ev["chain"], "kind": ev["kind"], "addr": ev["addr"]}),
                   "block_sec": block_sec(ev["chain"], cache)}
            r = read_log(src, lg, cache)
            look(src, ev, r, fill(ev, r), cache, events, cnt)
        except Exception as e:  # noqa: BLE001
            cnt["errors"] += 1
            cnt["errs"][ev["src"]] = str(e)[:160]
            put_off(ev, lg)


def known_addrs(chain, auto, cache):
    """種類 → その清算を出す、知っている契約の番地。番地で読むチェーン（BY_ADDR）でなければ None。"""
    fixed = BY_ADDR.get(chain)
    if fixed is None:
        return None
    out = {k: [m["addr"] for m in auto.values() if m["chain"] == chain and m["kind"] == k] for k in FAMILY.values()}
    k = f"markets:{chain}"
    if time.time() - (cache.get(k) or [0, 0])[1] > 86400:
        try:
            raw = call(chain, fixed["comp2"], sel("getAllMarkets()"))
            n = int.from_bytes(raw[32:64], "big")
            cache[k] = (["0x" + raw[76 + 32 * i:96 + 32 * i].hex() for i in range(n)], time.time())
        except Exception:  # noqa: BLE001  読めなければ、前の一覧か、見つけた分だけで読む（次の回にまた聞く）
            pass
    out["comp2"] += (cache.get(k) or [[]])[0]
    out["comet"] += fixed["comet"]
    return {k: sorted(set(v)) for k, v in out.items()}


def read_part(chain, frm, to, until, addrs=None):
    """この範囲の、清算の署名の記録を全部。addrs（種類 → 番地）があれば、その契約だけを ADDR_EACH 個ずつ。"""
    out = []
    for tp, kind in FAMILY.items():
        for some in [None] if addrs is None else [addrs[kind][i:i + ADDR_EACH] for i in range(0, len(addrs[kind]), ADDR_EACH)]:
            out += get_logs(chain, some, tp, frm, to, until=until)
    return out


def discover(state, t0, cache, events, cnt, seen):
    """清算イベントの署名だけで、チェーンの全契約の清算を拾う（12-16 14:20）。見つかった契約は state["auto"] に市場として残る。"""
    auto = state.setdefault("auto", {})
    dcur = state.setdefault("dcursor", {})
    dst = state.setdefault("dstats", {})   # 12-16 15:05：チェーンごとの探索の記録（見た範囲・拾ったログ・決め打ちの市場の分）
    known = {(x["chain"], x["addr"].lower()) for x in SOURCES}
    start = state.get("drr", 0) % len(DISCOVER_CHAINS)
    chains = (DISCOVER_CHAINS[start:] + DISCOVER_CHAINS[:start])[:DISCOVER_PER_STEP]
    for i, chain in enumerate(chains):
        if time.time() - t0 > STEP_BUDGET_SEC:
            break                                        # 見られなかったチェーンから、次の回を始める（12-31：前は、飛ばしたチェーンが次に見られるのは 1 周した後だった）
        state["drr"] = (start + i + 1) % len(DISCOVER_CHAINS)
        try:
            bs = block_sec(chain, cache)
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
            frm, to = span(dcur, chain, latest, bs, 3 * 3600)
            # 12-16 15:50：署名を OR でまとめた 1 回の問い合わせは、Base（Morpho が 1 日 63 件）で 6,781 ブロック見ても 0 件だった
            # （決め打ちの市場の分 known も 0）。提供元が OR の topics を正しく扱わないとみて、署名ごとに分けて問い合わせる。
            # 範囲が大きすぎると断られたら半分に分ける（get_logs）。
            end = to
        except Exception as e:  # noqa: BLE001
            cnt["errors"] += 1
            cnt["errs"][f"discover:{chain}"] = str(e)[:160]
            continue
        # 12-31：30 分ずつ（多くても 10,000 ブロック）読み、読めた所まで進める。前は最大 3 時間を 1 回で聞いていて、0.2 秒ごとのブロックの Base では
        # 25 秒で返らず、次の回も同じ幅で聞くので、いちど遅れると二度と追いつけなかった（この日は 10 時間読めていなかった）。
        # 古い所が 1 つも読めない時は、いちばん新しい RECENT ブロックだけを読む：鍵なしの口の多くは最新の 10,000 ブロックしか持たず、古い所を頼み続けると
        # ずっと進まない（この直しの前の版で、Base の穴が 9.9 → 11.2 時間と、時計と同じ速さで増え続けた）。飛ばした分は「読めていない時間」に残る。
        addrs = known_addrs(chain, auto, cache)
        wide, until = ADDR_WIDE if addrs else max(500, min(10000, int(1800 / bs))), t0 + STEP_BUDGET_SEC + 40
        for frm in [frm] + [end - RECENT + 1] * (end - frm >= RECENT):
            logs, to = [], frm - 1
            try:
                while to < end and (to < frm or time.time() - t0 < STEP_BUDGET_SEC):
                    hi = min(end, to + wide)
                    logs, to = logs + read_part(chain, to + 1, hi, until, addrs), hi
                break
            except Exception as e:  # noqa: BLE001  途中まで読めた分は数えて、続きは次の回に読む
                cnt["errors"] += 1
                cnt["errs"].setdefault(f"discover:{chain}", str(e)[:160])
                if to >= frm:
                    break
        else:
            continue
        if addrs and time.time() - t0 < STEP_BUDGET_SEC:         # 知らない契約は、番地なしで少しだけ読んで見つける。読めなくても穴には数えない
            have = {a for v in addrs.values() for a in v}
            try:
                logs += [x for x in read_part(chain, max(frm, to - NEW_BLOCKS + 1), to, min(until, time.time() + NEW_SEC)) if x["address"].lower() not in have]
            except Exception:  # noqa: BLE001
                pass
        dcur[chain] = max(frm, to + 1)                           # 読んだ所より前へは戻さない（同じ時間を 2 回数えてしまう）
        d = dst.setdefault(chain, {"scans": 0, "blocks": 0, "logs": 0, "known": 0})
        d["sec"] = round(d.get("sec", 0) + max(0, to - frm + 1) * bs)
        d.update({"scans": d["scans"] + 1, "blocks": d["blocks"] + max(0, to - frm + 1), "logs": d["logs"] + len(logs), "last": int(time.time())})
        by = {}
        for lg in logs:
            a = lg["address"].lower()
            if (chain, a) in known:
                d["known"] += 1
                continue                                      # 決め打ちの市場は通常の回で読む
            kind = FAMILY.get((lg.get("topics") or [""])[0])
            if not kind:
                continue
            by.setdefault((a, kind), []).append(lg)
        for (a, kind), lgs in by.items():
            mid = f"{kind}_{chain}_{a[:8]}"
            m = auto.setdefault(mid, {"id": mid, "chain": chain, "kind": kind, "addr": a, "first_seen": int(time.time()), "seen": 0})
            m["seen"] += len(lgs)
            m["last_seen"] = int(time.time())
            process({**m, "block_sec": bs}, lgs, latest, t0, cache, events, cnt, seen)
    return auto


def step(state):
    t0 = time.time()
    cache = state.setdefault("cache", {})
    cur = state.setdefault("cursor", {})
    events = state.setdefault("events", [])
    cover = state.setdefault("cover", {})          # 市場ごとの、読み終わった時間の合計（秒）。「0 件」と「測れていない」を分けるため（12-31）
    cnt = {"errors": 0, "opps": 0, "net": 0.0, "pos": 0, "errs": {}}
    seen = {(e["tx"], e.get("log_index")) for e in events}
    seen_tx = {e["tx"] for e in events}
    start = state.get("rr", 0) % len(SOURCES)
    order = SOURCES[start:] + SOURCES[:start]     # 決め打ちの市場を順番に（予算切れで後ろの市場が飢えないように）
    done_n = 0
    half = STEP_BUDGET_SEC * 0.6                    # 残り 4 割は署名で全契約を探す（discover）
    for src in order:
        if time.time() - t0 > half:
            break
        done_n += 1
        chain = src["chain"]
        topic = T_MORPHO if src["kind"] == "morpho" else T_AAVE
        try:
            if (src["kind"] == "aave2" or src.get("verify")) and f"ok:{src['id']}" not in cache:   # 初回だけアドレスを確かめる
                decode(["address[]"], call(chain, src["addr"], sel("getReservesList()")))
                cache[f"ok:{src['id']}"] = 1
            src = {**src, "block_sec": block_sec(chain, cache)}
            src["chunk"] = max(500, min(10000, int(1800 / src["block_sec"])))   # 1 回 30 分ぶん
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
            frm, to = span(cur, src["id"], latest, src["block_sec"], 3600, src["chunk"] * 3)
            logs = get_logs(chain, src["addr"], topic, frm, to) if to >= frm else []
            cur[src["id"]] = max(frm, to + 1)
            cover[src["id"]] = round(cover.get(src["id"], 0) + max(0, to - frm + 1) * src["block_sec"])
        except Exception as e:  # noqa: BLE001
            cnt["errors"] += 1
            cnt["errs"][src["id"]] = str(e)[:160]
            continue
        logs = [lg for lg in logs if lg["transactionHash"] not in seen_tx]
        process(src, logs, latest, t0, cache, events, cnt, seen)
    state["rr"] = (start + max(1, done_n)) % len(SOURCES)
    auto = discover(state, t0, cache, events, cnt, seen)
    later(state, t0, cache, events, cnt)
    # 12-20（要因 2）：kept_usd を持たない古い当たり（見込み 20 ドル超）にも、残った額を 1 回に 20 件まで付ける
    for e in [e for e in events if e.get("route") and "kept_usd" not in e and (e.get("net_usd") or 0) > 20][:20]:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        try:
            e["kept_usd"] = kept_usd(e["chain"], e["route"], cache)
        except Exception:  # noqa: BLE001
            e["kept_usd"] = None
    # 12-24 meta（P198）：「残っていない」と数えた古い当たりは、渡した分（paid）を見ていないので受領書を読み直す（1 回 5 件まで、1 件 1 回）
    for e in [e for e in events if e.get("route") and "paid" not in e["route"] and unrealized(e)][:5]:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        try:
            rc = rpc(e["chain"], "eth_getTransactionReceipt", [e["tx"]])
            e["route"]["paid"] = cashout(rc, e["route"].get("contract"))["paid"]
            e["kept_usd"] = kept_usd(e["chain"], e["route"], cache)
        except Exception:  # noqa: BLE001
            e["route"].setdefault("paid", {})
    for e in [e for e in events if e.get("kind") == "comp2" and e.get("slow") and "cash_before_usd" not in e and e.get("cash_tries", 0) < 3][:5]:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        e["cash_tries"] = e.get("cash_tries", 0) + 1
        try:
            cash_gate(e, block_sec(e["chain"], cache), cache)
        except Exception:  # noqa: BLE001
            pass
    for e in [e for e in events if (e.get("net_usd") or 0) >= 1 and e.get("chain") in BUILDER_PAY_CHAINS and "builder_pay_usd" not in e][:20]:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        take_builder_pay(e, cache, events)
    for e in [e for e in events if (e.get("net_usd") or 0) >= 1 and "bid_usd" not in e and e.get("bid_tries", 0) < 3][:20]:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        try:
            take_bid(e, cache, events)
        except Exception:  # noqa: BLE001  読めなければ、次の回にもう一度
            pass
    now = int(time.time())
    state["events"] = [e for e in events if now - e["t"] <= KEEP][-MAX_KEEP:]
    return {"opportunities": cnt["opps"], "est_net_usd": round(cnt["net"], 4), "positive": cnt["pos"], "errors": cnt["errors"],
            "summary_24h": summarize(state["events"], now), "errors_detail": cnt["errs"],
            "discovered_markets": len(auto), "discover_chains": len(DISCOVER_CHAINS),
            "discover_stats": state.get("dstats", {}),
            "note": "slow_catchable＝清算の60秒以上前から清算できる状態で、ガス後プラスだったもの（数分おきに見る bot でも取れた可能性）。"
                    "speed の cash_wait＝割れてはいたが担保の市場に現金が無く、入金を待っていたもの（取れた機会に数えない）。"
                    "speed の same_block＝1ブロック前は健全（価格更新と同じブロックで取られた速さ勝負）。"
                    "12-16 14:20：決め打ちの市場に加え、清算イベントの署名（Aave 系・Morpho・Compound v2 系・Compound v3・Euler v2）で "
                    f"{len(DISCOVER_CHAINS)} チェーンの全契約を探す。route＝受領書から読んだ換金ルート（借りた元・スワップの順番と量・残ったトークン）。"}
