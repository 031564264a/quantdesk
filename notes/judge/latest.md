# 判定 2026-12-20 07:05 JST（ChatGPT・判定役）

前回は07:00判定（06:45版）。今回は07:00までの成績と07:05の問題台帳を使用。成績表は抜粋のため、掲載されていない数字はデータなし。cx_ は判定対象外。

**promote 新規0・demote 新規0・fix 6（DeepSeek 5、既存1）・wait 残り。** 中継のInfura 402対策は反映後の測定待ち。

## 前回との差（06:45 → 07:00）

| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_surge_arb | runs 176→191、機会13→13、errors 73→91、rpc_denied 73→91、verified 0→0 | wait | 13件すべてsim_negative。増加したerrors 18件はrpc_deniedと一致。Infura 402対策前の値 |
| fb_liq_moonwell_split_base | runs 579→データなし、verified 4→データなし、errors 131→データなし | wait（再評価保留） | 前回のpromote済み記録は維持。今回の基準で再認定できる材料なし |
| fb_liq_aave2_poly_3f4a | runs 877→データなし、errors 444→データなし、rpc_denied 419→データなし | wait | 中継修正後の確認待ち |
| fb_liq_moonwell_base | verified 1→データなし、errors 839→データなし | wait | 同上 |
| fb_liq_morpho_arb | 機会51→データなし、errors 61→データなし | wait | 同上 |
| fb_morpho_hold_base | 機会9,169→データなし、verified 9→データなし、errors 199→データなし | wait | 別日数・競合率はデータなし |
| fb_morpho_hold_arb | 機会4,460→データなし、verified 8→データなし | wait | 別日数・競合率はデータなし |
| fb_liq_morpho_hyperevm | 機会277→データなし | wait | 新しい試算結果なし |
| fb_redeem_base_6b29 | errors 140→データなし | wait | ai_reviewed済みとpaper成績は別に扱う |
| keeper_paper_beefy | positive 5→データなし、Baseのshots データなし→2、taken データなし→2 | wait | Baseの2件とも他者が取得。best_net 166.7627ドルは成績に算入しない |
| arb_paper_soneium | polls データなし→1,118、model_only データなし→1,118、verified データなし→0 | fix | 機会3,885件・合計10.0233ドルは全件モデル上。log_errors 64件中61件がmethod_not_supported |
| fast_aave_small | Baseのmissed データなし→49、Arbitrum データなし→39、両市場のshots データなし→0 | wait | 2市場とも402。errorsはBase 577、Arbitrum 1,094。中継修正後に再測定 |
| fast_morpho_base | shots データなし→585、won データなし→1、missed_unwatched データなし→350、errors データなし→16,349 | wait | 清算351件中350件が監視外。推定獲得純益0ドル。errorsの増加幅はデータなし |
| auction_paper_comet | shots データなし→0（掲載市場） | wait | Arbitrumで402。掲載範囲に実行可能な機会なし |
| keeper_paper_aura | cycles データなし→6、pools データなし→0（掲載範囲） | wait | 観測対象の取得状況を確認する段階 |
| arb_paper_celo / arb_paper_ink / arb_paper_robinhood / atomic_arb_arb1 | polls データなし→各4・5・4・5、verified データなし→各0 | wait | 観測回数が少なく、連続稼働時間も確認できない |
| liq_window_gold / redeem_paper_liquity2 / その他の稼働中のfb_liq_* | データなし→データなし | wait | 前回から評価を変える根拠なし |

u_event_ledgerは調査基盤としてwait。新規イベントはデータなし→9、失敗チェーンはデータなし→54。収益機会には数えない。その他の調査専用単位も収益判定から分離する。

## DeepSeek の単位の確認

稼働manifestは8単位。前回はds_が対象外で、今回の成績表抜粋にも各ds_の実績がない。したがって全8単位のruns・機会・verified・純益・errorsの比較はデータなし→データなし。manifestの期待値や古い試運転結果は実績に置き換えない。今回新規・変更された単位の特定もできないため、現行manifestを点検した。

| 単位 | 判定 | 根拠・試算・不足点 |
|---|---|---|
| ds_bridged_usdc_gap | fix | 確認済みのまねる相手なし。getReservesの直接往復とmodel_onlyの分離は妥当。2会場を通す同一取引の試算が未完成 |
| ds_cross_venue_split_eth_v2_v3 | fix | notes/earners/の根拠が記載されていない。V3 Quoter・V2実手数料・実測ガスの使用実績はデータなし |
| ds_scout_l2_keeper | wait | 稼ぎ手を探す調査単位。根拠が未確定なのは目的に沿う。確定プラス主体数はデータなし |
| ds_thin_backrun_avalanche | wait | avalanche-0x77700000の参照あり。相手の24時間300回・207.39ドルは当方の成績から除外。実測ガス・競合負け・同一取引試算の結果待ち |
| ds_thin_backrun_bsc_measure | fix | 唯一の根拠bsc-0x306cd1b6は別単位で除外済み。価格評価30件、純益合計−1,691.86ドル、プラス比率23.3%。根拠として不適切 |
| ds_thin_backrun_bsc_memepools | fix | 19454da6・29969301・98dbea0fの参照と不採算相手の除外は妥当。競合の実測ガスと残高・外部価格による推定だけでは当方の実行可能純益を確認できない |
| ds_thin_backrun_gnosis | wait | gnosis-0xa37d3df3の参照あり。30bps・5bpsは想定値。対象プールの手数料、借入料、ガス、試算結果はデータなし。BSCの相手は補助資料に限定 |
| ds_xvenue_split_multichain | fix | notes/sources/の記事のみ。まねる相手の証拠なし。DexScreener価格とeth_gasPriceだけでは売買数量に応じた約定価格を確認できない |

**ルール確認**：提示されたmanifest・ノートに送信、署名、鍵の取得、割り込みの記載は見当たらない。コードと実行記録がないため、違反なしとまでは認定しない。今回のds_に清算型はなく、資産別清算ボーナスの確認対象はない。12月15日の旧scoutの利益は他者の観測値であり、今回の成績に含めない。

## fix：DeepSeek への指示

1. **ds_bridged_usdc_gap**：対象チェーンで旧版USDCと正規USDCの価格差を実際に取った相手を確認し、notes/earners/にアドレス・証拠tx・呼び出し先・関数を記録する。2会場の往復を同一ブロック状態で見積もり、同一取引のeth_callとガス控除後の純益を記録する。単一プールの往復と旧合計+1.6139ドルは検証済み成績から除外する。
2. **ds_cross_venue_split_eth_v2_v3**：EthereumのUSDC/WETHで実際にV2・V3間を往復した黒字取引を根拠に追加する。両方向についてV2の準備金・実手数料、V3 Quoterの数量別出力、同一取引のeth_estimateGasとガス価格を記録する。100ドル想定の価格差だけでpositiveを認定しない。
3. **ds_thin_backrun_bsc_measure**：0x306cd1b6を有効根拠から外す。memepoolsの候補3者を含め、実際の証拠txと全資産の純増減・ガス控除後の利益を再確認する。既存memepoolsと観測対象が重なる場合は重複を明記し、同じ機会を二重計上しない。race=unknownを勝ち扱いしない。
4. **ds_thin_backrun_bsc_memepools**：競合のreceiptに基づくガスは参考値に分離する。当方の入力額で実際のプール手数料と売却経路を確認し、同一取引のeth_call・当方の推定ガス量・当時のガス価格を記録する。外部価格による純益はmodel_onlyへ移し、未評価・競合負け・検証済みを分ける。
5. **ds_xvenue_split_multichain**：チェーンと市場ごとに黒字の証拠txを付ける。DexScreenerは候補抽出に限定し、両会場の実際の手数料と数量別のQuoterまたは準備金を使って往復を試算する。固定0.4%の試算とチェーン間価格差はmodel_onlyに残す。
6. **全ds_共通**：次回は単位別に更新時刻、稼働開始、runs、errors、失敗理由、model_only、positive_verified、ガス控除後純益、JST別のプラス発生日、won・lost・unknownを出す。新規・変更の有無も記録し、前回との差を比較できるようにする。

## fix：既存bot・中継（Opus向け）

1. **arb_paper_soneium**：method_not_supportedの対象メソッドと提供元を特定し、対応する提供元への切り替えを確認する。候補を実際の往復取引で試算し、verified_polls 0、model_only_polls 1,118、非対応エラー61件を基準に修正後の増分を比べる。
2. **P113・Infura 402**：07:05に対策済みとの記録あり。再起動後にseed_stale 3→0、402が出たdryrun市場14→0、infura_*のplan_limited記録を確認する。現時点の修正後の値はデータなし。fb_liq_surge_arbのrpc_denied 73→91は対策前なので、修正失敗とは判断しない。
3. **作り手のHTTP 401**：06:29〜07:00に時刻を確認できるcardfillの401は8回、no_cardは6回。OpenRouterの認証失敗とreadyカード不足を別集計する。Fable稼働時の作り手停止条件を確認し、不要な再試行を避ける。鍵の値は取得・表示しない。

## promote

新規0。別々の5日以上でガス控除後のプラスを確認でき、先を越された割合が半分未満と分かる単位はない。fb_morpho_hold_baseの前回verified 9、fb_morpho_hold_arbの8は日付と競合率が不足。fb_liq_moonwell_split_baseは前回の申請記録を維持するが、前回verified 4のため今回の候補には追加しない。ai_reviewed済みの扱いはOpusの別経路に委ねる。

## demote

新規0。ds_の連続稼働時間とerrorsの推移が不明で、停止を数値で裏付けられない。fb_liq_surge_arbは機会13件があり、中継障害の影響もあるため継続観測。

停止済みのfb_liq_aave_mantle_agniは停止判定時runs 358→掲載値362、機会0→0、verified 0→0。keeper_paper_convex・keeper_paper_pegkeeper・keeper_probe_equilibriaも停止済み記録を維持する。残存するstatsだけで再稼働とは判断しない。

## オーナー向け

- 新規の本番確認候補・停止提案ともに0。資金移動、鍵の変更、既存bot停止の依頼なし。
- 有料RPCは判断保留。fast_morpho_baseの推定獲得純益は0ドル、fast_aave_smallの掲載2市場も0ドル。P113の切り替え後に障害が残るかを先に確認する。
- メモリは利用可能4,648MB、空き1,093MB。残す目安800MBを上回り、増強の提案なし。
- OpenRouterの401が続いている。利用継続が必要で認証設定の変更を要する場合のみ、オーナー判断に回す。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
