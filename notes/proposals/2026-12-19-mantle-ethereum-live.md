# 提案：Mantle と Ethereum を本番に出す（2026-12-19 13:50 JST、会話の Opus。オーナー指示「だす」）

## 結論
コードの準備は済んだ。残りはオーナーだけができる 2 つ（上限の表に 2 チェーンを足す・ガス代を入れる）。

## 測定（サーバーの RPC、status/rpc_answers/pc-20261219-1330-*-live-check.json）
| 項目 | Ethereum | Mantle |
|---|---|---|
| 今のガス価格 | 基本料金 中央 0.067・9 割 0.13・最大 0.24 gwei（直近 1,024 ブロック） | 50 gwei（MNT 建て） |
| KMS のアドレスの残高 | 0.000257 ETH | 0 MNT |
| 24h の清算の純益（全員） | 243 ドル（Aave）＋53 ドル（Spark） | 401 ドル（Aave） |
| 本番の仕組み | liq_flash_l2 の市場 3 つ（Aave・Spark・Lido 市場）。上限に入れば auto_release がデプロイ | fb_liq_aave_mantle（契約は確認済みの fb_liq_aavefork_arb と同じ中身）。ai_live がデプロイして送る |

## オーナーの手順
1. `live/limits.yaml` の `max_gas_gwei` の行を次に変える（GitHub の画面で編集してよい。AI は書き換えない）：
   `max_gas_gwei: {ethereum: 0.3, arbitrum: 0.5, base: 0.5, polygon: 500, optimism: 0.5, scroll: 0.5, ink: 0.5, gnosis: 5, mantle: 100}`
   - ethereum 0.3：直近の最大 0.24 の少し上。清算 1 回（約 70 万ガス）は 0.13 gwei で約 0.00009 ETH。
   - mantle 100：今の 50 gwei の 2 倍。清算 1 回（約 66 万ガス）は約 0.03 MNT。
2. KMS のアドレス（0x721c2C3c…）にガス代を入れる：Ethereum に ETH を 3 ドル分ほど、Mantle に MNT を 3 ドル分ほど。
   合計の上限 X_total_at_risk_usd（10 ドル）の中に収める。Mantle のガスは ETH ではなく MNT。
3. 入口のスイッチ `/etc/quantdesk/AUTO_RELEASE` がある間、次の同期でデプロイが始まる（1 日 3 回まで・費用は 1 日の損失上限まで）。

## 守り（変えていない）
- 1 つの取引で借りる→清算→担保を全部売る→返す。利益・換金が足りなければ取引ごと取り消し＝損はガス代だけ。
- 送る直前に同じ取引を試しに動かし、換金できるお金（Mantle は WMNT・WETH・USDC・USDT）以外が手元に増えるなら送らない。
- 1 回 0.5 ドル・1 日 2 ドルの上限、停止スイッチ。

## 正直な見込み
- Mantle の稼ぎ手は、証拠の取引（0x9f04e1fc…）でガス代に 11.9 MNT を払っている（順番を買う上乗せ）。こちらの上限（1 回 0.5 ドル）では競り負ける。
  取れるのは誰も競っていない清算だけ。fb_liq_aave_mantle の paper は機会 0・負け 2。
- Ethereum も 5 件中 4 件が同じブロック。こちらは 12 秒ごとのブロックを見てから送るので、取れるのは残りもの。
- 測り方：fast_aave_small の mantle・ethereum の won/tie/lost/missed、liq_flash_l2 の ethereum の sim_ok・sent・landed、ai_live_exec の sent。
