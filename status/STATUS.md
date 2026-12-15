# STATUS（12-16 07:30 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- liq_flash_l2：候補 0・試算プラス 0・送信 0・着地 0
- liq_morpho_base：候補 9072・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 16 → 同じ取引の試算プラス 0 → 本番 試算プラス 0・着地 0
- 判断：判断できない：推定プラスの単位 16 個が、同じ取引の試算（sim_positive_step）をまだ報告しない。直すか止める。それまでは本番用の試し打ち（live_*.stats_dryrun の sim_positive）で判断する
- 型×チェーンで機会 0（止める候補）：arb:ink, arb:multi, other:multi, scout:multi, scout:base, scout:arbitrum, scout:polygon, scout:ethereum, scout:linea, scout:bsc, scout:sonic, scout:avalanche

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 37025.665・24h 54 件・純益 3029372.62 ドル・清算者 18・遅い割合 0.12
- morpho_base：点数 413.113・24h 104 件・純益 30688.36 ドル・清算者 26・遅い割合 0.25
- aave_base：点数 174.817・24h 9 件・純益 8740.85 ドル・清算者 5・遅い割合 0.0
- aave_polygon：点数 21.467・24h 23 件・純益 477.04 ドル・清算者 6・遅い割合 0.17
- spark_ethereum：点数 17.314・24h 40 件・純益 76.95 ドル・清算者 4・遅い割合 0.8

## 機会カード（cards.json）
- covered 10, needs_template 6, ready 2

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-16 07:03 codex claimed liq_aave_fork:aave_mantle
- card 12-16 07:03 codex skip liq_aave_fork:aave_mantle
- card 12-16 07:04 auto pushed liq_aave_fork:ethereum_lido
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

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 16 / notes の全ページ 3200
