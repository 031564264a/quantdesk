# 改善ループ 2026-12-14 01:20 JST：Euler v2 の稼ぎ手 → 新規 liq_paper_euler / 中継の -32701 を別の提供元へ / beefy の過大な報酬を疑わしい扱いに

wiki の status は 16:15Z（この回の開始 16:17Z）。DeepSeek の判定は 15:24Z（53 分前、2 時間以内）。

## 0. 稼いでいる主体（Dune 公開クエリの保存済み結果。この Dune は読み取りのみ）
- 仮説：Morpho・Aave 以外の貸付で、L2 の小口清算を繰り返して稼ぐ主体がいる（Euler v2 は清算者が少ないという前回の地図の見立ての確認）。
- 測定：Dune 9244874（9/4〜12/3）Euler v2 清算：Base 114 回・送信者 33・粗利約 3,000 ドル（うち 11/1〜12/3 が 2,870 ドル）、
  BNB 28 回・3,560 ドル、HyperEVM 51 回・400 ドル、Avalanche 4 回、Arbitrum 14 回・82 ドル。Dune 8860226（〜9/27、1 件ごと）で主体を分解：
  - base-0x3675abef：27 回・18 日、粗利中央値 0.18 ドル・ガス約 0.02 ドル、同じ分に 2 件以上は 81 分中 3 分 → **取れる候補（まねる）**
  - arbitrum-0x879c2a2f：7 回・粗利 32 ドル → 取れない（量が少ない）
  - multichain-0x1c5b7ac3：極小を全部拾う型、ガス代負けの回が多い → 取れない
  - arbitrum-0xaee4e2e8：RLP 担保 69 件を 1 分で（6/11、1 回限り）→ まねない
- 結論：Euler v2 の Base（と BNB）は、速さ勝負ではない小口清算として取れる候補。

## A. 直したこと（2 件）
1. 中継（arb_paper_ink・arb_paper_soneium：DeepSeek fix）
   - 測定：16:13Z の成績表で ink の errors 57（51 周回中 26）、soneium 27。last_error はどちらも allnodes/publicnode の -32701「Please specify an address」。
     95a74cf の bot 側の分割（address を 10 個ずつ）でも失敗が残る＝publicnode は address の配列でも断る。swap_logs 406 は別の提供元（rpc-gel・dRPC）に当たった周回。
   - 原因：中継は -32701 を「要求の誤り」としてそのまま返し、同じチェーンの他の提供元を試していなかった。
   - 修正：-32701／「specify an address」はその要求だけ次の提供元に回す（提供元は止めない）。どこも受け付けなければ元のエラーを返す。テスト追加。
   - 前後の比較：次の status で ink・soneium の errors（修正前 26/51 周回）と swap_logs の伸び。
2. keeper_paper_beefy（DeepSeek の対象外。新規の単位で、成績表に est_net 175.6 ドル・positive 4 が出た）
   - 測定：Base の strategy 0xb5c2…ae22 の callReward が 112.9 ドル、0x37d8…cde4 が 64.8 ドル、30 分後も誰にも取られていない（still_open 2）。
     Beefy の call 手数料は収益の 0.05% が標準 → 112.9 ドルは 1 回の収益約 22 万ドル。Base の Beefy でこれは考えにくく、
     Beefy 自身の harvester が 1 日 1 回呼ぶのに残っているのも矛盾する。＝推定の過大（読み違い）の疑い。
   - 修正：報酬が 5 ドルを超えるものは shot に数えず suspect として記録（callReward の生の値と strategy の native() も残す）。テスト追加。
   - 次の回：suspect の native() が WETH でなければ建ての読み違い。WETH なら harvest の simulate（呼んだ人に入る額）で確かめる。

## B. 新しい単位：liq_paper_euler（清算。Base・BNB・Arbitrum・Avalanche・HyperEVM）
- 借り手：EVC の ControllerStatusChanged を前へ（毎回）と過去へ（1 周回 30 回まで、120 日分）読む。アドレスは euler-xyz/euler-interfaces の CoreAddresses.json。
- 健全度：借入 vault の accountLiquidity(account, true) を Multicall3 で。初めて見た時点で HF<1 は baseline（不良債権の放置）、HF≥1 を見た後に HF<1 になったものだけ shot。
- 見積もり：checkLiquidation → (maxRepay, maxYield)、vault の oracle で USD に、担保 vault の cash が足りるか（collateral_locked）、
  中身を Uniswap V3 QuoterV2 で借入トークンに売った額で verified_net。HyperEVM は Quoter 未確認で model_only。
- 誰が取ったか：撃った口座の借入 vault の Liquidate ログ（winners・lag_sec）。
- 損失の保証者：atomic_revert（EVC の batch。失うのはガス代だけ）。別プロセスは増やしていない。INTERVAL_SEC 300、1 周回 60 秒まで。
- 不確かな点：このセッションから中継に届かないので、オンチェーンでは確かめていない（QuoterV2 の BNB・Arbitrum・Avalanche は Uniswap 公式 docs の値、コードが無ければエラーになる）。
  cash() の無い担保 vault（escrow 型）は現金の確認を飛ばす。AERO・reUSD 等は Aerodrome が主な売り場の可能性 → no_liquidity が多ければ足す。

## DeepSeek（15:24Z）の要点と違い
- demote 2（arb_paper_soneium・liq_window_gold）、fix 6（celo・ink・aura・convex・liq_paper_aave・liq_paper_morpho）、wait 7。
- arb_paper_celo（fix）：判定は「stats は polls 0」だが 16:15Z の stats は polls 51・errors 33・swap_logs 2,722。判定は古い stats を読んでいた。
  errors 33 の中身は stats に残らない（last_error が成功周回で消える）→ 次の課題。
- 見送り：liq_paper_morpho_hilif の清算取引の読み取りが Morpho API のスキーマ変更（transactions が無い）で毎回エラー（18 件）。shot 側は動く。次の回に直す。

## 結論
- 取れる：Euler v2 の Base 小口清算（候補、liq_paper_euler で確かめる）。
- 取れない：Euler v2 の Arbitrum（量が少ない）、極小を全部拾う型（ガス代負け）。
- infra不足：このセッションからのオンチェーン確認（中継・エクスプローラ・Goldsky に届かない）。

出典：https://dune.com/queries/9244874 、https://dune.com/queries/8860226 、https://docs.euler.finance/developers/evk/liquidationBot 、
https://github.com/euler-xyz/euler-interfaces （addresses/8453・56・42161・43114・999）
