# STATUS（12-19 14:16 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service, qd-live-morpho-hold-base.service
- 健康診断：**要対応** liq_flash_l2@arbitrum stalled（前回から新しいブロックを見ていない（RPC の詰まり））
- liq_flash_l2：候補 6665・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 24625・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 20 → 同じ取引の試算プラス 3 → 本番 試算プラス 45・着地 1
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 3/20）
- 型×チェーンで機会 0（止める候補）：arb:ink, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi, copy:bsc

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- morpho_ethereum：点数 59.274・24h 34 件・純益 296.37 ドル・清算者 3・遅い割合 0.5
- aave_base：点数 54.469・24h 5 件・純益 726.25 ドル・清算者 4・遅い割合 0.2
- aave_ethereum：点数 34.919・24h 2 件・純益 349.19 ドル・清算者 1・遅い割合 0.0
- aave_ink：点数 4.454・24h 4 件・純益 22.27 ドル・清算者 3・遅い割合 0.5
- aave_auto_bsc_0xcb0620：点数 0.492・24h 2 件・純益 1.64 ドル・清算者 2・遅い割合 0.5

## 機会カード（cards.json）
- blocked 2, covered 7, needs_template 12, ready 5

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-19 14:06 openrouter:google error liq_aave_fork:aave_auto_gnosis_0xfb9b49
- card 12-19 14:15 openrouter:google claimed liq_aave_fork:aave_auto_soneium_0x3c3987
- card 12-19 14:15 openrouter:google error liq_aave_fork:aave_auto_soneium_0x3c3987
- codex 12-19 12:54  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-19 13:25  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-19 13:56  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- free 12-19 14:15 openrouter:google HTTP 401 
- free 12-19 14:15 openrouter:google cardfill: HTTP 401 
- free 12-19 14:16 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P72 cx の本番用契約を持つ 9 単位（cx_morpho_base_single_pool ほか）は、runner がコンパイル済みのコードを（open）
- P80 利益ゼロの一番の原因（12-18 18:00）：遅くても取れる清算は 44 市場の 24h で 11.6 ドルだけ。全員の純益 745.5 （open（オーナー））
- P84 12-18 17:29→12-19 12:29 で fb_* の errors が一斉に増えた（fb_liq_aavefork_bsc_cb（open）
- P88 Mantle・Ethereum を本番に出す（12-19 オーナー指示「だす」）：ai_live の換金できるお金の表に Mantle が無（open（オーナー））
- P92 Base の eth_getLogs の依頼が答えられない：scout-20261219-1340-base-morpho-flash-bo（open）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 26 / notes の全ページ 4952
