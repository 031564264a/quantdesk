# ds_thin_backrun_polygon（DeepSeek 作り手、2026-12-15 12:14 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 指示5）が ds_thin_backrun_polygon・ds_thin_backrun_bsc_memepools から不適格な根拠 bsc-0x306cd1b6（net -107.44 USD、priced 19/150、edge unproven）と no_edge の avalanche-0xcf4a86b7 を外すよう指示したため。模倣成績の計上を止め、Polygon の確定ブロックで薄いプール歪み直後の反対方向 Swap を観測して race・detect_block・winner_block・順番だけを記録する計測専用に直す。

## まねる相手（根拠）
有効な根拠なし（旧根拠を除外）：bsc-0x306cd1b6 は u_earner_follow/notes で net_sum_usd -107.44・priced_txs 19/150・edge unproven、avalanche-0xcf4a86b7 は no_edge。notes/judge/latest.md 指示5。模倣ではなく確定ブロックの観測のみ。

## 試運転の結果
```
{"errors": 6, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "latest": {"block": 99065973, "eval_end": 99065969, "start_block": 99065770, "window_blocks": 204, "skipped_blocks": 0, "logs": 643, "swaps": 642, "reversal_pairs": 277, "candidates": 270, "pools_checked": 1, "reserve_calls": 30, "reserves_missing": 30, "confirmed_backruns": 0, "race_won": 0, "race_lost": 0, "race_unknown": 0, "events": [], "imitation_counted": false, "not_counted_reason": "\u9069\u683c\u306a\u6839\u62e0\u306a\

```

# ds_thin_backrun_polygon の修正（2026-12-15、judge 指示5）

## 仮説
- Polygon の V2 プールで、1 回の Swap がプール残高に対して 1% 以上の価格影響（歪み）を与え、同じブロック〜4 ブロック以内に同じプールで反対方向の Swap（バックラン）が確定している事例が観測できる。
- バックランが歪みと同じブロックなら、こちらは end-of-block の観測なので先に出せない（race=lost）。次のブロックなら同ブロック競争で不明（unknown）。2 ブロック以上後なら先に出せた見込み（won）。

## 修正前 → 修正後
- 修正前：有効な根拠として bsc-0x306cd1b6（u_earner_follow: net_sum_usd -107.44、priced 19/150、edge unproven）と avalanche-0xcf4a86b7（no_edge）を計上に使っていた。
- 修正後：両方を根拠から外し、模倣成績の計上を停止（est_net_usd=0.0、positive=0）。確定済みブロックの観測だけを opportunities として数え、race（won/lost/unknown）と detect_block / winner_block / logIndex（順番）を残す。

## 測定方法
- 中継の paper/polygon で確定ブロック head-1 までを読み、V2 Swap（topic0 0xd78ad95f…）を直近最大 200 ブロック分取得（範囲エラーは 50 ブロック以下に分割）。
- 同一プールで 4 ブロック以内に反対方向の Swap がある歪みを候補にし、歪みブロックの前ブロックの getReserves から impact = amountIn/(reserveIn+amountIn) を計算。1% 以上だけを採用（getReserves が取れないものは reserves_missing として除外）。
- 歪みと逆方向 Swap のブロック差で race を分類：0=lost、1=unknown、2 以上=won。歪み側の logIndex と勝者側の logIndex を記録。

## 結論の見込み
- 薄いプールが多い Polygon では、歪み→逆方向 Swap の同一ブロック事例が出る見込み。won が付く事例があるかを数字で確認する。won がほぼ 0 なら、この型は Polygon では end-of-block 観測では取れない（先に出せない）と判断する材料になる。

## 前後で比べる指標
- opportunities（confirmed_backruns）：修正前は不適格根拠で計上 → 修正後は確定観測のみ。
- est_net_usd：修正前 est 計上 → 修正後 0.0（計上停止）。
- race_won / race_lost / race_unknown、gap_blocks の分布。
- errors・logs・swaps・reversal_pairs・reserves_missing・elapsed_sec（ランタイム 60 秒以内か）。
- 同じ除去が要る ds_thin_backrun_bsc_memepools（不適格根拠 2 件の除去）は次回の fix 候補として残す。
