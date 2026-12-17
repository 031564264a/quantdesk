# STATUS（12-18 05:15 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service, qd-live-morpho-hold-base.service
- 健康診断：**要対応** liq_flash_l2@polygon stalled（前回から新しいブロックを見ていない（RPC の詰まり））／relay live_denied（本番の呼び出しを断った回数が 6 回増えた（容量切れ））
- liq_flash_l2：候補 6446・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 1859・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 23316・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 20 → 同じ取引の試算プラス 3 → 本番 試算プラス 45・着地 1
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 3/20）
- 型×チェーンで機会 0（止める候補）：arb:ink, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi, copy:bsc

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- comp2_base_0x628ff6：点数 5.287・24h 10 件・純益 28.84 ドル・清算者 6・遅い割合 1.0
- comp2_base_0xedc817：点数 1.792・24h 117 件・純益 11.56 ドル・清算者 6・遅い割合 0.83
- comp2_ethereum_0x6f95d4：点数 1.337・24h 2 件・純益 13.37 ドル・清算者 1・遅い割合 0.0
- aave_auto_manta_0x2f9bb7：点数 0.605・24h 2 件・純益 0.55 ドル・清算者 1・遅い割合 1.0
- aave_auto_bsc_0xcb0620：点数 0.445・24h 3 件・純益 13.35 ドル・清算者 3・遅い割合 0.0

## 機会カード（cards.json）
- blocked 5, covered 8, needs_template 13, ready 7

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-18 05:07 openrouter:google error liq_aave_fork:aave_auto_mantle_0xd9a413
- card 12-18 05:08 openrouter:google claimed liq_aave_fork:aave_auto_mantle_0x7c9c6f
- card 12-18 05:08 openrouter:google error liq_aave_fork:aave_auto_mantle_0x7c9c6f
- codex 12-18 03:54  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-18 04:25  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-18 04:56  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- free 12-18 05:08 openrouter:google HTTP 401 
- free 12-18 05:08 openrouter:google cardfill: HTTP 401 
- free 12-18 05:09 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P55 ログ窓の上限で読めない：cx_eth_liquidator_unwind（2/2 回「log query range must not ex（open 12-16 0）
- P56 本番用 liq_morpho_base の試し打ちが 55 分で 2 ブロックしか進まない（blocks 8,824→8,826、sim_r（fixing 12-16）
- P57 Opus の cx_ への直し指示が実行されない（cx_scroll の errors 9→13、同じエラーのまま）（fixing 05:20）
- P58 作り手が 2 つとも止まっている：DeepSeek（手元 LLM）は 12-15 21:31 から文脈超過（30,656/24,576 トー（open（オーナー））
- P63 作り手が 3 つとも止まっている（12-17 22:15）：Fable は ANTHROPIC_API_KEY が Secrets Mana（open（オーナー））

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 38 / notes の全ページ 3425
