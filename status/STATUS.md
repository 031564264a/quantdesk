# STATUS（12-25 14:50 JST、tools/wiki_digest.py が 15 分ごとに作る。毎回読む索引。詳細はキーで選んだページ）

## 決まり（全文は CLAUDE.md）
- 実資金・鍵・本番の起動・limits.yaml はオーナーだけ。AI は本番用コード・テスト・申請書まで。
- 0→1 禁止（稼いでいる相手をまねる）。bot は自己完結。良くなったかは前後の数字で決める。
- 新しい bot は 0 から書かない：機会カード（cards.json）を型（agents/templates/code/registry.json）に当てはめる。
- 狙うチェーン：すべて（12-22 オーナー指示。絞り込み・優先なし）。

## 本番（実資金）
- サービス：qd-live-liq-flash-l2.service, qd-live-liq-morpho-base.service
- 健康診断：**要対応** relay live_denied（本番の呼び出しを断った回数が 1 回増えた（容量切れ））
- liq_flash_l2：候補 7771・試算プラス 0・送信 3・着地 0
- morpho_hold_base：候補 2319・試算プラス 16・送信 1・着地 1
- liq_morpho_base：候補 52752・試算プラス 0・送信 0・着地 0
- 24 時間：-3.33 ドル（利益 0.03・損失 3.36・送信 3 回・デプロイ 8 回。損失はデプロイ代を含む。pnl.json の events の合計）
- これまでの全部の本番（単位の送る係も含む）：送信 33 回・デプロイ 72 回

## 歩留まり（calibration.json。本番の側は常駐の bot だけで、単位の送信は入っていない）
- paper 推定プラスの単位 27 → 同じ取引の試算プラス 10 → 本番 試算プラス 45・着地 1
- 判断：本番の着地が少ない（試算プラスに対して着地 1/45）
- 型×チェーンで機会 0（止める候補）：arb:ink, liq:polygon, liq:linea, keeper:base, keeper:scroll, scout:multi, scout:base, scout:arbitrum, scout:optimism, scout:polygon, scout:ethereum, scout:linea

## 狙う清算市場（markets.md。点数＝純益×（遅い割合＋0.1）÷清算者の数 の上位）
- aave_ethereum：点数 12.673・24h 5 件・純益 506.92 ドル・清算者 4・遅い割合 0.0
- aave_auto_gnosis_0xfb9b49：点数 2.152・24h 8 件・純益 86.07 ドル・清算者 4・遅い割合 None
- aave2_ethereum：点数 0.391・24h 9 件・純益 9.3 ドル・清算者 5・遅い割合 0.11
- aave_scroll：点数 0.334・24h 4 件・純益 6.67 ドル・清算者 2・遅い割合 0.0
- aave_auto_manta_0x2f9bb7：点数 0.144・24h 2 件・純益 0.24 ドル・清算者 1・遅い割合 0.5

## 機会カード（cards.json）
- blocked 1, covered 9, needs_template 28, ready 13

## 作り手（直近）
- qd-cx-builder.timer active
- qd-ds-builder.timer active
- qd-fable-builder.timer active
- qd-free-builder.timer active
- card 12-25 00:43 fable claimed liq_aave_fork:aave_auto_mode_0x04c3f4
- card 12-25 00:43 fable error liq_aave_fork:aave_auto_mode_0x04c3f4
- card 12-25 00:44 auto rejected liq_aave_fork:aave_auto_arbitrum_0xd059c
- codex 12-24 04:47  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-24 05:18  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- codex 12-24 05:49  RuntimeError: codex exit 1: visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2026 10:06 PM.
ERROR: You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at Dec 26th, 2 
- free 12-25 00:46 fable HTTP 400 
- free 12-25 00:47 fable  earner:gnosis-0x10497611.md
- free 12-25 00:47 fable HTTP 400 

## 未解決の問題（notes/problems.md の新しい 5 件）
- P177 dRPC の月の無料枠が切れた（「User monthly free request limit has been reached」code（open（オーナー・研究）
- P180 審査済み・デプロイ済みの単位の契約や依頼の形を作り手が書き換えると、送る係は古い契約に新しい形の依頼を出し、機会が来ても全部取り消しで送れな（open（12-23 1）
- P213 共有の実行契約を直して審査し直しても、もう置いたチェーンでは古い版が使われ続ける（open）
- P227 本番の単位の間隔が延びた（22 本の中央値 4.44 → 5.92 秒、morpho_op 2.3 → 3.9 秒。12-24 08〜12 （fixing（12-25）
- P229 本番 liq_flash_l2 が、古い版の Pool（POOL_REVISION 6 未満：Extra XLend・Spark・Seaml（open（採るかの判断待）

## wiki の使われ方（直近 24 時間、作り手に渡したページ）
- 渡したページ 69 / notes の全ページ 14691
