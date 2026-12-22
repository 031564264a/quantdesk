# STATUS（12-23 03:21 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- 健康診断：問題なし
- liq_flash_l2：候補 7134・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 36893・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 24 → 同じ取引の試算プラス 7 → 本番 試算プラス 45・着地 1
- 判断：本番の着地が少ない（試算プラスに対して着地 1/45）
- 型×チェーンで機会 0（止める候補）：arb:ink, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave2_ethereum：点数 221.845・24h 4 件・純益 1478.97 ドル・清算者 4・遅い割合 0.5
- aave_polygon：点数 21.765・24h 24 件・純益 1523.52 ドル・清算者 7・遅い割合 0.0
- aave_auto_celo_0x970b12：点数 21.37・24h 5 件・純益 854.8 ドル・清算者 4・遅い割合 0.0
- aave_base：点数 18.984・24h 2 件・純益 63.28 ドル・清算者 2・遅い割合 0.5
- morpho_ethereum：点数 8.831・24h 17 件・純益 457.03 ドル・清算者 12・遅い割合 0.71

## 機会カード（cards.json）
- blocked 3, covered 8, needs_template 20, ready 5

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-23 03:13 openrouter:google error liq_aave_fork:aave_auto_mantle_0xcfa5ae
- card 12-23 03:15 openrouter:google claimed liq_aave_fork:aave_auto_hyperevm_0xcecce
- card 12-23 03:15 openrouter:google error liq_aave_fork:aave_auto_hyperevm_0xcecce
- codex 12-23 02:03  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-23 02:34  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-23 03:04  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-23 03:15 openrouter:google HTTP 401 
- free 12-23 03:15 openrouter:google cardfill: HTTP 401 
- free 12-23 03:16 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P96 DefiLlama 調査で時間切れの行が「見た」ことになって飛ばされる：サーバー 19:15 JST の回の Arbitrum（wiki 1（open **12-20）
- P109 利益が出ない要因 8 つの洗い出し（notes/profit/2026-12-20-0410.md）：同じブロックで取られる 79%／清算の（open）
- P110 中継の接続の使い回し（0ee0509b）の直後、live レーンの断り denied が 0→28、本番 liq_flash_l2 の la（open：live-op）
- P112 liq_flash_l2 は取れる清算（sim_ok）が 0 のまま。他人に取られた清算が見張りにいたか（読み遅れ）、いなかったか（借り手の（open：live-op）
- P120 Morpho の本番 bot の試算の失敗 21 万回・試算プラス 0、遅くても取れた額の水増し（BSC 18,711 ドルは実際に残った額（open）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 53 / notes の全ページ 10503
