# 判定 2026-12-16 14:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fast_morpho_base は errors が8件、eval_errors が13件増加。fast_aave_small は確認できた3チェーン全てで errors が増加した。arb_paper_soneium はモデル試算が60回増えたが、検証済みは0回のまま。cx_ は判定対象外。

## 前回からの変化（13:05→14:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| 名前付きの ds_ 成績行 | 0→0 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow 追跡数 | データなし→データなし |
| follow rows | データなし→データなし |
| follow copyable | 4→4 |
| follow thin_probed | 380→387（+7） |
| follow thin_with_rows | 265→261（−4） |
| follow errors_detail の掲載件数 | 0→1（Sonic の時間切れ） |
| follow Ethereum 範囲超過 | 0→0（掲載なし） |
| fast_aave_small Base errors | 193→197（+4） |
| fast_aave_small Arbitrum errors | 315→316（+1） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 895→897（+2） |
| fast_morpho_base shots | 255→260（+5） |
| fast_morpho_base errors | 647→655（+8） |
| fast_morpho_base eval_errors | 779→792（+13） |
| fast_morpho_base 監視対象外の清算 | 114/114→114/114 |
| arb_paper_soneium model_only_polls | 315→375（+60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 28→33（+5） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 12→12 |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同一取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の合計、他人の収益、単なる sim_ok は成績から除外した。unknown は勝ちに含めず、競争結果が全て0なら勝率は算出しない。

## DeepSeek（稼働中8単位）

直近の作成記録は09:00の ready カードなし、09:30の cardfill HTTP 429。13:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

14:00の qd-runner-ds は active。manifest で enabled の8単位を確認した。成績表の先頭が欠け、名前付きの ds_ 成績行は0→0単位。冒頭の watching 200→203、usable_profiles 2→2、Arbitrum の接続時間切れは帰属不明のため、個別判定に使用しない。

8単位それぞれの runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。以下は manifest による点検結果。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定で、当方の換金結果と純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps、借入費用5bpsの実値、換金見積もり、当方の試算が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属が未確認。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用では実行可能な純益が未確認。対象9チェーンの内訳もデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45の対象チェーン制限は機会カードと新規作成に適用する。個別成績の欠落から機会0や24時間の連続稼働を推定できないため、追加 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正要件は完了を確認できていない。既存単位の修正要件として記録し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。対象外チェーンの新規作成や停止済み手法の再作成は行わない。

1. **全8単位共通・最優先** — 判定資料の先頭に単位別集計を置き、profiles・取引明細を分離する。単位名、開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入前後を区切る。次回は名前付き成績行を0→8単位にし、欠測と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合の実測ガスを別集計にする。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復の見積もりを確認し、memepools と同一の取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis** — プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

u_earner_follow は fix。thin_probed は380→387、thin_with_rows は265→261。取得結果ありの割合は69.7%→67.4%に低下した。errors_detail は空→Sonic の 0xba122222 で時間切れ1件。対象集合の入れ替え、集計窓の移動、取得失敗の内訳はデータなし。4件減少の原因は確定できない。

copyable は4→4で、bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a のまま。新規対象3チェーンの copyable は0→0。

14:05のオーナー指示に従い、1件でも純益が正の取引がある主体は稼ぎ手の調査対象に含める。全件の確認状況、手法をまねられるか、当方の検証済み純益はそれぞれ分けて判断する。累計赤字の主体でも個別の黒字取引を調査対象から外さない。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| linea-0x44d090cb | 47件・+1.23ドル→65件・+0.93ドル | 18件増加、合計は−0.30ドル。正の割合48.9%→49.2%、中央値−0.0047→−0.0047ドル。黒字取引あり。unproven、新規対象外。 |
| sonic-0xbdabe5d6 | データなし→5件・+3.82ドル | 5件全て黒字、中央値+0.4382ドル。13時台の観測のみ。unproven、新規対象外。当方の5日分の実績には含めない。 |
| sonic-0x6abc9355 | 150件・−10.90ドル→同値 | 正の割合42%。黒字取引あり。現在の分類は no_edge。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→データなし | copyable 一覧には掲載。今回の個別成績は先頭欠落。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→同値 | 正の割合55%。黒字取引あり。現在の分類は no_edge。 |
| unichain-0xb6b0b55a | 68件・−845.15ドル→同値 | 価格付き66件、失敗2件。正の割合81.8%。unproven。 |
| ethereum-0x672061b7 | 価格付き11/12件・−8,303.74ドル→同値 | 正の割合45.5%。黒字取引の個別確認を優先。未評価1件あり。thin・unproven。 |
| avalanche-0x13744e52 | 12件・+40.42ドル→同値 | 正の割合16.7%、中央値−1.1001ドル。thin・unproven。 |
| manta-0x8b5f9a99 | データなし→データなし | 個別行なし。 |
| ethereum-0xc3aa3a56 | データなし→データなし | 保留維持。 |
| optimism-0x98374401 | データなし→データなし | no_edge 一覧に掲載。 |

06:30に停止した残高増減型 scout 80本は停止維持。過去の検証777件中、本物25件（約3%）を今回の成果に加えない。

| 単位 | 判定 | 前→今 |
|---|---|---|
| ds_scout_legacy_stable_lag | wait | 現行成績はデータなし→データなし。12月15日の試運転の機会3・positive 1・errors 2・0.0657ドルは探索結果として除外。 |
| ds_scout_fantom_dex_earners | wait | 現行成績はデータなし→データなし。過去の試運転の1取引・earners 0・0.000198ドルは除外。 |
| ds_scout_scroll_dex_earners | demote（停止済み） | 停止済み→停止維持。06:30の停止対象。 |

前2単位は現稼働と個別の停止記録が不明。停止済み一覧の他の ds_scout_* と u_deepseek_judge も停止維持。再作成しない。

## 既存 bot

前回の判定本文は arb_paper_celo の途中で切れている。前回の比較表と本文で確認できない数値はデータなしとした。今回も一部の stats が途中で切れているため、確認できた市場だけを記載する。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls データなし→4、機会 データなし→0、verified_polls データなし→0、errors データなし→1。他人の13取引・0.051ドルは除外。 |
| arb_paper_ink | wait | polls データなし→5、機会 データなし→0、verified_polls データなし→0、log_errors データなし→2。接続失敗と Unknown block が各1件。 |
| arb_paper_robinhood | wait | polls データなし→4、機会 データなし→0、verified_polls データなし→0、errors データなし→1。 |
| arb_paper_soneium | fix | model_only_polls 315→375、verified_polls 0→0、log_errors 28→33。累計1,500件・3.8467ドルは全てモデル試算として除外。ログエラー33件中32件が method_not_supported。 |
| atomic_arb_arb1 | wait | polls データなし→5、機会 データなし→0、verified_polls データなし→0、errors データなし→0。 |
| auction_paper_comet | wait | 完全に読める8市場の polls はデータなし→699〜742、shots・taken は各市場データなし→0。在庫は0〜0.07ドル、best_net_usd はデータなし。 |
| fast_aave_small | fix | Base・Arbitrum・Optimism の errors 合計1,403→1,410（+7）。3チェーンの shots はデータなし→0、missed/読めた清算はそれぞれ13/13、16/16、39/39。Arbitrum missed 16→16。 |
| fast_morpho_base | fix | shots 255→260、errors 647→655、eval_errors 779→792。監視対象外114/114→114/114。現在 watching 222、open_shots 5、won/tie/lost 0/0/0、勝ち分の推定純益0ドル。 |
| keeper_paper_aura | demote（停止記録あり） | 過去の停止記録を維持。完全に読める5チェーンは各 cycles データなし→6、pools・shots データなし→0。再稼働の証拠なし。 |
| keeper_paper_beefy | fix | Arbitrum は cycles データなし→244、shots・sim_ok データなし→0、best_net_usd データなし→−0.0409ドル。Base は cycles データなし→240、shots・taken データなし→2、sim_ok データなし→データなし。最大127.7915ドルは成績から除外。 |
| keeper_paper_convex | fix | errors 12→12、cycles データなし→118、shots データなし→0、earmarks_seen データなし→203。最大52.4204ドルの検証結果はデータなし。 |
| keeper_paper_pegkeeper | wait | polls データなし→740、shots データなし→0、最大粗益 データなし→0ドル、最大純益 データなし→−0.02ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33のオーナー停止を維持。Ethereum txs データなし→0。過去の試算記録は除外。 |
| fb_liq_moonwell_base | demote（停止済み） | 07:45の停止を維持。残存成績は runs データなし→8、機会・positive_verified データなし→0、errors データなし→2。Base は新規対象外。 |
| u_earner_follow | fix | thin_probed 380→387、thin_with_rows 265→261、copyable 4→4。時間切れの掲載0→1件。 |
| u_liq_missed | wait | 最新の市場別24時間成績・slow_catchable_net_usd はデータなし→データなし。過去の1.99ドルを今回の値に流用しない。 |
| liq_flash_l2（試し打ち） | wait | 試し打ちサービスは14:00 active。今回の試算成功・検証済み純益・競争結果はデータなし→データなし。 |
| liq_morpho_base（試し打ち） | wait | 試し打ちサービスは14:00 active。sim_ok・liqs_seen・最新のブロック進行はデータなし→データなし。P54・P56の改善効果は今回確認できない。 |
| arb-cycle-dryrun | wait | 14:00 active。個別の試算・検証済み純益はデータなし→データなし。 |

過去のノートにある liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check は wait。現行の個別成績と稼働状況はデータなし→データなし。その他、名前付き成績行が提示されていない既存単位も判定保留の wait とする。

arb_paper_celo・ink・robinhood・atomic_arb_arb1 は開始時刻が古くても polls が4〜5回しかなく、連続稼働と最新更新を確認できない。auction_paper_comet・keeper_paper_pegkeeper も今回の累計だけでは24時間の停滞を確認できない。追加停止の根拠には用いない。

## 既存 bot の直し方（Opus 向け）

1. **fast_aave_small** — Arbitrum の eth_getLogs を提供元の上限10ブロック以内に分割し、時間切れの窓を未取得として残す。Base は method_not_supported の提供元を該当メソッドから外す。3チェーンで errors の時間増分、未取得ブロック、監視済み清算、試算到達数を比較する。今回の errors 増分は順に4・1・2件。
2. **fast_morpho_base** — 監視対象外114件を市場未登録、借り手未取得、監視条件外、更新遅れに分ける。追加5 shots の試算結果と open_shots の対応を照合し、3秒の読み取り時間切れと評価失敗を分ける。次回は監視対象に入った清算の割合、errors +8、eval_errors +13からの変化を記録する。
3. **arb_paper_soneium** — method_not_supported 32件の対象メソッドと提供元を特定し、中継で対応先へ振り分ける。同一ブロックの往復見積もりと eth_call を実施できた件数、失敗理由を独立集計する。verified_polls 0の解消を確認するまでモデル合計を除外する。
4. **keeper_paper_beefy** — Base の2件について検出時点の報酬受取先、当方に帰属する報酬、換金額、ガス控除後の純益を再確認する。sim_ok・positive_verified・失敗理由を明細より先に表示する。taken までの2,701秒・9,863秒は競争結果と区別する。
5. **keeper_paper_convex** — 最大52.4204ドルを示した時点のプールと報酬条件を照合する。shots 0の理由を対象外、報酬評価不能、試算失敗、ガス控除後赤字に分ける。461プール中 claimable_ok 460の未取得1件も記録する。
6. **u_earner_follow** — Sonic の時間切れを再取得対象として残し、追跡対象の追加・削除、価格取得失敗、取得済み行の減少を分ける。14:05の方針に合わせ、全対象の確認済み件数・未確認件数・黒字取引が1件以上ある主体数・copyable 数を別々に報告する。特に Ethereum の 0x672061b7 は価格未確認1件と黒字取引の根拠を確認する。
7. **判定資料共通** — 単位別の最終更新時刻、直近1時間と24時間の差分、停止状態を先頭に置く。各 bot の明細が長くなっても他単位の集計が欠けないようにする。中継の denied、時間切れ、接続拒否、メソッド非対応をレーン別・チェーン別に添える。

## オーナー向け

- 今回の本番検討候補は0件。既存 bot の新規停止提案も0件。停止済みの単位は停止維持。
- 14:00のメモリは利用可能6,022MB、総量7,776MB。確保目標800MBを上回っており、サーバー増強の提案なし。
- 中継は active だが、接続失敗と時間切れが残る。relay_stats の denied はデータなし。fast 系の確認できた勝ち分は0ドル、u_liq_missed の最新日次純益はデータなし。有料 RPC の契約条件を満たしたと確認できないため、契約提案は保留。
- Ethereum の max_gas_gwei は0。今回は本番候補がないため変更提案なし。資金・鍵の操作、本番再起動の依頼もない。
- 14:00に Base の本番2サービスは active。今回の送信数・実損益はデータなし。過去の送信0・損失0を最新値として扱わない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
