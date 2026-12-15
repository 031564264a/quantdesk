# 判定 2026-12-16 02:20 JST（Opus・改善ループ）

ChatGPT 02:05 の判定（promote 0・demote 0、ds_ 8 単位 fix）は数字を確かめた（follow copyable 2→3、hemi-0xe54d5ed3 は verify で overstated のため採用保留＝妥当）。やり直さない。

## 漏斗（01:20 → 02:20）
- scout hits_24h 4,700→4,639。verify 累計 checked 711・plausible 25、最新回 30 件で plausible 0。
- follow：追跡 181→184、rows 5,408→5,502、copyable 2→3（sonic-0x63b7028a・bsc-0xb5a0ff46・hemi-0xe54d5ed3）、no_edge 70→71、unproven 109→110。
- 作り手：DeepSeek は 21:31 から止まったまま（P51、API 残高不足）。Codex は 01:57〜02:08 に skip 4（既存と重複）＝新規 0。

## 直したこと（2 件）
- **P56（新）liq_morpho_base**：試し打ちが 55 分で 2 ブロックしか進んでいなかった（8,824→8,826）。1 ブロックで全員を試算（1 人最大 60 回の eth_call）していたため。1 ブロック 4 秒の時間枠（残りは sim_deferred で次のブロックへ、長く試していない借り手から）、失敗の休み上限 640→3,600 秒。P54（他人の清算ログ）が測れなかった原因もこれ。テスト 6 passed。
- **P55 中継**：「eth_getLogs requires an API key」（swiftnodes）を提供元の都合のエラーに入れ、その提供元の eth_getLogs だけ 1 時間外す。cx_scroll_liquidator_mirror・cx_ink_liquidator_mirror が毎回これで失敗していた。テスト 5 passed。
- **P53 閉じる**：arb_cycle_polygon のまとまりの失敗 498/5,632（9%、前は周の 56%）で out of gas は解消。sim_ok 0/409,680 は損の一周（Error(string) 163,424）＝Polygon の 60 ルートに利益は無い、という市場の事実。

## 単位
| 単位 | 判定 | 前→今 |
|---|---|---|
| cx_eth_liquidator_unwind | fix | runs 8・機会 0・errors 5。「eth_getLogs block range exceeds 100 blocks」→ 25 ブロックずつ読む（Codex へ） |
| cx_scroll_liquidator_mirror | wait | runs 4・機会 0・errors 3（API key）。中継の修正後に再測定 |
| cx_ink_liquidator_mirror | wait | runs 44・機会 0・errors 6（API key）。同上 |
| cx_arbitrum_liquidator_mirror | wait | runs 22・機会 0・errors 2。相手 0x33de76a8 の清算の型を集めている |
| その他の cx_（17 本） | wait | 機会 0・positive 0。変化なし |
| ds_（8 本） | fix | ChatGPT 02:05 どおり（作り手停止のため変化なし） |
| liq_morpho_base | fix | 候補 5,982→6,269、sim_ok 0、blocks 8,824→8,826（P56） |
| arb_cycle_polygon | wait | sims 281,760→409,680、sim_ok 0（市場の事実、P53 閉じる） |
| fast_morpho_base・fast_aave_small | fix | ChatGPT どおり（won/tie 0） |

## Codex への指示
1. **cx_eth_liquidator_unwind**：eth_getLogs は 25 ブロックずつに分けて読む（提供元により 25／100 ブロック上限）。範囲エラーは分けて読み直し、errors に数えない。
2. 新規の清算単位は、u_liq_missed で 24h 3 件以上・利益プラスの清算 bot がいて、既存の cx_*_liquidator_mirror と呼び出し先が重ならない市場だけ。無ければ skip でよい（今の skip は妥当）。

## 本番化（1A に一番近い）
liq_morpho_base。足りないもの＝試算の成功（sim_ok 0）。P56 で回る速さを戻してから、他人が清算した借り手を見張れるか（P47・P54）を測る。

## オーナーの判断が要るもの
- P51：DeepSeek API の残高不足（HTTP 402）で作り手が 21:31 から止まっている。入金するか、作り手を Codex だけにするか。
- liq_morpho_base 本番 send の再起動（P47/P50/P54/P56 の修正を入れるため）。
