# STATUS（12-16 06:45 JST、tools/wiki_digest.py が 15 分ごとに作る。固定の文脈。3,000 字以内）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- liq_flash_l2：候補 0・試算プラス 0・送信 0・着地 0
- liq_morpho_base：候補 7992・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 16 → 同じ取引の試算プラス 0 → 本番 試算プラス 0・着地 0
- 判断：paper が緩すぎる（推定プラスの単位のうち、同じ取引の試算でもプラスは 0/16）
- 型×チェーンで機会 0（止める候補）：arb:ink, arb:multi, other:multi, repeat_call:multi, copy:bsc

## 狙う清算市場（markets.md。清算者 2 人以下 か 遅くても取れた割合 30% 以上）
- spark_ethereum：24h 1322 件・純益 76.95 ドル・清算者 4・遅い割合 0.96
- aave_scroll：24h 10 件・純益 4.15 ドル・清算者 2・遅い割合 0.43
- aave_optimism：24h 6 件・純益 3.37 ドル・清算者 3・遅い割合 0.5

## 機会カード（cards.json）
- covered 2, needs_template 4, ready 1

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-free-builder.timer active
- card 12-16 06:31 codex pushed liq_aave_fork:aave_scroll
- card 12-16 06:31 codex claimed liq_aave_fork:aave_optimism
- card 12-16 06:31 codex pushed liq_aave_fork:aave_optimism
- codex 12-16 06:20  skip cx_spark_ethereum_liquidator_mirror
- codex 12-16 06:20  skip cx_spark_liquidator_mirror
- codex 12-16 06:32  no_card 
- free 12-16 06:22 openrouter:google no_card 
- free 12-16 06:30 openrouter:google HTTP 429 
- free 12-16 06:30 openrouter:google cardfill: HTTP 429 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P54 本番用 liq_morpho_base の試し打ちが他人の清算をほとんど見ていない（paper レーン 8,824 ブロックで 2 件、li（fixing 12-16）
- P55 ログ窓の上限で読めない：cx_eth_liquidator_unwind（2/2 回「log query range must not ex（open 12-16 0）
- P56 本番用 liq_morpho_base の試し打ちが 55 分で 2 ブロックしか進まない（blocks 8,824→8,826、sim_r（fixing 12-16）
- P57 Opus の cx_ への直し指示が実行されない（cx_scroll の errors 9→13、同じエラーのまま）（fixing 05:20）
- P58 作り手が 2 つとも止まっている：DeepSeek（手元 LLM）は 12-15 21:31 から文脈超過（30,656/24,576 トー（open（オーナー））
