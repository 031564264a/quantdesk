"""u_liq_missed（runner の単位）：他者が取った清算を全部数え、「取れたはずの金額」と「必要な速さ」を測る。

なぜ（notes/2026-12-14-1230-why-profit-zero.md の A）：
  清算 bot は自分が先に見つけたものしか記録しないので、利益 0 が「機会が無い」のか「遅くて負けている」のかを区別できない。
  この単位は清算のログ（Aave v3 の LiquidationCall、Morpho Blue の Liquidate）をすべて読み、1 件ごとに
    - ボーナス（受け取った担保の価値 − 返済額、清算したブロックの価格）と、清算者が払ったガス代（receipt）
    - 何秒前から清算できる状態だったか（そのブロックの 1 ブロック前・12 秒前・60 秒前・300 秒前の健全性）
  を記録する。60 秒以上前から清算できたものは「数分おきに見て回る bot でも取れた可能性がある」機会。
  逆に 1 ブロック前に健全だったものは、価格更新の直後に同じブロックで取られた「速さ勝負」の機会。
まねる相手：notes/2026-12-13-2045-dune-liquidation-market-map.md（Morpho Base・Aave Polygon・Arbitrum の清算者）。
自己完結。読むだけで、取引は送らない。中継の paper レーンだけを使う。

成績表：
  opportunities / est_net_usd / positive … この回に新しく見つけた「60 秒以上前から取れた・ガス後プラス」の件数と純益（累計される）
  latest.summary_24h … 直近 24 時間のチェーン・プロトコル別の件数、ボーナス・純益の合計、速さの内訳、上位の清算者
"""
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 120
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_liq_missed"}
STEP_BUDGET_SEC = 50
MAX_EVENTS_PER_SOURCE = 6      # 1 回で詳しく調べる清算の数（残りは件数とボーナスだけ）
OFFSETS_SEC = [0, 12, 60, 300]  # 0 = 1 ブロック前
WINDOW = 86400

SOURCES = [   # 15:50（オーナー「4 市場は少なすぎる。あいかわさんと比べて」）：4 → Aave 系 27 市場＋Morpho 2（bots/liq_paper_aave/markets.json で確かめ済みのアドレス）
    {"id": "morpho_base", "chain": "base", "kind": "morpho", "addr": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "native": "0x4200000000000000000000000000000000000006", "aave_pool": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5"},
    {"id": "morpho_ethereum", "chain": "ethereum", "kind": "morpho", "addr": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", "aave_pool": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"},
    {"id": "aave_ethereum" if "ethereum" == "ethereum" else "ethereum", "chain": "ethereum", "kind": "aave", "addr": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "aave_arbitrum" if "arbitrum" == "arbitrum" else "arbitrum", "chain": "arbitrum", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1"},
    {"id": "aave_base" if "base" == "base" else "base", "chain": "base", "kind": "aave", "addr": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_optimism" if "optimism" == "optimism" else "optimism", "chain": "optimism", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_polygon" if "polygon" == "polygon" else "polygon", "chain": "polygon", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"},
    {"id": "aave_avalanche" if "avalanche" == "avalanche" else "avalanche", "chain": "avalanche", "kind": "aave", "addr": "0x794a61358D6845594F94dc1DB02A252b5b4814aD", "native": "0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7"},
    {"id": "aave_bsc" if "bsc" == "bsc" else "bsc", "chain": "bsc", "kind": "aave", "addr": "0x6807dc923806fE8Fd134338EABCA509979a7e0cB", "native": "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"},
    {"id": "aave_gnosis" if "gnosis" == "gnosis" else "gnosis", "chain": "gnosis", "kind": "aave", "addr": "0xb50201558B00496A145fE76f7424749556E326D8", "native": "0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d"},
    {"id": "aave_scroll" if "scroll" == "scroll" else "scroll", "chain": "scroll", "kind": "aave", "addr": "0x11fCfe756c05AD438e312a7fd934381537D3cFfe", "native": "0x5300000000000000000000000000000000000004"},
    {"id": "aave_zksync" if "zksync" == "zksync" else "zksync", "chain": "zksync", "kind": "aave", "addr": "0x78e30497a3c7527d953c6B1E3541b021A98Ac43c", "native": "0x5AEa5775959fBC2557Cc8789bC1bf90A239D9a91"},
    {"id": "aave_sonic" if "sonic" == "sonic" else "sonic", "chain": "sonic", "kind": "aave", "addr": "0x5362dBb1e601abF3a4c14c22ffEdA64042E5eAA3", "native": "0x039e2fB66102314Ce7b64Ce5Ce3E5183bc94aD38"},
    {"id": "aave_celo" if "celo" == "celo" else "celo", "chain": "celo", "kind": "aave", "addr": "0x3E59A31363E2ad014dcbc521c4a0d5757d9f3402", "native": "0x471EcE3750Da237f93B8E339c536989b8978a438"},
    {"id": "aave_linea" if "linea" == "linea" else "linea", "chain": "linea", "kind": "aave", "addr": "0xc47b8C00b0f69a36fa203Ffeac0334874574a8Ac", "native": "0xe5D7C2a44FfDDf6b295A15c148167daaAf5Cf34f"},
    {"id": "aave_mantle" if "mantle" == "mantle" else "mantle", "chain": "mantle", "kind": "aave", "addr": "0x458F293454fE0d67EC0655f3672301301DD51422", "native": "0x78c1b0C915c4FAA5FffA6CAbf0219DA63d7f4cb8"},
    {"id": "aave_metis" if "metis" == "metis" else "metis", "chain": "metis", "kind": "aave", "addr": "0x90df02551bB792286e8D4f13E0e357b4Bf1D6a57", "native": "0xDeadDeAddeAddEAddeadDEaDDEAdDeaDDeAD0000"},
    {"id": "aave_soneium" if "soneium" == "soneium" else "soneium", "chain": "soneium", "kind": "aave", "addr": "0xDd3d7A7d03D9fD9ef45f3E587287922eF65CA38B", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_plasma" if "plasma" == "plasma" else "plasma", "chain": "plasma", "kind": "aave", "addr": "0x925a2A7214Ed92428B5b1B090F80b25700095e12", "native": "0x6100E367285b01F48D07953803A2d8dCA5D19873"},
    {"id": "aave_ink" if "ink" == "ink" else "ink", "chain": "ink", "kind": "aave", "addr": "0x2816cf15F6d2A220E789aA011D5EE4eB6c47FEbA", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_ethereum_lido" if "ethereum_lido" == "ethereum" else "ethereum_lido", "chain": "ethereum", "kind": "aave", "addr": "0x4e033931ad43597d96D6bcc25c280717730B58B1", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "aave_ethereum_etherfi" if "ethereum_etherfi" == "ethereum" else "ethereum_etherfi", "chain": "ethereum", "kind": "aave", "addr": "0x0AA97c284e98396202b6A04024F5E2c65026F3c0", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "aave_ethereum_horizon" if "ethereum_horizon" == "ethereum" else "ethereum_horizon", "chain": "ethereum", "kind": "aave", "addr": "0xAe05Cd22df81871bc7cC2a04BeCfb516bFe332C8", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "aave_spark_ethereum" if "spark_ethereum" == "ethereum" else "spark_ethereum", "chain": "ethereum", "kind": "aave", "addr": "0xC13e21B648A5Ee794902342038FF3aDAB66BE987", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
    {"id": "aave_spark_gnosis" if "spark_gnosis" == "gnosis" else "spark_gnosis", "chain": "gnosis", "kind": "aave", "addr": "0x2Dae5307c5E3FD1CF5A72Cb6F698f915860607e0", "native": "0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d"},
    {"id": "aave_zerolend_zksync" if "zerolend_zksync" == "zksync" else "zerolend_zksync", "chain": "zksync", "kind": "aave", "addr": "0x4d9429246EA989C9CeE203B43F6d1C7D83e3B8F8", "native": "0x5AEa5775959fBC2557Cc8789bC1bf90A239D9a91"},
    {"id": "aave_zerolend_linea" if "zerolend_linea" == "linea" else "zerolend_linea", "chain": "linea", "kind": "aave", "addr": "0x2f9bB73a8e98793e26Cb2F6C4ad037BDf1C6B269", "native": "0xe5D7C2a44FfDDf6b295A15c148167daaAf5Cf34f"},
    {"id": "aave_zerolend_base" if "zerolend_base" == "base" else "zerolend_base", "chain": "base", "kind": "aave", "addr": "0x766f21277087E18967c1b10bF602d8Fe56d0c671", "native": "0x4200000000000000000000000000000000000006"},
    {"id": "aave_zerolend_ethereum_lrt" if "zerolend_ethereum_lrt" == "ethereum" else "zerolend_ethereum_lrt", "chain": "ethereum", "kind": "aave", "addr": "0x3BC3D34C32cc98bf098D832364Df8A222bBaB4c0", "native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"},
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


def block_sec(chain, cache):
    """チェーンのブロック間隔（秒）を 1 日 1 回、直近 1,000 ブロックの時刻から測る。"""
    k = f"bt:{chain}"
    hit = cache.get(k)
    if hit and time.time() - hit[1] < 86400:
        return hit[0]
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    t1 = int(rpc(chain, "eth_getBlockByNumber", [hex(head), False])["timestamp"], 16)
    t0 = int(rpc(chain, "eth_getBlockByNumber", [hex(head - 1000), False])["timestamp"], 16)
    v = max(0.05, (t1 - t0) / 1000)
    cache[k] = (v, time.time())
    return v


def get_logs(chain, addr, topic, frm, to, depth=0):
    try:
        return rpc(chain, "eth_getLogs", [{"address": addr, "topics": [topic], "fromBlock": hex(frm), "toBlock": hex(to)}])
    except RuntimeError as e:
        if to - frm >= 20 and depth < 7 and any(w in str(e).lower() for w in ("range", "limit", "too many", "block", "large")):
            mid = (frm + to) // 2
            return get_logs(chain, addr, topic, frm, mid, depth + 1) + get_logs(chain, addr, topic, mid + 1, to, depth + 1)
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


LLAMA_CHAIN = {"hyperevm": "hyperliquid"}   # DefiLlama のチェーン名が中継と違うもの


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


def gas_usd(chain, tx, native_usd):
    r = rpc(chain, "eth_getTransactionReceipt", [tx])
    wei = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16)
    wei += int(r.get("l1Fee") or "0x0", 16)   # OP Stack（Base）の L1 分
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
    native = aave_price(chain, orc, src["native"], b)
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


# ---------- まとめ ----------
def summarize(events, now):
    out = {}
    for e in events:
        if now - e["t"] > WINDOW:
            continue
        s = out.setdefault(e["src"], {"count": 0, "bonus_usd": 0.0, "net_usd": 0.0, "net_pos_usd": 0.0, "bad_debt": 0,
                                      "speed": {}, "slow_catchable": 0, "slow_catchable_net_usd": 0.0,
                                      "liquidators": {}, "max_net_usd": 0.0, "detailed": 0})
        s["count"] += 1
        s["bad_debt"] += 1 if e.get("bad_debt") else 0
        if e.get("bonus_usd") is not None:
            s["bonus_usd"] += e["bonus_usd"]
        if e.get("net_usd") is not None:
            s["detailed"] += 1
            s["net_usd"] += e["net_usd"]
            s["net_pos_usd"] += max(0.0, e["net_usd"])
            s["max_net_usd"] = max(s["max_net_usd"], e["net_usd"])
        s["speed"][e.get("bucket", "not_checked")] = s["speed"].get(e.get("bucket", "not_checked"), 0) + 1
        if e.get("slow"):
            s["slow_catchable"] += 1
            s["slow_catchable_net_usd"] += e.get("net_usd") or 0.0
        lq = e.get("liquidator", "?")
        s["liquidators"][lq] = s["liquidators"].get(lq, 0) + 1
    for src, s in out.items():
        for k in ("bonus_usd", "net_usd", "net_pos_usd", "slow_catchable_net_usd", "max_net_usd"):
            s[k] = round(s[k], 2)
        # 12-16 06:30 Opus（市場の表）：清算者の数と「遅くても取れた割合」。狙う市場＝清算者が少ない・遅い市場（あいかわさん：競争なしの歩留まり 66%）
        s["n_liquidators"] = len(s["liquidators"])
        checked = sum(v for k, v in s["speed"].items() if k not in ("not_checked", "unknown"))
        slow = sum(v for k, v in s["speed"].items() if k in (">300s", "60s+"))
        s["slow_share"] = round(slow / checked, 2) if checked else None
        ev = [e for e in events if e["src"] == src and now - e["t"] <= WINDOW and (e.get("net_usd") or 0) > 0]
        ev.sort(key=lambda e: (not e.get("slow"), -(e.get("net_usd") or 0)))
        s["evidence"] = [{k: e.get(k) for k in ("tx", "block", "liquidator", "user", "coll", "debt", "debt_amt", "net_usd", "bucket")}
                         for e in ev[:3]]
        top = sorted(s["liquidators"].items(), key=lambda x: -x[1])[:5]
        s["top_liquidators"] = [{"addr": a, "count": c, "share": round(c / s["count"], 2)} for a, c in top]
        del s["liquidators"]
    return out


def step(state):
    t0 = time.time()
    cache = state.setdefault("cache", {})
    cur = state.setdefault("cursor", {})
    events = state.setdefault("events", [])
    errors, new_opps, new_net, new_pos = 0, 0, 0.0, 0
    errs = {}
    start = state.get("rr", 0) % len(SOURCES)
    order = SOURCES[start:] + SOURCES[:start]     # 29 市場を順番に（予算切れで後ろの市場が飢えないように）
    done_n = 0
    for src in order:
        if time.time() - t0 > STEP_BUDGET_SEC:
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
            frm = cur.get(src["id"], latest - int(1800 / src["block_sec"]))   # 初回は 30 分前から
            frm = max(frm, latest - int(3600 / src["block_sec"]))             # 遅れても 1 時間より古い分は飛ばす
            to = min(latest, frm + src["chunk"] * 3)
            logs = get_logs(chain, src["addr"], topic, frm, to) if to >= frm else []
            cur[src["id"]] = to + 1
        except Exception as e:  # noqa: BLE001
            errors += 1
            errs[src["id"]] = str(e)[:160]
            continue
        logs.sort(key=lambda x: -int(x["blockNumber"], 16))   # 新しい順（古いブロックの状態は読めないことがある）
        for i, lg in enumerate(logs):
            b = int(lg["blockNumber"], 16)
            ev = {"src": src["id"], "t": int(time.time() - (latest - b) * src["block_sec"]), "block": b, "tx": lg["transactionHash"]}
            detail = i < MAX_EVENTS_PER_SOURCE and time.time() - t0 < STEP_BUDGET_SEC
            try:
                reader = {"aave": read_aave, "aave2": read_aave2}.get(src["kind"], read_morpho)
                r = reader({**src, "aave_pool": src.get("aave_pool", src["addr"])}, lg, cache)
                ev.update({"user": r["user"], "liquidator": r["liquidator"], "bonus_usd": round(r["bonus_usd"], 4),
                           "debt_usd": round(r["debt_usd"], 2), "bad_debt": r["bad_debt"]})
                for k in ("coll", "debt", "debt_amt"):   # 12-16 06:30：再現テスト（直前のブロックで自分の契約でも取れたか）に使う
                    if k in r:
                        ev[k] = r[k]
                if detail:
                    g, sender = gas_usd(chain, lg["transactionHash"], r["native_usd"])
                    ev["gas_usd"] = round(g, 4)
                    ev["net_usd"] = round(r["bonus_usd"] - g, 4)
                    ev["sender"] = sender
                    ev["bucket"], vis = visible_bucket(r["check"], b, src["block_sec"])
                    ev["slow"] = vis is not None and vis >= 60 and ev["net_usd"] > 0
                    if ev["slow"]:
                        new_opps += 1
                        new_net += ev["net_usd"]
                    if ev["net_usd"] > 0:
                        new_pos += 1
            except Exception as e:  # noqa: BLE001
                errors += 1
                errs[src["id"]] = str(e)[:160]
            events.append(ev)
    state["rr"] = (start + max(1, done_n)) % len(SOURCES)
    now = int(time.time())
    state["events"] = [e for e in events if now - e["t"] <= WINDOW][-3000:]
    return {"opportunities": new_opps, "est_net_usd": round(new_net, 4), "positive": new_pos, "errors": errors,
            "summary_24h": summarize(state["events"], now), "errors_detail": errs,
            "note": "slow_catchable＝清算の60秒以上前から清算できる状態で、ガス後プラスだったもの（数分おきに見る bot でも取れた可能性）。"
                    "speed の same_block＝1ブロック前は健全（価格更新と同じブロックで取られた速さ勝負）。"}
