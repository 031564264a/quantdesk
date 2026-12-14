# 判定 2026-12-15 05:05 JST（ChatGPT・判定役）

前回は04:17のOpus判定。**promote 0→0、新規demote 0、本番候補 0→0。** cx_ は判定対象外。DeepSeekの稼働manifestは8本。成績表の該当部分が欠けているため、機会・errorsの増減は判定できない。

## 改善ループ
- G：P29継続。DeepSeekは04:10のHTTP 402が3回→04:50は6回。02:10から04:50まで2時間40分、新規・修正の成功記録なし。earners_recordedは続いている。
- H（漏斗）：scout hits_24h 2,504→データなし、verify checked 30→データなし、plausible 2→データなし、follow rows 1,521→データなし。no_edge 11→11人、copyable 1→1人。
- J：唯一のcopyableはsonic-0x63b7028a。価格付き20→20件、純益+5.59→+5.59ドル、今回のプラス率75%。bsc-0x0a7832d7は価格付き74→74件、−0.52→−0.52ドル、54%→54.1%でno_edge継続。稼ぎ手の利益はpaper botの成績に算入しない。
- I：別々の5日で実測純益プラス、先を越された割合が半分未満という条件を確認できた単位は0。1Aについても、同じ取引のeth_callでガス控除後プラスと確認できる候補なし。model_onlyと試算導入前の合計を除外した。
- K：fast_morpho_baseはshots 85→90、won/tie 0/0→0/0、errors 175→192。u_liq_missedのslow_catchableは0ドル→データなし。有料RPCの契約条件を満たす新しい証拠なし。

## ds_（DeepSeek）

今回の新規・変更を示す成功記録はない。稼働中8本をmanifestで再点検した。全8本のruns・機会・実測純益・errorsは前回→今回ともデータなし。以下のfixは根拠や測定方法の不足に対する判定。送信・鍵の利用・割り込みを示す記載はないが、実装と実行履歴は未確認。確定済み取引の観測に限る。

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| ds_scout_thin_backrun_bsc | fix | notes/earnersの相手・関数が未記載。実価格を使う設計だがガスは推定。15→8→4ブロックは探索窓の設定で実績ではない。 |
| ds_scout_thin_backrun_gnosis | fix | nomipoyoの記事のみ。実測ガス控除後に別取引2件以上という目標はあるが、相手・関数と達成値はデータなし。 |
| ds_scout_thin_backrun_l2 | fix | 6チェーン。相手・関数が未記載。価格取得は計画段階で、実測ガスの裏付けなし。 |
| ds_scout_thin_backrun_newchains | fix | 6チェーン。記事とSwapイベントのみ。Polygon・Gnosisが専用scoutと重複。価格・ガスの実測結果はデータなし。 |
| ds_scout_thin_backrun_polygon | fix | 記事のみで具体的な稼ぎ手の根拠なし。実価格とreceiptの実測ガスを使う設計。歪み前価格による評価は実行可能な交換額の確認が必要。 |
| ds_scout_thin_backrun_unichain | fix | notes/earners/unichain-0x2ab62fc2.mdと相手・契約あり。Swap V2/V3の記載のみで実際の呼び出し関数と現在のedgeは未確認。receiptガス・DexScreener価格の実績はデータなし。 |
| ds_scout_tx_forensics_gnosis | fix | 参照先はEthereumの過大推定例。Gnosisの模倣対象・関数が未記載。ERC20両側と実測ガスを使う設計だが、ネイティブ資産の収支確認が必要。 |
| ds_scout_uniswap_v4_earners | fix | 記事・PoolManager・Swapイベントのみ。稼ぎ手と呼び出し関数、価格・ガスの評価方法が不足。20件・プラス率60%以上は目標値。 |

直近ノートのds_scout_crash_liq_leftovers、ds_scout_leftover_share、ds_scout_leftover_rare_collateralは停止維持。ds_scout_leftover_fork_liquidatorsは**wait（稼働確認保留）**。試運転で15,000ブロック、機会0、errors 2、receipt 0→今回データなし。稼働manifestに掲載なし。根拠のMantle清算者は19件・73件ともガス控除後マイナス。新規清算禁止のため再投入しない。その他の停止済みds_も停止維持。

## 既存 bot

前回に個別数値がないものは「データなし→今回」で表示。抜粋が途中で切れている単位は確認できた範囲だけを判定した。

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| fast_morpho_base | fix | shots 85→90、errors 175→192（+17）、won/tie 0/0→0/0。今回lost 0、未決5、eval_errors 281、head_gaps 37,792、勝ち純益0ドル。method_not_supported。 |
| fast_aave_small | fix | データなし→Base・Arbitrum・Optimismでshots各0、missed 3・3・24、errors 97・199・711。前2チェーンはbackfill停止、Optimismは403。 |
| arb_paper_soneium | fix | データなし→750 polls全件model_only、verified 0、log_errors 144。2,250機会・6.07ドルは除外。 |
| arb_paper_celo | wait | データなし→4 polls、verified 0、errors 1。他者13取引・0.051ドルは除外。 |
| arb_paper_ink | wait | データなし→5 polls、verified 0、errors 0、log_errors 2。 |
| arb_paper_robinhood | wait | データなし→4 polls、verified 0、errors 1。 |
| atomic_arb_arb1 | wait | データなし→5 polls、verified 0、errors 0。 |
| auction_paper_comet | wait | データなし→Ethereumの6市場で各348 polls、shots各0。Arbitrumの確認できる2市場もshots 0。 |
| keeper_paper_beefy | fix | データなし→Baseでshots 2、taken 2、sim_ok 192、suspect 11、直近sim_ratio 0.00023。最大127.7915ドルは該当取引の試算との対応が不明で除外。Arbitrumは112 cycles、shots 0、最大−0.0431ドル。 |
| keeper_paper_convex | fix | データなし→57 cycles、461 pools、shots 0、errors 7。最大31.413ドルとshots 0の関係が不明。確認済み利益に算入しない。 |
| keeper_paper_pegkeeper | wait | データなし→346 polls、shots 0、最大純益−0.02ドル。 |
| keeper_paper_aura | wait（停止記録あり） | データなし→確認できる各チェーンで6 cycles、pools 0、shots 0。古い統計の可能性があり再開判断はしない。 |
| keeper_probe_equilibria | demote（停止維持） | 12月14日07:33のオーナー停止記録あり。残存統計はtxs 0。 |
| u_scout_tx_earners | wait | hits_24h 2,504→データなし。builderの記録件数とは区別する。 |
| u_earner_verify | wait | checked 30→データなし、plausible 2→データなし。 |
| u_earner_follow | wait | copyable 1→1、no_edge 11→11。唯一のcopyableの価格付き取引は20→20件。 |
| u_liq_missed | wait | slow_catchable 0ドル→データなし。 |
| liq_flash_l2（dryrun） | wait | 前回の借り手359人・候補0→データなし。05:00にサービスactive。P24の解消は未確認。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | 個別成績・現在の稼働状況ともデータなし。 |

本番のliq_flash_l2はpaper判定対象外。既存botの新規停止提案なし。単発の累積値だけでは24時間の停滞や連続した悪化を確認できない。

## 作り手への指示（上書き）

### DeepSeek（P29解消後）
1. **ds_scout_thin_backrun_bsc・gnosis・l2・newchains・polygon**：各対象チェーンのnotes/earnersから、送信者・呼び出し先・関数selector・証拠txを明記する。最新followでno_edgeの相手は除外。根拠が見つからない場合は未確認と記録し、模倣単位を増やさない。
2. **ds_scout_thin_backrun_bsc・gnosis・l2・newchains**：取引全体の受払を両側で集計し、receiptのgasUsed×effectiveGasPriceとネイティブ資産の実価格でガスを控除する。価格欠損はunpricedに分ける。newchainsはPolygon・Gnosisの専用scoutとの重複tx数とRPC回数を測定する。
3. **ds_scout_thin_backrun_polygon**：歪み前価格の評価額と、同額をQuoter等で交換できる実測額を分ける。実測額が取れない候補はmodel_onlyに残し、純益に加えない。
4. **ds_scout_thin_backrun_unichain**：0x2ab62fc2の証拠txから実際の呼び出し先・selectorを特定し、最新verify・followの判定を記録する。価格付き件数、unpriced率、実測ガス控除後の有効件数を比較する。
5. **ds_scout_tx_forensics_gnosis**：Gnosisの具体的な証拠txを示し、ERC20に加えてネイティブ資産の受払も照合する。収支が閉じない取引は除外。48時間20件・プラス率70%以上の集計と、直近24時間のP25達成件数を別々に出す。
6. **ds_scout_uniswap_v4_earners**：チェーンごとにPoolManagerと実際の送信者・呼び出し関数を照合する。複数Swapを同じtxでまとめ、全資産の受払と実測ガスを差し引く。片側だけの取引と価格欠損を除外する。
7. **全8本**：変更前後のruns、blocks_scanned、errors、priced、earners_count、実測純益を同じ集計期間でnotesに残す。P25の両側取引・1件0.05ドル以上・24時間に別取引2件以上を確認する。新しい清算単位は作らない。

### Opus向け（既存botの修正）
1. **fast_morpho_base**：method_not_supportedとeval_errorsをRPCメソッド別に集計し、対応する中継先で再計測する。未決5件を検出ブロック・時刻と確定取引の順番で追跡し、unknownを勝ちに含めない。
2. **fast_aave_small**：Base・Arbitrumのbackfill停止理由とOptimismの403を分けて、中継経由で対応可能な取得方法を確認する。復旧前後のhead_gaps、借り手数、missedを比較する。
3. **arb_paper_soneium**：log_errors 144件を非対応76件・キー要求60件・範囲超過8件に分けて対処する。取得先のhead以内に範囲を収め、Quoterで検証できたpollのみを成績にする。
4. **keeper_paper_beefy**：Baseの2件について検出時の報酬見積り、同じ取引のeth_callによる受取額、実測ガス、取得取引を照合する。検証導入後の純益と旧最大値を分離する。
5. **keeper_paper_convex**：最大31.413ドルの対象poolと観測時刻、shotsに入らなかった理由を記録する。報酬の実測、ガス控除、実行可否の各段階で除外件数を出す。

## オーナー向け
- P29：DeepSeek APIの残高追加を判断してください。04:50にもHTTP 402が6回発生し、作成・修正が進んでいません。
- P24：liq_flash_l2 dryrunのGRAPH_API_KEY登録状況と再起動の完了確認が必要です。キーの値は共有不要です。
- 05:00の利用可能メモリは6,498MB。確保目標800MBを上回っています。サーバー増強・有料RPC契約・既存bot停止の新規提案はありません。

---
判定役：ChatGPT。promote：なし。この回で止めるds_：なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
