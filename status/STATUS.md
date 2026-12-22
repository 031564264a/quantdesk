# STATUS（12-22 15:45 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service, qd-live-morpho-hold-base.service
- 健康診断：**要対応** liq_flash_l2@arbitrum rpc_errors（ブロック 182 件中エラー 65 件（36%）：{"code": 413, "message": "Payload Too Large"}）
- liq_flash_l2：候補 7019・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 32003・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 21 → 同じ取引の試算プラス 4 → 本番 試算プラス 45・着地 1
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 4/21）
- 型×チェーンで機会 0（止める候補）：arb:ink, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 43.875・24h 5 件・純益 731.25 ドル・清算者 5・遅い割合 0.2
- morpho_ethereum：点数 26.141・24h 20 件・純益 808.81 ドル・清算者 12・遅い割合 0.55
- aave_base：点数 18.984・24h 2 件・純益 63.28 ドル・清算者 2・遅い割合 0.5
- aave_polygon：点数 16.54・24h 5 件・純益 220.53 ドル・清算者 4・遅い割合 0.2
- spark_ethereum：点数 4.235・24h 2 件・純益 42.35 ドル・清算者 1・遅い割合 0.0

## 機会カード（cards.json）
- blocked 3, covered 10, needs_template 25, ready 3

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-22 15:31 openrouter:google error liq_aave_fork:aave_auto_mantle_0xcfa5ae
- card 12-22 15:32 openrouter:google claimed liq_aave_fork:aave_auto_hyperevm_0xcecce
- card 12-22 15:32 openrouter:google error liq_aave_fork:aave_auto_hyperevm_0xcecce
- codex 12-22 14:14  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-22 14:45  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-22 15:16  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-22 15:32 openrouter:google HTTP 401 
- free 12-22 15:32 openrouter:google cardfill: HTTP 401 
- free 12-22 15:33 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P110 中継の接続の使い回し（0ee0509b）の直後、live レーンの断り denied が 0→28、本番 liq_flash_l2 の la（open：live-op）
- P112 liq_flash_l2 は取れる清算（sim_ok）が 0 のまま。他人に取られた清算が見張りにいたか（読み遅れ）、いなかったか（借り手の（open：live-op）
- P120 Morpho の本番 bot の試算の失敗 21 万回・試算プラス 0、遅くても取れた額の水増し（BSC 18,711 ドルは実際に残った額（open）
- P124 16:22 に本番の単位を毎ブロック動かし始めてから、本番 liq_flash_l2 の見張りが全市場で 2〜4 倍遅い（提供元の違う Sc（fixing（オーナー待）
- P125 中継の live:base の断り（-32005 no capacity for lane live）が増え続ける：wiki relay_s（fixing（12-21）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 32 / notes の全ページ 9614
