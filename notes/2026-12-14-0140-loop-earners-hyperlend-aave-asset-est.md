# 改善ループ 2026-12-14 01:40 JST：稼ぎ手（HyperLend・Aave Base・Moonwell・Base 裁定・Euler v2）→ liq_paper_aave を資産ごとの推定に / 中継が -32701 を他の提供元へ回す

## 0. 稼いでいる主体（Dune 公開クエリの保存済み結果のみ。実行はしていない）
| 主体・手口 | 規模（90 日） | 速さ勝負か | 結論 |
|---|---|---|---|
| HyperEVM 0x7a0ea1f7（HyperLend 清算、9244865） | 328 回・ボーナス 23.5 万ドル・平均 717 ドル/回、送信者 54、1 位 25% | 急落時の大口は速い者。独占はされていない | **まねたい（infra不足）**：中継に HyperEVM の RPC が無い |
| Base 0x583dcfef（Aave v3 Base の tx.to 92%、9244865） | 1,571 回・70.2 万ドル | OEV 競り（SVR 等）の受け口と見られる | 速さ勝負で不可 |
| Base 0x704f3fb1 ほか（Moonwell、8816439 等） | 9 月 213 回・41 者 | 急落の数分に 6 者以上 | 取れない（小さい） |
| Base アトミック裁定（順位別、9250388） | 1 日 200 bot、30 位で粗利 24 ドル/日 | そうである | 速さ勝負で不可 |
| Euler v2（L2、9244874） | Base 114 回・ボーナス計 2,986 ドル（1 位 48%）、BNB 28 回・3,561 ドル、Arbitrum 14 回・82 ドル | — | 取れない（小さい）。ノートは作らない |
| Compound v3 Base cAEROv3 の buyCollateral（8934035） | 粗利率 21〜27%/月だが 1 か月 1〜2 千ドル | — | 既存の auction_paper_comet で監視中（新規なし） |
→ notes/earners/ に 4 件（hyperevm-0x7a0ea1f7、base-0x583dcfef、base-0x704f3fb1、base-atomicarb-ranks）。

## A. 直したこと
### 1. liq_paper_aave：推定を資産ごとの値に（DeepSeek fix）
- 仮説：Arbitrum 0x9647…（HF 0.9576、担保 1,124・借入 987 ドル、推定 +23.9 ドル）と Polygon 0x3360…（+29.2 ドル）が何時間も誰にも取られないのは、
  「追跡の不具合」ではなく推定が過大だから（固定 5% のボーナス・担保の合計額で計算しており、担保に使えない資産・停止中の資産・資産ごとのボーナスを見ていない）。
- 測定：追跡のコード（他者の LiquidationCall → lost）は正しく、lost 0 は「誰も清算していない」ことを示すだけ。サーバーの u_candidate_check の結果はまだ wiki に無い。
- 変更：撃つ時に getUserConfiguration・getReserveData・aToken/変動借入の残高・oracle 価格を読み、取れる担保（担保として有効・LT>0・停止なし・ボーナス>0）の最大と借入の最大で推定（plan_from_assets）。
  失敗時は従来の固定 5%（est_kind=fixed5）。既に open の古い shot は一度だけ見直して `reestimate` を記録し、est_net_open_usd を差し替える。stats に shots_asset / shots_fixed5 / no_seizable。
- DeepSeek との違い：DeepSeek は「追跡が機能していない」とした。追跡は動いており、直すべきは推定（上記）。
### 2. 中継：allnodes（publicnode）の -32701「Please specify an address…dedicated full node」を提供元の制限として扱う
- 測定：arb_paper_ink は 51 周回中 26 回、arb_paper_soneium も同じ -32701 で失敗（16:14Z）。ink の bot 側の分割（10 件ずつ）でも直らなかった。
- 変更：is_plan_error が -32701 とこの文言を拾い、その提供元の eth_getLogs だけ 1 時間外して同じチェーンの別の提供元（gelato・dRPC 等）へ回す。テスト追加。
- 次の回で見る：arb_paper_ink・arb_paper_soneium の errors が減ったか。

## B. まねる
新しい単位は作らない（この回で見つけた中でまねられるのは HyperLend だけで、RPC が無い）。
config/agentdesk.yaml に HyperEVM の公式公開 RPC（rps 1）を追加。次の回で chainId 999 → HyperLend の Pool（公式 docs）→ オンチェーン確認 → markets.json。

## 状態（wiki 16:15Z）
- DeepSeek 判定（15:24Z、約 1 時間前）：fix 6（arb_paper_celo・arb_paper_ink・keeper_paper_aura・keeper_paper_convex・liq_paper_aave・liq_paper_morpho）、wait 7、demote 2（arb_paper_soneium・liq_window_gold）。
- 16:14Z 前後に中継への接続拒否（Connection refused）が全単位で出ている（中継の再起動とみられる。services.txt では active）。
