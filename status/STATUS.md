# STATUS（12-23 09:34 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- 健康診断：問題なし
- liq_flash_l2：候補 7302・試算プラス 0・送信 1・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 39363・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 26 → 同じ取引の試算プラス 9 → 本番 試算プラス 45・着地 1
- 判断：本番の着地が少ない（試算プラスに対して着地 1/45）
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, liq:linea, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave2_ethereum：点数 221.845・24h 4 件・純益 1478.97 ドル・清算者 4・遅い割合 0.5
- aave_polygon：点数 32.224・24h 27 件・純益 1516.44 ドル・清算者 8・遅い割合 0.07
- aave_auto_celo_0x970b12：点数 28.492・24h 4 件・純益 854.76 ドル・清算者 3・遅い割合 0.0
- aave_ethereum：点数 1.934・24h 6 件・純益 16.12 ドル・清算者 5・遅い割合 0.5
- morpho_auto_polygon_0x1bf0c2：点数 0.876・24h 2 件・純益 17.51 ドル・清算者 2・遅い割合 0.0

## 機会カード（cards.json）
- blocked 3, covered 7, needs_template 23, ready 7

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-23 09:33 openrouter:google error liq_aave_fork:aave_auto_fantom_0x9fad24
- card 12-23 09:34 openrouter:google claimed liq_aave_fork:aave_auto_sonic_0xedc3cf
- card 12-23 09:34 openrouter:google error liq_aave_fork:aave_auto_sonic_0xedc3cf
- codex 12-23 08:13  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-23 08:44  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-23 09:15  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-23 09:33 openrouter:google cardfill: HTTP 401 
- free 12-23 09:34 openrouter:google HTTP 401 
- free 12-23 09:34 openrouter:google cardfill: HTTP 401 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P120 Morpho の本番 bot の試算の失敗 21 万回・試算プラス 0、遅くても取れた額の水増し（BSC 18,711 ドルは実際に残った額（open）
- P157 fb_liq_benqi_avax の機会 25 回が全部取り消し。残った記録 2 件は同じ借り手 0x4f40a768（返せる額 最大 8（open （12-23 ）
- P158 調査の依頼（requests/rpc）の待ちが増え続ける：05:43 の 78 件 → 07:40 の 224 件。1 回に答えるのは 1〜（open （12-23 ）
- P159 中継が「eth_getLogs spans at most 10 blocks a call」（-32602、pls）を単位にそのまま返す。（open **close）
- P162 中継が、最新のブロックをまだ持っていない提供元の断り「block not found: 26689207」（ethereum）を単位にそのま（open）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 55 / notes の全ページ 10997
