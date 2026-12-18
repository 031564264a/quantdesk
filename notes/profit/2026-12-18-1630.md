# 利益ゼロの原因分析 2026-12-18 16:30 JST（profit-fix 1 回目）

## 流れ（wiki status/ の 15:49 版、live_now 16:03）
| 段 | 本番 liq_flash_l2（send・dryrun 計） | fb_liq_moonwell_base（本番の依頼元、契約 0xee1ad43f デプロイ済み） |
|---|---|---|
| 機会（候補） | Arb 3,637＋8,314・Poly 2,873＋2,675・Base 0 | 1,187（9 時間で +4 だけ） |
| 試算成功 | 0 | 1 回（0.0468 ドル） |
| 送信・着地 | 0 | 0（ai_exec sent []） |
| 利益 | pnl 合計 +0.13（morpho_hold_base の 1 回だけ）・損 0.03 | 0 |

## 仮説
liq_flash_l2 の候補何千件は「誰も清算しない残りもの」（Arb EURS 借り・担保 0 の不良債権、Poly DPI 担保）を何度も数えているだけ。
u_liq_missed の 24h：liq_flash_l2 の市場の本物の清算は aave_arbitrum 4（0.99 ドル、same_block 2・0s+ 2）・aave_polygon 1（1.5、same_block）・aave_base 1（0.06）だけ＝取れる額が小さく、速さで負ける。
**遅くても取れた額（slow_catchable）の 24h の合計はほぼ Base の Moonwell**：comp2_base_0x628ff6 28.79 ドル・comp2_base_0xedc817 10.93 ドル（合計 39.7 ドル）。
fb_liq_moonwell_base はここを狙う単位で、デプロイ済みなのに送信 0。

## 測定（fb_liq_moonwell_base の累計、wiki の履歴から約 9 時間）
| 指標 | 9 時間前 | 今 |
|---|---|---|
| opportunities | 1,183 | 1,187 |
| dust_skipped | 2,410 | 2,955 |
| price_unreliable | 11 | 181 |
| sim_revert_protocol | 1,161 | 1,165（RedeemFailed:14＝現金不足 が 4 市場で 1,152） |
| race | lost 36 | lost 39・unknown 240 |

07:20 の手当て（返済を担保の市場の現金までに抑える）で取り消しは止まったが、現金がほぼ無い担保の市場では返済が 0.5 ドル未満になり「塵」として **6 時間** 飛ばしていた。
現金はブロックごとに動く。他者は現金が戻った間に取っている（0xceb3fe7e：Morpho のフラッシュ→cbBTC を引き出し→v3 で USDC、+10.93 ドル、>=60s＝遅くても取れた）。
もう 1 件（0xb8bca973、+28.69）はフラッシュも交換も無い＝押収した mToken を持ち続ける形（自己資金）。

## 原因（1 つに絞る）
Moonwell の単位が「現金不足で塵」になった借り手を、借り手が小さいときと同じく 6 時間見ない。

## 直したこと（1 件）
bots/fb_liq_moonwell_base/unit.py：pick_pair が cash_capped（返済が現金で抑えられたか）を返す。現金不足の塵は cash_wait に（担保の市場・その時の現金）を残し、
毎回（30 秒ごと）その市場の getCash を 1 回の multicall で読み、MIN_REPAY_USD（0.5 ドル）分以上戻ったら飛ばすのをやめて同じ回で試算する。
stats に cash_waiting・cash_released。テスト 1 本追加（全体 642 passed）。送信の判断・契約・上限は変えていない。

RPC の依頼：requests/rpc/profit-20261218-1630-moonwell-cash.json（4 担保市場と 2 借入市場の getCash、他者の 2 取引の受領書）。

## 次の回に確かめる数字（前→目標）
- fb_liq_moonwell_base の opportunities の増え（前 9 時間で +4 → 1 時間で +10 以上）
- cash_released（0 → 1 以上）、sim_ok・positive（前 1）、race の lost_race の増え方
- RPC の答え：担保市場の現金がほぼ 0 か（0 なら「持ち続ける形」の提案 notes/proposals/2026-12-18-moonwell-hold-base.md の判断材料）

## オーナーの判断が要るもの
- 押収した mToken を持ち続ける形（0xb8bca973 をまねる、自己資金）は資金が要る → notes/proposals/2026-12-18-moonwell-hold-base.md に提案だけ。
