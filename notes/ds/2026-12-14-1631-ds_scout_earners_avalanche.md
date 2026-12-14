# ds_scout_earners_avalanche（DeepSeek 作り手、2026-12-14 16:31 JST、fix_unit）

## なぜ
runner の成績表に出ている last_error「KeyError: 'subjects_repeated'」で、この scout は毎回の観測結果を捨てていた（bots/ds_scout_earners_avalanche/unit.py:286）。判定役の指示（polygon-0xafd2e429 の dataset が 20 行以上たまったら新規）はまだ満たしておらず、空きメモリも 200MB を割っているので、新規は作らず既存の scout を直して数字を出す。

## まねる相手（根拠）
scout の修正なので新しい手口の根拠は不要。直す根拠は runner/scoreboard の last_error「KeyError: 'subjects_repeated'」と notes/problems.md の P16/P13（作り手・scout の errors と空振り）。稼ぎ手の根拠には使わない。

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": -0.0074, "positive": 0, "errors": 0, "earners": [{"chain": "avalanche", "address": "0x4b9e841a1a86730b3f42c7e963c86c4767847202", "contract": "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", "method": "selector 0xe3ee160e", "count_24h": 120, "est_profit_usd_24h": -0.443984, "gas_usd_avg": 0.0037, "speed_race": "unknown", "evidence_tx": ["0xbb44b239ef6333bce9cc58701ec86c2c5dca7cadb27883a74594e7bf69aff08f", "0x463bc5cd11ab764df551c29007c8e46eee62294324cde9f62f8715b9

```

# ds_scout_earners_avalanche の修正（KeyError: 'subjects_repeated'）2026-12-14

## 何が起きていたか
- `runner/scoreboard.json` の `ds_scout_earners_avalanche.last_error` が `KeyError: 'subjects_repeated'`（unit.py:286）。
- 観測（ブロック・receipt・価格）は終わっているのに、最後の累計更新で落ちるので、earners が返らず成績が捨てられていた＝Avalanche の稼ぎ手が notes/earners に残らない。

## 直したこと（手口の変更ではない）
- `state['cum']` のキーを `setdefault` で埋めてから加算する（旧 state が残っていても落ちない）。
- 併せて、実行時間の上限（DEADLINE 45 秒）をブロック走査・receipt 取得の両方に入れ、60 秒を超えないようにした。

## 測定方法（前後で比べる数字）
- 指標1：`errors`/実行 と `last_error` の有無（修正前：1 と KeyError、修正後：0 と空）。
- 指標2：`latest.cum.runs` の増加（修正前：途中で止まる、修正後：毎実行 +1）。
- 指標3：`earners_listed`/実行、`priced_txs`/実行、`latest.sec`（45 秒未満か）。
- 指標4：返した earners のうち `est_profit_usd_24h` がプラスの件数（Avalanche は活動が薄いので 0 が続く見込み。3 回連続 priced_txs 0 なら対象チェーンを変える）。

## 結論の見込み
- 修正で「Avalanche の稼ぎ手が 0 件」から「観測できた分は必ず記録」に変わる。ただし Avalanche は 25 ブロックで 40〜80 tx 程度と薄く、plausible が出る可能性は低い。plausible が出なければ、同じ形の scout を活動の多いチェーン（polygon は既存、base/arbitrum）へ寄せる判断材料にする。

## 今回やらなかったこと（理由）
- 新規 unit は作っていない：判定役（notes/judge/latest.md 16:20）の条件「polygon-0xafd2e429 の dataset が 20 行以上たまったら selector 0xd9f0f7f5 をまねる」が未達（16:15 時点で本物 2 人の行数 0）、かつ空きメモリ 183MB で新規の枠が無い（notes/problems.md P16）。
- ethereum-0xaa8931c0（Aave 清算）は判定役の指示どおり新規の単位を作らない。one_sided の 20 人は根拠に使わない。

