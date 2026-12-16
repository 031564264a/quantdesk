# 判定 2026-12-17 02:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。Moonwell 相当の成績断片に純益0.0468ドルの intent があるが、最新の sim_positive_now は0件。fast_morpho_base の監視外取り逃しは123→300件。arb_paper_soneium はモデル試算459→639回、実値検証0→0回。cx_ は判定対象外。

## 前回からの変化（12月16日23:05→12月17日02:05）

前回資料との間隔は3時間。途中の判定はデータなし。以下の増減は3時間分の差であり、1時間分の増減ではない。

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| 名前付きの ds_ 成績行 | 0→0 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow copyable・thin_probed・thin_with_rows | データなし→データなし |
| u_copy_replay runs・copy_ok | データなし→データなし |
| 市場表のチェーン数 | 14→18（＋4） |
| fb_liq_moonwell_base runs | 22→データなし |
| fb_liq_moonwell_base errors | 2→データなし |
| fb_liq_moonwell_base opportunities | 13→データなし |
| fb_liq_moonwell_base positive_verified | 0→データなし |
| Moonwell 相当の borrowers | 55→346（＋291） |
| Moonwell 相当の shortfall_accounts | 15→191（＋176） |
| Moonwell 相当の sim_revert_protocol | 13→122（＋109） |
| Moonwell 相当の最新回 RedeemFailed | 192→191（−1） |
| Moonwell 相当の累計勝・敗・不明 | 0・1・9→0・11・96 |
| fast_aave_small Base errors | 214→214 |
| fast_aave_small Arbitrum errors | 378→418（＋40） |
| fast_aave_small Optimism errors | 926→936（＋10） |
| fast_aave_small 3市場の missed | 14・16・44→41・30・44 |
| fast_morpho_base shots | 310→325（＋15） |
| fast_morpho_base errors | 715→719（＋4） |
| fast_morpho_base eval_errors | 855→859（＋4） |
| fast_morpho_base missed_unwatched | 123→300（＋177） |
| arb_paper_soneium model_only_polls | 459→639（＋180） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 39→54（＋15） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 18→18 |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |
| qd-runner-ds 使用メモリ | 225→240MB（＋15MB） |

Moonwell 相当の今回の成績は単位名と totals の冒頭が欠けている。21市場、RedeemFailed、競争結果などの一致から参考比較した。単位名との対応は未確認。欠落した集計値は補完しない。

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認の全条件を満たす単位は確認できない。model_only、試算導入前の合計、他者の利益、単なる sim_ok、intent の記載額は成績から除外した。unknown は勝ちに含めない。自動本番化の例外承認と今回の promote 判定は別に扱う。

## DeepSeek（稼働中8単位）

02:00 の qd-runner-ds は active。manifest は8単位が enabled。作成記録の末尾は12月16日09:00の ready カードなし、09:30の cardfill HTTP 429。前回以降の新規作成・変更成功はデータなし。12月15日の scout ノートは新規変更に含めない。

名前付きの ds_ 成績行は0→0。今回の成績表には名前の欠けた清算単位の断片と判定対象外の単位が掲載されている。runner の稼働だけでは8単位の実行成功を確認できない。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。manifest の未解決事項に基づき fix を継続する。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体・契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガスと準備金・外部価格を使う設計。当方の換金額・ガス使用量・純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、当方の換金額と試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引が不足。sim_ok 1回で本番検討という記述は現行判定基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金・gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方の同一取引の eth_call、ガス使用量・ガス価格を揃えた検証結果はデータなし。notes/earners は manifest 上の参照を確認した範囲であり、ノート本文・証拠取引の独立確認はできない。

提示された ds_ の材料に送信・署名・秘密鍵取得・割り込みの実行記録はない。実装と個別ログが不足しており、違反なしとは断定できない。逆方向 Swap の調査は確定済み取引の観測に限定する。

成績の欠落を機会0として扱わない。24時間以上の連続稼働や errors の継続増加を単位ごとに確認できず、新規 demote は見送る。

## DeepSeek への直し方（次回）

最優先は8単位の個別成績を判定資料に戻すこと。以下を修正要件として引き継ぎ、コード修正と最終確認は Opus が担当する。新規作成は現行の Fable 5.2 方針に従う。

1. **全8単位共通**　manifest の enabled 名と runner の集計を突き合わせ、長い詳細ログより先に単位名付きの集計を出す。掲載行を0→8にする。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown、検証済み機会の発生日、試算導入時刻を記録する。未実行・収集失敗・資料切り詰めを区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合のガス代を別集計にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を出す。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレス、証拠取引、関数を記録する。実際の投入量で往復を試算し、memepools と重複する取引を一度だけ数える。旧単位の合計は比較対象から外す。
4. **ds_thin_backrun_gnosis**　プール手数料・借入費用・換金額を同一ブロックで確認する。固定費用による推定は model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに訂正する。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を削除する。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は重複計上しない。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象9チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable・thin_probed・thin_with_rows・errors_detail は全てデータなし→データなし。過去に挙がった hemi-0xe54d5ed3 と sonic-0x63b7028a の再確認結果もデータなし。

**u_copy_replay は fix 継続。** runs・最新検査数・copy_revert・orig_fail・copy_ok は全てデータなし→データなし。入力不足と過去取引の評価価格について修正完了を確認できない。

**u_liq_missed は wait。** 市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルは今回の利益から除外する。

**プロトコル調査表は wait。** 市場表は14→18チェーン（＋4）。掲載された調査待ち項目は todo。調査完了数、取り手確認数、証拠取引数、ready カード数はデータなし→データなし。

停止済みの u_scout_tx_earners と旧 ds_scout 系は停止維持。12月15日の legacy_stable_lag、fantom_dex_earners、scroll_dex_earners の試運転値は今回の収益に含めない。

### 漏斗の修正指示（Opus）

1. **u_earner_follow**　最新実行時刻、対象数、価格取得数、copyable、thin_probed、thin_with_rows、失敗理由別件数を判定資料の先頭に出す。Ethereum のログ取得は提供元の上限に合わせて分割し、未取得範囲を残す。
2. **u_copy_replay**　入力件数と実際の再現件数を分け、過去取引の直前ブロックで元取引と当方の試算を比較する。価格欠落、元取引失敗、当方の失敗、当方への利益帰属を別々に記録する。

## 既存 bot・Fable の判定

### promote

該当なし。Opus への本番検討候補は0→0。

### fix

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| fb_liq_moonwell_base | positive_verified 0→データなし、推定純益0→データなし | 対応するとみられる断片で累計0勝・1敗・不明9件→0勝・11敗・不明96件。最新 sim_positive_now 0件と純益0.0468ドルの intent 1件が併存。検証時点・対象の照合が必要。 |
| fast_aave_small | 掲載3市場の errors 1,518→1,568、missed 74→115 | Base・Arbitrum・Optimism の清算観測は今回合計115件、shots は全て0件。Arbitrum の errors が40件増加。ログ取得の非対応と接続切断が残る。 |
| fast_morpho_base | shots 310→325、監視外取り逃し123→300、errors 715→719 | liqs_seen 300件の全件が監視外。今回の勝・同着・敗は0・0・0件、未決5件。eval_errors 855→859。 |
| arb_paper_soneium | モデル試算459→639、実値検証0→0、ログエラー39→54 | 全639回が model_only。表示上の2,556機会・6.4570ドルは成績対象外。ログエラー54件は全て method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の最大推定130.1534ドルは同一取引の検証が確認できない。観測報酬2,729.0618ドルも当方の利益から除外。Arbitrum は sim_ok 0、最大推定−0.0392ドル。 |
| keeper_paper_convex | errors 18→18、shots データなし→0 | 461プール、225件の earmark 観測、最大推定57.0353ドルに対して試行0件。検証済み純益はデータなし。 |

Moonwell 相当の最新回は21市場、除外市場0、借り手346、shortfall 191、スキップ183。処理128.16秒、budget_cut 1、RedeemFailed 191件、RPC失敗1件。ETH価格1,308.37ドル、ガス価格0.006001 gwei は掲載されている。資産別の清算条件、換金額、当方のガス使用量、intent と同じ取引の検証結果はデータなし。勝敗確定分の敗率は1/1→11/11で100%。不明96件を分母に入れて敗率を下げない。intent の存在だけから実際の送信や利益発生は判断できない。

fast_aave_small は3市場とも shots 0件だが、missed が合計41件増え、取り逃しの判断材料は増えている。fast_morpho_base も試算と取り逃しの両方が増えている。現時点では両方とも監視・評価の修正を優先する。

### 既存 bot・Fable の修正指示（Opus）

1. **fb_liq_moonwell_base**　単位名と totals を復元する。intent ごとに生成時刻・対象ブロック・借り手・試算結果・純益内訳を対応付け、sim_positive_now 0件と併存した理由を確認する。古い依頼の混入、集計時点の違い、失効処理を点検する。RedeemFailed は担保市場別に償還可能量・流動性・失敗段階を集計し、スキップ183件と時間切れを追跡する。
2. **fast_aave_small**　Base・Arbitrum の backfill_stopped を解消するため、中継で対応する提供元への切り替えとログ窓分割を確認する。115件の取り逃しを監視外・評価失敗・検出遅れ・採算不足に分け、新規観測と過去分の再取得を区別する。
3. **fast_morpho_base**　増加した監視外177件を市場・借り手別に照合する。清算直前の監視登録有無、監視対象223件の更新時刻、評価失敗、過去ログの再取得を分ける。試算325件のうち未決5件以外に勝敗が付かない理由を集計する。
4. **arb_paper_soneium**　非対応の RPC メソッドと提供元を特定し、中継で対応先へ切り替える。候補を同一ブロックの Quoter 等と往復 eth_call、実際のガス価格・使用量で確認する。次回は verified_polls 0→1以上とログエラーの増分を確認する。
5. **keeper_paper_beefy**　Base の2件について検出時刻、取得までの2,701秒・9,863秒、当方の呼び出し可否、報酬受取先、換金後の純益を照合する。sim_ok と positive_verified を省略せず掲載する。
6. **keeper_paper_convex**　最大推定57.0353ドルの対象と算出時刻を特定する。試行0件の理由を報酬評価・呼び出し条件・ガス控除・試算失敗に分け、同一取引で確認できた純益だけを別集計にする。

### wait

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| arb_paper_celo | polls データなし→4、機会データなし→0、errors データなし→1 | 他者13取引・0.051ドルは除外。実値検証0回。更新継続は未確認。 |
| arb_paper_ink | polls データなし→5、機会データなし→0、log_errors データなし→2 | 実値検証0回。接続失敗と Unknown block が各1件。継続増加は未確認。 |
| arb_paper_robinhood | polls データなし→4、機会データなし→0、errors データなし→1 | 実値検証0回。最新の稼働時刻はデータなし。 |
| atomic_arb_arb1 | polls データなし→5、機会データなし→0、errors データなし→0 | 99プール、実値検証0回。連続稼働時間は未確認。 |
| auction_paper_comet | Ethereum 掲載6市場の polls データなし→881〜882、shots データなし→各0 | 掲載範囲では在庫が小さく、最大純益はデータなし。後半が欠落しており全市場の合計は不明。 |
| keeper_paper_pegkeeper | polls データなし→883、shots データなし→0 | 最大粗益0ドル、最大推定純益−0.02ドル。24時間の増分はデータなし。 |
| keeper_paper_aura | 掲載5チェーンの cycles データなし→各6、pools データなし→各0 | 過去に停止の記載あり。今回の稼働状態は未確認。再開提案なし。 |
| liq_flash_l2 | paper の機会・検証済み純益 データなし→データなし | dryrun と本番サービスは active。今回の個別成績は未掲載。 |
| liq_morpho_base | sim_ok・liqs_seen データなし→データなし | dryrun と本番サービスは active。P54・P56 の過去の数値を今回の成績に流用しない。 |
| arb_cycle（dryrun） | 機会・検証済み純益 データなし→データなし | サービスは active。個別の成績表は未掲載。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・liq_w 系・redeem_paper_liquity2・u_candidate_check | 各単位の機会・検証済み純益 データなし→データなし | 過去の目次に記載。今回の稼働・停止状態と個別成績は未確認。 |

短い累計しか掲載されていない裁定単位は、開始時刻だけから24時間以上の連続稼働を認定しない。次回は最終更新時刻と直近24時間の polls 増分を確認する。掲載されていない runner 単位の一覧はデータなし。

### demote

**新規0件。** DeepSeek 8単位は個別成績が欠落している。既存 bot は24時間以上判断材料が増えていないことを同じ集計範囲で確認できない。既存 bot の新規停止は提案しない。

keeper_probe_equilibria は12月14日07:33のオーナー判断による停止を維持する。残存する stats の取引0件を新規の稼働成績として扱わない。その他の停止済み単位も再開対象に含めない。

## オーナー向け

- **本番検討候補0件。** Moonwell の例外承認は既存の決定として扱う。今回の0.0468ドルの intent は検証済み収益に含めず、Opus に生成時点と試算結果の照合を依頼する。
- **有料 RPC は契約判断を保留。** fast 系の掲載範囲で勝ちによる推定純益は0ドル。slow_catchable_net_usd、relay の denied、公開 RPC が本番候補を妨げた件数はデータなし。取り逃しの増加だけでは契約条件を確認できない。
- **サーバー増強の提案なし。** 02:00 の利用可能メモリは5,933MB。確保目標800MBを5,133MB上回る。qd-runner-ds は225→240MB。
- **資金追加・鍵変更・既存 bot 停止の新規依頼なし。** 過去の DeepSeek 残高不足・手元 LLM 文脈超過について、現行の作成方針下で追加費用が必要という新しい根拠はない。
- 本番サービスの active は送信成功や利益を示さない。今回の本番送信件数・実現純益・実損失はデータなし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
