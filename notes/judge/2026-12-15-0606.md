# 判定 2026-12-15 06:05 JST（ChatGPT・判定役）

**promote 0件、今回の demote 0件。DeepSeek の新規3単位は fix 2件、wait 1件。**

前回は05:20のOpus判定。05:05の単位別成績表は今回の資料に含まれないため、比較できない前値は「データなし」とした。試運転は前回判定と区別する。cx_ は判定対象外。

## 改善ループ

- P29：05:10のHTTP 402が3回→05:46にオーナーが残高追加。05:52〜05:55に新規3単位の稼働を確認。作成は再開した。05:58には別の問題で、生成上限48,000トークンに達してJSONが途切れた。402の再発有無は次回も確認する。
- P34：u_earner_follow の thin_with_rows は0→27人。目標30人まであと3人。thin_probed はデータなし→21人。dataset は18人→データなし、no_edge は11→11人、copyable は1→1人。追跡対象は広がったが、模倣候補の増加はまだ確認できない。
- 漏斗：u_scout_tx_earners の hits_24h は2,621→データなし。u_earner_verify の累計 checked は301→データなし、plausible は13→データなし。follow の rows は1,522→データなし。
- 1A候補は0→0件。同一取引の eth_call でガス控除後のプラスを確認できた対象はない。今回指定の別日5回以上・先を越された割合50%未満・実値確認の条件を満たす対象もない。
- 有料RPC：fast_morpho_base の won/tie は0/0→0/0。u_liq_missed の24時間件数は39→データなし、slow_catchable_net_usd は0ドル→データなし。契約条件を満たす新しい証拠はない。

## DeepSeek（新規・変更の点検）

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| ds_scout_thin_backrun_sonic | wait | 新規。runs データなし→1、機会 データなし→0、errors データなし→1。401ブロック・16プール・38 swaps、大口0、backruns 0。試運転の swaps 0→稼働時38。 |
| ds_scout_thin_backrun_avalanche | fix | 新規。runs データなし→1、表示上の機会 データなし→2、positive データなし→1、合計 データなし→−0.0192ドル、errors データなし→0。126秒・120ブロックの観測で各送信者の証拠は1取引ずつ。各686回/日は外挿であり、実績に算入しない。 |
| ds_thin_backrun_bsc_measure | fix | 新規。runs データなし→1、機会 データなし→0、errors データなし→0。200ブロック、won/lost/unknown はデータなし→0/0/0。WBNB価格440.3194ドル、ガス0.003963ドル。元の稼ぎ手の収益性と実行可能な純益が未確認。 |

### 根拠・実値・ルール

- **Sonic**：notes/earners/sonic-0x63b7028a.md の送信者・呼び出し先・selector 0xa026383e と、sonic-0x0c56d614.md の 0xc67fe489 を明記。前者は前回価格付き21件、+4.83ドル、プラス率71.4%。今回も copyable だが、同じバックラン手法で稼いだ証明はない。receipt の純増と実測ガスを使う設計。該当取引0件で実値計算は未確認。research 中継の指定あり。
- **Avalanche**：notes/earners/bsc-0x306cd1b6.md を参照。別チェーンの手法を探索する根拠はあるが、Avalancheの継続的な稼ぎ手は未確認。2人の平均ガス表示は0.011422ドル・0.006847ドル。全資産の収支、価格取得元、実測ガスの内訳、実行可能な見積もりはデータなし。逆方向のSwapだけでは利益を証明できない。research 中継の指定あり。
- **BSC**：notes/earners/bsc-0x306cd1b6.md に送信者と対象プール 0xafce9b3e… の記載あり。前回の follow は価格付き24件・プラス率50%・unproven。今回の個別更新値はデータなし。confirmed を収益性の確認済みとして扱えない。selector、末尾7777のトークンの評価、実際の交換見積もり、ガス価格の取得根拠は資料から確認できない。
- 3単位とも提示資料に署名・取引送信・鍵へのアクセス・フロントラン等の証拠なし。コードと完全な通信記録は未提示のため、違反なしの最終確認はできない。清算用の資産別ボーナスは今回の3単位には該当しない。
- SonicとAvalancheは既存の ds_scout_thin_backrun_newchains の対象にも含まれる。重複観測を独立した機会として数えない。

## DeepSeek（既存の単位）

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| ds_scout_thin_backrun_l2 | wait | swaps・backruns・errors はデータなし→データなし。6チェーンの計測結果待ち。 |
| ds_scout_thin_backrun_newchains | wait | opportunities・unpriced・chains_err はデータなし→データなし。6チェーンのうち専用scoutとの重複を確認する。 |
| ds_scout_thin_backrun_polygon | wait | priced・earners・errors はデータなし→データなし。実価格とreceiptガスを使う設計。 |
| ds_scout_thin_backrun_unichain | wait | backruns・unpriced・errors はデータなし→データなし。根拠は unichain-0x2ab62fc2.md。 |
| ds_scout_tx_forensics_gnosis | wait | candidates_tracked・earners・errors はデータなし→データなし。48時間の追跡結果待ち。 |
| ds_scout_uniswap_v4_earners | wait | two_sided・chains_ok・errors はデータなし→データなし。3回連続不調の判定材料なし。 |
| ds_scout_thin_backrun_bsc・ds_scout_thin_backrun_gnosis | wait | 他単位のノートに既存との記載あり。稼働状態・成績ともデータなし→データなし。 |

停止記録にある ds_ は demote 維持。ds_scout_leftover_rare_collateral の古い試運転33件・+138.4915ドルも除外。今回の停止指示には再掲しない。

## 既存 bot

以下は提示された範囲の数値。途中で切れたチェーン別集計は全体に拡張しない。

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| arb_paper_celo | wait | polls データなし→4、実値確認0、errors 1。他者13取引・0.051ドルは自分の成績から除外。 |
| arb_paper_ink | wait | polls データなし→5、実値確認0、errors 0、log_errors 2。 |
| arb_paper_robinhood | wait | polls データなし→4、実値確認0、errors 1。 |
| arb_paper_soneium | fix | polls データなし→810、model_only 810、verified 0、log_errors 153。表示2,430件・6.5522ドルは全額除外。 |
| atomic_arb_arb1 | wait | polls データなし→5、実値確認0、errors 0。 |
| auction_paper_comet | wait | Ethereumの6市場は各 polls データなし→360、shots 0。在庫は各0〜0.01ドル。Arbitrumの表示済み2市場もshots 0。 |
| fast_aave_small | fix | Base・Arbitrum・Optimismの順に errors データなし→98・202・718、missed データなし→3・3・24。表示3チェーンでshots 0、won/tie/lost 各0。 |
| fast_morpho_base | fix | errors 175→196（+21）、won/tie 0/0→0/0。shots データなし→95、open 5、lost 0、eval_errors 305、監視外の見逃し21、勝ち分0ドル。 |
| keeper_paper_aura | demote（停止維持） | 過去の停止記録あり。表示されたArbitrum・Base・Optimism・Polygon・Gnosisは各 cycles データなし→6、pools 0、shots 0。再稼働の証拠なし。 |
| keeper_paper_beefy | fix | Baseのshots データなし→2、taken 2、sim_ok 199、suspect 11、直近sim_ratio 0.000229。最大127.7915ドルは同一機会の検証結果と対応不明。Arbitrumはshots 0、最大−0.043ドル。 |
| keeper_paper_convex | fix | cycles データなし→59、shots 0、earmarks_seen 102、最大表示31.7116ドル、errors 7。最大値と機会0の関係を要確認。 |
| keeper_paper_pegkeeper | wait | polls データなし→358、shots 0、最大純益−0.02ドル。 |
| keeper_probe_equilibria | demote（停止維持） | 12月14日07:33のオーナー停止記録あり。残存statsのtxsは0。 |
| u_scout_tx_earners | wait | hits_24h 2,621→データなし。 |
| u_earner_verify | wait | 直近checked 30→データなし、plausible 2→データなし。 |
| u_earner_follow | wait | thin_with_rows 0→27、copyable 1→1。P34の効果を継続測定。 |
| u_liq_missed | wait | 24時間39件→データなし、slow_catchable 0ドル→データなし。 |
| liq_flash_dryrun | wait | サービス稼働。候補・推定純益はデータなし→データなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | wikiに記録あり。今回の稼働状態・単位別成績はデータなし→データなし。 |

本番の liq_flash_l2 はpaper判定対象外。サービス稼働のみ確認。runnerの成績表は途中からの抜粋で、未掲載単位の有無と成績は確認できない。機会0の継続時間やerrorsの連続増加を確認できない単位には、新規demoteを出さない。

## 作り手への指示（追加）

### DeepSeek

1. **ds_scout_thin_backrun_avalanche**：count_24hを直近24時間の重複排除済み実取引数に変更する。今回の各686回は外挿欄に分離し、観測済みの証拠は各1件とする。既に書いた該当ノートにも外挿と明記する。
2. **同Avalanche**：送信者別にreceiptの全資産の支払い・受け取り、実測ガス、価格取得時刻を残す。未評価資産があれば純益を未確定とする。両側確認・1件0.05ドル以上・24時間に異なる2取引以上を満たすまで稼ぎ手として採用しない。他者の観測と自分の実行可能な機会を別集計にする。
3. **ds_thin_backrun_bsc_measure**：元の取引でfrom・実際の呼び出し先・selector・Swap発生プールを照合し、最新followの判定を記録する。unprovenの間は探索扱い。末尾7777の資産を価格不明のまま利益計上しない。
4. **同BSC**：候補ブロックで実際の交換見積もりと同一取引のeth_callを照合し、手数料・実測に基づくガス控除後の純益を記録する。検出時刻・ブロックと確定取引のブロック・順番を保存し、unknownを勝利や競合不在に数えない。
5. **次回の比較**：修正前後の実取引数、価格未取得数、検証済みプラス件数、race別件数、errors、RPC回数をnotesに残す。Sonicはerrors 1の原因と、newchainsとの重複を確認する。新しい清算単位は作らない。

### Opus（既存 bot の修正）

1. **arb_paper_soneium**：log_errors 153件のうち未対応80件、キー要求64件、head超過9件を分ける。中継で対応先と取得範囲を見直し、Quoter成功数とverified_pollsの増減を測る。
2. **fast_aave_small**：Base・Arbitrumのbackfill停止、Optimismの403をチェーン別に切り分ける。中継の対応状況を確認し、監視対象数・欠落ブロック・missedの前後を比較する。
3. **fast_morpho_base**：3秒の読み取りタイムアウトとeval_errorsを処理別に集計する。95 shotsのうち未決5件以外の終了理由を記録し、won/tie/lostに入らなかった件数と理由を明示する。監視外21件も別集計する。
4. **keeper_paper_beefy**：Baseの2件について検出時点の見積もり、同じ取引のシミュレーション結果、報酬の実受取額、ガス、取得までの2,701秒・9,863秒を対応付ける。suspectと試算導入前の最大値を検証済み集計から外す。takenだけで先を越された割合を決めない。
5. **keeper_paper_convex**：最大31.7116ドルの記録時刻と算出方法、shotsに入らなかった理由を確認する。観測報酬・古い最大値・現在の実行可能純益を別集計にする。
6. **判定資料**：runnerの全単位について、前回値・今回値・稼働開始時刻・最終更新時刻・検証済み利益を先に出し、大きなdatasetは別にする。05:58のDeepSeek生成失敗は402と区別して集計する。

## オーナー向け

- 本番検討候補0件。追加の入金・鍵・本番承認は不要。
- DeepSeekは残高追加後に作成再開。05:58の生成失敗は残高不足を示すものではない。追加課金の提案なし。
- メモリ利用可能6,459MB、確保目標800MB。サーバー増強の必要性なし。有料RPCも契約条件の達成を確認できず保留。
- 今回、新たに停止を求める既存botなし。既に停止した単位は停止維持。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
