# STATUS（12-18 00:00 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン（12-16 07:45 オーナー指示）：すべて。カードと新しい bot はここだけ。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service, qd-live-morpho-hold-base.service
- 健康診断：問題なし
- liq_flash_l2：候補 6402・試算プラス 0・送信 0・着地 0
- morpho_hold_base：候補 1219・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 22773・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 20 → 同じ取引の試算プラス 3 → 本番 試算プラス 45・着地 1
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 3/20）
- 型×チェーンで機会 0（止める候補）：arb:ink, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche, repeat_call:multi, copy:bsc

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 79.262・24h 14 件・純益 1022.73 ドル・清算者 4・遅い割合 0.21
- morpho_base：点数 39.804・24h 174 件・純益 13388.78 ドル・清算者 37・遅い割合 0.01
- aave_arbitrum：点数 37.847・24h 11 件・純益 716.02 ドル・清算者 7・遅い割合 0.27
- comp2_bsc_0xfd5840：点数 27.266・24h 3 件・純益 35.41 ドル・清算者 1・遅い割合 0.67
- aave2_ethereum：点数 23.337・24h 7 件・純益 176.13 ドル・清算者 4・遅い割合 0.43

## 機会カード（cards.json）
- blocked 12, covered 11, needs_template 12, ready 5

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-17 23:52 openrouter:google error liq_aave_fork:aave_auto_soneium_0x3c3987
- card 12-17 23:58 openrouter:google claimed liq_aave_fork:aave_auto_mantle_0x5757b1
- card 12-17 23:58 openrouter:google error liq_aave_fork:aave_auto_mantle_0x5757b1
- codex 12-17 22:44  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-17 23:15  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- codex 12-17 23:46  RuntimeError: codex exit 1: , visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd, 2026 8:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 22nd,  
- free 12-17 23:58 openrouter:google HTTP 401 
- free 12-17 23:58 openrouter:google cardfill: HTTP 401 
- free 12-17 23:59 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P57 Opus の cx_ への直し指示が実行されない（cx_scroll の errors 9→13、同じエラーのまま）（fixing 05:20）
- P58 作り手が 2 つとも止まっている：DeepSeek（手元 LLM）は 12-15 21:31 から文脈超過（30,656/24,576 トー（open（オーナー））
- P58 本番が古いコードのまま・見張りが少ない・RPC の接続切れに誰も気づかない（12-17 00:00〜02:30）（fixing）
- P63 作り手が 3 つとも止まっている（12-17 22:15）：Fable は ANTHROPIC_API_KEY が Secrets Mana（open（オーナー））
- P64 fb_hold_comp2_sei の errors 213→277（1 時間 +64、全部 rpc_denied 扱い）（open）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 36 / notes の全ページ 3380
