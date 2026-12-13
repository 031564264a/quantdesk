# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 07:01 JST、fix_unit）

## なぜ
Opus 06:25 の fix 指示 1〜3 に沿って、自分が作った scout（Aave v3 の清算を research レーンで読む）を直す。getLogs の失敗を握り潰さず logs_errors にチェーン別の理由を残し、チェーンごとの最後のブロックと清算イベントを state に積み上げて「24h 実数」を出し、粗利は担保評価額−返済額の未確認値として扱う。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に調査対象を書く：Aave v3 Pool（arbitrum/optimism 0x794a61358D6845594F94dc1DB02A252b5b4814aD、base 0xA238Dd80C259a72e81d7e4664a9801593F98d1c5）の LiquidationCall（topic0 0xe413a321…5286）の liquidator。既存の根拠ノートは notes/earners/polygon-0x705dfa3a.md（Aave v3 Polygon の清算、1 位でも 19%）と notes/earners/hyperevm-0x7a0ea1f7.md（HyperLend の清算、tx.to 1 位が 62%）。

## 試運転の結果
```
{"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "scanned": {"arbitrum": 533058940, "optimism": 160800264, "base": 70044650}, "logs_errors": {"arbitrum": "getLogs 533052940-533054939: RuntimeError: {'code': -32602, 'message': 'Archive requests require a personal token. Get one at: https://www.allnodes.com/publicnode'}"}, "window_hours": {"arbitrum": 0.4, "optimism": 3.3, "base": 3.3}, "events_24h": 0, "liquidators_24h": 0, "earners": [], "note": "est_profit_usd_24h \u306f\u62

```

# ds_scout_l2_liq_aave の修正（2026-12-14 06:40 JST、Opus 06:25 の fix 指示 1〜3）

## 何を直したか
1. **失敗を隠さない**：`getLogs` を `except: pass` で捨てていたのをやめ、`logs_errors[chain]` に「どの範囲で・何の例外か」を残す。
   戻り値の `errors` は失敗したチェーン数。0 件が「清算が無い」のか「中継が 413 で返した」のか切り分けられるようになった。
2. **窓を伸ばす（外挿しない）**：チェーンごとの次の読み出しブロック `cur[chain]` を state に保存し、毎回その続きから読む。
   清算イベントは state に積み上げて 24h より古いものを捨てる。`count_24h` は積み上げた実数のみ。
   初回は 3 チャンク（CHUNK<=2000）だけ過去に遡り、以後は前進。1 回の step は 60 秒に収めるため、
   遡りは複数回に分けて行う（`window_hours` を返すので、どこまで貯まったかが数字で分かる）。
   413 などで読めない時はそのチェーンの CHUNK を半分（最小 250）にして次の回に再試行する。
3. **粗利は未確認と明示**：`est_profit_usd_24h = Σ(担保数量×価格 − 返済数量×価格)`。売却の滑り（Quoter）と
   フラッシュローン手数料は含まないので、earners の各要素に `unconfirmed: true` を付け、戻り値の `note` にも書いた。
   単位を作る前に、上位アドレスの `evidence_tx` を 1 件ずつ receipt と突き合わせる（Opus の指示 3）。

## 仮説
- Aave v3 の清算は急落時にまとまって出て、同じ清算者が同じ日に複数回・同じ市場を分けて撃つ（notes/earners/polygon-0x705dfa3a.md、
  notes/earners/hyperevm-0x7a0ea1f7.md の「部分清算を複数者で分け合う」形）。
- L2（Arbitrum・Base・Optimism）はガスが数セントなので、1 回のボーナスが 0.2〜1 ドルでも成り立つ余地がある。
- ただし速さ勝負（同一ブロック内の先着）なら作らない。`speed_race` は同じ ±1 ブロックに別の清算者がいたかで「yes/unknown」を出す。

## 測定方法
- 対象イベント：Aave v3 Pool の `LiquidationCall`（topic0 0xe413a321…5286）。`liquidator` は data の 3 語目。
- 1 回の利益：`liquidatedCollateralAmount × 担保価格 − debtToCover × 返済トークン価格`（価格は coins.llama.fi、
  数量の小数桁も同レスポンスの decimals を使う）。
- ガス代：`eth_getTransactionReceipt` の gasUsed × effectiveGasPrice × WETH 価格（3 チェーンともネイティブは ETH）。
- 呼び出し先：`eth_getTransactionByHash` の `to`。
- 1 回の追加取得は予算制（block timestamp 10 件・tx/receipt 8 件）で、40 秒の締め切りを超えそうなら次回に回す。

## 結論の見込み
- 平常時は events_24h が 0〜数件（失敗ではない）。急落の日に 20 件以上出れば、earners の上位 1〜2 件で
  「同じアドレスが 3 回以上・利益 5 ドル以上・ガス 0.2 ドル未満」を満たす見込み。
- 満たさない場合（全件が速さ勝負・ガス負け）は、Aave の清算をまねる単位を作らない判断の根拠になる。

## 前後で比べる指標
| 指標 | 変更前（06:01 版・runs 2） | 変更後の見方 |
|---|---|---|
| scanned | {arbitrum:0, base:0, optimism:0}（読み出し範囲が空振り） | 各チェーンの head。0 なら中継の失敗 |
| logs_errors | 無し（握り潰し） | 空のチェーン数。413 なら CHUNK が自動で縮む |
| events_24h | 外挿・その場の窓だけ | state に積んだ実数 |
| window_hours | 無し | Arbitrum で 24 に近づくまでの進み具合 |
| earners | 0 件 | count_24h / est_profit_usd_24h / gas_usd_avg / speed_race |

## state.json の PermissionError について
取り込み直後に qdbot が `bots/ds_*/state.json` を書けない件は基盤（deploy/qd-sync.sh の chmod）で直った（Opus 06:25）。
単位側はファイルを触らない（state は runner が書く）。念のため、この単位は state に残す量を 24h 分に切り詰めて肥大を防ぐ。
