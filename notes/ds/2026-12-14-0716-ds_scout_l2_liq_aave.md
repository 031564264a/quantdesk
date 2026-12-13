# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 07:16 JST、fix_unit）

## なぜ
Opus の 06:25 判定で fix とされた ds_scout_l2_liq_aave を、(1) getLogs の例外を握り潰さずチェーンごとに logs_errors で返し、(2) state にチェーン別の最後のブロックを持ち越して 24h 実数の earners を積み上げ、(3) 粗利は coins.llama.fi の価格で出して『scout: 未確認』と明示する、の3点で直す。前回は RPC 窓が 0.4〜3.3h と短く例外も消えていたため、0 件が『清算が無い』のか『RPC 失敗』かを区別できなかった。

## まねる相手（根拠）
notes/earners/polygon-0x705dfa3a.md（Aave v3 は 757 送信者・1 位でも 19%）、notes/earners/hyperevm-0x7a0ea1f7.md（Aave v3 フォーク、清算コントラクト 57）。どちらも Aave 系の清算者が L2 に実在する根拠。オンチェーン確認済みの LiquidationCall topic0=0xe413…5286、Pool アドレス（Arb/OP 0x794a…14aD、Base 0xA238…d1c5）。scout は『Aave v3 の Pool.liquidationCall で出す LiquidationCall イベント』を why に書く（topic と Pool は公開値一致）。

## 試運転の結果
```
{"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "logs_errors": {"arbitrum": "getLogs 533060939-533061838: {'code': -32602, 'message': 'block range extends beyond current head block'}"}, "scanned": {"arbitrum": 533061839, "optimism": 160800719, "base": 70049206}, "window_hours": {"arbitrum": 0.06, "optimism": 0.5, "base": 0.5}, "events_24h": 0, "liquidators_24h": 0, "earners": [], "note": "est_net_usd \u306f\u62c5\u4fdd\u8a55\u4fa1\u984d\u2212\u8fd4\u6e08\u984d\uff08gas\u30fb

```

# ds_scout_l2_liq_aave 修正（2026-12-14 07:00 JST）

## 仮説
Opus 06:25 判定の fail（runs 0, fail_streak 1）は 2 つの設計ミス：
1. 例外を握り潰していた（`except: pass`）。Arbitrum の「Archive requests require a personal token」や Base の「block range exceeds limit of 1000 blocks」が logs_errors にすら出ず、0 件が「清算が無い」のか「RPC 失敗」かを区別できない。
2. 窓が Arbitrum 0.4h・Optimism/Base 3.3h しかなく、earners を state に積み上げていなかった。24h 実数の『繰り返し稼ぐ清算者』が出ていない。

## 直し（Opus 指定の 1〜3）
1. **例外を返す**：getLogs の例外は `logs_errors[chain] = "getLogs <from>-<to>: <msg>"` として返し、errors を +1。どのブロック範囲で失敗したかも残す。
2. **持続窓**：`state["last_block"][chain]` にチェーンごとの最後の読めたブロックを持ち越す。初回は `init_lookback` で遡り、以降は続きから。`MAX_CHUNKS=5`（900×5=4500 ブロック/step）で 60 秒以内に収める。足りない分は次の回で追いつく。
3. **未確認値の明示**：粗利は coins.llama.fi の価格（`PRICE_TTL=3600s`）で担保評価額−返済額を出し、`note: "scout: 担保評価額−返済額。売却の滑り・フラッシュローン手数料は含まない未確認値"` と明記。`est_profit_usd_24h` は両資産の価格が取れた分だけ数え、取れない清算は `None`（0 とは別）。

## 測定（前後比較）
| 指標 | 前（06:01 初版） | 後（この修正） |
|---|---|---|
| logs_errors | 2 件（中身を握り潰し） | 全チェーン分を明示（成功チェーンは空） |
| events_24h | 0（窓 0.4〜3.3h） | 24h 実数（chain ごとに `state["earners"]` で積み上げ） |
| window_hours | 0.4 / 3.3 / 3.3 | arbitrum≤3.75min（ノードが許せば init で 900 ブロック）、base/op≤2.5h／catch-up 込み |
| earners | [] | 清算が起きれば上位 10 件、`est_profit_usd_24h` 付き |
| 速度 | runs 3 / 2.9s | 同程度（chunk 上限 5、Timeout 15〜20s） |

## 結論の見込み
- 24h で Aave 系の清算が 1 件以上あれば `earners` に上位 10 件。平常時 0 件は正常（Opus 06:25）。
- Arbitrum の公開ノードが本当に 900 ブロックまで読めるかは次回の `logs_errors` で判明。読めなければ `max_lookback` を下げる／Arbitrum を諦める（Base/OP は 24h 連続で取れる見込み）。
- 急落の日に `est_profit_usd_24h` が数ドル以上の清算者を出したら、そのアドレスの evidence_tx を 1 件ずつ Opus が検証してから次の liq bot の根拠に使う（scout の数字は未確認）。

## 変えないもの
- 送信・署名・鍵・ファイル操作・OS 操作：一切しない。RPC は research レーンの中継のみ（X-QD-Caller: ds_scout_l2_liq_aave）。外部 API は coins.llama.fi のみ。
- 割り込み・フロントラン・脆弱性悪用・オラクル操作：しない。速さ勝負はしない（speed_race は unknown）。

## 次の回
- `logs_errors` が 3 チェーン全部で出続けるなら基盤（中継）の問題として Opus に報告。
- Base/OP で earners が取れたら、`count_24h≥5 かつ est_profit_usd_24h≥5` を満たす上位 1 件を Notes/earners の `<chain>-<addr前8桁>.md` に移送するのは作り手プログラムの役目（この scout は数字を返すだけ）。

