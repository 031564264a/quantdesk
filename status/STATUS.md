# STATUS（12-17 01:00 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- liq_flash_l2：候補 0・試算プラス 0・送信 0・着地 0
- liq_morpho_base：候補 19920・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 18 → 同じ取引の試算プラス 1 → 本番 試算プラス 0・着地 0
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 1/18）
- 型×チェーンで機会 0（止める候補）：arb:ink, arb:multi, other:multi, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 28641.618・24h 26 件・純益 3068744.78 ドル・清算者 15・遅い割合 0.04
- hyperlend_hyperevm：点数 84.933・24h 2 件・純益 283.11 ドル・清算者 2・遅い割合 0.5
- aave_base：点数 71.152・24h 25 件・純益 790.58 ドル・清算者 7・遅い割合 0.53
- morpho_base：点数 43.309・24h 164 件・純益 7283.75 ドル・清算者 37・遅い割合 0.12
- aave_avalanche：点数 24.863・24h 4 件・純益 213.11 ドル・清算者 3・遅い割合 0.25

## 機会カード（cards.json）
- blocked 7, covered 10, needs_template 8, ready 3

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-17 00:20 auto rejected liq_aave_fork:aave_auto_arbitrum_0xef4a2
- card 12-17 00:51 codex claimed liq_aave_fork:aave_auto_metis_0x65dec6
- card 12-17 00:51 codex error liq_aave_fork:aave_auto_metis_0x65dec6
- codex 12-16 23:49  RuntimeError: codex exit 1: tps://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at 4:08 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try agai 
- codex 12-17 00:20  RuntimeError: codex exit 1: tps://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at 4:08 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try agai 
- codex 12-17 00:51  RuntimeError: codex exit 1: tps://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at 4:08 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try agai 
- free 12-16 09:00 openrouter:google no_card 
- free 12-16 09:30 openrouter:google HTTP 429 
- free 12-16 09:30 openrouter:google cardfill: HTTP 429 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P54 本番用 liq_morpho_base の試し打ちが他人の清算をほとんど見ていない（paper レーン 8,824 ブロックで 2 件、li（fixing 12-16）
- P55 ログ窓の上限で読めない：cx_eth_liquidator_unwind（2/2 回「log query range must not ex（open 12-16 0）
- P56 本番用 liq_morpho_base の試し打ちが 55 分で 2 ブロックしか進まない（blocks 8,824→8,826、sim_r（fixing 12-16）
- P57 Opus の cx_ への直し指示が実行されない（cx_scroll の errors 9→13、同じエラーのまま）（fixing 05:20）
- P58 作り手が 2 つとも止まっている：DeepSeek（手元 LLM）は 12-15 21:31 から文脈超過（30,656/24,576 トー（open（オーナー））

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 27 / notes の全ページ 3304
