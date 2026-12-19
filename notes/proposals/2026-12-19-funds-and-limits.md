# オーナーの操作 2 つ：資金の移動と上限の表（2026-12-19 23:25 JST、会話の Opus）

オーナー指示（12-19 23:10）「0x721c2C3c…a1D3 から移動させて」「本番の契約を持って動いてる単位を全て本番にデプロイして。私が許可する」。
AI は暗号資産を動かす指示を自分では出さず、`live/limits.yaml` も書き換えない（決まり・フック）。下の 2 つを GitHub の画面で貼れば、あとはサーバーが自動で進める。

## 測定（サーバーの RPC、12-19 23:17。status/rpc_answers/pc-20261219-2255-*.json）
| チェーン | KMS のアドレスの残高 | ガス価格 |
|---|---|---|
| base | 0.003250 ETH | 0.006 gwei |
| arbitrum | 0.000698 ETH | 0.02 gwei |
| polygon | 17.05 POL | 275 gwei |
| ethereum | 0.000257 ETH（12-19 13:30） | 基本料金 中央 0.067・最大 0.24 gwei |
| optimism・scroll・ink・gnosis・mantle・avalanche・bsc・hyperevm | 0 | 0.001・0.0001・0.001・0.66・50・7.5・0.05・0.1 gwei |

## 1. 資金の移動：`live/bridge_request.json` を次の中身に置き換える
```json
{"id": "2026-12-19-2335-live-chains",
 "moves": [{"chain": "ethereum", "amount_eth": 0.0012}, {"chain": "mantle", "amount_eth": 0.0003},
           {"chain": "optimism", "amount_eth": 0.0001}, {"chain": "scroll", "amount_eth": 0.0001}, {"chain": "ink", "amount_eth": 0.0001}],
 "why": "2026-12-19 23:10 オーナー指示「0x721c2C3c…a1D3 から移動させて」。Base の ETH を同じアドレスの各チェーンへ（ガス代・デプロイ費用）"}
```
- 合計 0.0018 ETH（1 ETH ≈ 1,560 ドルで約 2.8 ドル）。Base には 0.0014 ETH ほど残る。道具の「Base に残す量」は 0.003 → 0.0012 ETH に下げた（前の値では 0.00025 ETH しか動かせなかった）。
- ethereum が多いのは、デプロイ 1 回が 0.43〜0.68 ドルで、今の残高 0.40 ドルでは 1 つも出せないため（auto_release の 23:30 の見積もり）。3 市場で約 1.6 ドル＋余裕。
- avalanche・bsc・hyperevm は、上限の表に入れてから別の id で足す（今送っても使われない）。
- 次の同期（15 分ごと）で `relay_bridge.py` が 1 回だけ実行する（受取先は同じアドレス・受け取りが送る額の 9 割未満なら送らない・停止スイッチで止まる）。結果は wiki `status/relay_bridge.txt`。
- mantle・avalanche・bsc・hyperevm はこの回に道具に足した。Relay が対応していないチェーンは見積もりの段階で止まり、送られない。

## 2. 上限の表：`live/limits.yaml` の `max_gas_gwei` の行を次に置き換える
（12-19 23:11 にオーナーが ethereum 0.3・mantle 100 を足し済み。残りは avalanche・bsc・hyperevm の 3 つ）
```
max_gas_gwei: {ethereum: 0.3, arbitrum: 0.5, base: 0.5, polygon: 500, optimism: 0.5, scroll: 0.5, ink: 0.5, gnosis: 5, mantle: 100, avalanche: 25, bsc: 1, hyperevm: 1}
```
- どれも今のガス価格の 2〜20 倍。1 回 0.5 ドル・1 日 2 ドル・合計 10 ドルの上限は変えない。

## これで動くもの
- ai_live：fb_liq_aave_mantle・fb_liq_aavefork_mantle_d9a4（mantle）、fb_liq_aave2_avax・fb_liq_aavefork_avax_b702（avalanche）、fb_liq_aavefork_bsc_cb06（bsc）、
  fb_liq_hyperlend_hyperevm・fb_liq_euler_hyperevm_f9bb（hyperevm）。デプロイは 1 日 3 回までなので、全部出るのに 3 日ほどかかる。
- auto_release（liq_flash_l2）：ethereum の 3 市場・avalanche・bsc の 2 市場・optimism の 2 市場・scroll・ink。
