# STATUS（12-23 17:40 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- 健康診断：**要対応** liq_flash_l2@polygon rpc_errors（ブロック 349 件中エラー 113 件（32%）：{"message": "User monthly free request limit has been reached", "code": 37}）／liq_flash_l2@polygon seed_stale（試し打ちの見張りの一覧が 75 分更新されていない）／liq_flash_l2@arbitrum rpc_errors（ブロック 611 件中エラー 175 件（29%）：{"message": "User monthly free request limit has been reached", "code": 37}）／liq_flash_l2@scroll rpc_errors（ブロック 275 件中エラー 135 件（49%）：{"message": "User monthly free request limit has been reached", "code": 37}）／liq_flash_l2@ink rpc_errors（ブロック 413 件中エラー 121 件（29%）：{"message": "User monthly free request limit has been reached", "code": 37}）／liq_flash_l2@avalanche rpc_errors（ブロック 246 件中エラー 212 件（86%）：{"message": "User monthly free request limit has been reached", "code": 37}）
- liq_flash_l2：候補 7446・試算プラス 0・送信 1・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 44395・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 26 → 同じ取引の試算プラス 9 → 本番 試算プラス 45・着地 1
- 判断：本番の着地が少ない（試算プラスに対して着地 1/45）
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, liq:linea, keeper:base, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum, scout:linea, scout:bsc

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_polygon：点数 32.425・24h 22 件・純益 1365.27 ドル・清算者 8・遅い割合 0.09
- aave_auto_celo_0x970b12：点数 18.368・24h 3 件・純益 367.35 ドル・清算者 2・遅い割合 0.0
- aave_auto_gnosis_0xfb9b49：点数 10.967・24h 2 件・純益 9.97 ドル・清算者 1・遅い割合 1.0
- aave_ethereum：点数 2.013・24h 8 件・純益 54.89 ドル・清算者 6・遅い割合 0.12
- morpho_base：点数 1.995・24h 14 件・純益 33.35 ドル・清算者 8・遅い割合 0.38

## 機会カード（cards.json）
- blocked 3, covered 8, needs_template 22, ready 8

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-23 17:38 openrouter:google error liq_aave_fork:aave_auto_gnosis_0xfb9b49
- card 12-23 17:40 openrouter:google claimed liq_aave_fork:aave_auto_fantom_0x9fad24
- card 12-23 17:40 openrouter:google error liq_aave_fork:aave_auto_fantom_0x9fad24
- codex 12-23 16:26  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-23 16:57  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-23 17:28  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-23 17:39 openrouter:google no_card 
- free 12-23 17:40 openrouter:google HTTP 401 
- free 12-23 17:40 openrouter:google cardfill: HTTP 401 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P158 調査の依頼（requests/rpc）の待ちが増え続ける：05:43 の 78 件 → 07:40 の 224 件。1 回に答えるのは 1〜（open （12-23 ）
- P159 中継が「eth_getLogs spans at most 10 blocks a call」（-32602、pls）を単位にそのまま返す。（open **close）
- P162 中継が、最新のブロックをまだ持っていない提供元の断り「block not found: 26689207」（ethereum）を単位にそのま（open （12-23 ）
- P164 research の hyperevm が、直近 10 回の点検のうち 9 回で詰まっている（09:34 版：217 回の呼び出しに待ち 4（fixing （12-2）
- P170 送る直前の「閉じ込め」の確かめ（live/ai_live.py の cash_delta）が、Aave v2 の預かり証の丸めで出る最小単位（open（12-23 1）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 67 / notes の全ページ 11536
