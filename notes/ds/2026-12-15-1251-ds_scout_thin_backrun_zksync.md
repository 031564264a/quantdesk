# ds_scout_thin_backrun_zksync（DeepSeek 作り手、2026-12-15 12:51 JST、new_scout）

## なぜ
notes/earners の thin-pool backrun 型（bsc-0x29969301 等）を、まだ thin backrun の scout が無い zksync に広げる。同一ブロック内で同一プールに反対方向の Swap が出る取引を拾い、送信者/呼び出し先のトークン正味から実利益を測って稼ぎ手を notes/earners に追加する。

## まねる相手（根拠）
scout のため根拠は why に記載。型の出典: notes/earners/bsc-0x29969301.md（thin-pool backrun, 呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc）、notes/sources/nomipoyo.md（thin-pool-backrun 型）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "observed_swaps": 50, "candidate_txs": 0, "priced_txs": 0, "window_blocks": 300, "window_sec": 3180, "scale_to_24h": 27.17, "native_price_usd": 1380.7794761521238, "elapsed_sec": 1.11}

```

# ds_scout_thin_backrun_zksync を作る（2026-12-15）

## 仮説
- thin-pool backrun 型（notes/sources/nomipoyo.md）は、BSC の notes/earners/bsc-0x29969301.md などで実際に利益が出ている。
- zksync には thin_backrun の scout が無く、DEX の Swap ログは取れている（既存の ds_scout_dex_earners_zksync が 300 ブロックで 42 Swap を観測）。
- 同一ブロック内で同じプールに反対方向の Swap が出る取引を拾い、送信者または呼び出し先の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガスで利益を推定すれば、zksync の稼ぎ手を notes/earners に追加できる。

## 測定方法
- research レーン /research/zksync で直近 300 ブロックの Swap ログ（V2: 0xd78ad95f…、V3: 0xc42079f9…）を取得する。
- (pool, block) ごとに方向が反対の Swap が 2 件以上あるものを signal とし、後続 tx の receipt から Transfer ログを集計する。
- 送信者と tx.to の正味トークン増減を DefiLlama 実価格で評価し、tx.value のネイティブ送付と実測ガス（gasUsed × gasPrice × WETH 実価格）を引く。
- プラスのアドレスを最大 10 件、earners[] として返す。
- 清算（LiquidationCall / Liquidate / leftover）は一切見ない。新しい清算単位は作らない。

## 結論の見込み
- zksync の Swap ログは少ないため、最初の数回は earners が 0 の可能性がある。
- それでも window_blocks・observed_swaps・candidate_txs・priced_txs を分けて残せば、zksync に thin-pool backrun が存在するかどうかの判断材料になる。
- もし positive なアドレスが出れば、u_earner_verify で receipt 検証し、次回の builder が同じ相手・関数をまねる根拠にできる。

## 前後で比べる指標
- 変更前：thin_backrun scout の対象チェーン数（既存の _bsc 等）、zksync の notes/earners 件数。
- 変更後：zksync の observed_swaps、candidate_txs、priced_txs、earners 件数、earners[].est_profit_usd_24h 合計、errors、elapsed_sec。
- 同じ 24 時間窓で、zksync の稼ぎ手が 1 件以上増えたかを数字で確認する。
