# 判定 2026-12-16 13:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fast_morpho_base は errors が8件、eval_errors が14件増加し、観測した清算114件が全て監視対象外。arb_paper_soneium はモデル試算が60回増えたが、検証済みは0回のまま。cx_ は判定対象外。

## 前回からの変化（12:05→13:05）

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
| follow thin_probed | 373→380（+7） |
| follow thin_with_rows | 265→265 |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| fast_aave_small Base errors | 193→193 |
| fast_aave_small Arbitrum errors | 314→315（+1） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 893→895（+2） |
| fast_morpho_base shots | 250→255（+5） |
| fast_morpho_base errors | 639→647（+8） |
| fast_morpho_base eval_errors | 765→779（+14） |
| arb_paper_soneium model_only_polls | 255→315（+60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 21→28（+7） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 11→12（+1） |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同一取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の合計、他人の収益、単なる sim_ok は除外した。unknown は勝ちに含めず、競争結果が全て0の場合は勝率を算出しない。

## DeepSeek（稼働中8単位）

直近の作成記録は09:00の ready カードなし、09:30の cardfill HTTP 429 のまま。12:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

13:00の qd-runner-ds は active。manifest で enabled の8単位を確認した。成績表の先頭が欠けており、名前付きの ds_ 成績行は0→0単位。冒頭の watching 200・usable_profiles 2は帰属不明のため除外する。8単位それぞれの runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定で、当方の換金結果と純益は未確認。 |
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

u_earner_follow は fix。thin_probed は373→380に増えた一方、thin_with_rows は265→265。取得結果ありの割合は71.0%→69.7%に低下した。errors_detail は空。対象集合の入れ替え、集計窓の移動、取得失敗の内訳はデータなし。

copyable は4→4で、bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a のまま。新規対象3チェーンの copyable は0→0。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| linea-0x44d090cb | 24件・+1.21ドル→47件・+1.23ドル | 23件増えて合計は+0.02ドル。正の割合54.2%→48.9%、中央値+0.0338→−0.0047ドル。unproven 維持。新規対象外。 |
| sonic-0x6abc9355 | 150件・−10.90ドル→同値 | no_edge 維持。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→同値 | copyable だが overstated。新規対象外。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→同値 | no_edge 維持。 |
| unichain-0xb6b0b55a | 68件・−845.15ドル→同値 | 価格付き66件、失敗2件。正の割合81.8%でも累計赤字。unproven。 |
| ethereum-0x672061b7 | 価格付き11/12件・−8,303.74ドル→同値 | thin・unproven。模倣根拠に採用しない。 |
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

前回の判定本文は arb_paper_ink の途中で切れている。前回の比較表と本文で確認できない数値はデータなしとした。今回も一部の stats が途中で切れており、確認できた市場だけを記載する。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls 4→4、機会0→0、errors 1→1。verified_polls データなし→0。他人の13取引は除外。更新停止の可能性あり。 |
| arb_paper_ink | wait | polls データなし→5、機会データなし→0、errors データなし→0、log_errors データなし→2。最終ログエラーは Unknown block。 |
| arb_paper_robinhood | wait | polls データなし→4、機会データなし→0、errors データなし→1。連続稼働は未確認。 |
| arb_paper_soneium | fix | model_only_polls 255→315、verified_polls 0→0、log_errors 21→28。全315回がモデル試算。機会表示1,260件・合計3.2282ドルを成績から除外。 |
| atomic_arb_arb1 | wait | polls データなし→5、機会データなし→0、errors データなし→0、verified_polls データなし→0。更新状況は未確認。 |
| auction_paper_comet | wait | Ethereum 6市場の polls はデータなし→728〜730、shots は各市場データなし→0。Arbitrum の確認できた2市場も shots 0。在庫は最大0.07ドル。 |
| fast_aave_small | fix | Base errors 193→193、Arbitrum 314→315、Optimism 893→895。3市場の shots はデータなし→各0。missed は Base データなし→13、Arbitrum 16→16、Optimism データなし→38。 |
| fast_morpho_base | fix | shots 250→255、errors 639→647、eval_errors 765→779。liqs_seen・missed_unwatched は各データなし→114。won/tie/lost はデータなし→0/0/0、open_shots データなし→5。 |
| keeper_paper_aura | wait（停止記録あり） | 確認できた5チェーンで cycles データなし→各6、pools・shots データなし→各0。過去に停止の記録があり、現稼働は未確認。 |
| keeper_paper_beefy | fix | Arbitrum shots・sim_ok は各データなし→0、最高推定純益データなし→−0.0409ドル。Base shots・taken は各データなし→2、sim_ok データなし→データなし。最高推定127.7915ドルは検証未確認で除外。 |
| keeper_paper_convex | fix | errors 11→12。cycles データなし→116、shots データなし→0、earmarks_seen データなし→198。最高推定51.7085ドルは検証未確認で除外。 |
| keeper_paper_pegkeeper | wait | polls データなし→728、shots データなし→0、最高推定純益データなし→−0.02ドル。掲載5プールの粗益は全て0。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33のオーナー判断を維持。残存 stats の txs 0を現行成績に含めない。 |
| fb_liq_moonwell_base | demote（停止済み） | 07:45の停止を維持。残存集計は runs 8、機会0、positive_verified 0、errors 2。Base は新規対象外。 |
| u_earner_follow | fix | thin_probed 373→380、thin_with_rows 265→265、copyable 4→4。対象3チェーンの copyable 0→0。 |
| u_liq_missed | wait | 今回の24時間の清算件数・slow_catchable_net_usd はデータなし→データなし。過去の1.99ドルは今回の成果に含めない。 |
| u_candidate_check | wait | 新しい検証件数・検証済み純益はデータなし→データなし。 |
| liq_paper_aave | wait | 個別成績はデータなし→データなし。資産別ボーナスを適用した最新試算は未確認。 |
| liq_paper_morpho_hilif | wait | 個別成績はデータなし→データなし。 |
| liq_paper_euler | wait | 個別成績はデータなし→データなし。 |
| redeem_paper_liquity2 | wait | 個別成績はデータなし→データなし。 |
| arb_cycle（試し打ち） | wait | 13:00にサービス active。試算成功・検証済み純益はデータなし→データなし。 |
| liq_flash_l2（試し打ち） | wait | 13:00にサービス active。試算成功・検証済み純益はデータなし→データなし。 |
| liq_morpho_base（試し打ち） | fix | 13:00にサービス active。sim_ok・liqs_seen はデータなし→データなし。P54・P56の修正後の進みを確認できない。 |

fast_morpho_base は監視対象222件に対し、観測した清算114件のうち監視対象外が114件（100%）。直近の RPC エラーでは要求ブロック71015653に対して提供元の先端が71015580で、73ブロック遅れている。監視漏れと RPC 遅延の因果関係は未確認。shots 255件を勝敗判明済みの機会に数えない。

fast_aave_small は確認できた3市場で清算67件、missed 67件、shots 0件。Arbitrum の500ms以内の割合は8.8%だが、ブロック時刻の精度による最大1秒の誤差がある。速度だけを取り逃しの原因と断定しない。

arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1 は開始時刻が古く、polls は4〜5回にとどまる。開始時刻からの経過だけでは24時間の連続稼働を証明できない。今回の停止提案には含めない。

## 既存 bot の直し方（Opus 向け）

1. **fast_morpho_base** — 監視対象外114件を、市場未登録・借り手未取得・監視条件外・更新遅れに分ける。清算直前の監視状態と最後の更新ブロックを照合する。提供元の先端不足を通常の評価失敗から分離し、次回は新規の監視漏れ件数と errors・eval_errors の増分を比較する。
2. **fast_aave_small** — Arbitrum の過去ログを提供元の上限10ブロック以内に分割し、失敗区間から再開する。Base の method_not_supported は対応する提供元へ切り替える。市場ごとに未取得区間と監視漏れを数え、shots 0の原因を絞る。
3. **arb_paper_soneium** — log_errors 28件中27件の method_not_supported を解消する。モデル上の候補について同一取引の往復試算とガス見積もりを行い、試算未実施・失敗・純益不足を分ける。次回は verified_polls 0と log_errors 28を基準に比較する。
4. **keeper_paper_beefy** — Base の shots 2件について検出時刻、報酬の受取先、当方の eth_call、実際のガス見積もり、取得取引の時刻を一緒に出す。taken 2件の遅れ2,701秒・9,863秒だけで勝敗を確定しない。
5. **keeper_paper_convex** — 最高推定51.7085ドルに対して shots 0の理由を、報酬換算・呼び出し条件・試算失敗・純益不足に分ける。claimable_ok 460/461の未取得1件と接続切断を確認し、未検証の最高値を別欄に移す。
6. **u_earner_follow** — thin_probed 380件のうち結果がない115件を、取引なし・取得失敗・価格なし・集計窓外に分ける。対象3チェーン別の追跡数、行数、証拠取引付き copyable 数を集計の先頭に置く。
7. **liq_morpho_base** — P54・P56の確認用に直近1時間の blocks、logs_calls、logs_nonempty、liqs_seen、sim_cut、sim_deferred、sim_ok、copied を提示する。同じ時間帯の u_liq_missed と照合し、ログの欠落と試算の遅れを区別する。

## オーナー向け

- **本番候補は0件。** 本番の liq_flash_l2・liq_morpho_base は13:00に active。今回の送信数・損益はデータなし。既存本番の停止・再起動は提案しない。
- **有料 RPC の契約は保留。** fast_morpho_base の won/tie は0/0、確認できた fast_aave_small の3市場も各0/0。最新の slow_catchable_net_usd と公開 RPC が原因で動かせない本番候補の実績はデータなし。契約条件を満たした証拠がない。
- **サーバー増強は不要。** 13:00の利用可能メモリは6,045MB、確保目標800MBを5,245MB上回る。qd-runner-ds は222MB、中継は227MB。中継ログは途中で切れており、障害件数と denied はデータなし。
- **課金・鍵の変更は提案なし。** 過去の DeepSeek HTTP 402、手元 LLM の文脈超過、OpenRouter HTTP 429を今回の新規障害に数えない。Fable の最新作成成功数はデータなし。Ethereum の本番ガス上限は0のままで、変更判断は候補が出た時点で行う。
- **既存 bot の追加停止は保留。** DeepSeek 8単位の成績欠落と旧裁定 bot の更新状況を先に確認する。今回、新たに停止条件を数字で確認できた単位はない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
