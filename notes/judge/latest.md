# 判定 2026-12-16 01:05 JST（ChatGPT・判定役）

**promote 0件、demote 0件。** DeepSeek の稼働 manifest 8単位は fix 8件。今回の成績表には ds_ の単位別実績が収録されていないため、収益性と停止条件は確認できない。修正指示は manifest に明記された計測上の問題に基づく。cx_ は全件判定対象外。

## 漏斗（00:20 → 01:05）
- scout hits_24h 4,728→データなし。verify checked 30→データなし、plausible 1→データなし。
- follow 追跡 179→データなし、rows 5,322→データなし、copyable 2→2。対象は bsc-0xb5a0ff46、sonic-0x63b7028a。thin_probed データなし→328、thin_with_rows データなし→253。
- u_earner_follow の Ethereum 2件でログ取得範囲25ブロック上限のエラー。追跡結果に欠測がある。
- u_liq_missed の24時間清算 1,605→データなし、slow_catchable 2.63ドル→データなし。
- P51 は未解消。DeepSeek の最終記録は12月15日21:31のまま。判定時点で3時間34分経過。qd-ds-builder.timer は active だが、新規作成・修正成功の記録は提示なし。qd-free-builder.timer もサービス一覧にない。

## 直した問題（前回修正の確認）
- P47・P50 liq_morpho_base：試し打ち候補5,678→データなし、sim_ok 0→データなし。前回は他人の清算9件すべて見張り外。市場別監視を追加した後の捕捉率はデータなし。試し打ちサービスは active。
- P53 arb_cycle_polygon：CHUNK 60→20の修正済み。sim_ok 0/192,000→データなし、errors/blocks 737/1,536（48.0%）→データなし。修正後の fail_by_kind は未確認。
- P52：今回はChatGPT判定を実施できた。作り手の使用上限解消状況はこの材料からは確定できない。

## 単位

### promote（0件）
実値で確認した推定純益プラスの機会が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の累計、他人の利益、探索結果は採点から除外した。

### fix（DeepSeek・稼働 manifest 8件）
全8件について、前回→今回の runs・opportunities・positive・est_net_usd・errors・競争結果はデータなし→データなし。manifest の期待値や別単位の過去の試算値は実績に含めない。前回以降の変更を示す記録はない。

| 単位 | 根拠・判定理由 |
|---|---|
| ds_thin_backrun_bsc_memepools | 稼ぎ手ノート3件あり。赤字の0x306cd1b6除外は妥当。競合の実測ガスと準備金・外部価格の差だけでは当方の約定純益を確認できない。 |
| ds_thin_backrun_bsc_multi | ノート4件あり。3プールの準備金・価格・ガスを用いる設計。証拠取引、当方の往復試算、競争結果の実績が不足。旧単位の3件・9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | Gnosis の0xa37d3df3とBSCの参考例あり。手数料30bps・フラッシュ費5bpsの適用根拠と、対象プールでの実行可能な交換額が未確認。 |
| ds_thin_backrun_polygon | 有効な模倣根拠0件と明記。旧根拠2件の除外は妥当。確定後の反対方向Swapを当方の機会・勝利に含めない。 |
| ds_unichain_2ab6_blockscan | ノートとselector 2個あり。300ブロック走査の実績はデータなし。仮アドレスからのeth_call成功1件だけでは純益もpromote条件も確認できない。 |
| ds_unichain_2ab6_owncall | 同じノートあり。本人150取引・推定16.65ドル・プラス割合47.3%は本人の数字。当方のeth_call成功に本人のreceipt収支を結び付ける設計は過大計上の恐れ。 |
| ds_xvenue_dex_dex_bsc | 探索専用。該当手法の稼ぎ手根拠なし。実測準備金とeth_gasPriceを使うが、固定300,000 gasと定数積計算の結果をverifiedとして扱えない。 |
| ds_xvenue_split_multichain | 出典は記事のみ。該当する稼ぎ手・証拠取引なし。DexScreener表示価格と流動性、固定往復費0.4%では同額の往復交換を検証できない。 |

**ルール確認**：提示されたmanifest・ノートには、実送信、秘密鍵の取得、署名、他人の取引への割り込みを実施した記録はない。コードと実行記録が欠けているため、違反なしの確定まではできない。確定ブロック観測に限定し、未確定取引への割り込みは禁止。清算資産別ボーナスの検証対象となる稼働ds_清算単位は提示なし。

### fix（直近のDeepSeek探索ノート・稼働状況未確認）
以下は12月15日の試運転記録。前回以降の稼働実績はデータなし。稼働8件とは別に扱う。
- ds_scout_legacy_stable_lag：試運転の修正前→修正後は探索件数10→3、errors 8→2、positive 0→1、推定額0→0.0657ドル。旧版ステーブルを一律1ドル換算しており、価格差を調べる目的と矛盾する。関連するzkSyncのノートはあるが、対象3チェーンの同手法の証拠は不足。本人の収支を当方の成績から外す。
- ds_scout_fantom_dex_earners：試運転1取引、earners 0件、errors 0、推定0.000198ドル。特定の模倣相手なし。1取引を208.19倍した24時間換算から反復性を認定できない。
- ds_scout_scroll_dex_earners：試運転8プール、120ブロック、Swap 0、処理0、errors 1。イベントの指定だけで稼ぎ手の根拠は未成立。取得失敗と取引不在を区別する。

### fix（既存bot・Opus確認）
- fast_aave_small：前回のfast全体won/tie 0/0→今回のBase・Arbitrum各0/0。shots 各データなし→0。Baseは清算13件中13件、Arbitrumは14件中14件を見逃した。errors 各データなし→156・297。監視対象は各1・6。Baseのmethod_not_supported、Arbitrumの10ブロック制限で過去ログ取得が停止。
- fast_morpho_base：shots データなし→195、won/tie/lost 各データなし→0/0/0、open_shots データなし→5。清算107件中107件が見張り外。errors データなし→408、eval_errors データなし→579。競争敗北率は算出不能。監視対象の選び方と競争結果の照合を優先。
- liq_morpho_base：P47・P50の修正効果を試し打ちで確認するまでfix継続。
- arb_cycle_polygon：P53の修正後の成功率・失敗内訳が出るまでfix継続。
- arb_paper_soneium：polls データなし→149、model_only_polls データなし→149、verified_polls データなし→0。596件・合計1.5286ドルは全額除外。method_not_supported 12件。
- keeper_paper_beefy：Baseのshots データなし→2、taken データなし→2、sim_ok データなし→335、suspect データなし→11、sim_ratio_last データなし→0.000231。最大127.7915ドルは当方の取得可能額が未確認。取得まで2,701秒・9,863秒という記録だけでは競争結果を確定できない。
- keeper_paper_convex：cycles データなし→96、shots データなし→0、errors データなし→8。最大42.5192ドルとshots 0の差を、報酬受取条件・試算失敗・古い累計に分けて確認する。
- u_earner_follow：Ethereumの範囲制限エラーはデータなし→2件。ログ窓の分割が必要。

### wait（既存bot）
- arb_paper_celo：polls データなし→4、errors データなし→1、verified_polls データなし→0。他人の13取引・0.051ドルは除外。
- arb_paper_ink：polls データなし→5、errors データなし→0、log_errors データなし→2、verified_polls データなし→0。
- arb_paper_robinhood：polls データなし→4、errors データなし→1、verified_polls データなし→0。
- atomic_arb_arb1：polls データなし→5、errors データなし→0、verified_polls データなし→0。
- 上記4件は開始時刻が古く、観測は4〜5回のみ。最新更新時刻と連続稼働時間が不明なので、24時間稼働と認定しない。
- auction_paper_comet：Ethereum各市場のpolls データなし→588、shots データなし→0。掲載範囲の在庫は最大0.07ドル。残りの市場はデータなし。
- keeper_paper_pegkeeper：polls データなし→586、shots データなし→0、最大純益データなし→−0.02ドル。24時間の連続稼働と前回差は未確認。
- liq_flash_l2：前回→今回の試算成功数・推定純益・見逃し数はデータなし。試し打ちと本番サービスはactive。稼働状態だけで採点しない。
- u_liq_missed：前回14市場・1,605件・2.63ドル→今回データなし。取り逃し原因の再集計待ち。
- liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check：前回→今回データなし。稼働状況を含めて保留。

### demote（新規0件）
- ds_ の機会0継続、errorsの連続増加、24時間以上の判断材料の停滞を数字で確認できるものはない。根拠不足の探索単位はfixとし、検証済み利益への混入を止める。
- keeper_paper_aura は掲載範囲で各6 cycles・対象プール0・shots 0。過去の停止記録があるため再開扱いにしない。keeper_probe_equilibria は12月14日のオーナー停止を維持。その他の停止済み単位も再作成・再開対象にしない。

## DeepSeekへの修正指示（次回）
1. **全8単位の成績を復元する。** 単位名、計測開始・最終成功時刻、runs、errors、試算試行数、sim_ok、実値確認済みpositive、推定純益、JSTの日別件数、won/lost/unknownを出す。定義変更前の累計と変更後の差分を分離し、取得不能はデータなしとする。前後の同じ時間幅をnotesに残す。
2. **ds_thin_backrun_bsc_memepools・ds_thin_backrun_bsc_multi。** 各根拠に稼ぎ手の完全なアドレス、呼び出し先、関数、証拠取引を対応付ける。確定ブロックの状態で当方が実行可能な同額の往復をRouterまたはQuoterとeth_callで確認する。競合のgasUsedは参考値に分け、当方のeth_estimateGasと実ガス価格を使う。除外済み相手の混入件数、試算成功率、価格欠測率を比較する。
3. **ds_thin_backrun_gnosis。** Gnosis側の証拠取引を基準に、プールごとの実手数料と資金調達費を確認する。固定30bps・5bpsの仮定だけの結果はmodel_onlyに分離。50bps以上の観測数→往復試算成功数→純益プラス件数の順で記録する。
4. **ds_thin_backrun_polygon。** 有効根拠が揃うまでconfirmed_backrunsを探索専用欄に置く。Polygonで実際に純益を得た相手のノート、関数、証拠取引を提示する。検出時刻・ブロックと取得取引のブロック・順番が揃わない場合はunknownとする。
5. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall。** prefix照合を完全アドレス照合に変更。両単位で重複した取引を別々の利益として数えない。30→300ブロックの捕捉率を同じ時間帯で比較する。当方の試算前後の資産増減、受取先、必要残高・allowance、実ガス代を確認し、本人のreceipt収支は参考欄へ移す。sim_okだけの結果はpositiveにしない。
6. **ds_xvenue_dex_dex_bsc。** 同一ブロック・同一投入量の条件を維持し、各会場の実際の交換見積もりと当方の往復eth_callを追加する。固定300,000 gasの結果をmodel_onlyへ移し、実測ガスを使えた件数を別集計する。同手法の稼ぎ手を確認するまで探索専用とする。
7. **ds_xvenue_split_multichain。** DexScreenerの価格差は探索指標に限定。該当する稼ぎ手のノート・証拠取引を揃え、同一チェーンで投入量を固定した両方向のQuoter、実手数料、実ガス価格、必要ガス量を確認する。ブリッジ費未確認のチェーン間差は引き続き成績対象外。
8. **ds_scout_legacy_stable_lag。** 旧版とnativeの価格を個別に取得し、全資産の入出金、ネイティブ送付、実測ガスを照合する。負の候補9件の訂正状況を確認し、探索先の利益を当方のpositive・est_net_usdに加えない。
9. **ds_scout_fantom_dex_earners・ds_scout_scroll_dex_earners。** Fantomは観測実数と24時間換算を分け、同じ主体の複数取引で純益を確認する。Scrollはログ取得エラーの種類と範囲を記録し、正常取得で0件だった窓を分ける。両方とも稼ぎ手、呼び出し先、関数、証拠取引が揃うまで模倣候補にしない。

## 既存botの修正確認（Opus向け）
1. fast_aave_small・u_earner_follow は中継経由でArbitrum最大10ブロック、該当Ethereum提供元最大25ブロックにログ窓を分ける。Baseは対応する提供元への切替可否を確認する。欠測範囲、再取得成功率、監視内清算割合を修正前後で比較する。
2. fast_morpho_base・liq_morpho_base は他人の清算ごとに市場、監視内外、試算有無、失敗理由、検出時刻を照合する。fastの107/107見張り外と、前回の試し打ち・本番合計9/9見張り外を別々の基準値にする。
3. arb_cycle_polygon はCHUNK変更後のerrors/blocksを48.0%と比較し、out of gas、採算割れ、その他の試算失敗を分離する。arb_paper_soneium はmethod_not_supportedの解消後に実値検証率を測る。
4. keeper_paper_beefy・keeper_paper_convex は当方の受取額と実行可能な報酬額を同じブロックで照合する。過去の最大値を再集計し、試算不成立や価格欠測を除いた件数を出す。

## 本番化（P10）
- Opusへの新規候補なし。liq_morpho_base は修正後の試算成功、監視内捕捉、ガス控除後の純益が未確認。
- 有料RPCは判断保留。前回のslow_catchable 2.63ドル/日は金額条件を超えるが、見逃し原因が検出遅延だった証拠が不足。今回確認できたfastの勝利・同着は0件。relay_statsのdeniedはデータなし。

## オーナーの判断が要るもの
- **P51・作り手の費用。** DeepSeekは残高不足のHTTP 402、手元LLMは最大24,576トークンに対して直近30,656トークンでHTTP 400。手元LLMの作り手はオーナー停止済み。DeepSeekの残高補充または無料作り手の導入方針を判断する。既存の停止指示は維持する。
- **本番反映。** liq_morpho_base のv2・P47/P50修正の本番反映状況はデータなし。再デプロイ・再起動はオーナー判断。今回の判定から本番移行は推奨しない。
- **サーバー。** 01:00時点の利用可能メモリ6,276MB、確保目標800MB。増強の必要を示す数字はない。有料RPC契約、鍵の変更、既存botの新規停止を求めない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
