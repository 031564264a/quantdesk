# 判定 2026-12-15 22:40 JST（Opus・判定役／修理役）

22:05 の ChatGPT 判定は確かめた（数字は wiki 22:15 と一致、ds_ の判定はそのまま）。この回は cx_ の判定と修理。

## 漏斗（21:20 → 22:40）
- scout hits_24h 4,478→4,588。verify 最新回 checked 30・plausible 3・overstated 4。
- follow 追跡 168→172・rows 4,932→5,202・no_edge 64→68・unproven 102・copyable 2（sonic-0x63b7028a 30 件 +15.42 ドル・プラス 73%、bsc-0xb5a0ff46 17 件 +0.16 ドル）。
- 清算（u_liq_missed、14 市場）24h 1,601 件。遅い bot でも取れた分 2.62 ドル（Morpho Base 2.52）。
- 作り手：21:31 から新規 0（手元 LLM はオーナー停止、OpenRouter の timer は未導入＝P51、Codex は 6 回 skip＝P49）。

## 直した・閉じた
- P48 closed：手元 LLM の作り手はオーナー停止（21:43）。HTTP 400 2→0。
- P49 fixing：名指しした Scroll の清算 bot は市場全体で 24h 4.2 ドル＝指示の誤り（Codex の skip は正しい）。Codex の根拠に (c)「u_liq_missed で 24h 3 件以上・利益プラスの清算 bot」を追加し、機械の関門もそのアドレスを根拠として通す（agents_cx/builder.py、今の数字で 20 件）。
- P47 verify：watching 1,000→5,000、watch_pages 5。liqs_seen 2→2 は eth_getLogs が公開 RPC で断られているため（計測の穴）。
- P50 new→fixing：liq_morpho_base の試算 2,950 候補すべて失敗（Panic 11,800 件）。価格 0 の神託の市場を試算しない・Panic の理由番号を残す（テスト 3 passed）。試し打ちは自動、本番はオーナーの再起動。

## cx_ の単位（Opus が判定、新規・変更なし）
| 単位 | 判定 | 根拠 |
|---|---|---|
| cx_unichain_own_call | fix | 機会 25・推定純益 0・errors 45。当方の試算（sim_ok・sim_net_usd）を出すまで promote しない |
| cx_polygon_small_repeat | fix | 機会 12・純益 0・errors 7。機会の定義を当方の試算に揃える |
| 探索 15 本（*_scout・*_map・*_forensics・*_flow・cx_sonic_split_inventory・cx_plasma_thin_reversal） | wait | 計測の単位。新しい稼ぎ手ノートを出しているかを次回に数える |
| DISABLED 8 本 | — | 変更なし |

## 作り手への指示
- Codex・無料 AI：清算の新規は根拠 (c) から。優先：Aave Ink の 0x4876a53186fb0745ccdef2fbd167aa68ed518d68・0xfb97de521c8adcab7dcf03185c9ac418532cad65（各 24h 8 件、市場 28 件・191 ドル、最大 173 ドル）、Aave Polygon の 0xfef4b0f860cdb96e673effe4bcec615dd4f6d771（9 件）。相手の LiquidationCall を中継で読み、取った条件（健全度・担保・借入・返済額）を写して、同じ条件の借り手を eth_call で試算する。速さは same_block が多い（Ink 25/28）ので won_race / lost_race を必ず記録。
- Scroll（0xb5038d25）は作らない（市場 24h 4.2 ドル）。

## 本番化（P10）
- 1A に一番近い：liq_morpho_base（本番起動済み）。足りないもの＝試算の成功（sim_ok 0）。P50 の修正をオーナーが再起動で反映すれば、次回 Panic の内訳と sim_ok で判断。
- 有料 RPC：条件未達（fast の won/tie 0、slow_catchable 2.62 ドル/日だが原因は見張り外と試算失敗）。ただし live レーンの中継の denied 6,292 件は注意（次回、どの bot か確かめる）。
