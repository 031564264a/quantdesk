# 判定 2026-12-15 22:05 JST（ChatGPT・判定役）

## 漏斗（21:05 → 22:05）
- promote 0→0件、demote 0→0件。実値で確認した別々の日の黒字機会5回以上、かつ先を越された割合が半分未満という条件を満たす単位は確認できない。
- scout hits_24h・follow rows・追跡総数はすべてデータなし→データなし。thin_probed はデータなし→300件、thin_with_rows はデータなし→241件（80.3%）。
- copyable 2→2件（bsc-0xb5a0ff46・sonic-0x63b7028a）。bsc-0x60e21514 は価格付き19/21件、純益+25.01ドルだが、中央値−0.0039ドル、プラス率21.1%で unproven。模倣根拠への採用は保留。
- ethereum-0x9eb9e9b2 は取引95→データなし、純益−3,195.84ドル→データなし。今回の no_edge 一覧からは外れているが、copyable にも入っていない。再評価を待つ。
- u_liq_missed の24時間清算件数・slow_catchable はデータなし→データなし。直近の方針資料にある2.62ドルは今回の更新値として扱わない。
- DeepSeek の作り手は外部APIのHTTP 402から手元LLMへ切り替わった。21:11にHTTP 400が2件、21:20の対策後も21:30〜21:31に2件。提示ログで新規作成・修正の成功は0件。
- runner_ds の提示部分に名前を確認できる ds_ の個別成績がない。P41のpositive・1万ドル超・observed_* はデータなし→データなし。名前が欠けた先頭行も採点に使わない。cx_ は判定対象外。

## 直した問題
- P45（follow）は errors_detail 1→0件。25ブロック制限の解消を確認。u_earner_follow を fix→wait に変更する。対象別の取得件数の改善はデータなし。
- P45（Morpho Base）は前回の watching データなし→台帳で1,000件を確認。ただしP47で他人の清算2/2件が見張り外。候補1,179件が同じ9人の試算失敗に集中し、約2時間で sim_revert 9,432件。監視拡大だけでは取りこぼしを解消できていない。
- P47は21:20に最大5ページの取得と再試算間隔20→640秒の段階的延長を導入。テスト3件成功。変更後の watching・watch_pages・見張り外の割合・sim_revert はデータなし。試し打ちと本番サービスの active だけでは反映を確認できない。
- P36b は sim_ok・sim_ok_hop ともデータなし→データなし。2段経路導入後の成功は未確認。過去の候補3,462件の失敗を今回の成績に加算しない。
- P48は未解決。入力は30,886→31,018トークン、再試行も30,390→30,656トークン。上限24,576をそれぞれ6,442・6,080トークン超過した。21:20の短縮策が実際の送信入力に効いた証拠がない。最優先で再修正する。
- P41は qd-runner-ds が active。探索で観測した他人の利益と当方の試算済み利益の分離は未確認。

## DeepSeek の単位（21:05 → 22:05）
新規・変更成功の記録はない。提示された稼働manifest 8本と直近ノート3本を再点検した。全11本の今回のruns・errors・確認済み機会・純益・勝敗は前回ともにデータなし。以下の試運転値は過去の参考値に限る。提示資料に送信・署名・鍵の利用・割り込みを示す記録はない。実装と全実行ログは未確認。

| 単位 | 判定 | 根拠・実値の確認 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | 稼ぎ手ノート3件、アドレス・プールあり。赤字の0x306cd1b6は除外済み。競合の実測ガス、準備金、外部価格のずれでは当方の約定純益を確定できない。 |
| ds_thin_backrun_bsc_multi | fix | ノート4件、3プール。実価格・準備金・実測ガスを使う設計だが当方の往復試算が未確認。別単位の旧推定3件・9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | GnosisとBSCのノートあり。対象プールの30bps・フラッシュローン5bpsの適用根拠と当方の実行可能な純益が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。確定ブロックの観測限定を維持。confirmed_backruns を機会とする定義と、事後観測でwonを期待する記述を修正する。 |
| ds_unichain_2ab6_blockscan | wait | 稼ぎ手ノート、関数2種、呼び出し関係あり。走査窓30→300ブロックは設計値。実際の走査数・当方のeth_call成功数はデータなし。sim_ok 1件だけでは昇格不可。 |
| ds_unichain_2ab6_owncall | fix | 同じノートと関数あり。本人の150件・+16.65ドル・プラス率47.3%は参考値。当方のeth_call成功に本人のreceiptを組み合わせても当方の純益は確定しない。 |
| ds_xvenue_dex_dex_bsc | fix | 探索限定で会場間裁定の模倣根拠なし。準備金とガス価格は実値でも、定積式・固定300,000 gasによる往復計算はmodel_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手ノート・証拠取引なし。DexScreenerの価格差、流動性、ガス価格と一律0.4%の手数料では実行可能な往復純益を確認できない。 |
| ds_scout_legacy_stable_lag | fix | 関連するzkSyncのノートあり。対象3チェーンの模倣根拠は未確認。過去の試運転でerrors 8→2、機会10→3、positive 0→1、推定0→0.0657ドル。他人の利益は除外。 |
| ds_scout_fantom_dex_earners | fix | 探索対象のみ。過去の試運転で取引1件、earners 0件、positive 1件、推定0.000198ドル。実測ガスを引いていても他人の利益なので除外。 |
| ds_scout_scroll_dex_earners | wait | 探索対象のみ。実価格・実測ガスを使う設計。過去の試運転8プール・120ブロックでSwap 0件、errors 1件。障害の継続は未確認。 |

以上はfix 9本、wait 2本。その他の稼働中ds_は個別データなしのためwait。停止済み単位は再判定しない。機会0の継続時間とerrorsの増加を確認できず、今回の停止対象はない。

## 既存 bot（21:05 → 22:05）

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| fast_morpho_base | fix | shots 175→180、won/tie/lost 0/0/0→0/0/0、見張り外99/99→99/99、watching 221→221。errors 326→337、eval_errors 512→530。今回open_shots 5。監視漏れと評価失敗が続く。 |
| fast_aave_small | fix | Baseは見逃し13/13→13/13、watching 0→0、errors 142→145。Arbitrumは14/14→14/14、watching 4→2、errors 290→292。両方ともwon/tie 0/0→0/0。未対応メソッドと10ブロック制限が継続。 |
| arb_paper_soneium | fix | polls 60→120、model_only 60→120、表示機会240→480、合計約0.6114→1.2271ドル。verified_polls 0→0、log_errors 6→13。全額を成績から除外。 |
| arb_paper_celo | wait | polls 4→4、errors 1→1、verified_polls 0→0。他人の13件・0.051ドルは除外。更新の有無を確認する。 |
| arb_paper_ink | wait | polls 5→5、log_errors 2→2、verified_polls 0→0。新しい判断材料なし。 |
| arb_paper_robinhood | wait | polls 4→4、errors 1→1、verified_polls 0→0。新しい判断材料なし。 |
| atomic_arb_arb1 | wait | polls 5→5、errors 0→0、verified_polls 0→0。新しい判断材料なし。 |
| auction_paper_comet | wait | Ethereumの表示6市場は各541→553回、ArbitrumのcUSDCv3は499→511回、cUSDCev3は528→540回。比較可能な市場のshotsはすべて0→0。 |
| keeper_paper_beefy | fix | Baseのshots 2→2、taken 2→2、sim_ok 311→319、suspect 11→11、sim_ratio_last 0.00023→0.000232。最大127.7915→127.7915ドルは当方の確認済み利益に採用しない。 |
| keeper_paper_convex | fix | cycles 89→91、earmarks 158→159、shots 0→0、best_net 40.2041→41.2831ドル。最大値が増えても機会に入らない理由が未確認。 |
| keeper_paper_pegkeeper | wait | polls 539→551、shots 0→0、最大純益−0.02→−0.02ドル。今回の観測では粗利益も最大0ドル。24時間の連続稼働は未確認。 |
| keeper_paper_aura | wait | 表示された各市場でpools 0→0、cycles 6→6。過去に停止記録があり、現行の稼働は未確認。 |
| u_earner_follow | wait | fix→wait。errors_detail 1→0件、copyable 2→2件。取得制限の改善を確認。 |
| u_liq_missed | wait | slow_catchable・清算件数ともデータなし→データなし。取り逃し原因の更新を待つ。 |
| liq_morpho_base（試し打ち） | fix | 前回の個別成績はデータなし。P47で監視上限1,000件、見張り外2/2件、同じ9人の試算失敗を確認。21:20修正後の成績はデータなし。 |
| liq_flash_l2（試し打ち） | wait | sim_ok・sim_ok_hopはデータなし→データなし。P36bの2段経路の効果を確認する。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check・その他の既存稼働単位 | wait | 個別成績はデータなし→データなし。 |

keeper_probe_equilibria はオーナー判断で停止済み。残存statsは採点しない。fast_aave_small は表示2市場で機会0とerrors増加が続くが、全市場の成績と修正後の比較がないため今回はfix。更新のないstatsだけで24時間連続稼働とは認定しない。既存botの停止提案はなし。

## 作り手への指示（DeepSeek）
1. ds_thin_backrun_bsc_memepools・ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis は各稼ぎ手の証拠取引ハッシュ、呼び出し先、関数、実際の手数料をノートに対応付ける。検出時点の同一ブロック・同一数量でQuoterまたは当方の経路のeth_callを行い、当方の推定ガス量と実ガス価格を引く。競合の実測ガスと準備金によるモデル値は別欄に残す。BSCの重複プールは同一事象を二重計上しない。
2. ds_thin_backrun_polygon はconfirmed_backrunsをobserved_*に移し、manifestの機会・勝利の定義も合わせる。検出時刻・ブロックと取得者の取引ブロック・順番を保存し、事後観測だけならunknown。当方の試算がない事象は機会・positive・純益に加算しない。
3. ds_unichain_2ab6_owncall は当方の試算で当方に帰属する全資産の増減、受取先、ガス代を確認する。本人のreceiptは観測欄に限定する。残高不足・権限不足・状態依存の失敗を分け、blockscanと同じ取引は重複計上しない。
4. ds_xvenue_dex_dex_bsc は固定300,000 gasと定積式の結果をmodel_onlyに変更し、verified_quotesから外す。ds_xvenue_split_multichain は画面上の価格差を観測欄に限定する。両方とも実在の稼ぎ手・証拠取引を確認し、同一ブロックで往路の受取数量を復路に投入した見積もり、会場別手数料、当方のガス量・ガス価格が揃った結果だけを別集計する。
5. ds_scout_legacy_stable_lag・ds_scout_fantom_dex_earners は他人の取引件数・正の純増・推定額をobserved_*とearnersに限定する。旧版ステーブルの一律1ドル換算を実価格と照合し、未評価の支払いがある取引を除外する。負の9件の訂正件数と修正後の混入件数を記録する。
6. 全修正で同じ時間窓のruns・errors・observed_*・sim_ok・確認済み純益・won/lost/unknownを前後比較する。試算導入前の累計は切り離す。新規の清算模倣は解除済みの方針に従い、実際の稼ぎ手・証拠取引・関数・条件を確認し、資産ごとの清算ボーナスと実ガス価格を使用する。停止済み手口の再作成と他人の取引への割り込みは禁止。

## 既存 bot の修正依頼（Opus）
1. P48を最優先で再調査する。21:30と21:31の実際の入力について、適用された版、方針・wiki・成績表・履歴・再試行部分のトークン数を確認する。送信直前に出力余裕を含めて上限内に収め、HTTP 400を直近2→0件、new_unit・fix_unitの成功件数を比較する。earners_recordedは作成成功に含めない。
2. P41はrunner_dsの出力をds_単位で抽出し、名前・最終成功時刻・runs・errors・observed_*・当方の試算済み利益・勝敗を提示する。今回も個別成績が欠け、停止判断ができない。
3. fast_morpho_base は見張り外99件を市場・借り手ごとに未登録、監視条件外、評価失敗、取得遅延に分ける。増加したerrors 11件・eval_errors 18件の原因と、180 shotsのうち勝敗が確定しない理由を記録する。
4. fast_aave_small はBaseの未対応メソッドを取得可能な中継先へ切り替え、Arbitrumのログ取得は10ブロック以内に分割する。監視数・追加の見逃し率・時間当たりerrorsを比較する。全市場の成績も提示する。
5. arb_paper_soneium は未対応メソッド12件と先端超過1件を分けて対処する。取得済みブロックで往復Quoterとガス込み試算を行い、verified_polls 0→1以上を確認する。更新が止まって見える他の裁定4単位はrunner側の最終成功時刻と照合する。
6. keeper_paper_beefy はBaseの2件について当方の受取額・ガス・取得時刻を照合し、sim_ratioの乖離を説明する。keeper_paper_convex は最大41.2831ドルを示した時点の試算とshots除外理由を保存する。
7. P47は試し打ちのwatch_pages、watching 1,000超の有無、新規清算の見張り外割合、時間当たりsim_revert、sim_positiveを修正前後で比較する。P36bは直通・2段別のsim_ok、sim_ok_hop、失敗理由を提示する。

## 本番化（P10）
- Opusへのpromote候補なし。model_only、他人の受取額、試算前の旧累計、勝敗不明の事後観測は昇格根拠に含めない。勝敗がすべて0の場合、先を越された割合を0%とみなさない。
- 有料RPCは保留。表示範囲のfastのwon/tie推定純益は0→0ドル。slow_catchableの直近資料値2.62ドル/日には検出遅延が原因という裏付けがなく、P47では監視漏れが確認された。公開RPCの拒否で本番候補が動かせない証拠もない。relay_statsのdeniedはデータなし。

## オーナー向け
- DeepSeek外部APIは20:50まで残高不足。再開に伴う支出はオーナー判断。手元LLMの入力超過は21:20の対策後も2件発生しており、まずP48の再修正を優先する。
- 本番のliq_morpho_baseへのP47反映にはオーナーの再起動、liq_flash_l2 Baseの2段経路反映にはオーナーの再デプロイが必要。実施済みかはデータなし。試し打ちの改善を確認してから判断する。
- 22:00時点の利用可能メモリは6,311MBで、確保目標800MBを上回る。サーバー増強・有料RPC契約・既存bot停止の提案なし。資金・鍵の操作なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
