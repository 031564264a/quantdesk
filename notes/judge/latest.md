# 判定 2026-12-22 21:20 JST（Opus・paper 判定役、PC）

前回は 12-22 19:30（追記 19:55）。数字は wiki 20:45 版（runner_ds updated 1797939906・runner 1797939912・markets.json 20:45）。research: 1 の単位は判定しない。

**promote 0・demote 4・fix 3・ほかは wait。**

## fix（直した 3 単位）

### 1. fb_liq_aavefork_bsc_cb06（本番の単位）：清算された借り手を知らなかった
- 仮説：さかのぼる幅が足りず、古い借り手が一覧に無い。
- 測定：この市場の 24 時間の清算は 1 件・見込み 118.55 ドル（0xee739cc5…、ブロック 140690247、同じブロックで取られた。勝者に残った額は未確認）。wiki の過去の版で、この単位の race_cum.unknown（知らない借り手の清算）は 12-21 01:15 JST に 5、04:30 に 6。借り手は 1,181 → 1,182 人。12-20 23:15 JST からの他人の清算 2 件は**どちらも知らない借り手**で、lost_race は 0。
- 1 ブロックは約 0.45 秒（26,006 ブロック／3 時間 15 分）。コードは 0.75 秒と見て 350 万ブロック＝30 日のつもりだったが、実際は約 18 日分だった。
- 直し：BACK_MAX 3,500,000 → 16,000,000（約 83 日）。動いている単位の記憶の下限も 1 回だけ下げる。今の幅 125 ブロック × 1 回 4 つなら読み終えるまで約 2〜3 日。
- 未確認：この借り手の最後の借入が本当に前の下限（136357198）より古いか（依頼 judge-20261222-2120-bsc-cb06-unknown-borrower の答え待ち）。知っていても同じブロックの競争に勝てるとは限らない。
- 次に比べる数字：borrowers 1,182 → 増えるか、race_cum.unknown 6 のまま止まるか、last_sec 1.8 秒が悪くならないか。

### 2. fb_liq_aave2_eth：試算 96 回が全部取り消しなのに、理由が残っていない
- 測定：opportunities 96・sim_revert_protocol 96・positive 0。Error(string) の中身（プールの理由の番号）を捨て、latest の 1 回分しか出していなかった。
- 直し：理由の番号を名前に残し、累計 revert_totals と直近 5 件 revert_last（借り手・組・借入と担保の額）を出す。取り消しの原因そのものはまだ直していない（未確認。同じ型の fb_liq_aavefork_arb では Error:45＝担保の流動性不足だった）。
- 市場の net_pos_usd は 1,478.97 ドルだが、作り手への支払いが約 1,530 ドル（notes/2026-12-22-2055-eth-backrun-and-real-profit.md）で、勝者に利益は残っていない。DISABLED にしないのは 12-22 の例外の決まりのため。markets.json が支払いを引いた値になったら見直す。

### 3. ds_bridged_lag_measure：開いたままの同じ割れを 10 分ごとに足していた
- 測定：1,091 回で 923 件・7,721.48 ドル（12-15 に直す前の異常値も含む）。毎回ほぼ同じ 2 プールを数えていた。
- 直し：1 つの割れは閉じるまで 1 回だけ数える。今の割れは gaps_now・gaps_now_net_usd に出す。累計は消していないので、7,721.48 ドルからの増え方で見る。

## demote（DISABLED を作った）

| 単位 | 数字 | 理由 |
|---|---|---|
| cx_bsc_thin_pool_map | runs 373、機会 0 | 固定の 2 取引が外れたまま、同じ結果を返し続ける |
| cx_eth_withdraw_forensics | runs 347、機会 0、errors 67 | runs≥300 でプラス 0 |
| cx_gnosis_predecessor_scout | runs 351、機会 0、errors 59 | 同上 |
| ds_thin_backrun_gnosis | positive 20,754・25,920.02 ドル、確かめた positive 0 | ずれたままのプールの同じずれを Swap のたびに足し、他人が取った分も数えていた。1 回 24.8 秒 |

## promote の候補

| 単位 | positive_verified（前 → 今） | 判定 |
|---|---|---|
| fb_liq_moonwell_split_base | 8 → 10（0.0229 ドル）、won 7→8・lost 28 | 本番で継続。受領書の損益は 5 件で計 +0.11 ドル（notes/2026-12-22-2000-live-loss-fix.md）。6 件目 0x92c18bb6…（19:53）は成功、受け取りは依頼 judge-20261222-2120-split-base-receipts の答え待ち |
| fb_liq_moonwell_base | 1 → 1 | 本番で継続（wait） |
| fb_morpho_hold_arb | 8 → 8、won 0 / lost 8 | wait：8 回とも先を越された。本番の同じ手口は sUSDX の閉じ込めで 19:51 に停止 |
| fb_morpho_hold_base | 9 → 9、won 5 / lost 57 | wait：同上 |

## wait（待っている出来事）
- 審査済み・本番の fb_liq_*・fb_redeem_base_6b29：HF<1 の借り手／償還の機会。redeem は sim_revert_swap 24,538（返済に足りない）で、値段の割れを待っている。
- fb_liq_sumer_base（3,077 回）：借り手 1 人・借入 0.371 ETH が清算できる状態になるのを待つ。
- fb_liq_euler_base_c64f（2,978 回）：見ている 109 口座の HF<1。
- fb_liq_moonwell_op（5,889 回）：不足のある 129 人は全部小口。小口でない借り手の清算を待つ。3 つとも runs≥300・プラス 0 だが、清算の出来事待ちとして前回どおり残した。
- ds_bridged_lag_dexscan・ds_thin_backrun_avalanche・ds_thin_backrun_bsc_memepools・ds_thin_backrun_bsc_measure・ds_xvenue_split_multichain：確かめた positive が 0。累計は信じない（P127）。
- ds_scout_l2_keeper（errors 132／211）・ds_bridged_usdc_gap（errors 186／363）：errors が半分を超える。runs は 300 前後。次回直すか止めるかを決める。
- 残りの cx_*：runs 300 未満。

## 1A に一番近い候補と足りないもの
fb_morpho_hold_arb：先を越されない速さ（0/8）、受領書で現金に戻る確かめ、Arbitrum 用の本番コード。

## 訂正
前回の判定が「P126」と書いた ds_* の累計の件は、problems.md に行が無く、P126 は別の件（Morpho の試算の失敗）に使われていた。P127 として足した。
