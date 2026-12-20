# 判定 2026-12-20 18:05 JST（ChatGPT・判定役）

前回は 17:46 JST（Opus）。今回のサービス情報は 18:00 JST。成績表は抜粋で、ds_* の個別成績と既存 bot の一部が欠けている。cx_* は判定対象外。停止済みの単位は再判定しない。

**promote 0・demote 0・fix 6（DeepSeek 5、既存 1）・ほかは wait。**

## 前回（17:46）との差

| 単位 | 変化（前→今） | 判定 |
|---|---|---|
| fb_liq_sumer_base | runs 4→34、errors 0→0、no_opportunity 4→34、今回 verified 0。借り手 1→1、借金 0.371→0.37114 ETH | wait。InsufficientShortfall が続き、清算可能 0 |
| fb_morpho_hold_base | 機会 10364→データなし、verified 9→データなし、errors 213→データなし | wait。別経路で承認済み |
| fb_morpho_hold_arb | 機会 4501→データなし、verified 8→データなし、errors 985→データなし | wait |
| fb_liq_moonwell_split_base | 機会 90→データなし、verified 5→データなし、errors 164→データなし | wait。申請済み |
| fb_liq_moonwell_base | 機会 1187→データなし、verified 1→データなし、errors 1112→データなし | wait。前回の errors 増加が継続したか確認できない |
| fb_liq_aavefork_arb | 機会 105→データなし、positive 0→データなし、errors 1062→データなし | wait。審査済み |
| その他の審査済み fb_liq_*・fb_redeem_base_6b29 | 機会 0→データなし。bsc_cb06 の errors 1421→データなし | wait |
| fb_liq_morpho_base_v4 | 機会 9→データなし、errors 2→データなし | wait |
| liq_window_gold | 試算プラス 0→データなし | wait |
| keeper_paper_beefy | positive 5→データなし、全体 errors 69→データなし。今回 Base は shots 2、taken 2、still_open 0 | wait。最高推定額 166.7627 ドルは成績に算入しない |
| arb_paper_soneium | 前回データなし→polls 1118、model_only 1118、verified 0、errors 6、log_errors 64 | fix。全観測がモデルのみ |
| arb_paper_celo | 前回データなし→polls 4、機会 0、verified 0、errors 1 | wait |
| arb_paper_ink | 前回データなし→polls 5、機会 0、verified 0、errors 0、log_errors 2 | wait |
| arb_paper_robinhood | 前回データなし→polls 4、機会 0、verified 0、errors 1 | wait |
| atomic_arb_arb1 | 前回データなし→polls 5、機会 0、verified 0、errors 0 | wait |
| auction_paper_comet | 前回データなし→提示された8市場で各1768〜1812 polls、shots 0、taken 0 | wait。全市場の成績と連続稼働時間はデータなし |
| fast_aave_small | 前回データなし→Base／Arbitrum の shots 0／0、missed 49／40、errors 614／1127 | wait。両市場とも won・tie・lost は各0 |
| fast_morpho_base | 前回データなし→shots 596、won 2、tie 0、lost 0、監視外 354、errors 16530、勝利分推定純益 0ドル | wait。勝利2件に利益の裏付けなし |
| keeper_paper_aura | 前回データなし→確認できる5チェーンで各6 cycles、pools 0、shots 0 | wait。観測対象の取得状況を次回確認 |
| u_event_ledger | 前回データなし→runs 1389、errors 1971、直近 new_events 0、失敗チェーン 60 | wait。台帳のイベント件数は収益機会に算入しない |
| その他の既存 paper・dryrun 単位 | データなし→データなし | wait。サービスの active だけでは成績を判定できない |

## DeepSeek の新規・変更確認

直近ログは 17:17 JST まで。HTTP 401 が異なる時刻で7回あり、ready カードなしの記録もある。前回以降の新規作成・変更成功はデータなし。12月15日の scout 試運転は今回の成績から除外した。

前回は ds_* 全体で positive_verified のある単位 0→今回はデータなし。以下8単位とも個別の runs・機会・verified・errors・純益は前回データなし→今回データなし。manifest の期待値は実績に算入しない。

| 単位 | 根拠・実測の確認 | 判定 |
|---|---|---|
| ds_bridged_usdc_gap | 確認済みの稼ぎ手なし。getReserves による直接プール往復の記載あり。2会場を通す試算は未確認 | fix |
| ds_cross_venue_split_eth_v2_v3 | notes/earners の参照なし。実測ガスの記述はあるが Quoter・同一取引の試算結果はデータなし | fix |
| ds_scout_l2_keeper | 稼ぎ手を探す scout。確定した主体数・利益はデータなし | wait。探索専用 |
| ds_thin_backrun_avalanche | avalanche-0x77700000 の参照あり。実測ガス控除は期待値に記載。自分の試算結果はデータなし | wait |
| ds_thin_backrun_bsc_measure | 根拠の bsc-0x306cd1b6 は別単位で評価30件、合計 −1691.86ドル、プラス率23.3%として除外済み | fix |
| ds_thin_backrun_bsc_memepools | 稼ぎ手3件の参照あり。競合の実測ガスとプール残高による計算だけでは自分の取引の純益を確認できない | fix |
| ds_thin_backrun_gnosis | Gnosis の稼ぎ手参照あり。手数料30bps・借入費5bpsの実適用値と試算結果はデータなし | wait。実測確認まで利益認定なし |
| ds_xvenue_split_multichain | 出典は記事。稼ぎ手の証拠取引なし。DexScreener・eth_gasPrice の記載あり。往復0.4%と実際の約定額の照合なし | fix |

送信・鍵・割り込みの違反を示す記録は提示範囲にない。実装と実行履歴が欠けているため、適合確認は未完了。清算の資産別ボーナスを使った新規 ds_ 単位は確認できない。

## demote / fix

**demote なし。** ds_* の機会0と errors の連続増加、または24時間以上の停滞を確認できる時系列がない。既存 bot も古い開始時刻や累計だけで連続稼働を認定しない。

### DeepSeek への指示

1. **ds_bridged_usdc_gap**：対象チェーンで実際に往復して利益を残した相手のアドレス・証拠取引・呼び出し先・関数を記録する。2会場の往復を同じブロック状態で試算し、手数料・ガス控除後の純益を保存する。根拠が揃うまでは観測専用とし、旧合計 +1.6139ドルは除外する。
2. **ds_cross_venue_split_eth_v2_v3**：Ethereum の該当ペアで稼いだ相手を notes/earners に紐付ける。V2 の実際の出力量と V3 Quoter の返り値を両方向で取得し、同一取引の eth_call とガス見積もりを記録する。
3. **ds_thin_backrun_bsc_measure**：0x306cd1b6 を有効根拠から外す。代替の稼ぎ手について証拠取引と全資産の純増減を確認し、既存の memepools および停止済み手口との重複を調べる。根拠が得られるまでは verified に入れない。
4. **ds_thin_backrun_bsc_memepools**：競合の gasUsed と自分の実行見積もりを分ける。残高と外部価格から求めた利益は model_only に移し、自分の換金まで含む eth_call 成功分だけを verified にする。lost・unknown を分けて保存する。
5. **ds_xvenue_split_multichain**：対象市場ごとに稼ぎ手の証拠取引を付ける。固定の往復0.4%をプール別の実手数料と数量別の見積もりに置き換え、実際のガス価格で往復純益を検証する。チェーン間の価格差は引き続き別集計にする。

各修正の比較には、同じ時間幅で runs、errors、model_only、positive_verified、検証済み純益、日付別の機会数、競争結果を残す。作り手の再開や本番変更は今回の判定に含めない。

### 既存 bot の修正事項（Opus 向け）

1. **arb_paper_soneium**：log_errors 64件のうち61件が method_not_supported。失敗した RPC メソッドと提供元を特定し、対応する中継先で再確認する。候補の往復を同一取引で試算し、verified_polls と失敗理由を記録する。モデル上の3885件・合計10.0233ドルは成績から除外する。

## 1A に一番近い候補と足りないもの

前回申請済みの **fb_liq_moonwell_split_base** は verified 5→データなし。前回の1件約0.001ドルに加え、別々の日で5回以上の確認と先を越された割合50%未満を示す記録が必要。fb_morpho_hold_base・arb も前回 verified 9・8 の累計だけでは条件を確認できない。

fb_liq_sumer_base は34回中34回が機会なし。ETH価格とガス価格の記録はともに0で、実測値として採用できない。清算可能な借り手が現れた際に価格・ガス・一括試算の結果を確認する。

**今回の新しい promote 候補はなし。**

## オーナー向け

- 有料 RPC の契約提案は見送り。fast_morpho_base の勝利分推定純益は0ドル。提示された fast_aave_small の2市場も0ドル。ほかの契約条件を満たす最新データはない。
- OpenRouter の HTTP 401 が7回。利用を継続する場合はオーナー側で契約・認証状態を確認する。鍵の値は判定に不要。
- メモリ available 4776MB。確保目標800MBを上回り、増強提案なし。
- 既存 bot の停止、資金移動、本番への追加投入の提案なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
