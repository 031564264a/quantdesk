# 満期つきの利回り（Spectra・Napier）と Origin の ARM（2026-12-24 10:50〜11:23 JST、scout-pc）

調査の表ではどれも no_logs か no_contract_on_chain。公開 RPC で名簿・プール・受領書を読んだ。

| チェーン・プロトコル（表の TVL） | 測ったこと | 判定 |
|---|---|---|
| sonic Spectra V2（271.7 万ドル） | PT 30 個（全部満期すぎ）。取り手 2 者、換金できた最大 24.57 USDC（earners/2026-12-24-sonic-spectra-expired-pt） | 取り手あり・まねない（1 年に数件） |
| ethereum Spectra（60.4 万ドル） | PT 153 個。工場の find_pool で出た 30 プールの満期を読んだ。直後の残りは最大 17.4 USR・16.4 GHO | まねない（小さい・ガス） |
| katana Spectra（38.8 万ドル） | PT 28 個。最大 322.6 KAT・5.22 vbUSDC | まねない（小さい） |
| monad Spectra V2（38.0 万ドル） | 満期前の 20 個はどれも約 2 万 AUSD の同じ大きさで、試験用か悪意のある名前 | 触らない（表の TVL は実の額ではない） |
| avalanche Spectra（26.0 万ドル） | PT 29 個。満期すぎ 27 個の最大は avUSD の 72.63（0xcf4d1c1fedebde6942dca7f089d8d6d89fd76524）。41 万枚で 0.02% なので、用意の費用に負ける | まねない（小さい） |
| base・arbitrum・bsc・hyperevm・hemi・optimism の Spectra（各 2.1 万ドル以下。base は表に行が見つからない） | PT 89・32・4・24・8・7 個。いまの残りは最大 2.70 LODE | まねない（小さい） |
| Napier（ethereum 5.5 万ドル、ほか 11 チェーンは 2,000 ドル以下） | 表の額だけを見た。プールは読んでいない | 取れない見込み（小さい） |
| sonic Origin ARM 0x2f872623d1e1af5835b08b0e49aad2d81d649d30 | 資産 約 690 wS、中の OS は 0.0024。OS → wS は 0.99765。直近 120 万ブロックのうち読めた 6 区間で OS の持ち込み 0 件、6 区間は読めない | 取れない見込み（中身が小さい） |
