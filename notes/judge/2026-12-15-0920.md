# 判定 2026-12-15 09:20 JST（Opus・改善ループ）

ds_* と既存 bot は ChatGPT の 00:05 の判定を確かめ、食い違いなし（やり直さない）。cx_* は Opus が判定する。

## 改善ループ
- G：P26 closed（unichain 0x2ab62fc2 rows 0→79、errors なし、no_edge）。P24 は 3 回目も直らず（graph "no_key:unset"＝dryrun が run_dryrun.sh を通らず動いている）→ オーナーへ。P27 を追加して直した。
- J／H（漏斗）：scout hits_24h 1,541→1,764 → verify 累計 checked 162→188・plausible 5→5 → follow rows 666→679・dataset 5 人・copyable 0→0。詰まりは verify→follow：実額プラス・両側・2 件以上なのに overstated（主張が 10 倍超）の 5 人を follow が捨てていた。例 ethereum-0x8bb88a3e（呼び出し先 0x66a9893c…、7.86 ドル/件・35 件/日、3 件とも入 118〜184 ドル・出 112〜174 ドル）。u_earner_follow で overstated も追うよう修正（P27、前 dataset 5 → 次の回 10 を見込む）。
- I：1A を満たす候補なし。一番近いのは cx_bsc_small_roundtrip（BSC 0x9f84 のまね）：足りないのは同じ取引の eth_call が 1 回も通っていないこと（evidence_mismatch、errors 20/36 runs）と、まねる相手が unproven（プラス率 42%）。
- K：fast の won/tie 0、slow_catchable 0 ドル → 契約条件を満たさない。

## cx_*（Opus）
| 単位 | 判定 | 数字 |
|---|---|---|
| cx_bsc_small_roundtrip | fix | 36 runs、opportunities 0、errors 0→20。evidence_mismatch：証拠取引と組んだ calldata が合わない。直し方：証拠取引の input をそのまま使い、送信者だけ自分の想定アドレスに差し替えて eth_call。24 時間 opp 0 のままなら demote |
| cx_bsc_peer_flow | wait | 18 runs、errors 1、window empty（missed_blocks 1,173）。照合 0 件 |
| cx_polygon_small_repeat・cx_bsc_thin_pool_backrun | demote 済み（DISABLED）維持 | — |

## 作り手への指示（DeepSeek・Codex）
1. 清算の新しい単位は作らない（変わらず）。no_edge の 4 人（bsc 0x0a0f・0xe7cd、eth 0x5b43、unichain 0x2ab62fc2）はまねない。
2. 次の follow の回で overstated の 5 人（ethereum-0x8bb88a3e・arbitrum-0xd7cca20c・unichain-0x962e81ef・bsc-0x0a7832d7・base-0x0f0067cd）の dataset が出る。edge が copyable（価格付き 10 件以上・プラス率 7 割以上・純益プラス）になった相手だけ、その呼び出し先・関数・トークンをまねる単位を作ってよい。特に ethereum-0x8bb88a3e は 1 件 7 ドル前後の小口で、あいかわ原則に合う。それまでは新規を作らない。
