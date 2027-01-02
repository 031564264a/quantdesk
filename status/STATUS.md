# STATUS（01-02 21:33 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md。要点の 1 枚は agents/rules.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 進め方は agents/process.md（12-30）：目的の数字は手取りと「取れたはずの額」。新しい単位は見込みの票（tools/prospect.py）が通ってから。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service
- 健康診断：**要対応** liq_flash_l2@polygon rpc_errors（ブロック 400 件中エラー 16 件（4%）：Invalid pointer in array at location 2304 in payload）
- お知らせ（オーナーの操作は要らない）：いちばん速い口（chainstack_base）の月の無料枠が切れている。送る直前の確かめが遅くなる（戻れば自動でまた使う）
- liq_flash_l2：候補 9981・試算プラス 0・送信 10・着地 0（これまでの合計。休ませた市場の分も含む）
- 止めてある本番 bot：morpho_hold_base, liq_morpho_base
- 24 時間：売買 +0.21 ドル（利益 0.47・失敗のガス代 0.26・送信 266 回）・デプロイ代 0.00 ドル（0 回）
- これまでの全部：**手取り -12.27 ドル**（売買 -2.74〔成功 16・取り消し 289〕、デプロイ代 −6.54〔契約 108 本。実際に払った額〕、売れずに持っている分 −3.00）

## 歩留まり（calibration.json。paper の合計 est_net_usd は判断に使わない：agents/process.md 8）
- paper（止めた単位も含む、これまでの全部）：推定プラスの単位 34 → 同じ取引の試算プラス 18 → 後のブロックでも残った 2 本（合計 0.99 ドル）
- 常駐の本番 bot（止めた bot の古い数字を含む。単位の送信は上の「これまでの全部」）：試算プラス 45・着地 1
- 判断：取れる額そのものが小さい：本番の手取り -12.27 ドル、paper で後のブロックでも残ったプラスは合計 0.99 ドル（2 本）。数を増やす・速くする前に、見込みの票（agents/process.md 2）で取れる額を測る
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, keeper:base, keeper:scroll, liq:gnosis, liq:ink, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum

## 狙う清算市場（markets.md。測ったのは 01-02 21:30 JST まで。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- morpho_base：点数 53.344・24h 57 件・純益 7468.23 ドル・清算者 14・遅い割合 0.0
- aave_auto_etlk_0x3bd16d：点数 43.512・24h 3 件・純益 118.67 ドル・清算者 3・遅い割合 1.0
- aave_polygon：点数 31.4・24h 27 件・純益 2242.85 ドル・清算者 10・遅い割合 0.04
- aave_arbitrum：点数 30.503・24h 3 件・純益 915.09 ドル・清算者 3・遅い割合 0.0
- comp2_optimism_0x8e0861：点数 28.55・24h 17 件・純益 856.5 ドル・清算者 3・遅い割合 0.0

## 機会カード（cards.json）
- 型に当てはまる（作るのは、見込みの票が通ってから） 1・清算 bot が見ている 9・もう単位がある 10・型が無い 29・純益が無い 1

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
