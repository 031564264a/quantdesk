# 「paper で利益が出る可能性のあるものは全部デプロイ」の仕分け（12-15 23:20 JST、Opus）

オーナー指示（22:40）：paper で利益が出る可能性のある bot は全部デプロイする。Aerodrome でも売れる清算プログラムを作る。
AI ができるのは本番用コード・テスト・申請書まで（CLAUDE.md の 1、live-release）。デプロイ・入金・承認・起動はオーナー。

## 仮説
scoreboard の「推定純益プラス」の単位のうち、live-release 1A（失敗してもガス代だけ・推定で 1 回プラス・明らかな計算の誤りを除く）を満たすものは本番用に作れる。

## 測定（wiki status 12-15 22:30、runner 17＋runner_ds 145 単位、推定純益プラスの単位 92）
| 区分 | 単位 | 判断 |
|---|---|---|
| 本番に出せる（作った） | liq_morpho_base v2（Aerodrome 対応） | 本番の試算 2,070 人ぶん全部リバート → 契約を v2 に。オーナーの再デプロイ待ち |
| 本番に出せる（作った） | ds_arb_paper_polygon → **arb_cycle_polygon**（新規） | 実見積もりで +15.0 ドルの往復など 20 回プラス（合計 153.8 ドル）。フラッシュローン＋リバート。申請書 live/requests/arb_cycle_polygon.md |
| 本番に出せる（用意済み） | liq_flash_l2 の Arbitrum・Polygon | 入金待ち（オーナー） |
| 計算の誤り（除外） | ds_bridged_lag_measure（4,788 ドル） | 歪み 124,667bps（1,246%）。価格の取り違え |
| 計算の誤り（除外） | keeper_paper_beefy（175.7 ドル） | beefy_check：表示の報酬 68 ドルに対し、試算の実際の callFee は 0.016 ドル、ガス 350 万 |
| 他人の利益（除外） | ds_scout_* 70 単位（最大 2.5e167 ドル） | 稼ぎ手の観測。自分の機会ではない。値の多くは価格の誤り |
| 片側の見積もり（まだ出せない） | ds_thin_backrun_gnosis（4,750 ドル）・bsc_memepools・avalanche・bsc_measure | 歪んだプールで買った分を DefiLlama の価格で数えている（売り先の 2 つ目のプールを見積もっていない）。1 回の最大は Gnosis の 0.48 ドル。競争（race）は全部 unknown。Gnosis・BSC・Avalanche は live/limits.yaml の max_gas_gwei に無い |
| 元手が要る（まだ出せない） | ds_bridged_usdc_gap（1.61 ドル） | 500 ドルの在庫が要る。最大 1.17 ドル（Avalanche、上限表に無いチェーン） |
| 中身が不明（まだ出せない） | ds_repeat_call_sonic（8.7 ドル） | 稼ぎ手の呼び出し先 0xaa52… をまねるが、何をする関数か未確認 → 損失の上限を名指しできない |
| 中身が空 | ds_xvenue_split_multichain（244.5 ドル） | 直近の splits が空、1 回ごとの記録が無い |

## 結論
- 本番に出せるのは 3 つ（Morpho v2・arb_cycle_polygon・liq_flash_l2 の 2 チェーン）。どれもオーナーのデプロイ・入金が要る。
- 片側の見積もりの thin_backrun 系は、売り先のプールまで含めた往復の試算に直せば arb_cycle と同じ契約（CycleArb）で出せる → 作り手と改善ループに回す。
- 上限表に無いチェーン（Gnosis・BSC・Avalanche・Sonic）で出すかはオーナーの判断（live/limits.yaml はオーナーだけが変える）。

## ついでに直したもの
- 本番の liq_flash_l2（Base）が見張り 0 人：中継が公開ノードの「methods disabled on public tier」（eth_getLogs の拒否）を呼び出し元へ返していた。
  提供元の都合のエラーとして扱い、そのメソッドだけ別の提供元に回すように（rpc_relay.py）。前：watching 0・backfill_error。後：次の wiki で確かめる。
