# ds_scout_block_earners（DeepSeek 作り手、2026-12-14 21:55 JST、new_scout）

## なぜ
判定役の指示（notes/judge/latest.md）で、copyable の稼ぎ手が 0 のため新規 bot は止め、新規 scout は「既存 scout が取れないチェーン 7 つを取れるようにする」か skip とされている。既存 scout（ds_scout_getlogs_fallback など）は eth_getLogs が method_not_supported・範囲制限を返すチェーンで 0 件になるので、getLogs を使わず eth_getBlockByNumber と receipt から直接稼いでいる送信者を探す scout を作る。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に調査対象を記載：中継 research レーンの各チェーンで eth_getBlockByNumber(full tx) → 送信者ごとに tx を集め、eth_getTransactionReceipt の ERC-20 Transfer ログ（topic0 0xddf252ad…）から送信者のトークン純増を計算し、api.dexscreener.com の実価格で USD 換算、receipt の gasUsed×effectiveGasPrice×ネイティブ実価格でガスを引く。notes/earners の ds_scout_getlogs_fallback（chains_ok 11・earners_count 1）が取れている一方、残りのチェーンは getLogs で取れていないため、そのギャップを埋める。

## 試運転の結果
```
{"opportunities": 10, "est_net_usd": -0.0546, "positive": 0, "errors": 0, "earners": [{"chain": "mantle", "address": "0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001", "contract": "0x4200000000000000000000000000000000000015", "method": "block-walk: getLogs \u3092\u4f7f\u308f\u305a\u30d6\u30ed\u30c3\u30af\u5185 tx \u306e receipt \u304b\u3089 ERC-20 \u7d14\u5897\u00d7Dexscreener\u5b9f\u4fa1\u683c\u2212\u5b9f\u6e2c\u30ac\u30b9\uff08\u30cd\u30a4\u30c6\u30a3\u30d6\u306f\u30e9\u30c3\u30d7\u30c9\u30cd\u30a4

```

# ds_scout_block_earners（2026-12-14、DeepSeek 作り手）

## 仮説
既存の scout（ds_scout_getlogs_fallback など）は eth_getLogs に依存しており、getLogs を method_not_supported・範囲制限で断るチェーンでは 0 件になる（判定役の「取れないチェーン 7 つ」）。一方 eth_getBlockByNumber(full tx) と eth_getTransactionReceipt は多くの無料 RPC で通る。ブロックを直接歩き、送信者ごとに receipt を読んでトークン純増を実価格で評価すれば、getLogs が使えないチェーンでも「同じアドレスが繰り返し稼いでいる」候補を拾えるはず。

## 測定方法
- 中継の research レーン `http://127.0.0.1:8545/research/<chain>` に X-QD-Caller ヘッダを付けて読む。
- 1 回の step で 3 チェーン × 直近 8 ブロックを eth_getBlockByNumber(full) で取得し、送信者ごとの tx 数上位 4 人を選ぶ。
- 上位送信者の tx（最大 2 件）の receipt を取り、ERC-20 Transfer（topic0 0xddf252ad…）から送信者の受取−支払をトークンごとに集計。api.dexscreener.com の実価格（chainId 一致のペアの最大）で USD 換算し、receipt の gasUsed×effectiveGasPrice×ラップドネイティブ実価格をガスとして引く。
- 送信者ごとに count・est_profit_usd_24h・gas_usd_avg・evidence_tx を state に累積（上位 400 人に制限）し、利益上位 10 人を earners として返す。cursor を進めて全対象チェーンを順に巡回する。
- 取引の送信・署名・鍵・ファイル操作はしない。使う外部 API は api.dexscreener.com のみ。

## 結論の見込み
- getLogs が取れないチェーン（polygon の method_not_supported、API キー必須のチェーンなど）で blocks_scanned が 0 から増える。
- 送信者の純増は「その tx 内の ERC-20 移動」だけなので、swap や清算の内部収益を完全には捉えないが、同一送信者が繰り返しプラスなら notes/earners に候補として上がり、u_earner_verify の verify 材料になる。
- 注意：count_24h は厳密な 24 時間窓ではなく「観測した tx 数の累積」であり、state の上限 400 人で古いものは利益下位から落ちる。厳密な 24h 集計は今後の修正で入れる。

## 前後で比べる指標
- 変更前：既存 scout（ds_scout_getlogs_fallback）の chains_ok 11・earners_count 1、取れないチェーン 7 つは blocks_scanned 0。
- 変更後：ds_scout_block_earners の chains_ok（>=3）、blocks_scanned（>=12）、receipts_read、earners_count（>=1）、est_net_usd の合計、positive の数、errors。
- 判定：24 時間後に notes/earners へ新規ファイルが増え、getLogs を断っていたチェーンの earner が 1 件以上載れば良い印。errors が 8 以上続く、または blocks_scanned 0 なら悪い印として修正する。

