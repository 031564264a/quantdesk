# STATUS（12-17 19:30 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service, qd-live-morpho-hold-base.service
- 健康診断：**要対応** liq_flash_l2@arbitrum stalled（前回から新しいブロックを見ていない（RPC の詰まり））／relay live_denied（本番の呼び出しを断った回数が 3 回増えた（容量切れ））
- liq_flash_l2：候補 6338・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 589・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 22270・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 20 → 同じ取引の試算プラス 3 → 本番 試算プラス 45・着地 1
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 3/20）
- 型×チェーンで機会 0（止める候補）：arb:ink, other:multi, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 64603.917・24h 22 件・純益 2422646.9 ドル・清算者 9・遅い割合 0.14
- comp2_bsc_0xfd5840：点数 100.488・24h 4 件・純益 167.48 ドル・清算者 1・遅い割合 0.5
- aave_base：点数 53.069・24h 27 件・純益 816.45 ドル・清算者 8・遅い割合 0.42
- morpho_base：点数 45.405・24h 197 件・純益 14669.24 ドル・清算者 42・遅い割合 0.03
- aave_auto_gnosis_0xfb9b49：点数 29.359・24h 2 件・純益 26.69 ドル・清算者 1・遅い割合 1.0

## 機会カード（cards.json）
- blocked 19, covered 10, needs_template 11, ready 1

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-17 18:55 openrouter:google error liq_aave_fork:aave_auto_mantle_0x5757b1
- card 12-17 19:26 openrouter:google claimed liq_aave_fork:aave_auto_mantle_0x5757b1
- card 12-17 19:26 openrouter:google error liq_aave_fork:aave_auto_mantle_0x5757b1
- codex 12-17 18:11  RuntimeError: codex exit 1: tps://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at 1:07 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try agai 
- codex 12-17 18:42  RuntimeError: codex exit 1: tps://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at 1:07 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try agai 
- codex 12-17 19:13  RuntimeError: codex exit 1: tps://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at 1:07 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try agai 
- free 12-17 19:26 openrouter:google HTTP 401 
- free 12-17 19:26 openrouter:google cardfill: HTTP 401 
- free 12-17 19:27 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P56 本番用 liq_morpho_base の試し打ちが 55 分で 2 ブロックしか進まない（blocks 8,824→8,826、sim_r（fixing 12-16）
- P57 Opus の cx_ への直し指示が実行されない（cx_scroll の errors 9→13、同じエラーのまま）（fixing 05:20）
- P58 作り手が 2 つとも止まっている：DeepSeek（手元 LLM）は 12-15 21:31 から文脈超過（30,656/24,576 トー（open（オーナー））
- P58 本番が古いコードのまま・見張りが少ない・RPC の接続切れに誰も気づかない（12-17 00:00〜02:30）（fixing）
- P61 live レーンの断りが続く（denied live 1,492→2,293、30 分で +801＝live 呼び出しの約 7%）。本番 l（open）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 33 / notes の全ページ 3366
