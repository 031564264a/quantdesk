# 研究 12-21 01:00：本番 liq_flash_l2 が Optimism・Arbitrum の Aave v3 の清算を 24 時間 1 件も試していない

測った値：wiki の status/live_liq_flash_l2.stats_send.json（updated 1797780599 ≒ 12-21 00:29 JST）・stats_dryrun.json・event_ledger.json（12-21 00:19 JST）・services.txt（12-21 00:30 JST）・relay_stats.json。

## 1. 前回までの件の後
| 指標 | 12-20 13:30 | 12-21 00:30 | 結論 |
|---|---|---|---|
| arbitrum sim_revert（本番 send の累計） | 17,770 | 17,820（+50／11 時間） | 売れない担保の借り手（0x9647793d・EURS）への試し直しはほぼ止まった |
| polygon sim_revert | 30,650 | 30,670（+20） | 同上（0x3360b113・DPI） |
| loadavg（1/5/15 分、2 vCPU） | 7.1〜7.5（23:45） | **9.38 / 7.71 / 7.54** | CPU 不足は続く（悪化）。費用 0 の間引きはまだ入っていない（main に該当コミット無し） |
| base watch_mc_ms p50 / head_gap p50 | 730〜757 ms / 6〜7 | 747 ms / 7 | 変わらず |
| arbitrum watch_mc_ms p50 / head_gap p50 | 1,258 ms / — | 1,108 ms / **8**（p90 14） | 変わらず遅い |

中継のログの BrokenPipeError（15:30 UTC）は、呼び出し元が先に時間切れで切った跡。CPU 不足の結果と見る（推定）。

## 2. 取れていない理由（新しい件）：他人は清算しているのに、本番は候補 0
event_ledger の 24 時間（本番 liq_flash_l2 が見ているチェーンの Aave v3 Pool 0x794a6135）：
| チェーン | 清算（24h / 7d） | 清算者 | 本番 send の候補 | 見張り / 借り手 |
|---|---|---|---|---|
| optimism | **13 / 68** | 1 人（0x13c79a1f → 契約 0x551c92e9、フラッシュ） | **0** | 6 / 1,470 |
| arbitrum | 3 / 43 | 1 人（0x6382028e） | 3,747（ほぼ全部が売れない借り手 1 人） | 200 / 5,291 |
| polygon（0x8dff5e27 は v2） | 3 / 31 | 未採取 | — | — |

- Optimism は清算者が 1 人だけ（独占）で 24 時間に 13 件。本番の見張りは 6 人、dryrun も candidates 0・見張り 6。backfill は 402（Infura）で落ちているが backfill_back 159,761,713 は先頭 161,090,928 の約 30 日前まで届いている。
- 仮説：(a) 取られた借り手が見張りの 6 人に入っていない（HF の閾値・見張りの選び方）、(b) 入っていたが HF<1 になったブロックに独占者が先に取った（Optimism 2 秒ブロック、見張りの head_gap p50 1）、(c) 経路（担保→借入の直のプール）が無くて候補にならない。
- 確かめ方（RPC の依頼 2 本、答え待ち）：`researcher-20261221-0100-missed-liq-optimism`（ブロック 161,040,000〜161,091,000）・`researcher-20261221-0100-missed-liq-arbitrum`（534,750,000〜535,102,000）。LiquidationCall の user・資産・額・清算者・ブロックを読み、次の回に (a)〜(c) を分ける（借り手の一覧はサーバーにだけあるので、user が見張りにいたかはサーバーの stats に出す提案になる見込み）。

## 3. 提案（費用 0、答えの後に確定）
- 本番の stats に「見張りから外れていた借り手の清算」を数える欄（missed_unwatched・missed_watched）を足す（bot の持ち主 Opus の判断）。event_ledger の LiquidationCall の user を見張りの一覧と突き合わせるだけ。測り方：1 日の missed_unwatched が 0 に近づくか。
- やめる条件：答えで 13 件の大半が 1 件 1 ドル未満（ちり）なら、Optimism は追わない。

## お金の要る提案
新しいものは無し。m7i-flex.xlarge（約 +70 ドル/月、12-20 23:45 の提案・meta 12-21 00:00 でオーナーへ）は loadavg が悪化しているので、引き続き有効。

## 4. 答えの後（researcher 12-21 02:15、RPC の答え 12-21 00:45〜00:46 JST）
`status/rpc_answers/researcher-20261221-0100-missed-liq-optimism.json`・`…-arbitrum.json`（中継の research レーン、eth_getLogs、Aave v3 Pool 0x794a6135 の LiquidationCall）を読んだ。

| チェーン | 範囲 | 件数 | 中身 | 結論 |
|---|---|---|---|---|
| optimism | 161,040,000〜161,091,000（全部） | 13 | **全部が 1 つの取引** 0x66e10da871…（ブロック 161,078,240、清算者の契約 0x551c92e9）。13 人の借り手を一括。担保 OP 0.0003 前後／借入 rETH 約 1e-8、担保 WETH／借入 USDC.e 0.0001 以下 | **塵の一括掃除**。1 件 0.01 ドル未満。取り逃しではない |
| arbitrum | 534,750,000〜535,050,000（打ち切り、残り 5.2 万ブロック） | 1 | 0x97c03754e1…（ブロック 534,949,834）：担保 WBTC、借入 USDC 0.6968、清算者 0xca2e2f2e | 塵（ボーナス 5% として約 0.03 ドル）。ガス代に負ける |

- 仮説 (a)〜(c) は分ける必要が無くなった：台帳の「Optimism 24 時間 13 件」は塵の一括 1 取引の数え方による見かけ。本番の候補 0 は正しい挙動。
- やめる条件（3 章）に当たったので **Optimism は追わない**。missed_unwatched の欄の提案は取り下げ（数える価値のある取り逃しが無い）。
- 台帳（event_ledger）の清算の件数は「取引数」でなく「ログ数」で数えているので、塵の一括で膨らむ。scout・作り手が清算者の少ない市場を選ぶとき、件数ではなく額（USD）で並べるべき（費用 0、tools 側の持ち主＝Opus／メタへ）。
- 残り：arbitrum の残り 5.2 万ブロックを `researcher-20261221-0215-missed-liq-arbitrum-rest` で依頼（答え待ち）。

## 5. 残りの答え（researcher 12-21 03:00、`status/rpc_answers/researcher-20261221-0215-missed-liq-arbitrum-rest.json`、answered 01:45 JST、research レーン eth_getLogs 0x1fe43710〜0x1fe50230・11 区切り）
| tx | ブロック | 担保 / 借入 | 借入の返済額 | 結論 |
|---|---|---|---|---|
| 0xef46270c1d… | 0x1fe4b63d | 0x2f2a2543 / 同じ | 0x5adb（23,259 最小単位） | 塵 |
| 0x696614b641… | 0x1fe4d1a7 | WETH / USDC | 0x47cc = 0.0184 USDC | 塵 |

Arbitrum の 352,000 ブロック（約 24 時間）の清算 3 件はすべて 1 ドル未満。**この件は閉じる**（本番 liq_flash_l2 の候補 0 は正しい）。
