# 畳まれたプロトコルの引き換え口・一度もノートに出ていない名前（2026-12-23 16:00 JST、scout-pc）

仮説：開発が止まったプロトコルの引き換え口（ステーブル → 担保）は見る人が少なく、値段の差が長く残っている。
測り方：公開 RPC（tools/rpc_quick.py）。数字は 15:41〜15:58 に読んだ値。

| プロトコル（調査の表の TVL） | 読んだもの | 測った数字 | 判定 |
|---|---|---|---|
| Lybra V1（ethereum、V1・V2 合わせて 22.8 万ドル） | eUSD 0x97de57ec338ab5d51557da3434828c5dbfada371 | 担保の外に余った stETH が 80.9（残高 142.31 − 預かり 61.39）。eUSD を渡せば誰でも受け取れる関数（excessIncomeDistribution）がコードにある。ただし eUSD は全部で 88,060 枚、Curve のプール 0x880f2fb3704f1875361de6ee59629c6c6497a5e3 に 1,304 枚だけで、買うと 1 枚 約 1.24 ドル | **まねない**（下の節） |
| Lybra V2（同上） | 金庫 0xa980d4c0c2e48d305b582aa439a3575e3de06f0e | 毎日 30 分ごとに 1% ずつ安くなる stETH の売り（15:52 に 36% 引き）。売る物は stETH の残高 − 預かり ＝ 1 wei。預かり 14.8 stETH なので、1 日に出るのは計算で 約 0.001 stETH | まねない（小さい） |
| FEI（畳まれた。DAI と 1:1 の交換口） | 0x7842186cdd11270c4af8c0a99a5e0589c7f249ce との出入り、16,000 ブロック（約 53 時間） | 発行 5 回・1,593 FEI、受け取り口へ 2,202 FEI。受領書 4 件の残りは 0.00003〜0.0001 ETH で、ガス 0.00003〜0.00015 ETH と同じ桁 | まねない（すでに取られて端数） |
| Interest Protocol（ethereum 103.6 万） | 0x4aae9823fb4c70490f1d802fc697f3fff8d5cbe3 | 金庫 121 個の借金（vaultLiability）が全部 0。合計の借金の値だけは 0 でなく、理由は未確認 | 取れない（清算する相手がいない） |
| Balmy（DCA。base・bsc は前の回で未確認だった） | 0xa5adc5484f9997fbf7d405b9aa62a7d88883c345 | paused() が 8 チェーン（ethereum・base・arbitrum・optimism・polygon・bsc・gnosis・avalanche）とも 1 | 取れない（止まっている） |
| Stake DAO（ethereum 8,940 万） | Accountant 0x93b4b9bd266ffa8af68e39edfa8cfe2a62011ce0 | 呼んだ人の取り分 getHarvestFeePercent は 0.025% | 保留（依頼 scout-20261223-1545-stakedao-accountant-ethereum の答え待ち） |
| Size Lending・TermMax・Teller | 調査の表 | base の Size は 6 ドル。TermMax・Teller は前の回と同じ | 取れない（小さい） |

## Lybra V1 で起きていること
- 証拠の取引：0xf1da9d0d52ba6f15e59c6dc89e5b160cdfaca6400fd9d2a0d76ffdce428616db（ブロック 26659996）。0x7a80de9e（送り主 0x28e328e985bcb6112cb39cda8ca96f2ed33141a9。既知の「小さな差を何でも拾う」bot）が、19.34 USDC で 15.608 eUSD を買い、0.013007 stETH に換えた。残りは 0.0000999 WETH、ガスは 0.0000909 ETH。差し引き 約 0.00001 ETH。
- 15.608 eUSD で 0.013007 stETH なので、契約が使った ETH の値段は計算で 約 1,194 ドル。同じ取引の USDC → WETH は 約 1,500 ドル。**契約の値段が市場より 2 割低い**（値段の元が何かは読んでいない）。
- eUSD が 1.24 ドルで売られているのは、この値段のずれがすでに織り込まれているから。80.9 stETH を取り出すには eUSD が 約 9.7 万枚要り、発行済みの全部より多い。
- ずれた値段に乗る形なのでまねない（bob の WBTC と同じ扱い。ledger/batch-20261223-1427-crash-unseen-chains）。残りもガスと同じ桁。

## 結論
仮説は外れ。引き換え口はどれも、見ている bot が端数まで取っているか、止まっているか、相手がいない。

## 読んでいないこと
excessIncomeDistribution を実際に流す試算はしていない。Lybra の値段の契約・FEI の交換口の手数料の設定は未確認。
