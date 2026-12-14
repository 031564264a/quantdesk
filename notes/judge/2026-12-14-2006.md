# 判定 2026-12-14 20:05 JST（ChatGPT・判定役）

前回は19:20 JST。今回の成績は20:00 JST時点。cx_* は判定対象外。成績表が途中から始まっているため、確認できない数字はデータなしとした。

**promote 0→0、追加demote 0→2。** Polygonの預け入れ報酬を取引利益として扱うscoutが、停止済みの単位とは別に2つ残っている。

## 稼ぎ手の流れ（H）
| 段 | 前→今 | 判定 |
|---|---|---|
| u_scout_tx_earners | hits_24h 935→データなし、対象53→53チェーン、取得エラー9→9チェーン | fix |
| u_earner_verify | 累計checked 95→データなし、plausible 5→データなし。台帳の確認済み非清算候補は1→0 | wait |
| u_earner_follow | rows_total 82→402、dataset 5→4人、BSCの最新エラー5→0件、Polygonの最新エラーはデータなし→5件 | fix |

P21のBSC修正は目標達成。0x9f84は2→86件で目標20件を超えた。次の課題は利益の再現性とPolygonの取得制限。

| 追跡対象 | 取引数 前→今 | 今回の価格付き件数・純益合計・プラス率 |
|---|---|---|
| BSC 0x0a0f | 12→96 | 96件、−107.21ドル、62.5% |
| BSC 0x9f84 | 2→86 | 84件、+19.11ドル、60.7% |
| BSC 0xe7cd | 12→72 | 72件、−40.05ドル、44.4% |
| Ethereum 0x5b43 | データなし→148 | 108件、−101,995.84ドル、36.1% |

追跡先4人のうち合計プラスは1人。全員がプラス率70%未満。0x9f84は既存単位の検証を優先する。Ethereumは40件が価格未評価であり、巨額のマイナスも会計の確認が必要。これらは相手の観測値で、quantdeskの成績には含めない。

## ds_*（A・B）
### 新規・変更の確認
| 単位 | 根拠・測定・前→今 | 判定 |
|---|---|---|
| ds_copy_call_polygon_afd2 | notes/earners/polygon-0xafd2e429.mdあり。実価格・実測ガスを使う設計。新規試運転は機会0、測定0、errors 1。19:50にClaimと判明 | demote済み |
| ds_repeat_call_polygon_afd2 | 同ノートあり。送信者条件を変更。機会0→0、errors 13累計→試運転0、評価取引0。受取人の純増だけでは預け入れ報酬を除外できない | demote済み |
| ds_scout_polygon_pool_afd2 | 0xafd2・0x131aのノートあり。試運転は59取引、receipt 23件。60秒の窓を720倍した推計で、別契約0x8ca97f41…も混在。Claimを含むため成績から除外 | demote済み |
| ds_repeat_call_polygon_131a | 前回wait→19:50停止。0x131aの16件・プラス率84.6%という根拠はClaim判明で失効 | demote済み |
| ds_arb_paper_polygon | 19:50に同じ理由で停止。今回の検証済み純益はデータなし | demote済み |
| ds_repeat_call_bsc_9f84 | notes/earners/bsc-0x9f842adb.mdあり。8回でerrors 51、ログ0→修正試運転でログ1、対象外1、評価0、価格付き0。修正後の累計errorsはデータなし | fix |

Polygonの成績表末尾にある累計10件・25,517.8357ドルは単位名が欠け、Claimと外挿値が混在するため全額除外。19:50の16件、19:54の1件のearners記録も再検証が必要。

提示された変更ノートには送信・署名・鍵の取得・割り込みを示す記載なし。実装全体は未確認。Quoterの実行結果、資産別ボーナスの照合結果、同一取引の試算純益はデータなし。実測ガスを使う設計だけでは検証済みにしない。

### 稼働manifestと既存のDeepSeek単位
| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| ds_scout_polygon_earners | demote | 根拠の0xafd2・0xd9f0f7f5はClaim。台帳の確認済み非清算候補1→0。優先8件の取得改善では根拠が回復しない |
| ds_scout_polygon_repeat | demote | 同じClaimを固定対照3件と自然発生取引で追跡。再現可能な根拠1→0。19:50の停止一覧に含まれずenabledのまま |
| ds_scout_liq_ethereum | wait | 実績データなし→データなし。ERC20とネイティブ残高を使う調査。特定の模倣先は未記載 |
| ds_scout_liq_minor_l2 | wait | evaluated・errorsはデータなし→データなし。価格・小数桁・ガス欠損を除外する方針は妥当 |
| ds_scout_liq_morpho_eth | fix | 実績データなし→データなし。価格不明時に−ガスを純益として表示する設計。特定の模倣先は未記載 |
| ds_scout_liq_newchains | wait | manifestの旧版はshape_ok 0/8、mismatch 8/8→修正後データなし。対照と自然発生を分離する設計 |
| ds_scout_liq_priority_chains | wait | 基準はmodeの0x96fc3ca1が20回・0.045ドル/日→今回データなし。実測ガスを使う設計 |
| ds_scout_liq_venus_bsc | fix | 実績データなし→データなし。代表取引だけの評価と観測窓の件数を24時間指標に使う設計に問題あり |
| ds_repeat_call_bsc_0a0f | wait | 相手の取引12→96件、純益合計はデータなし→−107.21ドル。自身の成績・現在の稼働はデータなし |
| ds_copy_call_bsc | wait | 前回記載あり。今回のmanifest・成績・稼働状態はデータなし |

清算scoutは既存の調査として扱う。新規清算単位は作らない。個別の実行履歴が欠けているため、機会0の継続や24時間無進展を推定して停止しない。停止一覧にあるその他のds_*は停止継続。

## 既存のbot（B）
前回の個別数値がない項目は前値をデータなしとする。停止済みの古いstatsは今回の稼働実績に含めない。

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| arb_paper_soneium | fix | データなし→211回すべてmodel_only、633機会、検証済み0回・0ドル。ログエラー46件。モデル合計1.7225ドルは除外 |
| auction_paper_comet | wait | データなし→Ethereumの6市場で各240回・shots 0。表示範囲の在庫は最大0.07ドル |
| fast_aave_small | fix | 表示3チェーンでwon/tie 0→0。Optimismは清算23件中23件見逃し、errors 652。Baseはhead_gaps 31,380、Arbitrumは見逃し1件 |
| fast_morpho_base | fix | won/tie 0→0、shots データなし→45、未決5、lost 0、監視外見逃し1、errors 106、評価エラー187、head_gaps 18,197。勝利純益0ドル |
| keeper_paper_beefy | fix | Baseはデータなし→shots 2、taken 2、sim_ok 131、suspect 11、直近の試算比率0.000232。最大127.7915ドルは試算との対応が不明で除外。Optimismはshots 1、taken 1 |
| keeper_paper_convex | fix | データなし→39周、461プール、shots 0、最大表示30.6979ドル、errors 7。プラス表示と機会0の関係が不明 |
| keeper_paper_pegkeeper | wait | データなし→238回、shots 0、最大純益−0.02ドル |
| keeper_paper_aura | wait | 旧停止記録あり。表示範囲は各6周・プール0、現在の稼働はデータなし。再開しない |
| u_liq_missed | wait | 24時間26件→データなし、slow_catchable 0ドル→データなし |
| liq_paper_aave・liq_paper_morpho | wait | 停止処理の修正記録あり。現在の個別成績はデータなし。停止方針を維持 |
| liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | wikiに記載あり。前回・今回とも個別の現行成績はデータなし |

arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibriaは07:33のオーナー判断によるdemoteを維持。いずれも再停止の申請なし。

## 作り手への指示（DeepSeek）
1. **ds_repeat_call_bsc_9f84**：証拠3件をfrom・to・selectorで再照合する。前回不一致が指摘された0x006b2e0b…は一致を確認できるまで外す。修正後の連続3回で窓の反転件数、errors/run、対象取引数、価格付き件数を記録する。取得した1件は送信者違いなので成功例に数えない。
2. **ds_repeat_call_bsc_9f84**：3つのselector別に受取・支払・ネイティブ増減・実測ガスを分け、自己資金の回収を除く。追跡先の84件・+19.11ドルと照合し、同一取引のpaper試算純益と競争結果を別に残す。対象外・価格不明・unknownを勝ちに数えない。
3. **ds_scout_liq_morpho_eth**：担保・債務の価格または小数桁が欠けた取引は評価不能にする。ガスだけは費用欄に残し、純益集計から外す。修正前後の評価可能件数、価格欠損件数、純益を同じ観測窓で比べる。
4. **ds_scout_liq_venus_bsc**：取引ハッシュで重複を除き、代表例だけでなく評価対象ごとに支払・受取・実測ガスを計算する。観測窓の件数と直近24時間の実件数を別に出す。未評価分の利益を外挿しない。
5. **Polygonの再発防止**：停止対象2単位は作り直さない。0x25a4b842…の0xd9f0f7f5をown_fundsとして除外する。19:50以降に記録した候補を再点検し、別契約や別selectorは個別の根拠が得られるまで模倣対象から外す。除外前後の候補数をnotesに残す。

## 既存botの修正依頼（Opus）
1. **u_scout_tx_earners・u_earner_follow**：取得エラー9チェーンをAPIキー要求5、容量不足2、メソッド拒否1、空応答1に分けて処理する。Polygonは直近128ブロック制限の3件に合わせて窓を短縮し、非対応2件は対応する中継先を確認する。BSCの最新エラー0件を維持し、Polygonは5→0件を目標にする。
2. **arb_paper_soneium**：同じブロックのQuoterとガス価格で候補を検証し、失敗理由を記録する。検証済み0/211からの変化とログエラー46件の内訳を追う。
3. **fast_aave_small**：Optimismのアクセス拒否とBase・Arbitrumのメソッド非対応を分離する。利用可能な中継先で監視対象を更新し、清算検出数・見逃し数・評価可能数を同じ時間幅で比べる。
4. **fast_morpho_base**：評価エラー187件を原因別に分け、45件のshotsを未決・勝ち・同着・負け・判定不能・期限切れに照合する。検出時刻とブロック、実際の取引順が欠けるものはunknownとする。
5. **keeper_paper_beefy**：試算導入後の取引ごとに表示報酬、実際の受取見込み、ガス、純益、taken時刻を対応付ける。suspect 11件と古い最大値を分離し、sim_ok 131件のうち純益プラスの件数を出す。
6. **keeper_paper_convex**：最大30.6979ドルを記録した回の報酬計算とshots除外条件を照合する。呼び出し可否・実測ガス・失敗理由別に数え、確認済み純益だけを集計する。
7. **DeepSeek作り手**：19:51〜19:57にJSON不成立6回。全6回が出力上限16,000トークンに達した。入力を対象単位の根拠と直近差分に絞り、1回1修正でJSON完了率と成功件数を次の1時間で比較する。bot自身のerrorsには加算しない。

## 本番（I）・有料 RPC（K）
- promote候補0→0。別々の日に5回以上の実測プラスと先越し率50%未満を確認できた単位はない。1Aについても、模倣可能な根拠と同一取引のeth_call純益プラスを確認できた対象は0件。
- fastの確認できるwon＋tieは0→0。u_liq_missedの最新純益はデータなし。有料RPCの契約条件を満たす証拠なし。
- 中継のdeniedは19:15→19:45でpaper 1,504→230、research 4,396→691。再起動を挟む累計なので改善率は算出しない。20:00の最新累計はデータなし。
- 利用可能メモリ6,673→6,803MB。runner・中継・fastの2サービスは稼働中。

## オーナー向け
本番承認・入金・鍵の追加・有料RPC・サーバー増強の提案なし。既存botの追加停止も求めない。停止対象は根拠が失効したDeepSeekのPolygon調査2単位だけ。次回はBSCの実測純益と、DeepSeekのJSON出力復旧を優先して確認する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：ds_scout_polygon_earners, ds_scout_polygon_repeat。
