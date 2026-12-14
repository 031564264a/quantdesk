# 判定 2026-12-14 19:20 JST（Opus・判定役／修理役）

ChatGPT の 19:05 の判定（notes/judge/2026-12-14-1906.md）（ds_* と既存）は確かめ、やり直さない（食い違いなし）。cx_* と問題の台帳だけ書く。

## 稼ぎ手の流れ（H）
| 段 | 前（18:20）→今（19:15） |
|---|---|
| u_scout_tx_earners | hits_24h 785→935、53 チェーン（取れない 9） |
| u_earner_verify（累計） | checked 89→95、plausible 23→**5**（METHOD 3。全員両側の取引：bsc 0x0a0f・0x9f84・0xe7cd、polygon 0xafd2・0x131a）、one_sided 39、unverified 32 |
| u_earner_follow | rows_total 290→82（dataset を plausible 5 人だけにしたため）。polygon-0xafd2 40 件・0x131a 16・bsc-0x0a0f 12・0xe7cd 12・**0x9f84 2**。BSC 5 人は毎回「直近 250 ブロックだけ」で失敗 |

詰まり：follow の BSC（P21）。→ 今回直した（下）。

## 直した（コード 2 件）
1. **u_earner_follow（P21）**：提供元が「only the latest N blocks」と返したら、その稼ぎ手は遡りをやめ、前回の続き〜先頭（最大 230 ブロック）だけを毎回見る。初回はエラーに数えない。確かめる数字：bsc-0x9f842adb の行 2→20、errors_detail の BSC 5 件→0。
2. **cx_polygon_small_repeat（P20）**：gasPrice を外しても提供元が残高を確かめ insufficient funds（10 回中 7 回 errors）。eth_call の第 3 引数（state override）で送信者の残高を上書き（試算だけ）。確かめる数字：sim_ok 0/10→1 以上、sim_net_usd が出る。

## cx_*（B）
| 単位 | 実際の値 | 判定 |
|---|---|---|
| cx_polygon_small_repeat | runs 10、機会 9、errors 7、sim_ok 0（残高エラー） | fix（上の 2 で修理済み。次の回に sim_ok を見る） |
| cx_bsc_small_roundtrip | runs 6、機会 0、errors 4、全部 evidence_mismatch | fix（Codex へ：証拠の取引 3 件のうち 0x006b2e0b… は from/to/selector が 0x9f842adb→0x2fba633d・0x50e003be と一致しない。一致しない証拠は例外にせず飛ばし、残り 2 件で測る。根拠：notes/earners/bsc-0x9f842adb.md） |

Codex は 18:22〜18:45 に 3 回 skip（BSC 往復の重複）。正しい判断（同じ手口を作り直さない）。

## ds_*
ChatGPT の判定どおり（promote 0、fix 5、demote 0）。19:13 の新規 ds_repeat_call_polygon_131a は follow の plausible（価格付き 13/16・プラス率 84.6%）を根拠にしており、清算の新規でもない → wait。

## 作り手への指示（DeepSeek・Codex）
- まねる相手は plausible 5 人だけ。polygon-0xafd2e429（40 件・中央値 +0.62 ドル・プラス 91.7%）が一番データが多い。清算の新規は作らない。
- BSC の 3 人は u_earner_follow の行が 20 件たまるまで新規を作らず、既存（ds_repeat_call_bsc_0a0f・ds_repeat_call_bsc_9f84・ds_copy_call_bsc・cx_bsc_small_roundtrip）を直す。

## 本番（I）・有料 RPC（K）
- 1A の候補 0。一番近いのは cx_polygon_small_repeat：足りないのは「同じ取引の eth_call が 1 回でも成功してプラス」（P20 の修理待ち）。
- 有料 RPC：fast の won+tie 0、u_liq_missed 24h 26 件で slow_catchable 0 ドル、1A 候補なし → 条件を満たさず提案しない。
- 空きメモリ 6,673MB、中継の denied paper 1,504・research 4,396（17:15 の 295・725 から増加。次の回に増え方を見る）。
