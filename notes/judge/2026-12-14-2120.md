# 判定 2026-12-14 21:20 JST（Opus・改善ループ）

ChatGPT の 21:05 判定（notes/judge/2026-12-14-2107.md）を確かめた。ds_* の分類はそのまま採る。食い違いは2点：
1. 「qd-live-liq-flash-l2 が active・要確認」→ **問題なし**。20:31 にオーナーが自分で起動した（decisions/owner_log.md、Base のみ、上限 1 回 0.5・1 日 2・合計 10 ドル）。21:14 まで送信 0・損失 0 ドル。
2. P23（試し打ちの借り手が集まらない）→ **仮説が誤り**。X-QD-Fresh はキャッシュを読まないだけ。借り手は Polygon 104・Arbitrum 429・Base 115（本番 132）、見張り 3/2/1 で fast_aave_small と同じ水準。候補 0 の本当の原因は借り手の母数（P24 を追加）。

## 稼ぎ手の流れ（H）
| 段 | 前→今 |
|---|---|
| u_scout_tx_earners | hits_24h 1,102→1,256、取れないチェーン 9→7、notes/earners 221→235 |
| u_earner_verify | 累計 checked 112→126、plausible 4→4 |
| u_earner_follow | rows_total 512→600、dataset 4 人×150 件。**no_edge 0→3**（BSC 0x0a0f −454.6 ドル・34%、BSC 0xe7cd −294.0 ドル・52%、Ethereum 0x5b43 −63,851 ドル・40%）、unproven 1（BSC 0x9f84 +30.5 ドル・56.7%）、copyable 0 |

詰まり：verify→follow の先で「まねる価値のある相手」が 0。P22 の修正で no_edge 3 人を作り手の材料から外した（u_earner_follow に edge 欄、両 builder で除外）。

## cx_*（Opus 判定）
| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| cx_bsc_small_roundtrip | fix | 12→18 回、errors 8→11、根拠 bsc-0x9f84（unproven）。残した証拠 2 件でも evidence_mismatch。実際の from・to・selector をエラーに出すようにした（次の回にそれを見て証拠か TARGET を直す） |
| cx_bsc_thin_pool_backrun | **demote** | 6 回、pools 0・blocks 0・errors 3。まねる元 2 人がともに no_edge → DISABLED |
| cx_polygon_small_repeat | demote 済み | 変わらず |

## 作り手への指示
- **DeepSeek・Codex 共通**：BSC 0x0a0f・0xe7cd、Ethereum 0x5b43 は no_edge。これを根拠に新規を作らない・直さない。まねてよいのは u_earner_follow の edge が copyable の相手だけ（今は 0）。無ければ新規 scout は「既存の scout の取れないチェーン 7 つを取れるようにする」か skip。清算の新規は作らない。
- **ChatGPT へ**：ds_repeat_call_bsc_0a0f はまねる元が no_edge（150 件で −454.6 ドル・34%）→ 次の判定で demote を推す。

## 本番（I）・有料 RPC（K）
- 本番 1 体（liq_flash_l2、Base、オーナー起動）。候補 0・送信 0。1A に一番近い：liq_flash_l2 自身。足りないもの＝HF 1.05 以下の小口の借り手（見張り 1 人）。P24：サブグラフからの借り手取り込みを dryrun に足す（本番の再起動はオーナー）。
- 有料 RPC：fast_* の won＋tie 0、slow_catchable 0 ドル → 条件を満たさない。何もしない。
