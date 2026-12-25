# STATUS（12-26 02:24 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：なし
- 健康診断：問題なし
- liq_flash_l2：候補 7870・試算プラス 0・送信 3・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 55975・試算プラス 0・送信 0・着地 0
- 24 時間：-2.19 ドル（利益 0.11・損失 2.29・送信 3 回・デプロイ 10 回。損失はデプロイ代を含む。pnl.json の events の合計）
- これまでの全部の本番（単位の送る係も含む）：送信 34 回・デプロイ 76 回

## 歩留まり（calibration.json。本番の側は常駐の bot だけで、単位の送信は入っていない）
- paper 推定プラスの単位 29 → 同じ取引の試算プラス 13 → 本番 試算プラス 45・着地 1
- 判断：本番の着地が少ない（試算プラスに対して着地 1/45）
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, liq:linea, keeper:base, keeper:scroll, liq:gnosis, liq:ink, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- morpho_base：点数 0.86・24h 41 件・純益 28.66 ドル・清算者 10・遅い割合 0.2
- aave2_ethereum：点数 0.847・24h 8 件・純益 23.1 ドル・清算者 6・遅い割合 0.12
- aave2_polygon：点数 0.761・24h 62 件・純益 18.55 ドル・清算者 10・遅い割合 0.31
- aave_scroll：点数 0.392・24h 5 件・純益 6.53 ドル・清算者 5・遅い割合 0.2
- aave_auto_manta_0x2f9bb7：点数 0.144・24h 2 件・純益 0.24 ドル・清算者 1・遅い割合 0.5

## 機会カード（cards.json）
- covered 7, needs_template 31, ready 13

## 作り手（直近）
- Dec 25 17:12:36 ip-172-31-22-67 bash[3561688]: stopped qd-ds-builder.timer
- Dec 25 17:12:37 ip-172-31-22-67 bash[3561688]: stopped qd-cx-builder.timer
- Dec 25 17:12:38 ip-172-31-22-67 bash[3561688]: stopped qd-free-builder.timer
- Dec 25 17:12:38 ip-172-31-22-67 bash[3561688]: stopped qd-fable-builder.timer
- card 12-26 02:08 openrouter:google error liq_aave_fork:hyperlend_hyperevm
- card 12-26 02:09 openrouter:google claimed liq_aave_fork:aave_sonic
- card 12-26 02:09 openrouter:google error liq_aave_fork:aave_sonic
- codex 12-26 00:58  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-26 01:29  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-26 02:00  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-26 02:09 openrouter:google HTTP 401 
- free 12-26 02:09 openrouter:google cardfill: HTTP 401 
- free 12-26 02:10 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P170 送る直前の「閉じ込め」の確かめ（live/ai_live.py の cash_delta）が、Aave v2 の預かり証の丸めで出る最小単位（open（12-23 1）
- P177 dRPC の月の無料枠が切れた（「User monthly free request limit has been reached」code（open（オーナー・研究）
- P180 審査済み・デプロイ済みの単位の契約や依頼の形を作り手が書き換えると、送る係は古い契約に新しい形の依頼を出し、機会が来ても全部取り消しで送れな（open（12-23 1）
- P213 共有の実行契約を直して審査し直しても、もう置いたチェーンでは古い版が使われ続ける（open）
- P228 本番に出た単位の列（unit）が Arbitrum で遅い。0.5 秒超えは 15.7%〔12-25 10:20〕・20.1%〔10:36〕（fixing（12-25）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 64 / notes の全ページ 15167
