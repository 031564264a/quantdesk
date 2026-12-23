# STATUS（12-24 02:37 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- 健康診断：問題なし
- liq_flash_l2：候補 7572・試算プラス 0・送信 3・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 46399・試算プラス 0・送信 0・着地 0

## 歩留まり（calibration.json）
- paper 推定プラスの単位 26 → 同じ取引の試算プラス 9 → 本番 試算プラス 45・着地 1
- 判断：本番の着地が少ない（試算プラスに対して着地 1/45）
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, liq:linea, keeper:base, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum, scout:linea, scout:bsc

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_auto_gnosis_0xfb9b49：点数 10.967・24h 2 件・純益 9.97 ドル・清算者 1・遅い割合 1.0
- comp2_manta_0x033f5e：点数 7.866・24h 21 件・純益 17.48 ドル・清算者 2・遅い割合 0.8
- morpho_base：点数 3.984・24h 18 件・純益 120.54 ドル・清算者 13・遅い割合 0.33
- aave_auto_mantle_0xcfa5ae：点数 1.228・24h 436 件・純益 14.8 ドル・清算者 10・遅い割合 0.73
- aave_auto_sonic_0xedc3cf：点数 0.979・24h 2 件・純益 0.89 ドル・清算者 1・遅い割合 1.0

## 機会カード（cards.json）
- blocked 1, covered 10, needs_template 23, ready 10

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-24 02:35 openrouter:google error liq_aave_fork:hyperlend_hyperevm
- card 12-24 02:36 openrouter:google claimed liq_aave_fork:aave_auto_mantle_0xcfa5ae
- card 12-24 02:36 openrouter:google error liq_aave_fork:aave_auto_mantle_0xcfa5ae
- codex 12-24 01:11  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-24 01:42  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-24 02:13  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-24 02:35 openrouter:google cardfill: HTTP 401 
- free 12-24 02:36 openrouter:google HTTP 401 
- free 12-24 02:36 openrouter:google cardfill: HTTP 401 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P162 中継が、最新のブロックをまだ持っていない提供元の断り「block not found: 26689207」（ethereum）を単位にそのま（open （12-23 ）
- P164 research の hyperevm が、直近 10 回の点検のうち 9 回で詰まっている（09:34 版：217 回の呼び出しに待ち 4（fixing （12-2）
- P170 送る直前の「閉じ込め」の確かめ（live/ai_live.py の cash_delta）が、Aave v2 の預かり証の丸めで出る最小単位（open（12-23 1）
- P177 dRPC の月の無料枠が切れた（「User monthly free request limit has been reached」code（open（オーナー・研究）
- P180 審査済み・デプロイ済みの単位の契約や依頼の形を作り手が書き換えると、送る係は古い契約に新しい形の依頼を出し、機会が来ても全部取り消しで送れな（open（12-23 1）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 66 / notes の全ページ 12300
