# ds_scout_earners_bsc_celo_mantle（DeepSeek 作り手、2026-12-14 17:12 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md の DeepSeek への指示 2）が最優先で、この scout は反復送信者の数をそのまま機会として数え、価格評価 0 件のままだった。tx の送信者とログの sender（ルーター）を分け、両側の ERC20 移動と実測ガスだけで純益を出し、除外理由をチェーン別に数える形に直す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why：BSC・Celo・Mantle の直近 4 ブロックの ERC20 Transfer ログ（topic 0xddf252ad…）と、その取引の receipt を research レーンで読み、tx.from ごとに両側の入出＋送金 value − 実測ガスで純益を出す。参考にした既存記録は notes/earners/mantle-0x590b48c1.md・mantle-0x5d521b4f.md・avalanche-0x26384954.md（いずれも未確認で、判定役の指示どおり裏づけが取れるまで模倣の根拠にしない）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 2, "earners": [], "latest": {"chains": {"bsc": {"logs": 935, "txs_unique": 302, "sampled": 24, "senders": 24, "repeat_senders": 0, "repeat_txs": 0, "receipts_tried": 24, "receipts_ok": 24, "receipts_fail": 0, "priced_txs": 0, "positive_txs": 0, "net_usd": 0.0, "window_sec": 1, "factor": 60.0, "blocks_ok": 2, "blocks_fail": 0, "excluded": {"dedupe": 633, "no_sender": 0, "unpriced_token": 0, "no_decimals": 0, "no_price_native": 0, "

```

# ds_scout_earners_bsc_celo_mantle の修正（判定役の指示 2、2026-12-14 17:2x JST）

## 仮説
BSC・Celo・Mantle のように swap が多いチェーンでは、同じ EOA が短い間に何度も同じ関数を叩いている。
その取引を receipt で見て「受け取った ERC20 − 出した ERC20 ＋ 送った value − 実測ガス」がプラスなら、それはまねできる稼ぎ手である。
逆に、これまでの記録（notes/earners/mantle-0x590b48c1.md の -0.088 ドル、avalanche-0x995be1ca.md の -1.58 ドル等）は
片側だけの入金や薄いトークンの価格で符号が狂っていた可能性が高く、そのままでは模倣の根拠にならない。

## 測定方法（この単位が返すもの）
- 各チェーンの直近 4 ブロックの ERC20 Transfer ログ（topics=[0xddf252ad…]）を取り、取引ハッシュで重複を除く。
- そのうち最大 24 取引を等間隔に抜き、receipt を取る。receipt.from（＝取引の送信者）でまとめ、2 回以上出てきた送信者だけを候補にする。
  → ログの sender（ルーター）や呼び出し先の契約は稼ぎ手にしない。
- 送信者視点で Transfer を入（to==sender）と出（from==sender）に分け、tx の value も出に足す。
  価格は coins.llama.fi の実価格（confidence 0.9 未満は捨てる）、小数桁は on-chain の decimals()。
  実測ガスは gasUsed × effectiveGasPrice × ネイティブ実価格。
- 価格欠損・小数桁欠損・ガス欠損・単価不明は「純益」にせず、チェーン別の excluded に理由別で数える。
- 反復送信者の件数（repeat_senders / repeat_txs）は記録するが、opportunities には入れない。
  opportunities ＝ 実際に価格評価できた取引の数。

## 前後で比べる指標
| 指標 | 修正前（16:50 の latest） | 修正後（次の step） |
|---|---|---|
| opportunities | 24（＝反復送信者の数。偽の機会） | 価格評価できた取引だけ |
| priced_txs | bsc 0 / celo 0 / mantle 0 | 5 以上を目標 |
| earners_listed | 0 | 1 以上（evidence_tx 付き） |
| receipts_ok÷tried | 未計測 | 0.8 以上 |
| excluded の内訳 | 無し（なぜ 0 件か分からない） | dedupe / no_sender / unpriced_token / no_decimals / no_price_native / no_gas / net_not_positive |

## 結論の見込み
- BSC は 4 ブロックで数百 tx 出るので、送信者の反復は拾える見込み。Celo・Mantle は件数が少なく 0 件の可能性がある（その場合は errors ではなく excluded と logs の数で示す）。
- 価格が取れないトークン（CELO の生トークン等）が多いと priced_txs が伸びない。そのときは unpriced_token の数で「取れなかった記録」を残し、同じ手口を作り直さない。
- earners が出ても、それは第三者の取引の観測値であって自分の純益ではない。notes/earners に載った後、u_earner_verify と Opus の確認が通るまで模倣の根拠にしない（判定役の指示どおり）。
- 速さ勝負はこの単位では判定しない（speed_race は unknown 固定）。

