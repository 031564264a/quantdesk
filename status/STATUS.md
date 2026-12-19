# STATUS（12-20 06:45 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service, qd-live-morpho-hold-base.service
- 健康診断：**要対応** liq_flash_l2@base seed_stale（試し打ちの見張りの一覧が 77 分更新されていない）／liq_flash_l2@polygon seed_stale（試し打ちの見張りの一覧が 80 分更新されていない）／liq_flash_l2@arbitrum seed_stale（試し打ちの見張りの一覧が 80 分更新されていない）
- liq_flash_l2：候補 6831・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 25407・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 21 → 同じ取引の試算プラス 4 → 本番 試算プラス 45・着地 1
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 4/21）
- 型×チェーンで機会 0（止める候補）：arb:ink, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi, copy:bsc

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_base：点数 156.062・24h 4 件・純益 725.87 ドル・清算者 2・遅い割合 0.33
- aave_ethereum：点数 34.919・24h 2 件・純益 349.19 ドル・清算者 1・遅い割合 0.0
- aave_auto_linea_0xc6ff96：点数 4.774・24h 16 件・純益 17.36 ドル・清算者 4・遅い割合 1.0
- morpho_arbitrum：点数 1.771・24h 5 件・純益 3.22 ドル・清算者 2・遅い割合 1.0
- aave_auto_bsc_0xcb0620：点数 0.492・24h 2 件・純益 1.64 ドル・清算者 2・遅い割合 0.5

## 機会カード（cards.json）
- blocked 1, covered 6, needs_template 14, ready 8

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-20 06:44 openrouter:google error liq_aave_fork:aave_auto_mantle_0xcfa5ae
- card 12-20 06:45 openrouter:google claimed liq_aave_fork:aave_auto_mode_0x04c3f4
- card 12-20 06:45 openrouter:google error liq_aave_fork:aave_auto_mode_0x04c3f4
- codex 12-20 05:24  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-20 05:55  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-20 06:26  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- free 12-20 06:44 openrouter:google cardfill: HTTP 401 
- free 12-20 06:45 openrouter:google HTTP 401 
- free 12-20 06:45 openrouter:google cardfill: HTTP 401 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P96 DefiLlama 調査で時間切れの行が「見た」ことになって飛ばされる：サーバー 19:15 JST の回の Arbitrum（wiki 1（open）
- P109 利益が出ない要因 8 つの洗い出し（notes/profit/2026-12-20-0410.md）：同じブロックで取られる 79%／清算の（open）
- P110 中継の接続の使い回し（0ee0509b）の直後、live レーンの断り denied が 0→28、本番 liq_flash_l2 の la（open：live-op）
- P111 u_scout_tx_earners の hits_24h が 12-19 から 20,000 ちょうどに張り付いている（数えの上限の疑い。（open：scout が）
- P112 liq_flash_l2 は取れる清算（sim_ok）が 0 のまま。他人に取られた清算が見張りにいたか（読み遅れ）、いなかったか（借り手の（open：live-op）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 41 / notes の全ページ 5622
