# STATUS（12-20 01:02 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service, qd-live-morpho-hold-base.service
- 健康診断：**要対応** liq_flash_l2@base seed_stale（試し打ちの見張りの一覧が 63 分更新されていない）／liq_flash_l2@polygon seed_stale（試し打ちの見張りの一覧が 72 分更新されていない）／liq_flash_l2@ethereum stalled（前回から新しいブロックを見ていない（RPC の詰まり））／liq_flash_l2@ethereum@spark_ethereum stalled（前回から新しいブロックを見ていない（RPC の詰まり））／liq_flash_l2@ethereum@ethereum_lido stalled（前回から新しいブロックを見ていない（RPC の詰まり））／liq_flash_l2@optimism stalled（前回から新しいブロックを見ていない（RPC の詰まり））
- liq_flash_l2：候補 6774・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 25127・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 21 → 同じ取引の試算プラス 4 → 本番 試算プラス 45・着地 1
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 4/21）
- 型×チェーンで機会 0（止める候補）：arb:ink, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi, copy:bsc

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 34.919・24h 2 件・純益 349.19 ドル・清算者 1・遅い割合 0.0
- morpho_ethereum：点数 31.858・24h 35 件・純益 300.55 ドル・清算者 5・遅い割合 0.43
- aave_base：点数 24.208・24h 4 件・純益 726.25 ドル・清算者 3・遅い割合 0.0
- aave_auto_linea_0xc6ff96：点数 0.723・24h 14 件・純益 2.63 ドル・清算者 4・遅い割合 1.0
- aave_auto_bsc_0xcb0620：点数 0.492・24h 2 件・純益 1.64 ドル・清算者 2・遅い割合 0.5

## 機会カード（cards.json）
- blocked 2, covered 8, needs_template 14, ready 7

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-20 00:52 openrouter:google error liq_aave_fork:aave_auto_linea_0xbdaa00
- card 12-20 00:55 openrouter:google claimed liq_aave_fork:aave_auto_fantom_0x9fad24
- card 12-20 00:55 openrouter:google error liq_aave_fork:aave_auto_fantom_0x9fad24
- codex 12-19 23:43  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-20 00:14  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-20 00:45  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- free 12-20 00:55 openrouter:google HTTP 401 
- free 12-20 00:55 openrouter:google cardfill: HTTP 401 
- free 12-20 00:56 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P88 Mantle・Ethereum を本番に出す（12-19 オーナー指示「だす」）：ai_live の換金できるお金の表に Mantle が無（open（オーナー））
- P94 DefiLlama 調査（qd-llama-survey）の BSC：RPC 2,273 回のうち 2,118 回がエラー（93%。wiki（open（12-19 1）
- P95 DefiLlama 調査の BSC が 180/1,227 行で「済み」になった：サーバー 19:00 JST の回（wiki 19:16 （open）
- P96 DefiLlama 調査で時間切れの行が「見た」ことになって飛ばされる：サーバー 19:15 JST の回の Arbitrum（wiki 1（open）
- P104 live/bridge_request.json が JSON として読めない：オーナーの 5456faec（23:36）が 2 つ目の依頼（open）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 38 / notes の全ページ 5285
