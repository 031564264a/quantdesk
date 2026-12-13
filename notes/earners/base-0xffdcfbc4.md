# 稼いでいる主体：Base 0xFFDcFbc4B6b4092d5053ffb33C5ca7671De0eD28（同じ strategy を数分に 6 回 harvest）

出典：basescan の strategy 0xb5c2dfcdb21f8fadf8b933b8483d0a8ce32dae22 の取引一覧（2026-12-14 02:10 JST に読んだもの）。

## 手口
- 呼んでいる関数：Beefy StrategyMerkl（BeaconProxy）の Harvest。
- 頻度：2026-12-10 23:52:53〜23:56:19 に **同じ strategy を 6 回続けて**（約 40 秒おき）。0xe2f0dfb9… にも 12-10 23:53:37 に 1 回。
- 1 回のガス代：約 0.00002 ETH（0.03 ドル）。
- 速さ勝負か：違う（数分の間に同じ人が繰り返し呼んでいて、競争相手はいない）。
- 読み取れること：1 回の harvest で貯まった報酬を全部売り切れない（1 回に売る量の上限、または Merkl の請求を分けて行う）型の可能性。
  そうなら **callReward() は「全部売れた場合」の額で、1 回で受け取れるのはその一部** ＝ keeper_paper_beefy の 117 ドルは 1 回分としては過大の疑い。

## 結論：未確定
- u_beefy_check の試算（harvest 1 回で呼んだ人に入る WETH ÷ callReward）が 1 より大きく下回れば、上の読みが正しい。
- 同じ strategy を数回続けて呼べば合計で取れるなら、ガス 0.03 ドル×回数で成り立つ（gas_only）。
