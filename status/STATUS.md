# STATUS（12-25 18:27 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- 健康診断：**要対応** liq_flash_l2@base seed_stale（試し打ちの見張りの一覧が 66 分更新されていない）／liq_flash_l2@arbitrum seed_stale（試し打ちの見張りの一覧が 103 分更新されていない）／liq_flash_l2@base@aave_auto_base_0x8f44fd seed_stale（試し打ちの見張りの一覧が 64 分更新されていない）
- liq_flash_l2：候補 7798・試算プラス 0・送信 3・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 53832・試算プラス 0・送信 0・着地 0
- 24 時間：-3.87 ドル（利益 0.03・損失 3.90・送信 3 回・デプロイ 11 回。損失はデプロイ代を含む。pnl.json の events の合計）
- これまでの全部の本番（単位の送る係も含む）：送信 33 回・デプロイ 75 回

## 歩留まり（calibration.json。本番の側は常駐の bot だけで、単位の送信は入っていない）
- paper 推定プラスの単位 27 → 同じ取引の試算プラス 11 → 本番 試算プラス 45・着地 1
- 判断：本番の着地が少ない（試算プラスに対して着地 1/45）
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, liq:linea, keeper:base, keeper:scroll, liq:gnosis, liq:ink, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 12.673・24h 5 件・純益 506.92 ドル・清算者 4・遅い割合 0.0
- morpho_base：点数 2.986・24h 4 件・純益 27.78 ドル・清算者 4・遅い割合 0.33
- aave_auto_gnosis_0xfb9b49：点数 2.07・24h 6 件・純益 82.8 ドル・清算者 4・遅い割合 None
- aave_bsc：点数 0.97・24h 3 件・純益 2.52 ドル・清算者 2・遅い割合 0.67
- aave2_ethereum：点数 0.391・24h 9 件・純益 9.3 ドル・清算者 5・遅い割合 0.11

## 機会カード（cards.json）
- blocked 1, covered 9, needs_template 30, ready 13

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-25 00:43 fable claimed liq_aave_fork:aave_auto_mode_0x04c3f4
- card 12-25 00:43 fable error liq_aave_fork:aave_auto_mode_0x04c3f4
- card 12-25 00:44 auto rejected liq_aave_fork:aave_auto_arbitrum_0xd059c
- codex 12-24 04:47  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-24 05:18  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-24 05:49  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-25 00:46 fable HTTP 400 
- free 12-25 00:47 fable  earner:gnosis-0x10497611.md
- free 12-25 00:47 fable HTTP 400 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P170 送る直前の「閉じ込め」の確かめ（live/ai_live.py の cash_delta）が、Aave v2 の預かり証の丸めで出る最小単位（open（12-23 1）
- P177 dRPC の月の無料枠が切れた（「User monthly free request limit has been reached」code（open（オーナー・研究）
- P180 審査済み・デプロイ済みの単位の契約や依頼の形を作り手が書き換えると、送る係は古い契約に新しい形の依頼を出し、機会が来ても全部取り消しで送れな（open（12-23 1）
- P213 共有の実行契約を直して審査し直しても、もう置いたチェーンでは古い版が使われ続ける（open）
- P228 本番に出た単位の列（unit）が Arbitrum で遅い。0.5 秒超えは 15.7%〔12-25 10:20〕・20.1%〔10:36〕（fixing（12-25）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 69 / notes の全ページ 14876
