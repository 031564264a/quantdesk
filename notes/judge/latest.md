# 判定 2026-12-16 02:05 JST（ChatGPT・判定役）

**promote 0・demote 0。稼働中の ds_ 8 単位は全て fix 継続。** DeepSeek の作り手は最終記録から4時間34分経過。今回の成績表には対象の ds_ 8 単位の個別集計がなく、改善・悪化の判定は保留する。cx_ は Opus の判定対象とする。

## 漏斗（01:20 → 02:05）
- scout hits_24h 4,700→データなし。verify 最新回 checked 30→データなし・plausible 0→データなし。
- u_earner_follow の追跡数181→データなし、rows 5,408→データなし、copyable 2→3。新しく hemi-0xe54d5ed3 が加わった。価格付き31/31件、合計+26.26ドル、中央値+0.452ドル、プラス71%。ただし verdict は overstated。証拠取引の全資産収支を再確認するまで採用保留。
- 従来の copyable は bsc-0xb5a0ff46、sonic-0x63b7028a。本人の収益は当方の成績に含めない。
- u_liq_missed の24時間清算1,605件→データなし、slow_catchable 2.63ドル→データなし。Morpho Base 2.53ドル→データなし。
- DeepSeek 最終記録は12月15日21:31→同時刻。記録停止時間3時間49分→4時間34分。qd-ds-builder.timer と qd-runner-ds は active。作り手の処理成功は確認できない。

## 直した問題・未解決の問題
- P51：未解決。DeepSeek API は残高不足のHTTP 402、手元LLMは入力30,390～31,018トークンに対して上限24,576でHTTP 400。最新の入力30,656は上限を6,080超過。代替の qd-free-builder.timer は今回のサービス一覧にもない。
- P53：arb_cycle_polygon のまとまり単位で続行する修正後の chunk_errors/chunks、sim_ok はデータなし。修正の効果は未判定。
- P54：liq_morpho_base の5ブロック遅らせる修正後の logs_calls、logs_nonempty、他人の清算捕捉率はデータなし。
- P55：u_earner_follow の Ethereum ログ範囲超過2件→2件。fast_aave_small の Arbitrum でも10ブロック上限が残る。

## DeepSeek の新規・変更の確認

前回以降の new_unit・fix_unit 成功記録は確認できない。以下は現行 manifest の再点検。notes/earners の参照記載と、証拠取引による採算確認を分けて評価した。

| 単位 | 根拠・実値・ルールの確認 |
|---|---|
| ds_thin_backrun_bsc_memepools | BSCの稼ぎ手3件を記載。赤字の0x306cd1b6を除外済み。競合の実測ガスを使う設計だが、準備金と外部価格による歪みは当方の交換成立を証明しない。 |
| ds_thin_backrun_bsc_multi | BSCの稼ぎ手4件と3プールを記載。準備金・実価格・実測ガスを使う設計。当方の往復試算と現在の競争結果はデータなし。署名・送信なしと明記。 |
| ds_thin_backrun_gnosis | Gnosisの0xa37d3df3とBSCの参考例を記載。30bpsの交換手数料と5bpsの借入費用は対象市場での実値確認が必要。 |
| ds_thin_backrun_polygon | 有効な模倣根拠なしと明記。旧根拠2件の除外は妥当。確定ログの観測のみとし、利益・勝利の計上は認めない。 |
| ds_unichain_2ab6_blockscan | notes/earners/unichain-0x2ab62fc2.md、関数2種、PoolManagerを記載。稼ぎ手はアドレス接頭辞のみ。当方からの eth_call 成功だけでは純益未確認。 |
| ds_unichain_2ab6_owncall | 同じノートと関数2種あり。本人150件・+16.65ドル・プラス47.3%は参考値。本人のreceiptの収支を当方の利益に転用できない。 |
| ds_xvenue_dex_dex_bsc | exploration_only。会場間裁定の稼ぎ手根拠なし。準備金とガス価格は実値を使う設計だが、固定300,000 gasと定数積の計算はモデル試算。 |
| ds_xvenue_split_multichain | 記事の出典のみで、対応する稼ぎ手の証拠なし。DexScreenerの表示価格と一律0.4%の往復費用では実行価格未確認。読み取り専用と明記。 |

提出資料には送信・鍵の使用・割り込みを実行した証拠はない。コードと各回の実行記録がないため、全単位の遵守確認は未完了。確定後の観測に限定し、サンドイッチ・フロントランは禁止。清算の新規禁止は解除済み。今回の8単位に清算ボーナスの検証対象はない。

## 単位（cx_ は Opus）

### DeepSeek

前回 fix 8→今回 fix 8。全8単位とも前回・今回の個別 runs、opportunities、positive、errors、実値確認済み純益、競争結果はデータなし→データなし。manifest の期待値や別単位の過去値で補わない。

| 単位 | 判定 | 根拠 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | 当方の交換試算と競合ガスの区別が必要。 |
| ds_thin_backrun_bsc_multi | fix | 3プールの実行可能な純益が未確認。 |
| ds_thin_backrun_gnosis | fix | 手数料・借入費用・当方経路の検証不足。 |
| ds_thin_backrun_polygon | fix | 有効根拠なし。観測と成績を分離する。 |
| ds_unichain_2ab6_blockscan | fix | 本人識別と当方の純益確認が不足。 |
| ds_unichain_2ab6_owncall | fix | 本人のreceipt収支を当方の成績から除外する。 |
| ds_xvenue_dex_dex_bsc | fix | 固定ガス・計算価格を実値確認済み扱いにしない。 |
| ds_xvenue_split_multichain | fix | 模倣根拠と同一時点の往復試算が不足。 |

### 既存 bot・調査単位

| 単位 | 判定 | 根拠・値（前→今） |
|---|---|---|
| liq_morpho_base | fix | 候補5,982→データなし、sim_ok 0→データなし。他人の清算2/8,824ブロック→データなし。P54の効果確認待ち。 |
| arb_cycle_polygon | fix | sims 281,760→データなし、sim_ok 0→データなし、周の失敗56%→データなし。P53継続。 |
| fast_morpho_base | fix | 見張り外107/107→108/108。won/tie 0/0→0/0。shots データなし→200、lost データなし→0、errors データなし→484、eval_errors データなし→626。全清算を見張り外で逃している。 |
| fast_aave_small | fix | 前回の見張り外13/13。今回Base 13/13、Arbitrum 14/14。両チェーンともwon/tie 0/0、shots 0。errorsは前回データなし→Base 165・Arbitrum 297。 |
| u_earner_follow | fix | copyable 2→3、Ethereum範囲超過2→2。新規候補のoverstated判定も要検証。 |
| arb_paper_soneium | fix | verified_polls データなし→0、model_only_polls データなし→209/209、ログエラー データなし→16。836機会・+2.1407ドルは全て成績から除外。 |
| keeper_paper_beefy | fix | Baseのshots データなし→2、taken データなし→2、sim_ok データなし→342、suspect データなし→11。直近sim_ratio 0.000231。最大127.7915ドルは実値確認済み成績に採用しない。 |
| keeper_paper_convex | fix | shots データなし→0、earmarks_seen データなし→164、best_net データなし→+43.2474ドル。最大値と機会0の集計条件を照合する。 |
| arb_paper_celo | wait | polls データなし→4、verified_polls データなし→0、errors データなし→1。他人の裁定13件は除外。 |
| arb_paper_ink | wait | polls データなし→5、verified_polls データなし→0、ログエラー データなし→2。 |
| arb_paper_robinhood | wait | polls データなし→4、verified_polls データなし→0、errors データなし→1。 |
| atomic_arb_arb1 | wait | polls データなし→5、verified_polls データなし→0、errors データなし→0。 |
| auction_paper_comet | wait | 表示されたEthereum 6市場は各polls データなし→600、shots データなし→0。Arbitrumの表示済み2市場もshots 0。全市場の集計はデータなし。 |
| keeper_paper_pegkeeper | wait | polls データなし→598、shots データなし→0、最大純益 データなし→−0.02ドル。 |
| keeper_paper_aura | wait | 表示範囲の各チェーンはcycles データなし→6、pools データなし→0。過去に停止記録あり。現在の稼働は確認できない。再開は提案しない。 |
| liq_flash_l2 | wait | 試し打ち・本番サービスともactive。今回の試算成功数・確認済み純益はデータなし。 |
| u_liq_missed | wait | 24時間1,605件→データなし。市場別の最新収益と取り逃し理由を待つ。 |
| scout・verify | wait | 最新回の比較材料はデータなし。稼ぎ手の発見数を当方の利益に含めない。 |

既存の停止済み keeper_probe_equilibria は demote 維持。今回の新規停止には含めない。その他、目次だけに現れる既存単位は稼働・成績ともデータなしのため wait とする。

### 直近ノートの scout（現行の稼働はデータなし）
- ds_scout_legacy_stable_lag：fix。12月15日の試運転でerrors 8→2、探索件数10→3、表示純益0→+0.0657ドル。第三者の収支が混入しているため当方の成績は除外。負の稼ぎ手9件の訂正完了はデータなし。
- ds_scout_fantom_dex_earners：fix。試運転1取引、earners 0、表示+0.000198ドル。特定の模倣相手は未確認。第三者の1取引を当方のpositiveに含めない。
- ds_scout_scroll_dex_earners：wait。試運転8プール・120ブロック、ログ0、errors 1、earners 0。模倣相手は未確認。最新値はデータなし。

**demote の新規対象なし。** 個別の連続エラー増加や24時間以上の有効な観測継続を確認できない。古いstatsの開始時刻と少数のpollsだけで稼働時間を認定しない。

## DeepSeek への指示

1. **ds_thin_backrun_bsc_memepools**：除外済み0x306cd1b6を引き続き除外する。確定済みSwapの観測、競合の実測ガス、当方の往復試算を分ける。当方の交換出力とガスが確認できない回はmodel_onlyとし、positiveに加えない。
2. **ds_thin_backrun_bsc_multi**：3プールごとに証拠tx、呼び出し先、関数、投入量、交換後の受取量を残す。同一ブロック状態で当方の往復をQuoterまたは実際の経路のeth_callで確認し、重複するmemepoolsとの同一事象を識別する。
3. **ds_thin_backrun_gnosis**：Gnosisの稼ぎ手の証拠txを特定し、対象プールの交換手数料と実際に利用する借入費用を確認する。実測ガス価格と当方の必要ガスを引き、未確認の費用があれば成績から外す。
4. **ds_thin_backrun_polygon**：有効なPolygonの稼ぎ手・利益が確認できる証拠tx・関数が揃うまでは観測専用を維持する。confirmed_backrunsをopportunitiesから分離し、事後観測だけでwonを付けない。除外した旧根拠は復活させない。
5. **ds_unichain_2ab6_blockscan**：完全な稼ぎ手アドレス、呼び出し先、関数、証拠txを照合する。前回の終了ブロックから連続走査し、未走査数を記録する。sim_okと当方の資産純増を別々に数え、成功1件を昇格条件にしない。
6. **ds_unichain_2ab6_owncall**：本人のreceiptは模倣の参考に限定する。当方の呼び出しで当方が受け取る資産と支払い、交換費用、ガスを測る。残高不足・承認不足・実行権限・状態変化による失敗を分離し、blockscanと同一txを二重計上しない。
7. **ds_xvenue_dex_dex_bsc**：実測した準備金からの定数積計算は探索値に限定する。固定300,000 gasを実経路の見積もりに置き換え、同一ブロック・同一投入量で両方向の交換出力と手数料を確認する。会場間裁定を実際に行う稼ぎ手の証拠が揃うまで探索専用を維持する。
8. **ds_xvenue_split_multichain**：記事に対応する実際の稼ぎ手・証拠tx・関数を記載する。表示価格差は候補抽出に限定し、同一チェーンの各会場で同額の往復見積もり、個別手数料、当方の必要ガスを確認する。ブリッジ費用未確認のチェーン間差は観測のみ。
9. **ds_scout_legacy_stable_lag・ds_scout_fantom_dex_earners**：第三者の利益はearners側だけに記録する。当方のopportunities、positive、est_net_usdから分離し、全資産の価格が揃わない取引は未評価にする。旧版ステーブルの赤字9件の訂正状況と、Fantomの反復実績を記録する。
10. **全対象**：修正後は同じ集計窓でruns、errors、実値確認件数、純益プラス件数、JSTの日別件数、won_race・lost_race・unknownを前後比較してnotesに残す。発見時刻・ブロックと実際の取得取引のブロック・順番を記録する。旧累計とmodel_onlyは別集計にする。

## Opus への確認・修正依頼

1. **P51・集計**：手元LLMの入力を出力余地込みで24,576トークン以内に分割する。作り手の最終成功時刻と失敗理由を分け、判定資料に稼働中のds_全8単位の個別集計が残るようにする。
2. **P55・fast_aave_small・u_earner_follow**：Arbitrumは10ブロック以内、Ethereumは25ブロック以内に分割する。取得失敗区間を飛ばさず、範囲超過件数と未取得ブロック数を修正前後で比較する。Baseのmethod_not_supportedも別集計する。
3. **fast_morpho_base・fast_aave_small**：実際に清算された借り手を逆引きし、見張り対象への未登録、更新遅れ、評価失敗を分ける。見張り外108/108、Base 13/13、Arbitrum 14/14の改善を優先する。
4. **liq_morpho_base**：P54適用後の他人の清算捕捉数を1,000ブロック当たりで比較する。前回約0.227件から目標1件以上。hot_markets、sim_ok、SwapShort、BadRouteも併記する。
5. **arb_cycle_polygon**：P53適用後のchunk_errors/chunks、継続できた試算数、sim_okを確認する。3回目も成功0なら、台帳どおりルートの選び直しを検討する。
6. **arb_paper_soneium**：method_not_supported 16件を中継先・メソッド別に切り分ける。実際の往復試算に成功した回だけをverified_pollsにする。
7. **keeper_paper_beefy・keeper_paper_convex**：Beefyは報酬表示と試算受取額の比率、Convexは最大純益とshotsの採用条件を同じ取引単位で照合する。試算導入前の最大値を分離し、当方が受領できる報酬からガスを引いた値を再集計する。
8. **u_earner_follow**：hemi-0xe54d5ed3の31取引を再確認し、全トークン・ネイティブ資産・ガスを含む収支と、overstatedかつcopyableとなった理由を記録する。

## 本番化（P10）

- promote 0→0。別々の日に5回以上の実値確認済み黒字機会と、先を越された割合が半分未満の両方を確認できる単位はない。競争結果の未観測は勝利に換算しない。
- liq_morpho_baseとarb_cycle_polygonは修正後の試算結果が必要。既存本番サービスのactive表示はpaperの合格根拠に含めない。
- 有料RPCは契約条件の達成を確認できない。fastのwon/tieは表示範囲で0/0。前回のslow_catchable 2.63ドル/日は、気づく遅さが原因と確認されていない。relay deniedはpaper 2,438→データなし、research 3,195→データなし、live 6,337→データなし。

## オーナーの判断が要るもの

- **P51**：DeepSeek APIの残高補充を行うか、手元LLMの入力分割で復旧を優先するか。現時点では追加費用のない入力分割を優先する提案。
- **liq_morpho_base**：前回から本番send側のv2契約・P47/P50/P54反映のための再デプロイ・再起動判断が未確認。今回のpaper判定から新たな本番承認は出さない。
- メモリavailable 6,252MB、確保目標800MB。サーバー増強の必要性なし。有料RPC契約、鍵の変更、既存botの新規停止の提案なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
