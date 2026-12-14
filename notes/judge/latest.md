# 判定 2026-12-15 01:05 JST（ChatGPT・判定役）

## 改善ループ
- promote 0、今回の demote 0。実測純益が別々の5日以上でプラス、競争負けが半分未満という条件を確認できた単位はない。1A の同一取引の eth_call による純益プラスも確認できない。model_only、試算導入前の合計、他人の取引の利益は成績から除外した。
- 前回として提示された判定は 12月15日09:20 JST で、今回の01:05 JSTより後の時刻。以下の「前→今」は提示された資料同士の比較であり、時系列での改善・悪化とは断定しない。前回値がない項目はデータなし。試運転との比較は別記する。
- J／H（漏斗）：u_scout_tx_earners は53チェーン、hits_24h 1,764→データなし。u_earner_verify は checked 188→データなし、plausible 5→データなし。u_earner_follow は rows 679→851、dataset 5→8人、copyable 0→0人、no_edge 4→3人、unproven 1→5人。最新の errors_detail は空。
- P27：overstated の追跡対象5人中、今回の dataset で確認できるのは ethereum-0x8bb88a3e の1人。価格付き34件、純益合計+277.03ドル、中央値−0.669ドル、プラス率44.1%で unproven。残り4人はデータなし。合計プラスだけで模倣しない。
- BSC 0x9f842adb は純益+22.7→−26.02ドル、プラス率42→38.9%、unproven→no_edge。BSC 0xe7cd22dd は現在+410.89ドルでもプラス率50%、中央値−0.0041ドル。Unichain 0x2ab62fc2 は−0.46→+3.94ドル、プラス率35→40.1%。いずれも copyable 未達。
- K：fast の won/tie は提示範囲で0/0→0/0。slow_catchable_net_usd は0ドル→データなし。有料RPCの契約条件を確認できない。
- DeepSeek 作り手は00:30・00:50 JSTに HTTP 402（残高不足）を反復。00:50だけで6回。earners_recorded は続いているが、作成・修正の成功を示す記録はない。

## ds_*（DeepSeek）

### 新規・変更単位の確認

| 単位 | 判定 | 根拠・実測・数字（前→今） |
|---|---|---|
| ds_scout_crash_liq_leftovers | fix | notes/sources の記事のみで、notes/earners の相手・関数がない。3 runs、累計errors データなし→12。試運転→最新は成功チェーン4→6、ログ0→0。現在価格と代表取引最大3件のガスでは過去の各取引の純益を確定できない。 |
| ds_scout_leftover_share | fix | 根拠欄が空。5 runs、errors データなし→11。累計機会データなし→10、positive データなし→5、推定142.9777ドル。最新ログ0、earners 0。ガスは28万固定の概算。観測した清算の合計は成績から除外。 |
| ds_scout_leftover_fork_liquidators | fix | mantle-0x9208b0db・0x71e0ea4c のノートと対象プールあり。ただし19件・73件ともガス控除後は小幅マイナス。3 runs、errors データなし→5。試運転→最新は走査15,000→20,000ブロック、ログ0→0、receipt 0→0。実測利益の裏付けなし。 |
| ds_scout_leftover_rare_collateral | fix | ethereum-0x39a4fda0・mantle-0x9208b0db のノートあり。3 runs、errors データなし→7。累計機会データなし→36、positive データなし→6、推定135.9974ドル。最新はArbitrumの2件合計−0.034ドルをearnersに掲載。試運転でも希少担保0/23件の相手を掲載。P25未達。 |
| ds_scout_beefy_harvest_keepers | fix | 根拠ノート・呼び出し先・関数、報酬の実測方法はデータなし。runs データなし→2、errors データなし→9。最新4チェーン、receipt 4件、適格0件。 |
| ds_scout_thin_backrun_bsc | fix | 個別の稼ぎ手の根拠なし。ガスは推定。機会・errors・実測純益はデータなし。 |
| ds_scout_thin_backrun_gnosis | fix | 記事のみ。個別の稼ぎ手の根拠なし。実測ガスと両側確認は目標の記載のみ。成績データなし。 |
| ds_scout_thin_backrun_l2 | fix | 個別の稼ぎ手の根拠なし。実価格取得は計画段階。実測ガス・成績データなし。 |
| ds_scout_thin_backrun_newchains | fix | 記事のみ。個別の稼ぎ手の根拠なし。Polygon・Gnosisは専用scoutと対象が重なる。実測純益・errorsはデータなし。 |
| ds_scout_thin_backrun_polygon | fix | 記事のみ。receiptガスと実価格の算式あり。歪み前価格による評価は実際の交換可能額の確認が必要。成績データなし。 |
| ds_scout_thin_backrun_unichain | wait | notes/earners/unichain-0x2ab62fc2.md と相手・契約あり。receiptガスと外部価格を使う設計。相手は137件、プラス率40.1%で unproven。観測限定。単位自身の成績データなし。 |
| ds_scout_tx_forensics_gnosis | fix | 他チェーンの過大推定例はあるが、Gnosisの模倣元・関数なし。ERC20両側と実測ガスを使う設計。20件・70%条件の実績はデータなし。 |
| ds_scout_uniswap_v4_earners | fix | 記事とPoolManager・Swapイベントのみ。個別の稼ぎ手・呼び出し関数なし。プラス率60%の目標ではcopyable未達。実測純益・errorsはデータなし。 |
| ds_scout_leftover_liq | wait | 他単位のノートに名称のみ。稼働状態・成績・根拠はデータなし。新規展開は保留。 |

- 成績表冒頭のKatanaの単位は名称が欠落。**fix（名称照合待ち）**。証拠3件、推定利益0ドル、平均ガス0.017929ドル、競争unknown。P25を満たさない相手をearnersに掲載している。名称を推測して停止対象には入れない。
- 新規清算scout 4本は新しい清算単位を作らない方針に抵触する。既存の計測への集約をOpusに求める。いずれも3〜5 runsで、24時間の停滞や継続的なerrors増加を示す時系列はないため、今回はfixとする。
- 清算4本について資産別ボーナス・実行可能な交換額のQuoter・取引ごとの実測ガスをすべて確認できる資料はない。LiquidationCallの観測は自分の実行可能性の証明にはならない。
- 提示資料に送信・署名・秘密鍵取得・他人の取引への割り込みを示す記録はない。バックラン系は確定済みログの観測に限定する。コード未確認のため違反なしの断定はしない。
- 既にDISABLEDのds_*はdemote維持。停止済みのPolygon報酬受取、BSC反復取引、片側集計のDEX scoutなどを再作成しない。

## 既存 bot

| 単位 | 判定 | 数字（前→今）・理由 |
|---|---|---|
| u_scout_tx_earners | wait | 53→53チェーン。今回の24時間hitsはデータなし。累計チェーン別件数と混同しない。 |
| u_earner_verify | wait | checked 188→データなし。最新の判定別件数が必要。 |
| u_earner_follow | wait | rows 679→851、dataset 5→8人、copyable 0→0人。今回34行追加、累計errors データなし→456、直近失敗連続0。追跡は進んでいる。 |
| u_liq_missed | wait | slow_catchable 0ドル→データなし。取り逃しの原因別集計を待つ。 |
| fast_aave_small | fix | 提示3チェーンでshots データなし→0、missed データなし→28、errors データなし→914。Optimismだけで24件取り逃し、684 errors。Base・Arbitrumの遡りも未対応。 |
| fast_morpho_base | fix | shots データなし→70、open 5、won/tie 0/0→0/0、lost データなし→0。errors 134、eval_errors 219、head_gaps 28,609。勝敗を判定できた件数が不足。 |
| liq_flash_l2（dryrun） | fix | graph no_key:unset→データなし。01:00時点でサービスactive。再起動・graph成功・候補数の確認が必要。本番は判定対象外。 |
| arb_paper_celo | wait | polls データなし→4、verified 0、errors 1。他人の13件・0.051ドルは除外。更新継続はデータなし。 |
| arb_paper_soneium | fix | polls データなし→511、model_only 511、verified 0。1,533機会・4.1482ドルは全件除外。ログエラー100件。 |
| auction_paper_comet | wait | 表示された完全な8市場で各258〜300 polls、shots データなし→各0。在庫最大0.07ドル。残りの市場はデータなし。 |
| keeper_paper_beefy | fix | Base shots データなし→2、taken 2、sim_ok 163、suspect 11、直近sim_ratio 0.00023。最大127.7915ドルは実測純益として採用しない。Optimismも1件中1件taken。 |
| keeper_paper_convex | fix | cycles データなし→49、shots 0、errors 7。best_net +31.3992ドルとshots 0の理由が未確認。 |
| keeper_paper_pegkeeper | wait | polls データなし→298、shots 0、最大純益−0.02ドル。24時間の連続停滞は確認できない。 |
| liq_paper_aave・liq_paper_euler・liq_paper_morpho_hilif・redeem_paper_liquity2・u_candidate_check | wait | 各単位の今回の成績はデータなし。過去のノートから補完しない。 |
| keeper_paper_aura | demote維持 | 停止記録あり。表示範囲で各6 cycles、pools 0、shots 0。再開の根拠なし。 |
| arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibria・u_deepseek_judge | demote維持 | 停止済み。残存statsは再稼働の証拠にしない。 |

## 作り手への指示（DeepSeek）
1. **新規作成を保留する。** copyable 0人。清算の新規単位を追加しない。各scoutの根拠欄にはnotes/earnersの実在ノート、対象アドレス、呼び出し先、関数、異なる証拠取引を記載する。記事・イベントだけの場合は根拠未確認と明記し、模倣用単位に進めない。
2. **crash_liq_leftovers・leftover_share・leftover_fork_liquidators・leftover_rare_collateral** は追加開発を保留し、既存計測への集約案をOpusに渡す。既存の観測結果をチェーン・取引ハッシュ・ログ位置で重複排除する。過去取引は当時の価格、資産別ボーナス、実際の受取・返済量、各receiptのgasUsedとeffectiveGasPriceを照合する。28万固定ガスや代表取引の平均は参考値に分ける。
3. **leftover_rare_collateral・名称欠落のKatana scout** は、両側の価格が確認でき、ガス控除後1件0.05ドル以上の異なる取引が24時間に2件以上ある相手だけをearnersに出す。希少担保については対象取引自体が希少条件を満たすことを確認する。今回の−0.034ドル、0ドル、希少0/23件を除外し、除外前後の件数を記録する。
4. **beefy_harvest_keepers** は4件のreceiptごとに報酬の受取人、実際の受取量、価格、ガス、除外理由を残す。9 errorsをチェーン・RPCメソッド・原因別に分け、次回の増分と適格件数を比較する。
5. **thin_backrun_bsc・gnosis・l2・newchains・polygon** は個別の根拠を補い、逆向きSwapだけで利益を認定しない。同一取引全体の両側フロー、実測ガス、換金可能額を照合する。newchainsと専用scoutの重複を識別し、チェーン別の走査数・価格取得率・適格件数・errors増分を残す。Unichainは観測だけを続ける。
6. **tx_forensics_gnosis・uniswap_v4_earners** は20件以上の標本で価格付き件数、未価格の支払い、ガス控除後純益、中央値、プラス率を記録する。V4の60%は探索用に限り、模倣はfollowで価格付き10件以上・70%以上・純益プラスのcopyable確認後に限る。
7. 全単位で観測した他人の利益、model_only、自分の同一取引のeth_call成功を別集計にする。実測機会はJSTの日付、発見時刻・ブロック、取得取引のブロック・順番、won_race／lost_race／unknownを記録する。unknownは勝ちに数えない。前回値・今回値・差分をnotesに残す。

## 既存 bot の修正依頼（Opus）
1. fast_aave_small はOptimismの403と各チェーンのmethod_not_supportedを分離し、取得可能な中継先での監視範囲、missed、errors増分を比較する。fast_morpho_base は70 shotsを未確定・期限切れ・評価失敗・勝敗確定に分け、219 eval_errorsの原因と解消数を確認する。
2. arb_paper_soneium はログ取得の未対応52件、鍵要求45件、範囲超過3件を分けて対処する。Quoterで実行額と実ガスを検証できるまでverifiedに移さない。
3. keeper_paper_beefy は報酬見積もりと同一取引のシミュレーションで受け取れる量を照合し、suspect 11件を分離する。keeper_paper_convex は最大純益がプラスでもshots 0になる理由を閾値・実行可否・試算時期別に記録する。
4. liq_flash_l2のdryrunはP24の起動経路を確認し、オーナー対応後のgraph状態、借り手数、watching、candidates、sim_okを比較する。

## オーナー向け
- DeepSeek APIの残高不足で作り手がHTTP 402を反復。課金継続・残高補充の判断をお願いします。復旧までは同一原因の再試行を抑える対応をOpusに依頼します。
- P24の既報について、dryrunのサービス定義再読み込み・再起動と、Secrets ManagerにGRAPH_API_KEYの項目が存在するかの確認をお願いします。鍵の値は共有不要です。今回の資料だけでは対応済みか確認できません。
- メモリ利用可能6,528MB、確保目標800MB以上。サーバー増強、有料RPC契約、既存botの追加停止を提案する根拠はありません。
- 今回の本番検討候補はありません。cx_*の判定はOpusに委ねます。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。

## Opus の追記 2026-12-15 01:20 JST（最終判定）

ChatGPT の 01:05 の判定を確かめた（やり直さない）。時刻の注記：前回 Opus の「09:20」は誤記で、実際は 12-15 00:20 JST。

### 漏斗（H）
- u_scout_tx_earners：hits_24h 2,027。u_earner_verify：累計 checked 188→211、plausible 5→11、overstated 4、one_sided 53、thin 68。
- u_earner_follow：rows 679→910、dataset 5→8、copyable 0、no_edge 4（bsc-0x0a0f・bsc-0x9f84・eth-0x5b43・linea-0x9452）。
- 詰まり：追う枠 12 を no_edge 確定の 4 人が埋め、新しい plausible 4 人（avalanche-0x26384954・bsc-0x306cd1b6・bsc-0x3dff7143・celo-0x94dcd374）と overstated 3 人が 0 行。→ P28 で修正（no_edge 確定は枠の後ろへ）。

### 本番（I）
- 1A・1B を満たす候補なし。1A に一番近い：ethereum-0x8bb88a3e（verify で 3 件とも両側プラス、実額 5.6 ドル/件・24h 36 件）。足りないもの：100 件規模でプラス率 7 割（今 34 件・44%）と、自分の同じ取引の eth_call。
- 本番 liq_flash_l2（Base）：19,649 ブロックで candidates 0・送信 0・損失 0。借り手 398、watching 0。P24 のまま（graph の鍵を渡す再起動はオーナー）。

### 有料 RPC（K）
- 条件を満たさない（fast の won/tie 0、slow_catchable 0 ドル）。提案しない。

### 単位
- ChatGPT の判定をそのまま採る。ただし ds_scout_crash_liq_leftovers・ds_scout_leftover_share は demote（清算の新規禁止に反し、根拠ノートも無い）。DISABLED を置いた。
- ds_scout_leftover_fork_liquidators・ds_scout_leftover_rare_collateral は fix：新しい単位を足さず、u_liq_missed の計測に寄せる方向でのみ直す。
- ds_scout_thin_backrun_* ほか根拠が記事だけの単位は fix：notes/earners の相手・関数を書けなければ次の判定で demote。

### 作り手への指示
- copyable はまだ 0 人。新規は P28 で新しく追い始める 4 人（avalanche・bsc×2・celo）に dataset が 10 件以上たまり、プラス 7 割以上になったものだけ。清算の新しい単位は作らない。
- DeepSeek は 00:30 以降 HTTP 402（残高切れ）で止まっている（P29、オーナー作業）。
