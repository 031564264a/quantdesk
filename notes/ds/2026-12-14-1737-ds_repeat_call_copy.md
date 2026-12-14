# ds_repeat_call_copy（DeepSeek 作り手、2026-12-14 17:37 JST、new_unit）

## なぜ
判定役の指示（本物と確認済みの稼ぎ手をまねる）に従い、plausible の polygon-0xafd2e429 が呼ぶ 0x25a4…8b07 の関数 0xd9f0f7f5 を、既存の cx_polygon_small_repeat のように固定 1 本の calldata で試すのではなく、全送信者の新しい呼び出しから実測純益と『後からでもスロットが残っているか』を測る単位にする。同じ『小さく繰り返す』手口が BSC の本物と確認済みの 3 アドレスにもあるので、別チェーンへ広げて同時に測る。

## まねる相手（根拠）
notes/earners/polygon-0x131a714d.md（本物と確認済み：呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07・関数 0xd9f0f7f5、24h 120 回・推定 +9.51 ドル・平均ガス 0.0034 ドル）、notes/earners/polygon-0xafd2e429.md（u_earner_follow で plausible：同じ契約・同じ関数、追跡 36 件・純益中央値 +0.62 ドル・プラス率 91.7%）、notes/earners/bsc-0x0a0f9f7b.md（本物と確認済み：0x278d858f05b94576c1e6f73285886876ff6ef8d2・0x0dac3134・4 回/24h・+4.98 ドル）、notes/earners/bsc-0x9f842adb.md（0x2fba633d7b9bfe947cfa7d2d86aef05014b41024・0x50e003be・+3.67 ドル）、notes/earners/bsc-0xe7cd22dd.md（0xe2fa480bd15c45574ccd3e7d6c95dd911bc7a238・0x67656e33・+3.04 ドル）

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chains": {"polygon": {"logs": 142, "txs_unique": 136, "matching": 7, "receipts_ok": 7, "receipts_fail": 0, "priced": 7, "profitable": 5, "pure_receipt": 5, "opportunities": 0, "won": 0, "lost": 0, "unknown": 0, "est_net_usd": 0.0, "excluded": {"not_direct": 5, "reverted": 0, "no_transfer": 0, "no_price": 0, "no_gas": 0, "net_not_positive": 2}, "head": 99021299, "from_block": 99021150, "to_block": 99021299, "missed_blocks": 0, 

```

# ds_repeat_call_copy（2026-12-14 18:00 JST 作成）

## 仮説
- 本物と確認済みの polygon-0x131a714d と plausible の polygon-0xafd2e429 は、同じ契約 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 の同じ関数 0xd9f0f7f5 を、小さいガス（0.0034 ドル）で 24 時間に 120 回前後呼び、1 回 0.5〜0.7 ドルを受け取っている。
- もしこれが「交換型（何かを払って、より高いものを受け取る）」で、かつ後からでも同じ calldata が成立するなら、コピーで取れる小さなエッジになる（あいかわさんの「小口の一時的なエッジ」に合う）。
- 逆に「資格型（何も払わず受け取るだけ＝pure_receipt）」なら、まねできない。そこを数字で分けるのがこの単位の目的。

## 測定方法（すべて実際の値）
1. 中継の paper レーンで対象契約の直近ログを取り、対象関数を直接呼んだ取引だけを残す（全送信者。mempool は見ない＝割り込みではない）。
2. 純益 = 送信者視点の ERC20 純増（llama の実価格、小数桁は llama→decimals()）× 価格 − 実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）− 送った value。
3. プラスで、かつ支払いを伴う呼び出しだけを機会にする。機会ごとに同じ calldata を latest で eth_call し、成立＝won（スロットが後からでも残っていた）、リバート＝lost、中継の失敗＝unknown。
est_net_usd は won の実測純益だけを足す（推測を足さない）。

## 結論の見込み
- 期待：won 率 30% 以上・1 機会 0.3 ドル以上なら、この手口は本番候補（1A：失敗してもガスだけ）として live-release に上げる価値がある。
- ありそうな外れ方：pure_receipt が大半（資格型）／lost がほぼ全部（スロットが残らない）。どちらでも「この稼ぎ手の手口はコピーでは取れない」という結論が数字で残り、同じ手口を作り直さない記録になる。

## 前後で比べる指標
- 変更前：この手口の測定は無し（cx_polygon_small_repeat は既知 1 本の calldata を 1 回 eth_call しただけ）。
- 変更後：opportunities、est_net_usd、positive、won/lost/unknown、pure_receipt、errors を 24 時間窓で比べる。
- 特に見る：polygon の opportunities が 24h 20 件以上か（記録の 120 回と桁が合うか）、won の純益中央値が 0.3 ドル以上か、BSC 3 契約が 2〜4 回/24h 出るか。
- 悪い印：profitable が多いのに opportunities 0（pure_receipt 型）、lost 90% 以上、errors が 3 回続けて増加。
