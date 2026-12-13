# Research gate report

> 合成データの結果は配管テストであり、エッジの証拠ではない。

## range_trap — FAIL → paper 不可

| gate | result | detail |
|---|---|---|
| 1 Mechanism | PASS | スイープ後レンジ内回帰したケースの8本後リターンが、同時間帯ランダムと有意差なし |
| 2 Execution | FAIL | base net -636.70 (n=128, E[R]=-0.248) / cost×2 net -942.06 E[R]=-0.366 |
| 3 Holdout | FAIL | 2 folds, combined net -263.78; 2026-02-15:-229.8(n=35); 2026-03-17:-33.9(n=33) |
| 4 Stability | FAIL | range_bars=19: E[R]=-0.256; range_bars=29: E[R]=-0.268; exit_after_bars=6: E[R]=-0.253; exit_after_bars=10: E[R]=-0.266 |
| 5 Luck | FAIL | block-bootstrap p95 DD 52.14% of sleeve (limit 6%), P(total>0)=0.00 |
| 6 Baseline | FAIL | strategy E[R]=-0.248 vs random mean -0.197 (runs=5) |
| 7 Timestamp | PASS | 20 signals recomputed on truncated data, mismatches 0 |
| 8 Paper | PASS | replay episodes 128 (need 30); live paper count is checked by the ladder |

## vwap_reclaim — FAIL → paper 不可

| gate | result | detail |
|---|---|---|
| 1 Mechanism | PASS | 買い越し条件の有無で回復後リターンに差がない |
| 2 Execution | FAIL | base net -1085.77 (n=208, E[R]=-0.308) / cost×2 net -1952.65 E[R]=-0.573 |
| 3 Holdout | FAIL | 2 folds, combined net -526.67; 2026-02-15:-275.2(n=51); 2026-03-17:-251.5(n=50) |
| 4 Stability | FAIL | exit_after_bars=10: E[R]=-0.320; exit_after_bars=14: E[R]=-0.302; target_r=1.2: E[R]=-0.291; target_r=1.8: E[R]=-0.304 |
| 5 Luck | FAIL | block-bootstrap p95 DD 64.94% of sleeve (limit 6%), P(total>0)=0.00 |
| 6 Baseline | FAIL | strategy E[R]=-0.308 vs random mean -0.277 (runs=5) |
| 7 Timestamp | PASS | 20 signals recomputed on truncated data, mismatches 0 |
| 8 Paper | PASS | replay episodes 208 (need 30); live paper count is checked by the ladder |

## basis_clip — FAIL → paper 不可

| gate | result | detail |
|---|---|---|
| 1 Mechanism | PASS | コスト超過の乖離が max_hold 以内に縮小する割合が50%未満 |
| 2 Execution | PASS | base net 194.55 (n=29, E[R]=0.329) / cost×2 net 34.57 E[R]=0.058 |
| 3 Holdout | PASS | 2 folds, combined net 97.71; 2026-02-15:57.6(n=9); 2026-03-17:40.1(n=6) |
| 4 Stability | PASS | entry_mult=1.2: E[R]=0.280; entry_mult=1.8: E[R]=0.378; max_hold_bars=58: E[R]=0.324; max_hold_bars=86: E[R]=0.329 |
| 5 Luck | PASS | block-bootstrap p95 DD 0.00% of sleeve (limit 6%), P(total>0)=1.00 |
| 6 Baseline | PASS | strategy E[R]=0.329 vs random mean -0.125 (runs=5) |
| 7 Timestamp | PASS | 20 signals recomputed on truncated data, mismatches 0 |
| 8 Paper | FAIL | replay episodes 29 (need 30); live paper count is checked by the ladder |

## pair_spread — FAIL → paper 不可

| gate | result | detail |
|---|---|---|
| 1 Mechanism | PASS | ホールドアウトで残差の半減期が24本を超える |
| 2 Execution | PASS | base net 262.21 (n=22, E[R]=0.528) / cost×2 net 104.08 E[R]=0.219 |
| 3 Holdout | PASS | 2 folds, combined net 160.23; 2026-02-15:121.4(n=8); 2026-03-17:38.8(n=7) |
| 4 Stability | PASS | z_entry=1.6: E[R]=0.382; z_entry=2.4: E[R]=nan; exit_after_bars=19: E[R]=0.527; exit_after_bars=29: E[R]=0.566 |
| 5 Luck | PASS | block-bootstrap p95 DD 2.54% of sleeve (limit 6%), P(total>0)=1.00 |
| 6 Baseline | PASS | strategy E[R]=0.528 vs random mean -0.216 (runs=5) |
| 7 Timestamp | PASS | 20 signals recomputed on truncated data, mismatches 0 |
| 8 Paper | FAIL | replay episodes 22 (need 30); live paper count is checked by the ladder |

## flush_recovery — FAIL → paper 不可

| gate | result | detail |
|---|---|---|
| 1 Mechanism | PASS | 清算スパイク後、清算前安値回復ケースの10分後リターンがゼロと区別できない |
| 2 Execution | FAIL | base net -54.27 (n=25, E[R]=-0.134) / cost×2 net -146.80 E[R]=-0.345 |
| 3 Holdout | FAIL | 2 folds, combined net -61.93; 2026-02-15:-46.3(n=9); 2026-03-17:-15.6(n=5) |
| 4 Stability | FAIL | liq_pct=0.94: E[R]=-0.201; liq_pct=0.96: E[R]=-0.236; reclaim_window=12: E[R]=0.045; reclaim_window=18: E[R]=-0.166 |
| 5 Luck | FAIL | block-bootstrap p95 DD 7.26% of sleeve (limit 6%), P(total>0)=0.05 |
| 6 Baseline | PASS | strategy E[R]=-0.134 vs random mean -0.265 (runs=5) |
| 7 Timestamp | PASS | 20 signals recomputed on truncated data, mismatches 0 |
| 8 Paper | FAIL | replay episodes 25 (need 30); live paper count is checked by the ladder |
