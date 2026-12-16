# 判定 2026-12-16 12:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fast_morpho_base は errors が12件、eval_errors が18件増加。arb_paper_soneium はモデル試算が60回増えたが、検証済みは0回のまま。cx_ は判定対象外。

## 前回からの変化（11:05→12:05）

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
| follow thin_probed | 368→373（+5） |
| follow thin_with_rows | 266→265（−1） |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| fast_aave_small Base errors | 192→193（+1） |
| fast_aave_small Arbitrum errors | 313→314（+1） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 893→893 |
| fast_morpho_base shots | 245→250（+5） |
| fast_morpho_base errors | 627→639（+12） |
| fast_morpho_base eval_errors | 747→765（+18） |
| arb_paper_soneium model_only_polls | 195→255（+60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 15→21（+6） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 11→11 |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同じ取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の合計、他人の収益、単なる sim_ok は除外した。unknown は勝ちに含めず、競争結果が全て0の場合は勝率を算出しない。

## DeepSeek（稼働中8単位）

直近の作成記録は09:00の ready カードなし、09:30の cardfill HTTP 429 のまま。11:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

12:00の qd-runner-ds は active。manifest で enabled の8単位を確認したが、成績表は今回も先頭が欠けている。確認できた名前付きの ds_ 成績行は0→0単位。冒頭の清算記録は帰属不明のため除外する。8単位それぞれの runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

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

単一チェーンを明記した7単位は全て新規対象外。07:45の対象チェーン制限は新規作成に適用する。個別成績の欠落から機会0や24時間の連続稼働を推定できないため、追加 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正要件は完了を確認できていない。既存単位の修正要件として記録し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。

1. **全8単位共通・最優先** — 判定資料の先頭に単位別集計を置き、profiles・取引明細と分離する。単位名、開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入前後を区切り、次回は名前付き成績行を0→8単位にする。欠測と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合のガス代を別集計にする。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復の見積もりを確認する。memepools と同じ取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis** — プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

u_earner_follow は fix。thin_probed は368→373に増えた一方、thin_with_rows は266→265に減少した。取得結果ありの割合は72.3%→71.0%。対象集合の入れ替え、集計窓の移動、取得失敗のどれによるものかはデータなし。errors_detail は空。

copyable は4→4で、bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a のまま。新規対象3チェーンの copyable は0→0。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| sonic-0x6abc9355 | 150件・−10.90ドル→同値 | no_edge 維持。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→同値 | copyable だが overstated。新規対象外。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→同値 | no_edge 維持。 |
| unichain-0xb6b0b55a | 68件・−845.15ドル→同値 | 価格付き66件、失敗2件。正の割合81.8%でも累計赤字。unproven。 |
| ethereum-0x672061b7 | 価格付き11/12件・−8,303.74ドル→同値 | thin・unproven。模倣根拠に採用しない。 |
| avalanche-0x13744e52 | 12件・+40.42ドル→同値 | 正の割合16.7%、中央値−1.1001ドル。thin・unproven。 |
| linea-0x44d090cb | データなし→24件・+1.21ドル | 正の割合54.2%、中央値+0.0338ドル。plausible・unproven。新規対象外。 |
| manta-0x8b5f9a99 | 35件・−2.30ドル→データなし | 今回は個別行を確認できず。 |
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

前回の判定本文は arb_paper_ink の途中で切れている。前回の比較表と本文で確認できない数値はデータなしとした。今回も一部の stats が途中で切れており、確認できた市場だけを記載する。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls 4→4、機会0→0、errors 1→1。他人の13取引は除外。更新停止の可能性があり、連続稼働は未確認。 |
| arb_paper_ink | wait | polls データなし→5、機会 データなし→0、errors データなし→0、log_errors データなし→2。 |
| arb_paper_robinhood | wait | polls データなし→4、機会 データなし→0、errors データなし→1。 |
| arb_paper_soneium | fix | model_only_polls 195→255、verified_polls 0→0、log_errors 15→21。累計1,020機会・2.6119ドルは全て成績から除外。ログ失敗21件中20件が method_not_supported。 |
| atomic_arb_arb1 | wait | polls データなし→5、機会 データなし→0、errors データなし→0。 |
| auction_paper_comet | wait | Ethereum 6市場の polls データなし→716〜718、Arbitrum の確認可能な2市場はデータなし→675・704。各市場 shots・taken はデータなし→0。確認可能な在庫は最大0.07ドル。 |
| fast_aave_small | fix | Base errors 192→193、Arbitrum 313→314、Optimism 893→893。Arbitrum missed 16→16。確認できた3市場の shots はデータなし→各0。Base・Arbitrum で履歴取得の停止理由あり。 |
| fast_morpho_base | fix | shots 245→250、errors 627→639、eval_errors 747→765。won/tie/lost はデータなし→0/0/0、open_shots データなし→5。liqs_seen と missed_unwatched はともにデータなし→114。勝敗未確定。 |
| keeper_paper_aura | demote（停止済み） | 停止記録あり。確認できた5チェーンで cycles データなし→各6、pools・shots データなし→各0。再開の根拠なし。 |
| keeper_paper_beefy | fix | Arbitrum sim_ok データなし→0、best_net データなし→−0.0409ドル。Base shots・taken データなし→各2、best_net データなし→127.7915ドル、sim_ok データなし→データなし。Base の金額は検証済み収益から除外。 |
| keeper_paper_convex | fix | errors 11→11、cycles データなし→115、shots データなし→0、best_net データなし→51.318ドル。報酬観測198件と当方の利益を分離する必要あり。 |
| keeper_paper_pegkeeper | wait | polls データなし→716、shots データなし→0、best_net データなし→−0.02ドル、max_gross データなし→0ドル。24時間の連続稼働は未確認。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33のオーナー判断を維持。Ethereum txs データなし→0。 |
| fb_liq_moonwell_base | demote（停止済み） | 07:45の停止を維持。runs データなし→8、機会 データなし→0、positive_verified データなし→0、errors データなし→2。Base は新規対象外。 |
| liq_flash_l2（試し打ち） | wait | 試し打ちサービスは12:00に active。sim_ok・positive_verified・競争結果はデータなし→データなし。 |
| liq_morpho_base（試し打ち） | wait | sim_ok・liqs_seen ともにデータなし→データなし。試し打ちサービスは active。P54・P56の過去の数値は今回の成績に加えない。 |
| arb-cycle-dryrun | wait | サービスは12:00に active。機会・検証済み純益・勝敗はデータなし→データなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2 | wait | いずれも個別の現行成績・稼働状態はデータなし→データなし。 |
| u_liq_missed・u_candidate_check | wait | 現行の市場別集計・候補検証結果はデータなし→データなし。過去の取り残し推定は今回の利益に含めない。 |

既存 bot の新規 demote は0。古い started と少数の polls だけでは、24時間以上連続稼働して判断材料が増えていないことを確認できない。fast_aave_small は一部市場で errors が連続増加しているが、全市場の機会・エラー推移と履歴取得の修正効果が不明のため、単位全体は fix とする。

## 既存 bot の直し方（Opus 向け）

1. **u_earner_follow** — 追跡対象の追加・脱落・取得失敗・集計窓からの除外を別々に数える。thin_probed が5増えて thin_with_rows が1減った理由を記録する。対象3チェーンの追跡数、価格付き件数、copyable 数を先頭に出す。
2. **arb_paper_soneium** — method_not_supported の対象メソッドと提供元を特定し、中継で対応提供元に切り替える。検出した往復を同一ブロックの実行見積もりと eth_call で確認し、未検証の1,020件を分離したまま log_errors 増分と verified_polls を比較する。
3. **fast_aave_small** — Arbitrum の eth_getLogs を10ブロック以下に分割し、Base は対応提供元で履歴取得を再開する。未取得区間を保持し、回復後の backfill 成功数・head_gaps 増分・監視済み清算数・missed を市場別に比較する。資産別ボーナスと換金額、ガス控除後の試算結果も残す。
4. **fast_morpho_base** — 3秒の読み取りタイムアウトと評価失敗をメソッド別に集計する。観測した清算114件が全て監視外になった原因を、借り手未登録・監視条件・更新遅延に分ける。未決5件の検出時刻とブロックを取得取引に照合し、期限後も判定不能なら unknown にする。次回は errors 増分12・eval_errors 増分18と比較する。
5. **keeper_paper_beefy** — Base の2件について検出時点の報酬受取先・換金額・ガス代・同一取引の eth_call 結果を出す。取得まで2,701秒・9,863秒の記録を検出ブロックと照合し、当方が実行可能だったかを個別に確かめる。Base の sim_ok を省略せず集計する。
6. **keeper_paper_convex** — best_net 51.318ドルと shots 0が併存する理由を記録する。最大値の算出時点、対象プール、報酬の帰属、実行可否、見送り理由を照合する。試算導入前の最大値を分離し、検証後の純益を別集計にする。

## オーナー向け

- 本番検討候補は0→0。既存の Base 本番2サービスは12:00に active。今回の送信数・損益はデータなし。本番の変更や既存 bot の新規停止は提案しない。
- 有料 RPC は契約保留。fast_morpho_base の勝ちによる推定純益は今回0ドル。日次1ドル以上の獲得可能利益、または公開 RPC が本番候補を阻害している証拠は未確認。中継の denied 集計はデータなし。
- メモリは合計7,776MB、利用可能6,108MB。確保目標800MBを上回り、増強不要。
- Ethereum の max_gas_gwei は0のまま。今回の候補はなく、上限変更・追加資金・鍵の変更は不要。旧作成経路の HTTP 429 を理由とする課金も提案しない。
- 最優先は判定資料の欠落解消。DeepSeek 8単位の実績を確認できない状態が続いており、停止判断にも昇格判断にも使えない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
