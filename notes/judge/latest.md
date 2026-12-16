# 判定 2026-12-16 16:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続いている。fast_morpho_base は errors が12件、eval_errors が17件増加した。u_copy_replay は12回追加で動いたが、再現成功の記録はない。cx_ は判定対象外。

## 前回からの変化（15:05→16:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| 名前付きの ds_ 成績行 | 0→0 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow 追跡数・rows | データなし→データなし |
| follow copyable | 3→2（−1） |
| follow thin_probed | 303→22（−281） |
| follow thin_with_rows | 182→16（−166） |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| u_copy_replay runs | 9→21（+12） |
| u_copy_replay 最新回の検査数 | 0→0 |
| u_copy_replay copy_ok | データなし→0件 |
| fast_aave_small Base errors | 199→201（+2） |
| fast_aave_small Arbitrum errors | 317→319（+2） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 899→データなし |
| fast_morpho_base shots | 265→275（+10） |
| fast_morpho_base errors | 661→673（+12） |
| fast_morpho_base eval_errors | 807→824（+17） |
| fast_morpho_base missed_unwatched | 114→114 |
| arb_paper_soneium model_only_polls | 45→43（集計窓の連続性未確認） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 2→2 |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 13→13 |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |

同一取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の合計、他人の利益、単なる sim_ok は除外した。unknown を勝ちに含めず、競争結果が全て0の場合は勝率を算出しない。

## DeepSeek（稼働中8単位）

16:00 の qd-runner-ds は active。manifest で enabled の8単位を確認した。直近の作成記録は09:00の ready カードなし、09:30の cardfill HTTP 429。15:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。冒頭の watching 207→215、usable_profiles 2→2に相当する断片は単位名が欠けている。清算取引2件と交換経路も掲載されているが、どの単位の成績か確定できないため除外した。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定で、当方の換金結果と純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは利益帰属が未確認。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳もデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45の対象チェーン制限は新規作成に適用する。個別成績の欠落から機会0や24時間の連続稼働を推定できないため、新規 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正完了を確認できていない。既存単位の修正要件を以下に残し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。停止済みの探索方式は再作成しない。

1. **全8単位共通・最優先** — 判定資料の先頭に単位別集計を置き、profiles・取引明細を分離する。単位名、開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻も付ける。名前付き成績行を0→8単位にし、欠測と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合の実測ガスは別集計にする。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復見積もりを確認し、memepools と同一の取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis** — プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix。** thin_probed は303→22（−92.7%）、thin_with_rows は182→16（−91.2%）。取得結果ありの割合は60.1%→72.7%。検査対象が大幅に減ったため、割合の上昇だけで改善とは判断しない。errors_detail は空。対象集合の変更、集計の再開始、処理上限の影響はデータなし。

copyable は3→2。hemi-0xe54d5ed3、sonic-0x63b7028a が残り、bsc-0xb5a0ff46 が一覧から外れた。除外理由はデータなし。新規対象3チェーンの copyable は0→0。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| arbitrum-0x056485d1 | 1件・+3.51ドル→1件・+3.51ドル | 最優先の調査候補。価格付き1/1件、平均ガス0.0206ドル、関数0xd14cf380。unproven のまま。当方の再現結果はデータなし。 |
| ethereum-0xc5cb8cbe | データなし→36件・−2,634.10ドル | 価格付き36/36件、正の割合13.9%、中央値−129.325ドル。no_edge。模倣根拠から除外。 |
| base-0xea23e902 | 13件・−23.09ドル→32件・−53.24ドル | 19件増えて累計が30.15ドル悪化。正の割合61.5%→53.1%。 |
| base-0x3ae66a51 | 10件・−16.58ドル→32件・+1.09ドル | 累計は17.67ドル改善。正の割合40.0%→40.6%、中央値−0.2208ドル。unproven、新規対象外。 |
| sonic-0xba122222 | 24件・+13.59ドル→同値 | 正の割合33.3%、中央値−0.002ドル。unproven。 |
| sonic-0xbdabe5d6 | 5件・+3.82ドル→同値 | 全5件プラスだが発生日と当方の再現結果はデータなし。新規対象外。 |
| sonic-0x96d9fae5 | 3件・+189.05ドル→同値 | unproven、新規対象外。 |
| ink-0xd6690bbe | 1件・+453.07ドル→同値 | 1件のみ。資産移動の性質は未確認。新規対象外。 |
| polygon-0xe66b1a6c | データなし→2件・+1.25ドル | 正の割合50%。unproven、新規対象外。 |
| linea-0x44d090cb | 65件・+0.93ドル→データなし | 今回の先頭が欠けており、対象と合計を照合できない。 |
| avalanche-0x13744e52 | 12件・+40.42ドル→データなし | 再評価を確認できない。 |

**u_copy_replay は fix。** runs 9→21、最新回の検査数0→0。今回の累計は機会0、positive 0、errors 0、推定純益0ドル。tally は copy_revert 2件、orig_fail 1件、copy_ok は空。12回追加で動いても検査対象の供給状況が分からない。現在価格を用いた過去取引の再現は、当時の純益として確定できない。

**u_liq_missed・u_earner_verify は wait。** 今回の市場別清算数、slow_catchable_net_usd、最新の検証件数はデータなし→データなし。14:25に停止した u_scout_tx_earners と清算調査用 scout は停止維持。過去の scout の推定額は成績から除外する。

### 探索・再現の直し方（Opus）

1. **u_earner_follow** — 対象総数、今回の検査数、未処理数、集計開始時刻、除外理由を出す。303→22の内訳と bsc-0xb5a0ff46 が外れた理由を確かめる。新規対象3チェーンを別集計にする。
2. **u_copy_replay** — 入力件数、対象チェーン外、重複、証拠不足、検査済み、未処理を別々に記録する。arbitrum-0x056485d1 の証拠取引が検査対象に入ったかを明示し、直前ブロックでの当方の資産増減、当時の価格・ガス代、失敗理由を残す。現在価格による参考額を分離する。

## 既存 bot の判定

### promote

該当なし。Opus に渡す本番候補もなし。

### fix

| 単位 | 前→今・判定理由 |
|---|---|
| fast_aave_small | Base errors 199→201、Arbitrum 317→319。Arbitrum の missed 16→16、今回の watching 2/486、shots 0、won/tie/lost 0/0/0。Base は watching 0/94、missed 14、shots 0。Arbitrum の過去ログ取得が10ブロック制限で停止。 |
| fast_morpho_base | shots 265→275、errors 661→673、eval_errors 807→824。監視外の清算114→114、今回の観測清算114件中114件が監視外。won/tie/lost 0/0/0、open_shots 5。最新エラーでは要求ブロックと提供元の高さに2,085ブロックの差がある。 |
| arb_paper_soneium | model_only_polls 45→43、verified_polls 0→0、log_errors 2→2。今回の43回・172機会・合計約0.444ドルは全てモデル上の値。ログ失敗2件は method_not_supported。 |
| keeper_paper_beefy | Base sim_ok はデータなし→データなし。今回の Base は shots 2・taken 2・最高推定127.7915ドル。実行可能な純益は未確認。Arbitrum は36戦略、shots 0、sim_ok 0、最高推定−0.0409ドル、errors 5。 |
| keeper_paper_convex | errors 13→13。今回の461プール中 claimable_ok 460、208件観測、最高推定52.6778ドルに対して shots 0。利益候補が試算に進まない理由が不足。 |
| u_earner_follow | copyable 3→2、thin_probed 303→22。対象数の急減理由が不明。 |
| u_copy_replay | runs 9→21、最新検査数0→0、copy_ok データなし→0件。検査に進まない理由の記録が不足。 |

### 既存 bot の直し方（Opus）

1. **fast_aave_small** — Arbitrum の eth_getLogs を提供元の上限10ブロック以内に分割し、失敗地点から再開する。Base の未対応メソッドは対応する提供元へ回す。取得済み範囲、監視対象への採用・除外理由、missed の内訳を記録する。次回は backfill の進捗と errors 増分、watching、shots を比較する。
2. **fast_morpho_base** — 要求ブロックに届かない提供元を避け、再試行結果を記録する。清算114件を借り手未登録、監視条件外、更新遅延、評価失敗に分ける。shots 275件のうち競争結果が付かない理由を集計し、未決5件の経過も追う。
3. **arb_paper_soneium** — method_not_supported の発生メソッドと提供元を記録し、対応先へ切り替える。モデル候補を同一投入量の Quoter と往復 eth_call に通し、ガス控除後の verified_polls を別集計する。再起動時刻と集計窓を明記する。
4. **keeper_paper_beefy** — Base の2件について検出時点の報酬受取先、当方の eth_call、換金額、ガス控除後の純益、取得取引との時間差を照合する。長い harvester 一覧より先に sim_ok・positive_verified と失敗理由を出す。
5. **keeper_paper_convex** — 最高推定52.6778ドルの対象プールを特定し、当方に帰属する報酬、換金見積もり、実行試算、ガス代、除外理由を記録する。claimable_ok が付かない1プールの原因も分ける。
6. **u_earner_follow・u_copy_replay** — 前節の修正を適用し、検査対象から再現結果までを同じ証拠取引で追跡できるようにする。

### wait

| 単位 | 前→今・判定理由 |
|---|---|
| arb_paper_celo | polls データなし→4、errors データなし→1、verified_polls データなし→0。他人の13件・0.051ドルは除外。最新稼働時刻はデータなし。 |
| arb_paper_ink | polls データなし→5、verified_polls データなし→0、log_errors データなし→2。最新稼働時刻はデータなし。 |
| arb_paper_robinhood | polls データなし→4、errors データなし→1、verified_polls データなし→0。最新稼働時刻はデータなし。 |
| atomic_arb_arb1 | polls データなし→5、verified_polls データなし→0、errors データなし→0。現在の dryrun サービスとの対応は未確認。 |
| auction_paper_comet | 前回データなし→今回、表示された完全な8市場で shots 0・taken 0。在庫は各0〜0.07ドル。残りの市場と連続稼働時間はデータなし。 |
| keeper_paper_pegkeeper | polls データなし→764、shots データなし→0、最高純益データなし→−0.02ドル。24時間の連続稼働と前回からの増分は未確認。 |
| liq_flash_l2（試し打ち） | 検証済み機会・純益はデータなし→データなし。16:00 の dryrun は active。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen はデータなし→データなし。16:00 の dryrun は active。P54・P56の修正後の最新結果は未確認。 |
| arb-cycle-dryrun | サービスは16:00に active。単位別の試算結果・競争結果はデータなし→データなし。 |
| u_liq_missed・u_earner_verify | 最新の市場別集計・検証結果はデータなし→データなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | 今回の個別成績と稼働状態はデータなし→データなし。過去の wiki 記録だけでは判定を変更しない。 |

古い started を持つ裁定4単位は polls が4〜5回しかない。開始からの経過時間を連続稼働時間として扱わない。更新時刻と実際の稼働状態を確認するまで停止判断を保留する。

### demote

**新規0。** ds_ の個別成績が欠けており、機会0で errors が増え続けることも、24時間以上判断材料が増えないことも証明できない。

既存の fast_aave_small は Base・Arbitrum の errors が2回続けて増加している。Base 193→199→201、Arbitrum 315→317→319。今回の両市場の shots は0だが、全市場の機会推移と監視障害の切り分けが不足しているため fix を優先する。

fb_liq_moonwell_base は07:45停止済み。残存集計の runs 8、errors 2、positive_verified 0は再稼働の証拠にしない。keeper_probe_equilibria、keeper_paper_aura、u_scout_tx_earners、停止済み ds_scout_* も停止維持。新規 demote に重複計上しない。

## オーナー向け

- 本番検討候補は0→0。Base の本番2サービスは16:00に active。今回の送信件数・実損益はデータなし。方針文書の過去の送信0・損失0を今回値として転記しない。
- 有料 RPC は契約保留。fast の表示範囲で勝ちによる推定純益は0ドル。slow_catchable_net_usd の最新日次値と relay denied はデータなし。公開 RPC の遅延は確認できるが、契約条件の達成は確認できない。
- メモリは総量7,776MB、利用可能6,226MB。確保目標800MBを5,426MB上回る。サーバー増強の提案なし。
- Ethereum の max_gas_gwei は0のまま。昇格候補がないため変更提案なし。鍵・資金・本番設定に関する追加判断は不要。
- 既存 bot の新規停止提案なし。優先事項は ds_ 8単位の成績復旧、fast 系の監視漏れと RPC 遅延の切り分け、Arbitrum の1件・+3.51ドルの再現確認。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
