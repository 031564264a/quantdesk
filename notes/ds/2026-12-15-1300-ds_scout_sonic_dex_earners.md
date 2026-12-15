# ds_scout_sonic_dex_earners（DeepSeek 作り手、2026-12-15 13:00 JST、fix_unit）

## なぜ
判定役の指示3に従い、SonicのSwap V2/V3ログを読む scout を修正する。observed/processed/priced を分け、価格欠落とネイティブ受取不明を除外し、探索結果を当方の opportunities・est_net_usd・positive から分離して、送信者ごとの実測値と24時間換算値を別フィールドで出す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why のイベント（Swap V2 topic0 0xd78ad95f… / V3 topic0 0xc42079f9…、router 呼び出し 0x5543c617…・0xe4ba0871… への送信者）を調べる。根拠: notes/earners/sonic-0x63b7028a.md（u_earner_follow: txs 25 / priced 25 / net +15.39 / positive_share 0.76, copyable）と notes/earners/sonic-0x86de987c.md（本 scout の旧記録、600 回・推定 -6.64 ドル）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [{"chain": "sonic", "address": "0x0f0067cd819cb8f20bda62046daff7a2b5c88280", "contract": "0x4346f1a87be660107699693adb9d4e1b722c8d72", "method": "DEX Swap \u9001\u4fe1\u8005\uff08Swap V2/V3 \u30ed\u30b0\u306e router \u3078 tx\u3002selector 0xfd66ae06\u3002\u9001\u4fe1\u8005\u306e ERC20 \u6b63\u5473\u5897\u6e1b\u00d7DefiLlama \u5b9f\u4fa1\u683c \u2212 \u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6 \u2212 \u5b9f\u6e2c\u30a

```

# ds_scout_sonic_dex_earners の修正（判定役の指示 3、2026-12-15）

## 変更前（旧）
- 探索結果が当方の opportunities / est_net_usd / positive に混ざっていた。
- Sonic は 1,475 tx のうち 60 tx（約 4.1%）しか処理できず、earners に推定 -6.64 ドルの送信者（sonic-0x86de987c）が載っていた。

## 仮説
観測・処理・価格付けを分け、価格欠落とネイティブ受取不明を除外し、送信者ごとに実測値と 24 時間換算値を別フィールドで出すと、u_earner_verify / u_earner_follow に渡せる候補の質が上がる。

## 測定方法
- 中継 research /sonic で Swap V2（0xd78ad95f…）・V3（0xc42079f9…）ログを 300 ブロック窓で取得。
- 観測 tx から最大 250 件を等間隔に標本化し、eth_getTransactionByHash と eth_getTransactionReceipt を 10 件ずつバッチで読む（時間予算 50 秒）。
- 送信者の ERC20 正味増減 = receipt の Transfer ログ（from/to が送信者）をトークン別に合算し、decimals（eth_call）と DefiLlama 実価格で USD 化。
- 純益 = 正味トークン USD − 送付ネイティブ（tx.value × wS 実価格）− 実測ガス（gasUsed × effectiveGasPrice × 同価格）。
- 価格・decimals 欠落は unpriced_txs、送信者の増減なしは no_sender_flow_txs、受取がネイティブのみで receipt から追えない tx は outflow_only_txs に分けて priced から除外。
- earners は priced かつ net>0 の送信者のみ上位 10 件。count_window / est_profit_usd_window と 24 時間換算の count_24h / est_profit_usd_24h を別に出す。
- 返り値の opportunities / est_net_usd / positive は 0（探索結果を当方の成績から分離）。speed_race は unknown。

## 結論の見込み
priced 率は旧より上がる見込み。ただし Sonic は USDC.e / wS 以外の価格が llama に無い場合があり、priced は過半に届かない可能性がある。earners が 0 の回は unpriced_txs と outflow_only_txs の内訳で原因を分ける。

## 前後で比べる指標
- 旧: observed 1,475 tx・processed 60（4.1%）・earners に負の推定を含んだ。
- 新: observed_txs / sampled_txs / processed_txs（比率）/ priced_txs / unpriced_txs / no_sender_flow_txs / outflow_only_txs / distinct_senders / positive_senders / earners 件数 / errors。
- 判定: 3 runs 後に processed 比率 10% 以上、priced_txs が 0 より大きい、earners は net>0 のみ、errors が増え続けないこと。
