# ds_scout_forensics_base（DeepSeek 作り手、2026-12-14 20:59 JST、new_scout）

## なぜ
Base の稼ぎ手 0x0f0067cd…（notes/earners/base-0x0f0067cd.md、24h 120 回・+336 ドル）は短い窓の換算だけでプラス率が未確認なので、bot-tx-forensics の型で 24 時間の取引を Transfer ログから集めて 1 本ずつ両側の ERC20 純増×llama 実価格−実測ガスに分解し、本物かを確かめる。判定役の指示 3 に合わせ、同じ相手の取引を 20 件以上・プラス率 6 割以上でなければ notes/earners には書かない。

## まねる相手（根拠）
対象は notes/earners/base-0x0f0067cd.md（base 0x0f0067cd819cb8f20bda62046daff7a2b5c88280、呼び出し先 0x0b0b18effe597714da672faf5c5f8736532c0a7e）。調べるイベントは ERC20 の Transfer（topic0 0xddf252ad…、topic2=対象アドレス）と Base WETH の Withdrawal/Deposit。根拠が scout 自身の検証なので earner_evidence の代わりに why に記載。

## 試運転の結果
```
{"opportunities": 59, "est_net_usd": -17.0945, "positive": 14, "errors": 3, "earners": [], "chains_ok": 1, "txs_found": 114, "txs_evaluated": 59, "window_blocks": 15000, "one_sided_skipped": 1, "dust_skipped": 0, "positive_share": 0.237, "eth_usd": 1453.96, "sec": 28.67}

```

# ds_scout_forensics_base（2026-12-14 21:10 JST 作成、DeepSeek）

## 仮説
notes/earners/base-0x0f0067cd.md の稼ぎ手（Base 0x0f0067cd819cb8f20bda62046daff7a2b5c88280、呼び出し先 0x0b0b18effe597714da672faf5c5f8736532c0a7e、24h 120 回・推定 +336 ドル）は、u_scout_tx_earners が 1200 ブロック窓×36 換算で出した数字で、プラス率も片側かどうかも確かめていない。bot-tx-forensics の手順 4（1 本ずつ分解）で 24 時間の取引を Transfer ログから集め、receipt ごとに両側の ERC20 純増×llama 実価格 − 実測ガスを出せば、本物の稼ぎ手か（プラス率・合計純益）が分かるはず。

## 測定方法
- research レーン Base。eth_getLogs（Transfer の topic2 = 0x0f0067cd…）を最大 24 時間（43200 ブロック）さかのぼる。範囲は 8000 ブロックから半分ずつ縮めて通る幅を探す（1 回最大 18 呼び出し・45 秒で打ち切り、カバーした窓で 24h 換算）。
- 集めた tx（新しい 60 件まで）の receipt を読み、Transfer / WETH の Withdrawal・Deposit ログから 0x0f0067cd… のトークン純増を出し、llama 実価格（decimals 付き）で USD 化、実測ガス（gasUsed×effectiveGasPrice×ETH 実価格）を引く。
- 片側（入金だけ＝Claim・預け入れの引き出し等）とほこり（両側それぞれ 0.02 ドル未満）は除く。価格の付かないトークン（スパム・アドレスポイゾニング）は数えない。
- 評価 20 件以上・プラス率 6 割以上・合計純益プラスのときだけ earners に 1 件を返す（判定役の指示 3）。

## 結論の見込み
- 本物なら txs_evaluated 20 以上・positive_share 0.6 以上で earners 1 件（+ 数百ドル/日）が出る。
- 水増し・片側なら 0 件かプラス率 4 割前後になり、notes/earners の数字を下げる材料になる。

## 前後で比べる指標
- 変更前：ds_scout_earners_base の base 0x0f0067cd は 120 回・+336.04 ドル・ガス 0.0031 ドル（1200 ブロック窓×36 換算、プラス率なし、片側の除外なし）。
- 変更後：ds_scout_forensics_base の txs_evaluated / positive_share / est_net_usd / gas_usd_avg / window_blocks。
- 良い印：txs_evaluated >= 20 かつ positive_share >= 0.6 かつ est_net_usd > 0。
- 悪い印：txs_evaluated == 0（eth_getLogs が通らない）または positive_share < 0.4。
