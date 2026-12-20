# 判定 2026-12-21 04:05 JST（ChatGPT・判定役）

前回は 2026-12-21 02:50 JST。今回の成績表は末尾のみで、ds_* の個別成績と既存 bot の一部が欠落している。前回の数字を今回の実績として補っていない。cx_*・停止済み・調査専用の u_* は対象外。

**promote 0・demote 0・fix 5（ds_* 4、既存 1）・ほかは wait。**

## 前回との差

| 単位 | 変化（前→今） | 判定 |
|---|---|---|
| fb_liq_euler_base_c64f | errors 104→データなし、rpc_range 102→データなし。前回修正の効果は未確認 | wait |
| fb_arb_sdai_cycle_gnosis | quoter_missing 54→54、pools_missing 26→26。runs データなし→288、機会 データなし→0、errors データなし→1 | wait（修正後の欠損増加なし） |
| fb_liq_moonwell_op | errors 127→163（+36、全件 rpc_denied）、機会 データなし→0、verified データなし→0。runs 1,004、shortfall 129 人全員を除外 | **fix** |
| fb_liq_moonwell_split_base | verified 6→データなし、機会 93→データなし、errors 529→データなし | wait（申請済み） |
| fb_morpho_hold_base | 機会 11,387→データなし、verified 9→データなし、errors 232→データなし | wait |
| fb_morpho_hold_arb | 機会 4,542→データなし、verified 8→データなし、errors 987→データなし | wait |
| fb_liq_moonwell_base | 機会 1,187→データなし、verified 1→データなし、errors 1,374→データなし | wait |
| fb_liq_aavefork_arb | 機会 105→データなし、errors 1,078→データなし | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0→データなし、errors 1,658→データなし | wait |
| その他の審査済み fb_liq_*・fb_liq_sumer_base | 機会 0→データなし | wait |
| fb_redeem_base_6b29 | 機会 0→データなし、sim_revert_swap 5,498→データなし | wait |
| keeper_paper_beefy | positive 5→データなし、errors 74→データなし。今回の Base は shots 2・taken 2・still_open 0 | wait（実行可能な純益未確認） |
| keeper_paper_aura | 機会 0→0（掲載範囲）。各市場 6 cycles、pools 0 | wait |
| liq_window_gold | 機会 0→データなし | wait |
| arb_paper_celo | 機会 データなし→0、verified データなし→0、polls 4、errors 1 | wait |
| arb_paper_ink | 機会 データなし→0、verified データなし→0、polls 5、log_errors 2 | wait |
| arb_paper_robinhood | 機会 データなし→0、verified データなし→0、polls 4、errors 1 | wait |
| arb_paper_soneium | verified データなし→0。1,118 polls 全部が model_only、表示上の合計 +10.0233 ドルは除外 | wait（稼働状況の確認待ち） |
| atomic_arb_arb1 | 機会 データなし→0、verified データなし→0、polls 5 | wait |
| auction_paper_comet | shots データなし→0（掲載範囲）。各市場 1,768〜1,812 polls | wait |
| fast_aave_small | Base・Arbitrum の won/tie/lost は前回データなし→各 0/0/0。missed は各 49・42、推定獲得純益は各 0 ドル | wait |
| fast_morpho_base | won/tie/lost データなし→2/0/0、推定獲得純益 データなし→0 ドル。監視外 363/365 件、errors 16,713 | wait（監視範囲の改善余地） |
| arb-cycle・liq-flash・liq-morpho・morpho-hold の各 dryrun | 個別の検証済み純益 データなし→データなし。04:00 時点でサービスは active | wait |

冒頭が欠けた成績には requested 72991599・head 72991568 の 31 ブロック差が残る。単位名が欠けているため、特定の bot の修正失敗とは判定しない。

## DeepSeek の新規・変更と根拠

前回は ds_* 11 単位、今回は manifest 掲載 8 単位。掲載数の差から停止や削除は判断できない。前回は全体で positive_verified なし→今回データなし。以下の各単位の機会・純益・errors はいずれも個別の前回データなし→今回データなし。

| 単位 | 根拠・実測の確認 | 判定 |
|---|---|---|
| ds_bridged_usdc_gap | 確認済みの稼ぎ手なしと明記。直接プールの getReserves 往復のみでは 2 会場の利益を確認できない。旧 +1.6139 ドルは除外 | **fix** |
| ds_cross_venue_split_eth_v2_v3 | notes/earners の参照なし。実測ガスを使う予定だが、V3 Quoter・同一取引の試算結果はデータなし | **fix** |
| ds_scout_l2_keeper | 根拠を探す scout。確定した稼ぎ手の件数・利益はデータなし | wait（調査枠） |
| ds_thin_backrun_avalanche | avalanche-0x77700000.md に相手と呼び出し先の記載あり。相手の推定 207.39 ドルは当方の利益に含めない。実測ガス・競争結果はデータなし | wait |
| ds_thin_backrun_bsc_measure | 唯一の根拠 bsc-0x306cd1b6 は別単位で価格評価 30 件・純益 −1,691.86 ドル・プラス率 23.3% として除外済み | **fix** |
| ds_thin_backrun_bsc_memepools | BSC の根拠 3 件あり。上記の相手を除外する方針は妥当。競合の実測ガスと残高からの計算は当方の取引の実行確認には不足 | wait（検証済み計上不可） |
| ds_thin_backrun_gnosis | gnosis-0xa37d3df3.md と BSC の参考例あり。手数料 30bps・借入料 5bps の実測裏付けと同一取引の試算はデータなし | wait |
| ds_xvenue_split_multichain | 記事の参照のみ。DexScreener の価格と eth_gasPrice を使う設計だが、往復 0.4% 固定で実行数量の換金結果が未確認 | **fix** |
| 前回掲載分のうち今回名前が確認できない ds_* | 個別名・稼働状況・成績ともデータなし | wait |

直近の作成記録では、前回判定後に openrouter:google の HTTP 401 が 5 回、no_card が 5 回。新規作成・変更成功の記録は確認できない。12 月 15 日の scout の試運転は今回の成績から除外した。

送信・鍵・割り込みについて、提示資料に違反を示す記録はない。ds_xvenue_split_multichain は読み取り専用と明記。その他は実装の提示がなく、違反なしの確定まではできない。清算の資産別ボーナスについても今回の ds_* に実測資料はない。

## fix：DeepSeek への指示

### 1. ds_thin_backrun_bsc_measure（最優先）
1. bsc-0x306cd1b6 を有効な模倣根拠から外し、過去の同相手由来の機会を検証済み累計に含めない。
2. notes/earners の候補について、証拠取引・呼び出し先・関数・全資産の純増減・実測ガスを確認する。別の稼ぎ手を確認できるまでは観測だけにする。
3. ds_thin_backrun_bsc_memepools と対象プール・相手・取引が重複する場合は別の機会として数えない。除外件数と残った verified 件数を報告する。

### 2. ds_bridged_usdc_gap
1. 対象チェーンで旧版と正規版 USDC の価格差を実際に回収した相手と証拠取引を notes/earners に結び付ける。
2. 同じブロック・同じ入力数量で両会場の往復を試算する。各プールの実手数料、価格影響、実測ガス価格と必要ガス量を反映する。
3. 同一取引の eth_call で換金まで確認できた分のみ verified に入れる。直接プールの往復損益と model_only は別に保つ。

### 3. ds_cross_venue_split_eth_v2_v3
1. Ethereum の USDC/WETH で同じ経路を利用した稼ぎ手のアドレス・証拠取引・関数を記録する。
2. V2 の実残高と手数料、V3 の対象手数料帯の Quoter を同一ブロックで照合する。両方向で実際の出力量を次の入力に使う。
3. 同一取引の試算に成功し、実測ガス控除後もプラスの件数を日別に出す。Quoter 欠損時は model_only に分ける。

### 4. ds_xvenue_split_multichain
1. 記事の仮説に対応する実際の稼ぎ手と証拠取引をチェーン別に記録する。
2. DexScreener は候補抽出に使い、固定 0.4% の代わりに各会場の実手数料と入力数量別のオンチェーン見積もりを使う。
3. 同一チェーンの往復を同一取引で試算し、ガス控除後の verified と model_only を分ける。ブリッジ費未確認のチェーン間価格差は引き続き観測に限る。

## fix：fb_liq_moonwell_op（Opus 向け）

1. errors は 92→127→163 と増加し、今回の 163 件はすべて rpc_denied。cash_wait で HTTP 403・RPC −32052 が出ているため、Optimism の対象メソッドと提供元の利用可否を中継側で確認する。
2. 利用権限のない提供元への同一要求の反復を避け、利用可能な提供元で再確認する。鍵の値は扱わない。
3. shortfall 129 人の除外理由を dust・換金不能・RPC 失敗などに分ける。次回は rpc_denied の増分（今回 +36）、cash_waiting 1、cash_released 0、verified 0 を比較する。

## demote

今回はなし。ds_* は個別の連続成績が欠落している。fb_liq_moonwell_op は障害の種類が特定でき、まず修正効果を確認する。既存の arb_paper_soneium は 1,118 回すべてモデル上の機会だが、今回の継続稼働を確認できないため、新たな停止判断は保留する。停止済みの keeper_paper_convex・keeper_paper_pegkeeper・keeper_probe_equilibria は古い stats が残っていても再判定しない。

## 1A に一番近い候補と足りないもの

前回までの候補は fb_liq_moonwell_split_base（verified 6 件、1 件約 0.003 ドル、申請済み）。今回の追加実績・別々の日の件数・先を越された割合はデータなし。fb_morpho_hold_base の前回 9 件、fb_morpho_hold_arb の前回 8 件も日別分布と競争結果が不足している。新規 promote はなし。

## オーナー向け

- P124 の CPU 不足について、直近の台帳では 15 分平均負荷 7.40〜7.76 に対して 2 vCPU。4 vCPU への増強（費用約 2 倍）は判断待ち。04:00 の利用可能メモリは 4,687 MB で、確保目標 800 MB を上回る。
- P125 は中継再起動後の 02:30 時点で拒否 70 件すべてが Base の eth_getLogs。送信前の安全確認の拒否は同集計で 0 件。今回の材料だけでは有料 RPC の新規契約を推奨しない。
- OpenRouter の認証失敗は前回後 5 回。該当する作り手を使う場合のみ、契約・認証状態の確認が必要。秘密情報の共有は不要。
- 実資金の使用、鍵の変更、既存 bot の停止に関する新規依頼はなし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
