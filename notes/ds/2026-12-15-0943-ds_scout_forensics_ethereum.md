# ds_scout_forensics_ethereum（DeepSeek 作り手、2026-12-15 09:43 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md の DeepSeek 指示 3）に従い、ds_scout_forensics_ethereum が他人の観測利益を当方成績 est_net_usd（92184.0515 ドル）に混ぜていた点を直す。ethereum の直近 8 ブロックで同一送信者の反復取引を拾い、取引ごとに支払側・受取側の Transfer、ネイティブ残高差分、decimals、未価格資産、ガスを照合し、照合済みだけを候補（observed・日換算なし）にして、est_net_usd は常に 0 にする。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why（調べる対象：ethereum の全取引の from と receipt の ERC-20 Transfer ログ topic0=0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef、および eth_getBalance のブロック差分）。修正対象は既存 scout ds_scout_forensics_ethereum（判定役 notes/judge/latest.md 指示 3、変更前 totals.est_net_usd=92184.0515、opportunities=1、earners_found=0）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chain": "ethereum", "head": 26632180, "block_from": 26632173, "blocks_scanned": 8, "window_sec": 84, "scanned_txs": 2108, "senders_seen": 1532, "repeat_senders": 8, "receipts_read": 30, "measured_txs": 30, "verified_txs": 0, "verified_senders": 0, "pos_senders": 0, "unpriced_txs": 0, "native_mismatch_txs": 30, "native_unmeasured_txs": 0, "failed_txs": 0, "native_delta_measured": 1, "observed_net_usd_window": 0.0, "earners_coun

```

# ds_scout_forensics_ethereum 修正（2026-12-15 09:45 JST、DeepSeek・fix_unit）

## 根拠（判定役の指示）
- notes/judge/latest.md「DeepSeek への指示」3：ds_scout_forensics_* は本人の観測値を当方成績から分け、Ethereum の大きな数字は元取引ごとに支払側・受取側・ネイティブ・桁数・未価格資産・ガスを照合する。未照合分と日換算額を候補に書き込まない。
- 変更前の成績表（runner/scoreboard.json）: ds_scout_forensics_ethereum totals.est_net_usd = 92184.0515、opportunities = 1、latest.earners_found = 0、receipts_read = 18、elapsed_sec = 15.28。

## 仮説
他人（反復送信者）の観測利益が当方の est_net_usd に混入していた。照合（支払側・受取側・ネイティブ残高差分・decimals・未価格資産・ガス）を必須にすれば、est_net_usd は 0 のまま、実測は observed_net_usd_window と earners に分離され、未照合は件数として可視化される。

## 測定方法
- research レーンで ethereum の直近 8 ブロックを eth_getBlockByNumber(true) で取得。同一送信者が未取得の取引を 2 件以上持つ場合だけ追う（最大 8 人・receipt 30 件・残高差分 16 組・42 秒予算）。
- 取引ごとに：ガス = gasUsed×effectiveGasPrice、送付ネイティブ = tx.value、ERC-20 Transfer（topic0=0xddf252ad…、4 topic は除外）から from=本人を支払側、to=本人を受取側に集計、トークンは decimals()（state にキャッシュ）と DefiLlama 実価格でドル換算。
- ネイティブは eth_getBalance(addr, bn-1) と (addr, bn) のブロック差分で取り、差分 == −(送付ネイティブ + ガス) を要求（不一致＝内部送金・別入金など説明不能 → 候補外）。
- 未価格資産・decimals 不明・残高差分取得不可も候補外。候補は日換算せず window 実測のみ（entry に window_sec を付ける）。
- 返り値は est_net_usd=0.0 固定、opportunities=照合済みプラス送信者数、observed_net_usd_window、earners（上位10件）、opportunities_by_day_jst。

## 前後で比べる指標
| 指標 | 前 | 後（期待） |
|---|---|---|
| totals.est_net_usd | 92184.0515 | 0.0 固定 |
| opportunities | 1（未照合の大きな数字） | 照合済みプラス送信者数（0 か 1 以上） |
| earners の根拠 | 支払側/受取側/ネイティブ/桁数/ガスの照合なし | verified_txs に入った送信者のみ |
| 未照合の見え方 | なし | unpriced_txs / native_mismatch_txs / native_unmeasured_txs |
| RPC | receipts_read 18・elapsed 15.28s | rpc_calls と elapsed_sec を毎回記録（60 秒以内） |

## 結論の見込み
- 変更前の +955,875.8235 / 92184.0515 ドル相当の「元取引」は当方からは再取得できないため、単位側では金額を主張せず、同じ型の照合を毎回必須にして再発を防ぐ。候補は照合済みだけ。
- 制約：厳密なネイティブ照合は WETH の wrap/unwrap や同一ブロック内の内部送金を含む送信者を候補外にする。native_unmeasured_txs が支配的なら公開 RPC が履歴残高を返していない証拠になるので、次回はその件数で判断する。
- 参照：earners の書き出し用に「どのイベントを調べるか」は manifest の why（全取引の from / ERC-20 Transfer ログ / eth_getBalance 差分）。

