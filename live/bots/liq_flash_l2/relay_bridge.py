#!/usr/bin/env python3
"""KMS のアドレスにある Base か Arbitrum（--from）の ETH を、Relay（relay.link）で他のチェーンの同じアドレスへ移す（オーナーだけが実行する。AI は実行しない）。

なぜ：2026-12-17 00:16 オーナー「0x721c…1D3 にしかお金がない」。残高は Base だけなので、liq_flash_l2 の他のチェーン
      （Arbitrum・Optimism・Ink・Scroll）にデプロイの費用とガス代を置くには、ここから移すしかない。
      L2 → L2 の公式ブリッジは無い（L1 経由で 7 日かかる）ので、Relay の API（https://docs.relay.link）を使う。
受け取りは送り先チェーンの同じアドレス（recipient = 送り主）。数十秒で着く。

使い方（サーバーで、オーナーが）：
  cd /home/ubuntu/quantdesk/live/bots/liq_flash_l2
  sudo bash -c 'set -a; . /etc/quantdesk/liq_flash_l2.env; set +a; /home/ubuntu/qd/bin/python relay_bridge.py arbitrum'          # 見積もりだけ
  sudo bash -c 'set -a; . /etc/quantdesk/liq_flash_l2.env; set +a; /home/ubuntu/qd/bin/python relay_bridge.py arbitrum --send'   # KMS で署名して送る
  チェーンは arbitrum / optimism / ink / scroll（ETH で受け取る）、polygon（POL で受け取る。ガス代は POL のため）。金額は --amount-eth 0.0008（省略時 0.0008 ETH）。

  12-26 オーナー許可：Polygon の POL を Base の ETH へ移すときだけ、金額は --amount-pol で書く（--amount-eth では動かない＝qd-sync の依頼からは実行されない）：
  sudo bash -c 'set -a; . /etc/quantdesk/liq_flash_l2.env; set +a; /home/ubuntu/qd/bin/python relay_bridge.py base --from polygon --amount-pol 80 --send'

守り：1 回 MAX_AMOUNT_ETH まで／送った後も Base に KEEP_ON_BASE_ETH を残す／受取先が自分のアドレスで、受け取る額が
      送る額の 90% 以上か、手数料が 0.00005 ETH（約 0.08 ドル）以下の見積もりだけ／送る前に同じ取引を eth_call で試算／停止スイッチがあれば送らない。
"""
import os
import sys
import time

import requests

import bot

BASE_CHAIN_ID = 8453
QUOTE_URL = "https://api.relay.link/quote"
# 12-19：mantle（MNT で受け取る。ガス代は MNT のため）を足した。polygon と同じく、違う通貨で受け取るのでドル建てで比べる
DEST = {"arbitrum": 42161, "optimism": 10, "ink": 57073, "scroll": 534352, "polygon": 137, "mantle": 5000,
        "avalanche": 43114, "bsc": 56, "hyperevm": 999, "ethereum": 1,
        "linea": 59144, "berachain": 80094,   # avalanche＝AVAX・bsc＝BNB・hyperevm＝HYPE で受け取る
        # 12-23 夜：gnosis（xDAI）・celo（CELO）を足した。過去 24 時間の全チェーンの清算で、遅くても取れた 10.71 ドルのうち 9.97 ドルが Gnosis の RMM、
        # 上乗せ 367 ドルが Celo の Moola だったのに、どちらも残高 0 で契約を置けなかった（notes/2026-12-23-2000-where-the-money-is.md）。
        # Relay の見積もり（Arbitrum から 0.001 ETH）：gnosis 1.517 → 1.485 ドル、celo 1.517 → 1.482 ドル。守りはほかの送り先と同じ
        "gnosis": 100, "celo": 42220,
        # 12-24：zksync（ETH）・xlayer（OKB）・plume（PLUME）を足した。審査済みの単位（fb_liq_aave3_zksync・fb_liq_venus_zksync・
        # fb_liq_aave3_xlayer・fb_liq_morpho_plume）が残高 0 で置けないため。Relay の対応チェーンの一覧で 3 つとも受け取り可を確かめた
        # （sei は一覧に無いので足していない）。守りはほかの送り先と同じ（notes/2026-12-24-1530-deposit-draft.md）
        "zksync": 324, "xlayer": 196, "plume": 98866,
        "base": BASE_CHAIN_ID}        # 12-26：base は polygon からだけ
ETH_DEST = {"arbitrum", "optimism", "ink", "scroll", "ethereum", "linea", "zksync"}  # 受け取りも ETH。polygon は POL（ネイティブ）で受け取る
# 12-23 オーナー許可「はい、分配機能を直してください」：送り元に Arbitrum を足した（ビットバンクが安く出金できるのは Arbitrum）。
# 送り元はこの 2 つだけ。値は（チェーン番号、送った後も必ず残す ETH、エクスプローラー）
NATIVE = "0x0000000000000000000000000000000000000000"
DEFAULT_AMOUNT_ETH = 0.0008
MAX_AMOUNT_ETH = 0.003           # 1 回に送る上限（約 4 ドル）
# 12-19 23:40（オーナー指示「今のお金を使ってもいい」「0x721c… から移動させて」）：0.003 → 0.0012。前の値では残高 0.00325 ETH のうち 0.00025 しか動かせず、
# ethereum のデプロイ（1 回 0.43〜0.68 ドル）に足りなかった。Base のガスは 0.006 gwei で、100 万ガスの取引でも 0.000006 ETH＝0.0012 ETH で約 200 回分ある
# 12-20 17:30（オーナー指示「Avalanche・BSC・HyperEVM の 5 本と 3 市場を本番にデプロイして」）：0.0012 → 0.0006。
# Base の残高 0.001424 ETH のうち 0.000224 しか動かせず、3 チェーンのデプロイ（見積もり avalanche 0.097・bsc 0.024 ドル/回、その 1.5 倍の残高が要る）に足りない。
# 0.0006 ETH でも Base の 100 万ガスの取引が約 100 回分ある
KEEP_ON_BASE_ETH = 0.0006        # Base の本番（Aave・Morpho・Moonwell）のガス代として残す
KEEP_ON_ARBITRUM_ETH = 0.0015    # Arbitrum の清算（12-27 の利息の清算など）のガス代として残す
ORIGIN = {"base": (BASE_CHAIN_ID, KEEP_ON_BASE_ETH, "https://basescan.org/tx/"),
          "arbitrum": (42161, KEEP_ON_ARBITRUM_ETH, "https://arbiscan.io/tx/"),
          "polygon": (137, 3.0, "https://polygonscan.com/tx/")}      # 12-26：残すのは 3 POL（約 0.17 ドル）
MAX_AMOUNT_POL = 85.0            # 1 回に送る POL の上限（いまの値段で約 4.9 ドル。ETH の上限 0.003 と同じくらい）
MAX_POL_USD = 6.0                # POL の値段が上がっても、1 回はこのドルまで
MAX_GAS_COST_POL = 0.5           # Polygon で送る取引のガス代の上限（約 0.03 ドル）
TIP_POLYGON = 30 * 10 ** 9       # Polygon はチップの下限が約 25〜30 gwei
MIN_OUT_RATIO = 0.90             # 受け取りがこれ未満の見積もりは使わない（ただし手数料が下の絶対額以下なら使う）
# 12-20 00:30（オーナー指示「改善して」）：少額（0.0001 ETH）は Relay の固定の手数料の割合が大きく、optimism 87%・scroll 61%・ink 87% で
# 3 件とも止まった。手数料そのものは 0.02〜0.06 ドル。割合で駄目でも、手数料が絶対額でこれ以下なら送る（どちらも超えたら送らない）
MAX_FEE_ETH = 0.00005            # 約 0.08 ドル
MAX_FEE_USD = 0.10
MAX_GAS_COST_ETH = 0.0002        # Base で送る取引のガス代の上限


def check_quote(q, owner, amount_wei, same_currency=True, origin_id=BASE_CHAIN_ID):
    """Relay の見積もりから送る取引を取り出し、守りを確かめる。(tx, 理由) を返す。"""
    steps = q.get("steps") or []
    txs = [it.get("data") or {} for s in steps for it in (s.get("items") or []) if s.get("kind") == "transaction"]
    if len(txs) != 1:
        return None, f"取引の数が 1 ではない（{len(txs)}）"
    d = txs[0]
    if int(d.get("chainId") or 0) != origin_id:
        return None, f"送る取引が送り元のチェーンではない（chainId {d.get('chainId')}）"
    if (d.get("from") or "").lower() != owner.lower():
        return None, "送り主が KMS のアドレスではない"
    if int(str(d.get("value") or "0"), 0) != amount_wei:
        return None, f"送る額が違う（{d.get('value')}）"
    det = q.get("details") or {}
    rcpt = (det.get("recipient") or "").lower()
    if rcpt and rcpt != owner.lower():
        return None, f"受取先が自分のアドレスではない（{rcpt}）"
    cin, cout = det.get("currencyIn") or {}, det.get("currencyOut") or {}
    if same_currency:
        out = int(cout.get("amount") or 0)
        if out <= 0 or (out < amount_wei * MIN_OUT_RATIO and amount_wei - out > int(MAX_FEE_ETH * 10 ** 18)):
            return None, f"受け取る額が少なすぎる（{out / 1e18:.6f} ETH）"
    else:  # 違う通貨（POL）で受け取るときはドル建てで比べる
        try:
            usd_in, usd_out = float(cin.get("amountUsd")), float(cout.get("amountUsd"))
        except (TypeError, ValueError):
            return None, "見積もりにドル建ての額が無い"
        if usd_in <= 0 or usd_out <= 0 or (usd_out < usd_in * MIN_OUT_RATIO and usd_in - usd_out > MAX_FEE_USD):
            return None, f"受け取る額が少なすぎる（${usd_out:.2f} / ${usd_in:.2f}）"
    return {"to": d["to"], "data": d.get("data") or "0x", "value": amount_wei}, None


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in DEST:
        raise SystemExit("使い方: relay_bridge.py <arbitrum|optimism|ink|scroll|polygon|mantle|avalanche|bsc|hyperevm|ethereum|linea|berachain|gnosis|celo> [--from base|arbitrum] [--amount-eth 0.0008] [--send]")
    dest = sys.argv[1]
    send = "--send" in sys.argv
    chain = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else "base"
    if chain not in ORIGIN or chain == dest:
        raise SystemExit(f"送り元は {'・'.join(ORIGIN)} だけ（送り先と同じは不可）：{chain}")
    origin_id, keep, scan = ORIGIN[chain]
    pol = chain == "polygon"
    if pol != (dest == "base"):
        raise SystemExit("polygon から送れるのは base だけ、base へ送れるのは polygon からだけ")
    if pol != ("--amount-pol" in sys.argv) or (pol and "--amount-eth" in sys.argv):
        raise SystemExit("polygon から送る額は --amount-pol、ほかは --amount-eth で書く")
    amount_eth = DEFAULT_AMOUNT_ETH
    if "--amount-eth" in sys.argv:
        amount_eth = float(sys.argv[sys.argv.index("--amount-eth") + 1])
    if pol:
        amount_eth = float(sys.argv[sys.argv.index("--amount-pol") + 1])
    unit, top, gas_top = ("POL", MAX_AMOUNT_POL, MAX_GAS_COST_POL) if pol else ("ETH", MAX_AMOUNT_ETH, MAX_GAS_COST_ETH)
    if not 0 < amount_eth <= top:
        raise SystemExit(f"金額は 0〜{top} {unit}")
    if bot.KILL.exists():
        raise SystemExit("停止スイッチ /etc/quantdesk/KILL がある")
    amount = int(amount_eth * 10 ** 18)
    bot.RELAY = "http://127.0.0.1:8545/live/"
    owner = bot.OWNER
    bal = int(bot.rpc(chain, "eth_getBalance", [owner, "latest"]), 16)
    print(f"{chain} の残高 {bal / 1e18:.6f} {unit}")
    if bal - amount < int(keep * 10 ** 18):
        raise SystemExit(f"送ると {chain} の残りが {keep} {unit} を下回る（{chain} の本番のガス代が無くなる）")
    body = {
        "user": owner, "recipient": owner, "originChainId": origin_id, "destinationChainId": DEST[dest],
        "originCurrency": NATIVE, "destinationCurrency": NATIVE, "amount": str(amount), "tradeType": "EXACT_INPUT",
    }
    for wait in (20, 40, 0):             # 鍵なしの見積もりは回数の制限がある（12-23 に実際に当たった）。まだ何も送っていないので待って聞き直す
        q = requests.post(QUOTE_URL, json=body, timeout=20)
        if q.status_code != 429 or not wait:
            break
        time.sleep(wait)
    if q.status_code != 200:
        raise SystemExit(f"Relay の見積もりが取れない（{q.status_code}）: {q.text[:300]}")
    tx, why = check_quote(q.json(), owner, amount, dest in ETH_DEST and not pol, origin_id)
    if why:
        raise SystemExit(why)
    co = q.json()["details"]["currencyOut"]
    if pol and float(q.json()["details"]["currencyIn"]["amountUsd"]) > MAX_POL_USD:
        raise SystemExit(f"1 回に送る額が {MAX_POL_USD} ドルを超える")
    print(f"{dest} へ {amount / 1e18:.6f} {unit} を送り、{int(co['amount']) / 1e18:.6f}（{'ETH' if dest in ETH_DEST or pol else 'そのチェーンのガスの通貨'}、${co.get('amountUsd')}）を受け取る見積もり（宛先 {tx['to']}）")
    # 送る前に同じ取引を試算する（失敗するなら送らない）
    call = {"from": owner, "to": tx["to"], "value": hex(tx["value"]), "data": tx["data"]}
    bot.rpc(chain, "eth_call", [call, "latest"])
    gas = int(bot.rpc(chain, "eth_estimateGas", [call]), 16) * 3 // 2
    base_fee = int(bot.rpc(chain, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    tip = TIP_POLYGON if pol else 10 ** 6
    max_fee = base_fee * 2 + tip
    if gas * max_fee > int(gas_top * 10 ** 18):
        raise SystemExit(f"ガス代が高い（{gas * max_fee / 1e18:.6f} {unit}）")
    if not send:
        print("見積もりだけ（送るには --send）")
        return
    nonce = int(bot.rpc(chain, "eth_getTransactionCount", [owner, "pending"]), 16)
    full = {"chainId": origin_id, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee, "gas": gas,
            "to": tx["to"], "value": tx["value"], "data": tx["data"]}
    signer = bot.KmsSigner(os.environ["KMS_KEY_ID"], owner)
    h = bot.rpc(chain, "eth_sendRawTransaction", [bot.sign_tx(full, signer)])
    print("送信:", h, f"（{scan}{h}）")
    for _ in range(60):
        time.sleep(3)
        rec = bot.rpc(chain, "eth_getTransactionReceipt", [h])
        if rec:
            print("status", rec["status"], "（0x1 なら成功。送り先には数十秒〜数分で着く）")
            return
    print("受領書がまだ無い。少し待ってエクスプローラーで確かめる:", h)


if __name__ == "__main__":
    main()
