# DefiLlama：ノートに名前が一度も出てこない貸し借りを TVL の順に（2026-12-23 07:26 JST、scout-pc）

調査の表の 17,041 行のうち、earner_candidates のあるものは 351 行（重なりを含む）。見た目で選んだ呼び出し先などは、ほとんどが前の回までのノートにあった（全部は突き合わせていない）。そこで、名前がノートに無い貸し借りから 4 件を選び、公開 RPC で読んだ。

| プロトコル | 読んだ契約 | 測ったこと | 判定 |
|---|---|---|---|
| Curve LlamaLend V2（Ethereum・Optimism） | 工場 0x8f6b56ec5ddf1f2691a1059f1d3cd97ac9eab0bd（11 市場）・0x5f94073e3f51c1fff92ffc6b4b06b7af193b3640（3 市場） | 借金は Ethereum で 約 1,569 万ドル（sDOLA 813 万・sfrxUSD 612 万ほか）、借り手 78 人。Optimism はほぼ空。いちばん低い健全度は 0.03%（借金 0.013 crvUSD）、大口は 0.35%（借金 143 万）。**大口 5 人の健全度は 14 日前から動いていない** | 保留。利息では割れない作り（値段の帯が同じ率で動く）。sDOLA・sfrxUSD がドルから外れた日だけ |
| Aave V1（Ethereum） | 0x398ec7346dcd622edc5ae82352f02be94c62d119 | 借金の残りは DAI 11,768・TUSD 10,580・USDC 7,215・BUSD 3,652 など。180 日を 15 日おきに並べて、減ったのは小口が数回 | まねない（合わせて数万ドル、動きが無い） |
| Compound V1（Ethereum） | 0x3fda67f7583380e67ef93072294a7fac882fd7e7 | paused() が 1 | 取れない（止まっている） |
| HyperLend Isolated（HyperEVM） | 0xf55af86c9ec3a7d5fa6367c00a120e6b262f718d（4 市場） | 借金は 約 3.95 万 USD₮0・0・約 2.6 万 USDC・56.8 WHYPE | 保留（小さい。清算のログは読んでいない＝未確認） |
| Amply Finance とみられる貸し借り（Cronos zkEVM） | 0x4643aca481f5c9843cb73cd9ed274a1b247f3d2b | 161 日で清算 78 件・約 750 ドル。割れたまま 2 日以上残った例あり | 保留（earners/2026-12-23-zkcro-amply-liquidation） |
