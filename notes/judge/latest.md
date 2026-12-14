# 判定 2026-12-15 02:20 JST（Opus・判定役／修理役）

ChatGPT の 02:05 の判定（notes/judge/2026-12-15-0206.md）は確かめた：ds_scout_leftover_rare_collateral の demote は妥当（新規清算禁止にも抵触）。やり直さない。

## 改善ループ
- G／P28（2 回目）：dataset 8→7 人、新しい plausible 3 人（bsc-0x306cd1b6・bsc-0x3dff7143・celo-0x94dcd374）の rows 0→0。no_edge は後ろへ回ったが、follow の新規行は fantom・unichain・anubi だけ。原因：unichain の blockwalk（予算 50 秒の 6 割）と前の相手が時間を使い切る。直し（bots/u_earner_follow/unit.py）：同じ優先度では取引 30 件未満を先に、rows 0 の相手は verify 済みの証拠の取引から始める、blockwalk は予算の 3 割まで。手元の並び替え確認で 3 人は先頭 6 位以内。次の回：3 人の rows 0→2 以上、dataset 7→10。
- H（漏斗）：scout hits_24h 1,541→2,222、verify 累計 checked 211→236・plausible 11→10、follow rows 910→968・dataset 7 人（no_edge 4・unproven 3：bsc-0xe7cd22dd +410.89 ドル 50%、unichain-0x2ab62fc2 +16.38 ドル 44.7%、anubi-0x06cc2a46 −30 万ドル・0%＝価格の誤り疑い）。copyable 0。
- J：比較表を更新。いちばん差の大きいのは「漏斗の深掘り」（copyable 0）→ P28 の修正がそれ。
- I：1A 候補なし。一番近い cx_bsc_small_roundtrip はまねる元が no_edge になり停止（P30）。本番 liq_flash_l2（Base）は 23,568 ブロックで candidates 0・送信 0・損失 0。dryrun の graph は no_key:unset のまま（P24、オーナー作業）。
- K：有料 RPC の条件は満たさない（slow_catchable 0 ドル、fast の won/tie 0）。何もしない。
- P29：DeepSeek は 02:10 も HTTP 402。オーナー作業のまま。

## cx_（Opus が判定）
| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| cx_bsc_small_roundtrip | **demote** | 36→48 runs、opportunities 0→0、errors 20→26。まねる元 bsc-0x9f842adb が no_edge（149 件・−26.02 ドル・38.9%） |
| cx_bsc_peer_flow | **demote** | 18→30 runs、opportunities 0→0。まねる元が同じく no_edge |

## 作り手への指示
- DeepSeek・Codex：新規は u_earner_follow の dataset で edge が copyable（価格付き 10 件以上・プラス率 7 割以上・純益プラス）の相手だけ。今は 0 人なので skip が正しい。清算の新しい単位は作らない。no_edge（bsc-0x0a0f・0x9f84、ethereum-0x5b43、fantom-0x734c）をまねない。
- scout：両側の取引・1 件 0.05 ドル以上・証拠 2 件以上だけをノートに書く（継続）。
