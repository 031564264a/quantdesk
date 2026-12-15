# 判定 2026-12-15 23:20 JST（Opus・判定役／修理役）

23:05 の ChatGPT 判定は Codex の使用上限で失敗（P52）。この回は Opus が全部を見る。

## 漏斗（22:40 → 23:20）
- scout hits_24h 4,588→4,686。verify 最新回 checked 30・plausible 0（累計 25/642）。
- follow 追跡 172→177・rows 5,202→5,380・no_edge 68→70・unproven 102→105・copyable 2（sonic-0x63b7028a +15.42 ドル、bsc-0xb5a0ff46 +0.16 ドル、変化なし）。
- 清算（u_liq_missed、14 市場）24h 1,601 件。遅い bot でも取れた分 2.62 ドル（Morpho Base 2.52）。
- 作り手：DeepSeek 21:31 から記録なし、OpenRouter 未導入、Codex 23:00 から使用上限 → 新規は 22:33・22:35 の cx_ 2 本だけ。

## 直した・新しい問題
- P50（2 回目）：liq_morpho_base 試し打ち v2 は候補 5,355・sim_ok 0。routes_found 40 市場中 no_route 38 で、原因は中継の再起動中（接続拒否）の失敗を「ルート無し」として 1 時間覚えていたこと。失敗は 60 秒後に探し直す・route_errors で数える。古い api_error（priceUsd）の表示も消す。テスト 4 passed。
- P52 new→fixing：Codex 使用上限中に作り手が毎分 2 回失敗 → 「usage limit」なら 30 分休む（agents_cx/builder.py）。
- P53 new：arb_cycle_polygon 試し打ち sim_ok 0/28,800、last_error「out of gas」。次の回に内訳を数えて SIZES・CHUNK を減らす。
- P51：作り手 3 系統が止まっている → オーナー案件に変更。

## cx_ の単位
| 単位 | 判定 | 根拠・前回との差 |
|---|---|---|
| cx_ink_liquidator_mirror（新、22:33） | wait | 根拠＝u_liq_missed の Aave Ink 上位 0x4876a531・0xfb97de52（各 24h 8 件）。8 回走って peer_logs 0・機会 0。違反なし。次回も peer_logs 0 なら遡りの範囲を直させる |
| cx_arbitrum_liquidator_mirror（新、22:35） | wait | 根拠＝Aave Arbitrum 上位 0x33de76a8（24h 3 件）。4 回・機会 0、プロファイル作成済み。違反なし |
| cx_unichain_own_call | fix | 機会 25→27・純益 0・errors 45→46。latest が read_error「'str' object has no attribute 'get'」＝応答の型の取り違え。直すまで promote しない |
| cx_polygon_small_repeat | fix | 機会 12・純益 0・errors 7、試算は call_reverted。当方の試算に揃える |
| 探索 15 本 | wait | 変化なし |
| DISABLED 8 本 | — | 変更なし |

ds_ は 22:05 の ChatGPT 判定のまま（作り手が止まり新規・変更なし）。

## 作り手への指示（再開したら）
- 22:40 と同じ：清算の新規は根拠 (c)（Aave Ink 0x4876a531…・0xfb97de52…、Aave Polygon 0xfef4b0f8…）から。won_race / lost_race を必ず記録。

## 本番化（P10）
- 1A に一番近い：liq_morpho_base。足りないもの＝試算の成功（sim_ok 0）。P50 の修正は試し打ちに自動で入る。本番 send は旧コード（watching 1,000）でオーナーの再デプロイ・再起動待ち。
- 有料 RPC：条件未達（fast の won/tie 0、slow_catchable 2.62 ドル/日）。
