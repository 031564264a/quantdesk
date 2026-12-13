"""auction_paper_comet（runner の単位）：Compound v3（Comet）の「清算済み担保の割引販売（buyCollateral）」の paper。

仕組み：Comet は借り手を absorb（清算）すると担保をプロトコルの在庫にし、準備金（getReserves）が targetReserves を
下回っている間、誰にでも割引価格で売る（buyCollateral）。割引 = storeFrontPriceFactor × (1 − liquidationFactor)。
在庫を買って DEX で売れば差額が取れる。フラッシュローンで1取引にまとめれば、損が出る時は巻き戻る（flashloan_revert）。
プロトコルが公開している販売窓口をそのまま使うもので、他人の取引への割り込みではない。

稼いでいる主体（Dune の公開クエリ、2026-10-12 実行）：
  - 8934028「absorb + buyCollateral per Comet」：365日で Ethereum cUSDCv3 の買い手 39・約 7,100 万ドル分、
    Arbitrum cUSDCv3 37・約 410 万ドル、Base cUSDCv3 66・約 520 万ドル。90日では多くの市場で買い手 2〜4（競争が少ない）。
  - 8934035「buyCollateral monthly volume and buyer gross profit」：粗利率は月ごとに 5〜27%（例：2025-11 Base cUSDCv3 約 4.2 万ドル）。
この単位は撃たずに測る：5 分ごとに全市場の在庫（getCollateralReserves）・準備金・価格を multicall で読み、
  売っている（reserves < targetReserves）在庫に、推定純益 = 在庫の価値 × (割引 − 売却コスト) − ガス代 が出ていれば shot。
  次の周回で在庫が減っていれば taken（誰かが買った。何秒後か）、残っていれば still_open（競争が少ない印）。
アドレス出典：https://github.com/compound-finance/comet/tree/main/deployments/<chain>/<market>/roots.json（"comet"）。
Unichain・Ronin は中継に RPC が無いので外した。
自己完結。RPC は中継の paper/<chain> だけ。署名鍵を持たず取引は送らない。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/"
PRICE_API = "https://coins.llama.fi/prices/current/"
HERE = Path(__file__).resolve().parent
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
SELL_COST = 0.003         # 担保を DEX で売るコスト（手数料＋滑り）の見込み
BUY_GAS = 600_000         # フラッシュローン＋buyCollateral＋スワップのガスの見込み
MIN_VALUE_USD = 20
MARKETS = {  # chain: {market: comet}
    "ethereum": {"cUSDCv3": "0xc3d688B66703497DAA19211EEdff47f25384cdc3", "cWETHv3": "0xA17581A9E3356d9A858b789D68B4d866e593aE94",
                 "cUSDTv3": "0x3Afdc9BCA9213A35503b077a6072F3D0d5AB0840", "cWstETHv3": "0x3D0bb1ccaB520A66e607822fC55BC921738fAFE3",
                 "cUSDSv3": "0x5D409e56D886231aDAf00c8775665AD0f9897b56", "cWBTCv3": "0xe85Dc543813B8c2CFEaAc371517b925a166a9293"},
    "arbitrum": {"cUSDCv3": "0x9c4ec768c28520B50860ea7a15bd7213a9fF58bf", "cUSDCev3": "0xA5EDBDD9646f8dFF606d7448e414884C7d905dCA",
                 "cWETHv3": "0x6f7D514bbD4aFf3BcD1140B7344b32f063dEe486", "cUSDTv3": "0xd98Be00b5D27fc98112BdE293e487f8D4cA57d07"},
    "base": {"cUSDCv3": "0xb125E6687d4313864e53df431d5425969c15Eb2F", "cUSDbCv3": "0x9c4ec768c28520B50860ea7a15bd7213a9fF58bf",
             "cWETHv3": "0x46e6b214b524310239732D51387075E0e70970bf", "cAEROv3": "0x784efeB622244d2348d4F2522f8860B96fbEcE89",
             "cUSDSv3": "0x2c776041CCFe903071AF44aa147368a9c8EEA518"},
    "optimism": {"cUSDCv3": "0x2e44e174f7D53F0212823acC11C01A11d58c5bCB", "cUSDTv3": "0x995E394b8B2437aC8Ce61Ee0bC610D617962B214",
                 "cWETHv3": "0xE36A30D249f7761327fd973001A32010b521b6Fd"},
    "polygon": {"cUSDCv3": "0xF25212E676D1F7F89Cd72fFEe66158f541246445", "cUSDTv3": "0xaeB318360f27748Acb200CE616E389A6C9409a07"},
    "scroll": {"cUSDCv3": "0xB2f97c1Bd3bf02f5e74d13f02E3e26F93D77CE44"},
    "mantle": {"cUSDEv3": "0x606174f62cd968d8e684c645080fa694c1D7786E"},
    "linea": {"cUSDCv3": "0x8D38A3d6B3c3B7d96D6536DA7Eef94A9d7dbC991", "cWETHv3": "0x60F2058379716A64a7A5d29219397e79bC552194"},
}
NATIVE = {"ethereum": "coingecko:ethereum", "arbitrum": "coingecko:ethereum", "base": "coingecko:ethereum",
          "optimism": "coingecko:ethereum", "polygon": "coingecko:polygon-ecosystem-token", "scroll": "coingecko:ethereum",
          "mantle": "coingecko:mantle", "linea": "coingecko:ethereum"}


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


S = {s: sel(s) for s in ["tryAggregate(bool,(address,bytes)[])", "numAssets()", "getAssetInfo(uint8)", "baseToken()",
                         "baseTokenPriceFeed()", "baseScale()", "targetReserves()", "storeFrontPriceFactor()",
                         "getReserves()", "getCollateralReserves(address)", "getPrice(address)"]}


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def multicall(chain, calls):
    data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls])
    ret = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
    return decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]


def u(b, signed=False):
    if len(b) < 32:
        return None
    return decode(["int256" if signed else "uint256"], b[:32])[0]


def prices(keys):
    try:
        r = requests.get(PRICE_API + ",".join(keys), timeout=30).json()["coins"]
        return {k.lower(): v["price"] for k, v in r.items()}
    except Exception:  # noqa: BLE001
        return {}


def setup(chain, comet):
    r = multicall(chain, [(comet, S[s]) for s in ["numAssets()", "baseToken()", "baseTokenPriceFeed()", "baseScale()",
                                                  "targetReserves()", "storeFrontPriceFactor()"]])
    n = u(r[0][1])
    if not n:
        raise RuntimeError("numAssets failed")
    info = multicall(chain, [(comet, S["getAssetInfo(uint8)"] + encode(["uint8"], [i])) for i in range(n)])
    assets = []
    for ok, b in info:
        if not ok or len(b) < 256:
            continue
        off, asset, feed, scale, bcf, lcf, lf, cap = decode(["uint8", "address", "address", "uint64", "uint64", "uint64",
                                                              "uint64", "uint128"], b[:256])
        assets.append({"asset": asset, "feed": feed, "scale": scale, "lf": lf / 1e18})
    return {"base": decode(["address"], r[1][1][:32])[0], "base_feed": decode(["address"], r[2][1][:32])[0],
            "base_scale": u(r[3][1]), "target": u(r[4][1]), "sfpf": u(r[5][1]) / 1e18, "assets": assets, "t": time.time()}


def discount(sfpf, lf):
    """Comet の割引：storeFrontPriceFactor × (1 − liquidationFactor)。"""
    return sfpf * (1 - lf)


def evaluate(value_usd, disc, gas_usd, sell_cost=SELL_COST):
    return value_usd * (disc - sell_cost) - gas_usd


def step(state):
    out = {"opportunities": 0, "positive": 0, "est_net_usd": 0.0, "errors": 0}
    meta = state.setdefault("meta", {})
    st = state.setdefault("stats", {})
    open_ = state.setdefault("open", {})
    now = time.time()
    base_keys = []
    for chain, mk in MARKETS.items():
        for name, comet in mk.items():
            m = meta.get(f"{chain}:{name}")
            if m:
                base_keys.append(f"{chain}:{m['base'].lower()}")
    px = prices(list(set(NATIVE.values())) + base_keys)
    for chain, mk in MARKETS.items():
        try:
            gwei = int(rpc(chain, "eth_gasPrice", []), 16) / 1e9
        except Exception as e:  # noqa: BLE001
            for name in mk:
                st.setdefault(f"{chain}:{name}", {})["last_error"] = str(e)[:150]
            out["errors"] += 1
            continue
        nat = px.get(NATIVE[chain])
        gas_usd = BUY_GAS * gwei * 1e-9 * nat if nat else None
        for name, comet in mk.items():
            key = f"{chain}:{name}"
            cs = st.setdefault(key, {"polls": 0, "selling_polls": 0, "shots": 0, "taken": 0, "taken_lag_sec": [],
                                     "best_net_usd": None, "inventory_usd": 0.0})
            try:
                if key not in meta or now - meta[key]["t"] > 86400:
                    meta[key] = setup(chain, comet)
                m = meta[key]
                calls = [(comet, S["getReserves()"]), (comet, S["getPrice(address)"] + encode(["address"], [m["base_feed"]]))]
                for a in m["assets"]:
                    calls += [(comet, S["getCollateralReserves(address)"] + encode(["address"], [a["asset"]])),
                              (comet, S["getPrice(address)"] + encode(["address"], [a["feed"]]))]
                r = multicall(chain, calls)
                reserves = u(r[0][1], signed=True)
                base_px = u(r[1][1]) or 0                       # 価格フィードの単位（多くは USD・8桁、WETH 市場は ETH 建て）
                base_usd = px.get(f"{chain}:{m['base'].lower()}")
                selling = reserves is not None and reserves < m["target"]
                cs["polls"] += 1
                cs["selling_polls"] += int(selling)
                inv_usd, best = 0.0, None
                for i, a in enumerate(m["assets"]):
                    amt = u(r[2 + 2 * i][1]) or 0
                    apx = u(r[3 + 2 * i][1]) or 0
                    k2 = f"{key}:{a['asset'].lower()}"
                    if not apx or not base_px or not base_usd:
                        continue             # 価格が取れない回は判定しない（taken と取り違えない）
                    if not amt:
                        if k2 in open_:      # 在庫がなくなった＝誰かが買った
                            o = open_.pop(k2)
                            cs["taken"] += 1
                            cs["taken_lag_sec"] = (cs["taken_lag_sec"] + [int(now - o["t"])])[-50:]
                        continue
                    value_usd = amt / a["scale"] * apx / base_px * base_usd
                    inv_usd += value_usd
                    if value_usd < MIN_VALUE_USD:
                        continue
                    disc = discount(m["sfpf"], a["lf"])
                    net = evaluate(value_usd, disc, gas_usd or 0)
                    best = net if best is None else max(best, net)
                    if k2 in open_:
                        if amt < open_[k2]["amt"] * 0.5:   # 半分以上減った＝誰かが買った
                            o = open_.pop(k2)
                            cs["taken"] += 1
                            cs["taken_lag_sec"] = (cs["taken_lag_sec"] + [int(now - o["t"])])[-50:]
                        continue
                    if selling and gas_usd is not None and net > 0:
                        open_[k2] = {"t": now, "amt": amt, "value_usd": round(value_usd, 2), "net": round(net, 2),
                                     "disc": round(disc, 4)}
                        cs["shots"] += 1
                        out["opportunities"] += 1
                        out["positive"] += 1
                        out["est_net_usd"] += round(net, 2)
                        with open(HERE / "paper.jsonl", "a") as f:
                            f.write(json.dumps({"t": int(now), "event": "shot", "market": key, "asset": a["asset"],
                                                **open_[k2]}) + "\n")
                cs["inventory_usd"] = round(inv_usd, 2)
                cs["selling"] = selling
                if best is not None:
                    cs["best_net_usd"] = round(best if cs["best_net_usd"] is None else max(cs["best_net_usd"], best), 2)
                cs["still_open"] = sum(1 for k in open_ if k.startswith(key + ":"))
                cs.pop("last_error", None)
            except Exception as e:  # noqa: BLE001
                cs["last_error"] = str(e)[:150]
                out["errors"] += 1
    (HERE / "stats.json").write_text(json.dumps(st, indent=1))
    out["est_net_usd"] = round(out["est_net_usd"], 2)
    out["inventory_usd"] = {k: v.get("inventory_usd") for k, v in st.items() if v.get("inventory_usd")}
    out["still_open"] = len(open_)
    return out
