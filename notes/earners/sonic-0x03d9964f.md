# 稼いでいる主体：Sonic 0x03d9964f4D93a24B58c0Fc3a8Df3474b59Ba8557（Beefy の harvest 呼び出し）

出典：sonicscan の Beefy StrategyMerkl 0x669e3FAB6Ce236894ae6ffF9b6C6C6Dc1bB1aEf4 の取引一覧（2026-11-27 時点の保存版）、
docs.beefy.finance の strategy-contract・fees breakdown。

## 手口
- 呼んでいる関数：strategy の Harvest（harvest() / harvest(address callFeeRecipient)）。誰でも呼べ、収益の 0.01〜0.5%（標準 0.05%）が
  ネイティブで呼んだ人に入る。額は view の callReward() で事前に分かる。
- 頻度：この strategy の Harvest 24 件が全部この 1 アドレスから、2025-02-26〜03-24 にほぼ 1 日 1 回（同じ分に 2 回が 1 度）。
- 1 回のガス代：0.13〜0.17 S（当時 68.75 gwei）。1 回の受け取り額はページからは分からない（この単位の seen_reward_usd で測る）。
- 速さ勝負か：違う。決まった間隔で回る keeper（Beefy 自身の harvester とみられる）。間が空いた時に先に呼べるかどうかの勝負で、ブロック内の位置は関係ない。

## 他に調べたもの
- Polygon の Beefy StrategyCompoundV3 0xB19ef8aE7528D74B747fbE16b46a394A02ccB14b：Harvest 25 件（2024-06〜2025-03、間が最大 6 か月空く）。呼び出し元は取れず。
  → 間が空く strategy は外部が呼べる余地がある。
- Optimism の StrategyExactlySupply 0x0513…412c、Sonic の StrategyFactory 0xf454…534d：取引 0 件（何も無かった）。

## 結論：未確定（paper で測る）
- まねる手口として keeper_paper_beefy を作った（13 チェーン、callReward − ガス代、ガス 0.5 ドル以下だけ数える）。
- 取れる条件：callReward が L2 のガス代（数セント）を超える時間が、公式 harvester が来る前にあること。
- 取れない条件：shot が必ず次の周回（15 分）までに taken、または best_net_usd が常にマイナス。

## 追記（2026-12-14 02:10 JST、basescan の 0x03d9964f… のページ）
- Base でも同じアドレスが動いている：EOA、取引 259,886 件、ETH 残高 0.0278。直近 25 件は Harvest 24 件（16:25〜16:49 の 25 分で 24 件、
  毎回違う strategy）と Beefy CLM の Move Ticks 1 件。1 件のガス代 0.000004〜0.000025 ETH。名前タグなし。
- keeper_paper_beefy（Base）で harvest を見つけた strategy の呼び出し元も 9 件がこのアドレス。
- 結論：Beefy 自身の keeper（CLM の運用も兼ねる）とみてよい。Base では他に 6 つの EOA が交代で harvest している（[[base-0xca732a3d]]）。
