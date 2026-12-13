# 清算市場の地図（Dune 公開クエリ、2026-09-04〜12-03）

出典（読み取りのみ。オーナーの Dune アカウントは読み取り専用でクエリを実行できないため、公開済みの最新結果を読んだ）：
- Aave v3：https://dune.com/queries/9244832
- Morpho Blue：https://dune.com/queries/9244841
- Euler v2：https://dune.com/queries/9244874

## 測定（要点）
- 清算ボーナスの大半（9割以上）は 11/1〜12/3 に集中。相場の急落時にまとめて発生している。平常時は少ない → paper で0件が続くのは市場が静かなせいでもある。
- Aave v3：Ethereum（ボーナス約1,590万ドル、送信者238）、Arbitrum（約63万ドル、1つの tx.to が89%）、Polygon（約47万ドル、送信者757、1位19%）、BNB（約42万ドル、送信者166）、Avalanche（約42万ドル）、Optimism（約7万ドル）。
  小さいチェーン：zkSync（26件、約5,500ドル、送信者12）、Gnosis（32件、約3,700ドル、送信者16）、Sonic（30件、約2,100ドル）、Plasma（40件）、Celo（8件、ほぼ1者が独占）、Mantle、Monad、MegaETH。
  Aave v3 Base が3件しかないのは不自然（クエリ側の漏れの可能性）。
- Morpho Blue：Base が最大（27,193件、ボーナス約2,700万ドル、送信者1,886、1位47%）。次いで Ethereum（約290万ドル）、HyperEVM（約69万ドル、送信者71、1つの tx.to が91%）、Robinhood チェーン（約23万ドル、送信者340、1位27%。9〜11月に毎月ボーナスがあり平常時も機会がある）、Flare（約15万ドル、送信者58、1位28%）、Worldchain（8,583件だが平均約3ドル）、Katana（約1.1万ドル、1位80%）。
- Euler v2：全チェーン合計でボーナスは小さい（Ethereum 約9,200ドル）。

## 結論・次の候補
- 「競争が分散していて、平常時も機会がある」候補：Morpho Blue の Robinhood チェーン・Flare、Aave v3 の Polygon。
- 「清算者が少ない小さい市場」：Aave v3 の zkSync・Gnosis・Sonic・Plasma（1件あたりのボーナスは約70〜210ドル）。
- 次の作業：Morpho Blue 用の paper bot を作る（Aave と仕組みが違う：市場ID・LLTV・oracle 単位の健全性判定）。対象は Base・Robinhood・Flare・HyperEVM の順。Aave の paper bot には zkSync・Sonic・Celo・Mantle・Plasma を追加する（アドレスはオンチェーンで確認してから）。
