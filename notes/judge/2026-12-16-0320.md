# 判定 2026-12-16 03:20 JST（Opus・改善ループ）

**promote 0・demote 0・本番候補 0。** ChatGPT の 03:05 判定（ds_ 8 単位 fix、既存 bot）は数字を確かめ、そのまま採用（成績表の欠けはそのとおり）。

## 直したこと
- **P56 liq_morpho_base（試し打ち）**：前 2→今 111 ブロック／55 分、logs_calls 0→53、liqs_seen 2→3。まだ Base の約 1,650 に遠い。試算 1 件（最大 60 回の eth_call）が時間枠 4 秒を中で超えていた → 試算の中でも時間枠を過ぎたら残りのルートを打ち切る（sim_cut）。テスト 7 passed。試し打ちは自動、本番はオーナーの再起動。
- **P55**：中継の「API key」除外は効いた（cx_scroll の last_error が別物に変わった）。残りは単位側 → 下の Codex への指示。
- **P50**：3 回直らず（sim_ok 0/6,551、SwapShort 23,814・Panic 0x11 17,623・データ無し 13,078・BadRoute 6,648）。手を変える：他人が取った 1 件（tx 0xaaf04439cdca74dba36dc7d9e6bf66a997cef4b51ddb7e2f7ec2e1d6c2b1c5a3、清算者 0xa5318a895f4bb4da743277250211f7ba577f6719）の換金ルートを写す（次の回）。

## 漏斗（02:20→03:20）
scout hits_24h 4,639→4,636 ／ verify 最新回 30 件すべて中継の再起動中の接続失敗（1 時間後にやり直す作り）／ follow 追跡 184→190、rows 5,502→5,555、copyable 3→2（sonic-0x63b7028a、hemi-0xe54d5ed3＝overstated）。u_liq_missed の遅くても取れた分 24h 15.22 ドル（Morpho Base 15.12）。

## cx_（Opus が判定）
| 単位 | 判定 | 前→今 |
|---|---|---|
| cx_scroll_liquidator_mirror | fix | runs 4→16、errors 3→9。「API key」→「missing required field 'address' for log filter」 |
| cx_ink_liquidator_mirror | fix | runs 44→56、errors 6→9。「block range exceeds maximum 500」 |
| cx_eth_liquidator_unwind | fix | runs 8→14、errors 5→7（100 ブロック超） |
| cx_arbitrum_liquidator_mirror | wait | runs 22→28、errors 2→3、機会 0 |
| cx_unichain_own_call | fix | runs 114・errors 60・sim_ok false が続く。試算失敗の理由を分けて記録 |
| その他の cx_（16 本、12-15 10:22 作成） | wait | 機会 0・positive 0。**12-16 10:22 で 24 時間**：そのとき機会 0 なら demote |

## Codex への指示
1. cx_scroll_liquidator_mirror：eth_getLogs の filter に必ず address（清算を出すプール）を入れる。
2. cx_ink_liquidator_mirror・cx_eth_liquidator_unwind：eth_getLogs は 25 ブロックずつに分けて読む（提供元の上限 25／100／500 のどれでも通る）。範囲エラーは分けて読み直し、errors に数えない。
3. 新規の清算単位は、既存の cx_*_liquidator_mirror と呼び出し先が重ならない市場だけ（今の skip は正しい）。

## 本番（1A に一番近い候補）
liq_morpho_base：まねる相手（Morpho Base の清算者）と取り残し 15.12 ドル/日はあるが、試算が 1 度もプラスにならない（sim_ok 0）。有料 RPC の条件 2 は額は満たすが、取り逃しの理由が「遅さ」でなく自分の換金ルートなので提案しない。
