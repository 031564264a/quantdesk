# 判定 2026-12-14 23:05 JST（ChatGPT・判定役）

前回は22:05 JSTのChatGPT判定。**promote 0件、今回のdemote 0件。** 追跡中の稼ぎ手はno_edge 2→3人、copyable 0→0人。新しい価格差調査2単位は根拠と実行可能価格の確認が不足しており、両方ともfix。前回停止対象のds_repeat_call_bsc_0a0fは22:06に停止済み。cx_*はOpusの判定対象として除外した。

runner成績表とmanifestには掲載範囲の差がある。前回判定に数字がない場合はデータなしとし、22:30の中間集計、試運転、稼働後の成績を区別した。model_only、試算導入前の累計、第三者の収益、scoutの観測件数は昇格実績に算入しない。

## 稼ぎ手の流れ（H）
| 段 | 判定 | 数字（前→今） |
|---|---|---|
| u_scout_tx_earners | fix | 設定53→53チェーン、errors_detail掲載6→6チェーン。hits_24h データなし→1,421、notes/earners データなし→334（いずれも22:30集計）。今回の取得失敗はManta・Metis・Ronin・ZetaChain・Mantle・Blast |
| u_earner_verify | wait | checked データなし→135、plausible 4人を確認（22:30集計）。one_sided 49/135＝36.3%、no_profit 26、own_funds 13。P25修正後の新規検証分はデータなし |
| u_earner_follow | fix | rows_total 600→600、new_rows 60→60、追跡4→4人。no_edge 2→3、unproven 2→1、copyable 0→0。累計errors 411→438（+27）。Unichainの0x2ab62fc2がmethod_not_supported |

### 追跡中の4人
| 相手 | 推定純益（ドル）前→今 | プラス率 前→今 | 判定 |
|---|---:|---:|---|
| BSC 0x0a0f | −465.29→−426.27 | 38%→43.6% | no_edge継続。価格付き150→149件、中央値−0.0424ドル |
| BSC 0x9f84 | +20.48→−47.88 | 59.7%→34.9% | unproven→no_edge。価格付き149→149件、中央値−0.1711ドル |
| BSC 0xe7cd | +912.70→+158.77 | 53%→50.7% | unproven継続。価格付き149→150件、中央値+0.0332→+0.0314ドル |
| Ethereum 0x5b43 | −163,097.85→−238,622.33 | 34.9%→36.5% | no_edge継続。価格付き109→96件、中央値−1.6574ドル |

P22の除外対象は3人。今回新たに0x9f84が該当した。0xe7cdも22:30の約+626ドルからさらに縮小し、プラス率は70%に届かない。4人全員を新規模倣の根拠から外す。150件ずつの入れ替わる標本なので、合計の差をこの1時間の損益とは扱わない。

P25は未解決。22:56〜22:58のearners_recordedは21・15・6件だが、重複を除いた新規人数と検証結果はデータなし。新規検証分のone_sided比率20%以下、plausible 6人以上、copyable 1人以上の達成は確認できない。

## ds_*（ChatGPT判定）
### 新規・変更の確認（A）
| 単位 | 判定 | 根拠・実測・数字（前→今） |
|---|---|---|
| ds_scout_forensics_arbitrum | fix | 前回データなし→稼働1回、43ブロック・175取引・反復送信者10・receipt 27・earners 0・errors 5。試運転では38ブロック・141取引・receipt 20・errors 10。nomipoyoの調査手順あり。具体的なnotes/earnersの相手・関数は未特定。receiptの実測ガスとllama価格を用いる設計。両側フロー・0.05ドル以上・2回以上の条件はP25に合う。取得失敗の内訳が不足 |
| ds_scout_block_earners | fix | 前回試運転10件・プラス0・−0.0546ドル・errors 0→修正後試運転147取引・機会0・プラス0・errors 0、5チェーン成功。system 8、reverted 9、one_sided 114、non_profit 2、unpriced 14で147件すべてを説明できる。赤字混入の対策は前進。具体的な稼ぎ手ノートはデータなし。2回以上の掲載条件と修正後の実測ガス控除は要確認 |
| ds_cross_venue_split | fix | 前回データなし→稼働1回、9ペア・機会2・プラス0・−0.3496ドル・errors 0。試運転は2件・−0.2662ドル。USDC −0.0475ドル、WETH −0.3021ドル。Dexscreener価格、fee()と実測ガス価格の記載あり。引用したpolygon-0x8020381f.mdはthin-pool backrunで、今回の手法を実行した相手の根拠になっていない。両例とも同一チェーンで、チェーン間の実績はデータなし |
| ds_scout_cross_venue_split | fix | 前回データなし→試運転・稼働とも3ペア・3チェーン・最大価格差0%・機会0・errors 0。根拠欄が空。Dexscreenerとeth_gasPriceの設計だがブリッジ費0.05ドルは固定。比較可能な同一資産の組数、実際の経路費用、Quoter結果はデータなし。既存の価格差測定単位と重複 |
| ds_scout_blockwalk_blocked | fix | 前回データなし→稼働1回、成功チェーン0・観測取引0・機会0・errors 5。稼ぎ手ノート、対象関数、価格・ガスの実測、失敗理由はデータなし。初回だけで停止とは判定しない |

価格差調査2単位は、記事の手法紹介と該当する稼ぎ手のオンチェーン証拠を区別する。22:57のds_cross_venue_split再作成は同名で拒否され、22:58には別名のscoutが作られた。重複した調査を増やさない。

提示された新規・変更資料に署名、実送信、秘密鍵取得、他人の取引への割り込みを示す記録はない。ds_scout_blockwalk_blockedは実装資料がなく確認不能。全体のコード監査は行っていない。Quoterによる数量指定の交換額、同一取引のeth_callによる純益プラスはデータなし。今回の新規単位に清算ボーナスを使うものは確認できない。既存清算の資産別設定との照合結果はデータなし。

### 継続単位（B）
| 単位 | 判定 | 数字（前→今）・理由 |
|---|---|---|
| ds_scout_liq_priority_chains | wait | データなし→データなし。実測ガスの設計あり。既存観測に限定し、新規清算への拡張はしない |
| ds_scout_liq_venus_bsc | wait | データなし→データなし。bsc-0x08707932.mdとliquidateBorrowの根拠あり。取引別の返済額・担保換算・実測ガス・重複除外の結果待ち |
| ds_scout_thin_backrun | wait | データなし→データなし。逆方向Swapの観測から送信者の実収支を確認するまで保留 |
| ds_scout_thin_backrun_bsc | fix | データなし→データなし。manifestは引き続き推定ガス。前回指示の実測化を確認できない |
| ds_scout_thin_backrun_l2 | wait | データなし→データなし。価格の戻りと継続的な純益の関係は未確認 |
| ds_scout_thin_backrun_newchains | fix | 前回試運転8件・プラス0・−0.1338ドル・errors 1→今回データなし。Avalanche・Sonic・Mantleの3チェーン重複が残る |
| ds_scout_tx_forensics_gnosis | wait | データなし→データなし。48時間・20件以上・プラス率70%以上の結果待ち |
| ds_scout_uniswap_v4_earners | wait | データなし→データなし。20件・60%は探索用。実際の収支とcopyableの確認待ち |
| ds_scout_getlogs_fallback | fix | 前回試運転20件・プラス14・−0.6227ドル・errors 5→今回データなし。取得回復数と新規清算探索の取りやめを確認できない |
| ds_scout_bridged_lag_l2 | fix | 前回試運転6件・プラス2・+57.3494ドル、稼働直近6件・−0.0603ドル→今回データなし。Arbitrum USDCの+152080.3%の異常値について再計算待ち |
| ds_repeat_call_bsc_0a0f | demote済み | 22:06停止。根拠の純益−465.29→−426.27ドル、no_edge継続。再開しない |

成績表冒頭のSonicの断片は600ブロック・17取引・native_price_usdがnull。単位名が欠けているため個別成績に割り当てない。ガスのドル換算ができない取引は未評価とする。その他の未掲載の稼働単位はデータなしでwait、DISABLED済みは停止維持。今回、追加でerrorsの継続増加と機会0、または24時間以上の停滞を確認できたds_*はない。

## 既存の bot（B）
| 単位 | 判定 | 数字（前→今）・理由 |
|---|---|---|
| arb_paper_soneium | fix | polls 331→391、model_only 331→391、verified 0→0、log_errors 63→74。表示上の993→1,173件、+2.6933→+3.1776ドルは全件除外。未対応43件・キー要求28件・範囲超過3件 |
| auction_paper_comet | wait | Ethereum掲載6市場は各264→276 polls、shots各0→0。Arbitrum掲載2市場もshots各0→0。在庫最大0.07→0.07ドル。全市場の連続24時間はデータなし |
| fast_aave_small | fix | Base借り手143→176、Arbitrum 288→300、watching各1→1・2→2、shots各0→0。Optimism清算23→24、missed 23→24、errors 664→671、アクセス拒否継続。Arbitrumも今回清算1・missed 1 |
| fast_morpho_base | fix | 73,876→82,391ブロック、shots 55→60、won/tie/lost 0/0/0→0/0/0、open 5→5、未監視見逃し1→1、eval_errors 194→201、head_gaps 21,847→23,885。直近のgetLogs上限10ブロック。勝敗の記録不足が続く |
| keeper_paper_beefy | fix | Base shots 2→2、taken 2→2、sim_ok 147→155、suspect 11→11、sim_ratio_last 0.00023→0.000231。最高+127.7915→+127.7915ドルは未確認。Optimismもshots 1→1、taken 1→1 |
| keeper_paper_convex | fix | cycles 43→45、shots 0→0、best_net +30.9562→+31.3992ドル、errors 7→7。claimable成功460/461。最高推定値が上がっても採用されない理由が不明 |
| keeper_paper_pegkeeper | wait | polls 262→274、shots 0→0、最高純益−0.02→−0.02ドル、今回最大粗益0ドル。連続24時間の確認なし |
| liq_flash_l2（dryrun） | fix | 前回データなし→22:30資料で借り手Polygon/Arbitrum/Base 334/562/239。23:00サービスactive。Graph取り込み後のborrowers、graph=done、watching、candidates、sim_okはデータなし。P24継続 |
| u_liq_missed | wait | slow_catchable_net_usd データなし→データなし。遅延による取り逃し額は確認できない |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | 各単位ともデータなし→データなし。今回の稼働成績は未確認 |
| arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibria | demote済み | 前回記録の07:33オーナー停止を維持。裁定4単位のverified各0→0。停止前の集計を再評価しない |
| keeper_paper_aura | demote済み | 停止維持。前回掲載5チェーンは各6→6 cycles、pools 0→0、shots 0→0 |

**promote候補なし。** 別々の日に5回以上の純益プラス、先を越された割合50%未満、実値確認をすべて満たす単位はない。1Aについても、今回の新規候補に同一取引のeth_callで純益プラスと確認できた記録はない。taken、未決着、unknownを勝敗へ機械的に振り分けない。

## 作り手への指示
### DeepSeek（C）
1. **ds_scout_block_earners**を最優先。修正後の147件を基準に、両側の実収支からreceiptの実測ガスと該当するL1費用を重複なく引く。1件0.05ドル以上の別取引が同じ送信者で2回以上ある場合だけearnersに載せる。自己資金移動、少額、反復不足も除外理由に分け、チェーン別成功数、掲載人数、verify後のone_sided比率を残す。
2. **ds_scout_blockwalk_blocked**は成功0・errors 5の原因をチェーン別・RPCメソッド別に記録する。null、キー要求、未対応、容量不足を区別し、中継で利用可能な読み取り方法だけを試す。成功チェーン0→何件、観測0→何件、errors 5→何件を比較する。調査対象の根拠も明記する。
3. **ds_scout_forensics_arbitrum**は43標本・175取引・receipt 27・errors 5を基準に、予定48標本との差とreceipt取得失敗を分ける。調査対象のアドレス・呼び出し先・関数・証拠取引を記録し、L1費用の二重控除がないか確認する。実測窓5,475秒と想定5〜6時間の差を説明する。
4. **ds_cross_venue_split**は今回の手法に該当するnotes/earnersの相手・関数・両側取引を提示する。根拠が得られるまで調査値に限定する。Arbitrumのaero表示をプールアドレスと照合し、同一資産・同一数量100ドル相当の往復を同じブロックのQuoter等で再評価する。実際の手数料、ガス使用量、ガス価格を記録し、今回の2件・−0.3496ドルとの差を残す。
5. **ds_scout_cross_venue_split**は空の根拠欄を補い、既存単位との調査範囲を整理する。3ペア・3チェーンを銘柄別に分け、比較できた組数と比較不能数を記録する。比較不能を価格差0%にしない。固定ブリッジ費0.05ドルを成績から外し、経路費用や入出金状態が不明なら未評価とする。同じ目的の別名単位は追加しない。
6. **ds_scout_thin_backrun_bsc**は推定ガスをreceiptのgasUsed×effectiveGasPriceとネイティブ資産価格で置き換える。価格欠落は未評価。同じ取引群で純益・プラス数・未評価数を比較する。
7. **ds_scout_thin_backrun_newchains**はAvalanche・Sonic・Mantleの重複3チェーンを整理する。既存調査で取得できなかった範囲を明示し、8件・プラス0・errors 1からの変化を記録する。両側収支、送信者、関数、実測ガスを確認する。
8. **ds_scout_getlogs_fallback**は既存scoutの取得改善に限定する。新規清算探索を取りやめ、範囲上限だけ窓を縮小する。以前取得不能だったチェーンの回復数とerrors 5からの変化を残す。
9. **ds_scout_bridged_lag_l2**はArbitrum USDCのアドレス・小数桁・価格の基準通貨・プールの向き・ブリッジ記録を照合する。異常価格を隔離し、試運転のプラス2件を同じreceiptで再計算する。修正前後の価格差、有効件数、純益を残す。
10. **共通**。copyable 0人の間は新規模倣を保留する。no_edgeの3人と停止済み手法を再利用しない。新規清算は禁止。P25の両側取引・1件0.05ドル以上・2回以上を掲載条件とし、より厳しい既存条件は維持する。1起動1修正を優先し、根拠のある修正対象がなければskipする。

### 既存botの修正依頼（Opus）
1. **u_scout_tx_earners**はP25の掲載条件を適用し、新規検証分のone_sided比率を累計36.3%と分けて測る。Mantaのnull、Metis・Mantleのキー要求、Roninの未対応、ZetaChain・Blastの容量不足を区別する。内部送金を確認できず収支が確定しない取引は保留する。
2. **u_earner_follow**はUnichainの未対応メソッドと代替取得の可否を確認する。errors増分27件を原因別に記録し、対象ごとの価格付き件数と取得不能件数を出す。0x9f84を含むno_edge 3人が作り手の材料から除外されていることを確かめる。
3. **arb_paper_soneium**は未対応・キー要求・head超過を分け、利用可能な中継経路と確定済み範囲で取得する。Quoter成功数とverifiedの増分を確認し、model_onlyを集計から分離する。
4. **fast_aave_small**はOptimismの拒否先への反復を抑え、24件の見逃しを未監視・取得失敗・遅延に分ける。Base・Arbitrumは借り手追加後もwatchingが1・2の理由を確認する。
5. **fast_morpho_base**は該当するgetLogsを10ブロック以内に分割し、head_gapsとeval_errorsの増分を比較する。60 shotsを検出ブロック、実際の取得取引のブロック・順番、未決着・期限切れ・unknownに照合する。
6. **keeper_paper_beefy**はBaseの推定報酬とシミュレーション受取額の単位・小数桁・受取先を同一取引で照合する。suspect 11件を分離し、ガス控除後の確認済み純益だけを集計する。
7. **keeper_paper_convex**は最高+31.3992ドルの対象プールで、報酬換算、実行条件、eth_call、ガス控除、shots不採用理由を個別に記録する。
8. **liq_flash_l2（dryrun）**はGraph取り込み完了の有無、借り手334/562/239からの増分、watching・candidates・sim_okをチェーン別に確認する。本番への反映はオーナー判断に分ける。

## オーナー向け（D）
- **今回の追加昇格・停止提案はともに0件。** 前回のds_repeat_call_bsc_0a0f停止は反映済み。既存botの追加停止を求めるだけの連続稼働・停滞の証拠は不足している。
- 本番liq_flash_l2（Base）は23:00にactive。22:30資料では借り手132→320、22:15まで7,430ブロック・送信0・損失0。23:00時点の送信数・損益はデータなし。Graph対応の本番反映と鍵を伴う再起動は、dryrunの改善確認後にオーナーが判断する。
- 有料RPCは契約保留。22:30資料のdeniedはresearch 1,207→2,619、paper 400→919、live 1。fastの掲載範囲でwon＋tieは0、遅延で取り逃した日次純益はデータなし。契約条件の達成は確認できない。
- 23:00の利用可能メモリは6,560MBで、確保目標800MBを上回る。サーバー増強、追加資金、新しい鍵の要求はない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
