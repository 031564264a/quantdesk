# 提案：本番 liq_flash_l2 の BSC は借り手の読み込み（backfill）が中継の 20 秒切れで止まり、清算が実際に起きた市場 0xcb0620b1 の借り手を 3 人しか知らない。live:bsc に範囲の広い eth_getLogs の提供元を 1 本足す（まず費用 0、だめなら有料）（researcher 12-20 20:00）

Claude-Session: researcher-pc。コードも設定も変えていない（中継・本番 bot は全員に効く。直すのは Opus／メタ／live-ops）。
前提：[unfunded-chains](2026-12-20-unfunded-chains.md)（BSC 0xcb0620b1 は 37 時間で清算 2 件・約 13 ドル＋下の 1 件の中身）、[drpc-range-plan-limited](2026-12-20-drpc-range-plan-limited.md)。

## 仮説
BSC の本番 bot が清算の候補を 1 件も見ない（candidates 0）のは、市場が静かなせいだけでなく、借り手の一覧を作れていないから。
live レーンの BSC の提供元（bsc_public・pub_bsc_*）は eth_getLogs の幅に厳しく、backfill の読みが中継の中で分割・待ちを重ねて 20 秒で切れている。

## 測定（wiki status/、20:00 JST 頃の版。全部サーバーが中継で取った値）
| 指標 | 値 | 出典 |
|---|---|---|
| liq_flash_l2 bsc@aave_auto_bsc_0xcb0620 の borrowers / watching | **3 / 2** | live_liq_flash_l2.stats_send.json |
| 同 bsc（既定市場）の borrowers / watching | 55 / 5（比べ：base 1,596 / 200） | 同 |
| 両市場の backfill_error | `Read timed out. (read timeout=20)`（/live/bsc） | 同 |
| scan_sec p50 / p90 | 61.9 / 295.1 秒（base 8.2 / 12.0） | 同 |
| head_gap p50 / p90 | 3 / 5 ブロック（BSC 約 0.45 秒/ブロックで約 1.4〜2.3 秒遅れ） | 同 |
| live:bsc の 0.2 秒待ち（rps_wait_by） | **3,401 回**（live:bsc の呼び出し 9,916 回の 34%、呼び出し元は liq_flash_l2 だけ） | relay_stats.json の rps_wait_by・callers |
| bsc_public の request_shape エラー | 9,678 / 34,551 回（28%） | relay_stats.json |
| BSC の eth_getLogs 上限（覚えた値） | drpc 100・pub_bsc_2 25・alchemy 10。ankr_bsc は 9,452 回でエラー 0（ただし lanes は paper・research だけ） | relay_stats.json、config/agentdesk.yaml 106 行 |
| research の依頼でも BSC の getLogs は 5,000 ブロックで「40 chunks of 100 を超える」と断られた | researcher-20261220-1845-unfunded-liq2-bsc | status/rpc_answers |

取り逃した実例（RPC で確かめた）：tx 0x0fdd82cf…（blk 139,813,975、清算者の契約 0xb5371bbe）。契約の手元 +0.15410 USDC（0x8ac76a51）と **+0.029279 WBNB**（0xbb4cdb9c）、gas 626,060・ガス代 0.0000626 BNB。
WBNB のドル値は未確認（1 BNB 600〜900 ドルなら 約 18〜26 ドル）。受け取りは USDC・WBNB とも CASH。

## 直し方（案、費用の小さい順）
1. **費用 0**：config/agentdesk.yaml の ankr_bsc（キー付き無料枠 rps 3）の lanes に live を足す。backfill（eth_getLogs）だけでも live に広い幅の提供元が 1 本入る。rps 3 なので watch の eth_call は今どおり bsc_public 中心。
2. **費用 0**：liq_flash_l2 の backfill の eth_getLogs だけ paper レーン（ankr_bsc・drpc_bsc がある）で読む。送る判断に使う eth_call は live のまま。本番 bot のコードの変更なので Opus が決める。
3. **有料（オーナー判断）**：1・2 で borrowers が増えないときだけ、BSC 用のキー付き提供元を 1 本。候補は Chainstack（今の Developer 枠はノード 1 つで Base に使用中。上の枠の月額は未確認、公開料金表で確かめていない）か BSC 専業のノード業者（料金未確認）。

## 期待効果
- 0xcb0620 市場の借り手を 3 人 → 全員（数は未確認。清算者 4 人がばらけて取っている市場）に。上の実例級（約 13〜26 ドル/件、37 時間に 1〜2 件）が候補に入る。
- 取れる割合は paper/live の won_race が 0 件なので 0 と置く（期待値は 未確認）。失敗しても損はガス代だけ（フラッシュローン、リバート）。

## 測り方
直しの前後で live_liq_flash_l2.stats_send.json の bsc@aave_auto_bsc_0xcb0620 の borrowers・backfill_error・scan_sec、relay_stats の rps_wait_by live:bsc と usage live:ankr_bsc を 1 時間ずつ比べる。
成功＝borrowers が 3 → 20 以上、backfill_error が消える。

## やめる条件
- 1 をしても borrowers が増えない（ankr も幅で断る）→ 2 へ。2 でも増えない → 有料は提案しない（原因は提供元でない）。
- ankr_bsc の月 70,000 回の枠が 1 週間で半分を超える → live から外す。
