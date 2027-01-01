# STATUS（01-01 18:03 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md。要点の 1 枚は agents/rules.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 進め方は agents/process.md（12-30）：目的の数字は手取りと「取れたはずの額」。新しい単位は見込みの票（tools/prospect.py）が通ってから。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service
- 健康診断：問題なし
- お知らせ（オーナーの操作は要らない）：いちばん速い口（chainstack_base）の月の無料枠が切れている。送る直前の確かめが遅くなる（戻れば自動でまた使う）
- liq_flash_l2：候補 7870・試算プラス 0・送信 4・着地 0（これまでの合計。休ませた市場の分も含む）
- 止めてある本番 bot：morpho_hold_base, liq_morpho_base
- 24 時間：売買 +0.00 ドル（利益 0.00・失敗のガス代 0.00・送信 0 回）・デプロイ代 0.09 ドル（2 回）
- これまでの全部：**手取り -12.47 ドル**（売買 -2.93〔成功 15・取り消し 23〕、デプロイ代 −6.54〔契約 108 本。実際に払った額〕、売れずに持っている分 −3.00）

## 歩留まり（calibration.json。paper の合計 est_net_usd は判断に使わない：agents/process.md 8）
- paper（止めた単位も含む、これまでの全部）：推定プラスの単位 32 → 同じ取引の試算プラス 16 → 後のブロックでも残った 2 本（合計 0.99 ドル）
- 常駐の本番 bot（止めた bot の古い数字を含む。単位の送信は上の「これまでの全部」）：試算プラス 45・着地 1
- 判断：取れる額そのものが小さい：本番の手取り -12.47 ドル、paper で後のブロックでも残ったプラスは合計 0.99 ドル（2 本）。数を増やす・速くする前に、見込みの票（agents/process.md 2）で取れる額を測る
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, keeper:base, keeper:scroll, liq:gnosis, liq:ink, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum

## 狙う清算市場（markets.md。測ったのは 01-01 17:58 JST まで。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_auto_xdc_0x70d800：点数 814878244.979・24h 2 件・純益 8148782449.79 ドル・清算者 1・遅い割合 0.0
- morpho_auto_hyperevm_0x68e37d：点数 102.675・24h 12 件・純益 331.21 ドル・清算者 3・遅い割合 0.83
- comp2_bsc_0xeca881：点数 74.382・24h 2 件・純益 123.97 ドル・清算者 1・遅い割合 0.5
- morpho_auto_worldchain_0xe741bc：点数 25.914・24h 70 件・純益 210.11 ドル・清算者 3・遅い割合 0.27
- morpho_ethereum：点数 2.686・24h 3 件・純益 80.57 ドル・清算者 3・遅い割合 0.0

## 機会カード（cards.json）
- 型に当てはまる（作るのは、見込みの票が通ってから） 4・清算 bot が見ている 10・もう単位がある 12・型が無い 29・純益が無い 1

## 作り手（直近）
- card 12-26 02:08 openrouter:google error liq_aave_fork:hyperlend_hyperevm
- card 12-26 02:09 openrouter:google claimed liq_aave_fork:aave_sonic
- card 12-26 02:09 openrouter:google error liq_aave_fork:aave_sonic
- codex 12-26 00:58  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-26 01:29  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-26 02:00  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-26 02:09 openrouter:google HTTP 401 
- free 12-26 02:09 openrouter:google cardfill: HTTP 401 
- free 12-26 02:10 openrouter:google no_card 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P170 送る直前の「閉じ込め」の確かめ（live/ai_live.py の cash_delta）が、Aave v2 の預かり証の丸めで出る最小単位（open（12-23 1）
- P177 dRPC の月の無料枠が切れた（「User monthly free request limit has been reached」code（open（オーナー・研究）
- P180 審査済み・デプロイ済みの単位の契約や依頼の形を作り手が書き換えると、送る係は古い契約に新しい形の依頼を出し、機会が来ても全部取り消しで送れな（open（12-23 1）
- P213 共有の実行契約を直して審査し直しても、もう置いたチェーンでは古い版が使われ続ける（open）
- P228 本番に出た単位の列（unit）が Arbitrum で遅い。0.5 秒超えは 15.7%〔12-25 10:20〕・20.1%〔10:36〕（fixing（12-25）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 0 / notes の全ページ 15282
