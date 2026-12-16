# 判定 2026-12-16 11:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fast_morpho_base は errors が12件、eval_errors が17件増加。arb_paper_soneium はモデル試算が60回増えたが、検証済みは引き続き0回。cx_ は判定対象外。

## 前回からの変化（10:05→11:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow 追跡数 | データなし→データなし |
| follow rows | データなし→データなし |
| follow copyable | 4→4 |
| follow thin_probed | 367→368（+1） |
| follow thin_with_rows | 270→266（−4） |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| fast_aave_small Base errors | 191→192（+1） |
| fast_aave_small Arbitrum errors | 312→313（+1） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 892→893（+1） |
| fast_morpho_base shots | 240→245（+5） |
| fast_morpho_base errors | 615→627（+12） |
| fast_morpho_base eval_errors | 730→747（+17） |
| arb_paper_soneium model_only_polls | 135→195（+60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 9→15（+6） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 11→11 |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同じ取引の eth_call でガス控除後の正の純益を確認した positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の累計、他人の収益、単なる sim_ok は成績から除外した。unknown は勝ちに含めず、競争結果が全て0の場合も勝率を算出しない。

## DeepSeek（稼働中8単位）

直近の作成記録は09:00の ready カードなし、09:30の cardfill HTTP 429 のまま。10:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

manifest で enabled の8単位を確認した。11:00の qd-runner-ds は active。ただし、成績表は今回も先頭が欠け、名前付きの ds_ 成績行は確認できた範囲で0→0単位。冒頭の清算記録は帰属不明のため除外する。8単位それぞれの runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定で、当方の実行可能な純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは、当方への利益帰属が未確認。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用では実行可能な純益が未確認。対象9チェーンの内訳もデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45の対象チェーン制限は新規作成に適用する。成績の欠落から機会0や24時間の連続稼働を推定できないため、追加 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正要件は完了を確認できていない。既存単位の修正要件として記録し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。対象外チェーンへの新規展開や独自実装は行わない。

1. **全8単位共通・最優先** — 判定資料の先頭に単位別の集計表を置き、大きな profiles と取引明細を分離する。単位名、開始時刻、最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入前後を区切る。次回は名前付きの成績行を0→8単位にする。未計測はデータなしとする。
2. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合のガス代を別集計にする。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復の見積もりを確認する。memepools と同じ取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis** — プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

u_earner_follow は fix。thin_probed は367→368に増えた一方、thin_with_rows は270→266に減少した。対象集合の入れ替え、集計窓の移動、取得失敗のいずれによるものかはデータなし。errors_detail は空。copyable は4→4で、bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a のまま。新規対象3チェーンの copyable は0→0。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| sonic-0x6abc9355 | 150件・−10.90ドル→150件・−10.90ドル | no_edge 維持。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→31件・+26.26ドル | copyable だが overstated。新規対象外。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→60件・−2.28ドル | no_edge 維持。 |
| unichain-0xb6b0b55a | 65→68件、−845.23→−845.15ドル、正の割合81.5%→81.8% | 今回は価格付き66件、失敗2件。0.08ドル改善しても累計赤字。unproven。 |
| manta-0x8b5f9a99 | 35件・−2.30ドル→35件・−2.30ドル | overstated・unproven。 |
| ethereum-0x672061b7 | 価格付き11/12件・−8,303.74ドル→同値 | thin・unproven。模倣根拠に採用しない。 |
| avalanche-0x13744e52 | 12件・+40.42ドル→同値 | 正の割合16.7%、中央値−1.1001ドル。thin・unproven。新規対象外。 |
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

前回の判定本文は arb_paper_ink の途中で切れている。前回の比較表と本文で確認できない値はデータなしとした。今回も一部の stats が途中で切れているため、確認できた市場だけを記載する。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls 4→4・機会0→0・errors 1→1。他人の13取引は除外。 |
| arb_paper_ink | wait | polls 5→5・機会0→0・log_errors 2→2。 |
| arb_paper_robinhood | wait | polls データなし→4・機会 データなし→0・errors データなし→1。 |
| arb_paper_soneium | fix | model_only_polls 135→195・verified_polls 0→0・log_errors 9→15。780機会、合計約2.00ドルは全て成績から除外。 |
| atomic_arb_arb1 | wait | polls データなし→5・機会 データなし→0・errors データなし→0。 |
| auction_paper_comet | wait | Ethereum 6市場の polls データなし→704〜706、Arbitrum の確認できた2市場はデータなし→663・692。これら8市場の shots はデータなし→各0。在庫は最大0.07ドル。 |
| fast_aave_small | fix | Base・Arbitrum・Optimism の errors は191→192・312→313・892→893。shots は各データなし→0。Arbitrum の missed 16→16。3市場の今回の missed は13・16・37。 |
| fast_morpho_base | fix | shots 240→245・errors 615→627・eval_errors 730→747。won/tie/lost はデータなし→0/0/0、open_shots はデータなし→5。観測清算114件の全てが監視外。 |
| keeper_paper_aura | demote（停止済み） | 過去の停止記録を維持。確認できた5チェーンで cycles データなし→各6、pools・shots は各データなし→0。 |
| keeper_paper_beefy | wait | Arbitrum は shots データなし→0・sim_ok データなし→0・最高推定純益 データなし→−0.0409ドル。Base は shots/taken データなし→2/2、最高推定純益 データなし→127.7915ドル。sim_ok はデータなし→データなし。検証済み利益には算入しない。 |
| keeper_paper_convex | fix | errors 11→11、shots データなし→0、最高推定純益 データなし→50.0186ドル。461プール中460で claimable_ok。正の推定と shots 0 の理由が未確認。 |
| keeper_paper_pegkeeper | wait | polls データなし→704・shots データなし→0・最高推定純益 データなし→−0.02ドル。表示5件とも gross 0ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33のオーナー判断を維持。Ethereum の過去の txs はデータなし→0。 |
| fb_liq_moonwell_base | demote（停止済み） | 07:45の停止を維持。残存集計は runs データなし→8・機会 データなし→0・positive_verified データなし→0・errors データなし→2。Base は新規対象外。 |
| liq_flash_l2 | wait | 試し打ち・本番サービスは11:00に active。直近の検証済み純益・競争結果・送信数はデータなし→データなし。 |
| liq_morpho_base | wait | 試し打ち・本番サービスは11:00に active。sim_ok・liqs_seen はデータなし→データなし。P54・P56の改善後の現状は判定保留。 |
| arb-cycle-dryrun | wait | 11:00にサービス active。機会・検証済み純益はデータなし→データなし。 |
| u_liq_missed | wait | 直近24時間の slow_catchable_net_usd と遅延別の取り逃し額はデータなし→データなし。過去の1.99ドルは今回の成績に含めない。 |
| u_earner_follow | fix | thin_probed 367→368・thin_with_rows 270→266・copyable 4→4。集計対象の変化を確認する。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | 今回は過去の記録のみ。各単位の現稼働・機会・検証済み純益はデータなし→データなし。 |

古い stats の開始時刻だけでは連続稼働を確認できない。polls が少ない単位も含め、24時間以上判断材料が増えていないと断定できる新規停止対象はない。停止済み単位は新規 demote に重複計上しない。

## 既存 bot の直し方（Opus 向け）

1. **fast_morpho_base** — 最優先。監視外114/114件を、市場未登録・借り手未取得・監視条件外・更新遅延に分ける。既存の清算を直前ブロックで再確認し、監視対象に入っていた件数を測る。接続切断と試算失敗を別集計にする。次回は errors 増分12件、eval_errors 増分17件、監視外率100%と比較する。未決着5件の結果も追跡する。
2. **fast_aave_small** — Arbitrum の eth_getLogs を提供元の上限10ブロック以内に分割し、最後に成功した範囲から再開する。Base の method_not_supported と各市場のタイムアウトを分けて記録する。次回は3市場の errors 増分各1件、Arbitrum の missed 16件、500ms以内の割合7.8%と比較する。時刻の秒単位による誤差を考慮する。
3. **arb_paper_soneium** — log_errors 15件のうち14件が method_not_supported。対応する提供元への切り替え結果を記録する。モデル上の候補と同じ投入量で往復の見積もりと eth_call を確認し、検証成功・失敗・未対応を分ける。次回は verified_polls 0回、log_errors 増分6件と比較する。
4. **keeper_paper_convex** — 最高推定純益50.0186ドルの記録時刻・対象プール・試算方式を明示する。shots 0の理由を、過去集計・報酬評価・実行条件・試算失敗に分ける。実際の受取額とガス控除後の純益を確認した件数を別集計にする。
5. **u_earner_follow** — thin_with_rows が270→266となった対象の差分を記録する。調査対象からの除外、集計窓外、取得失敗、価格不足を区別する。次回は対象数・行あり件数・消失理由別件数を並べ、減少分を説明できるようにする。
6. **判定資料の集計** — 既存 bot も単位別の短い成績表を先に置く。Base の Beefy と清算試し打ちの検証結果、u_liq_missed の直近24時間、relay の denied、最終更新時刻を収録する。長いアドレス一覧による欠落を防ぐ。

## オーナー向け

- **本番候補なし。** 検証済みの正の純益が別々の日に5回以上あり、競争条件も満たす単位は確認できない。既存本番2サービスの active は収益の証明にならない。
- **有料 RPC は保留。** fast_morpho_base の勝ちによる推定純益は今回0ドル。遅延起因の取り逃し額と relay の denied はデータなし。契約条件を満たす証拠はない。
- **サーバー増強は不要。** 11:00の利用可能メモリは6,088MBで、確保目標800MBを5,288MB上回る。
- **資金・鍵・既存 bot の追加停止に関する判断依頼なし。** Ethereum の max_gas_gwei は0のまま。本番候補が出るまで変更を求めない。新規作成は指定3チェーンと Fable 5.2 の方針を維持する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
