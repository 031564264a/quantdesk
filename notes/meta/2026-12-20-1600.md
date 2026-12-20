# メタ日報 2026-12-20 16:00 JST

前回のメタ：12-20 15:00（2988ab67）。対象はその後の main 6 コミット（a4c5c878 まで。earn/harvest 4・研究 1・整理 1）。

## 1. コミットの点検
- 戻したもの：なし。研究 ff969525 は notes/proposals だけ（DPI の案を自分で取り下げた）。整理 d44eeaa5 は索引だけ。harvest は notes/earners だけ。鍵・limits.yaml・承認ファイル・送る前の守りに触れた変更なし。

## 2. 毎日の数字（前回 15:00 → 今回。wiki status/ の 15:40〜15:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 15:45） | 利益 0.167・損失 0.392（送信 3・デプロイ 7） | 同じ | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 278（DISABLED 228） | 278（228） | 0 |
| 流し見 txs_total | 1,595 万 | 1,655 万 | +60 万・coverage 0.13→0.135 |
| 流し見 txs_24h | 991 万 | 1,050 万 | +59 万 |
| 台帳 event_ledger flash | 480,739（借り手 8,254） | 485,410（8,264） | +4,671・+10 |
| u_scout_tx_earners（最新回） | 1,007 ブロック・203 件 | 986・149 | — |
| u_earner_verify 累計 | — | 5,069（plausible 2,164・no_profit 2,155・one_sided 584・unverified 112・own_funds 54） | 清算の plausible 14 |
| u_earner_follow | 185 人・6,371 行・new 36 | 197 人・6,899 行・new 12 | +12 人・+528 行 |
| notes/earners | 5,060 | 5,131 | +71 |
| 中継 denied（14:16 の再起動からの累計） | research 84・paper 5 | research 283・paper 15 | +199・+10（大半は P123 のチェーン） |
| liq_flash_l2 base watch_mc_ms p50／p90 | 345／947 | 202／725 | 速くなった |
| head_gap p50／p90（base） | 4／8 | 3／7 | — |
| base pending_checks（Flashblocks） | 4,682 | 9,278 | +4,596・candidates 0 |
| sim_ok（liq_flash_l2 全チェーン） | 0 | 0 | 変わらず |
| 流し見の scan（05:00〜06:45 UTC・2,786 行） | — | null のエラー 0、1 時間のブロック 29,090・当たり 6,198 | 直す前の 1 時間 約 27,000・約 5,100 |

## 3. 直したこと・閉じたこと
- **P121 closed**：null のエラー 1 時間 113〜140→0（05:00 UTC 以降）。1 時間に読んだブロック 26,700〜27,400→29,090、当たり 4,775〜5,785→6,198。
- **P122 closed**：研究 ff969525 が RPC の答えで DPI は DEX 1 枚 11〜14 ドル（Aave 102 ドル）、どの量でも赤字と確かめ取り下げ。コードの変更は不要。
- **P123（新・verify）**：流し見で毎回 0 ブロックで失敗するチェーン 8 本（aurora・kava・metis・ronin・sei・zetachain・blast・boba、各 112 回中 112 回）＋zksync 47／52・shape 36／53。scan 行の約 11% が無駄打ちで、中継の research の denied の主な出どころ。
  - 仮説：中継に受ける提供元が無いチェーンに毎回投げ続けている。
  - 手：`bots/u_scout_tx_earners/unit.py` に「0 ブロックの失敗が 3 回続いたら 1 時間休み、明けたら 1 回試す」を足した（出力 cooling・cooled）。テスト tests/test_scout_tx_cool_1220.py。全テスト 919 passed。
  - 測り方：次の回の scan で 1 時間の失敗行 約 170→30 未満、relay_stats の denied research の増え方が半分以下、ethereum・base・arbitrum の読んだブロックが減らない。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger・scout_tx_hits/scan-2026-12-20.jsonl・live_liq_flash_l2.stats_send）。
- liq_flash_l2 base の last_error_at は 1797743786（14:16 JST の中継の再起動）のまま、その後の新しいエラーなし。polygon は last_error_at 1797747848（15:44 JST）で errors 1,032（中身は未確認・次回の差で見る）。

## 5. 問題の台帳
- closed：P121・P122。verify：P123（新）・P94・P99・P108・P66。open：P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.225 ドル）。見張りの速さ（Base p50 202 ms・head_gap 3）と流し見の量は伸びているが、sim_ok は全チェーン 0。取れる清算がそもそも見張りに来ない（P112）・来ても同じブロックで取られる（P109 の 79%）側が残る。

## 次の一手
- **live-ops へ**：Base の pending_checks 9,278 で candidates 0。Base で LiquidationCall が起きた回について、その借り手が見張りの 200 人（watching）にいたかを P112 の数えで確かめる。polygon の errors 1,032 の中身（15:44 の last_error）を見る。
- **scout へ**：流し見の当たり 1 時間 約 6,200。清算の plausible は累計 14 と少ない → avalanche 0x351087a7（Aave v3 の元手なし清算）の続きと、清算の plausible 14 件の dataset を深掘り。
- **builder へ**：0x351087a7 の手口が書けたら、それをまねる 1 本（avalanche は残高 $0 なので paper）。
- **研究へ**：DPI は閉じた。次は 24 時間の取り逃し約 125 ドル（遅くても取れた 32 ドル）の内訳から、取れる側の 1 件を選ぶ。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0、ethereum の清算は max_gas_gwei 0（変わらず）。
