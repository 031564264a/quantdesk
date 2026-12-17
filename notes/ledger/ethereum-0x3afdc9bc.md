# ethereum 0x3afdc9bc（Compound v3 cUSDTv3・absorb と buyCollateral）
（12-18 06:30 定期調査。台帳 06:05 JST 版。送り主は台帳で未採取＝actors 0。証拠の取引は今回読めず、アドレスの正体は公開の既知アドレスとの照合）
- Compound v3 の USDT 市場（cUSDTv3）。absorb 2・buyCollateral 2（1 日）。absorb は誰でも呼べ、吸収した担保を buyCollateral で割引で買う 2 段。
- 元手：buyCollateral は USDT が要る（フラッシュで可）。換金：担保は WETH・WBTC・wstETH 等で深い。速さ勝負（absorb と buy を同じ取引でやる bot がいる）。
- 判定：まねない（Ethereum）。Base・Arbitrum の Comet は quantdesk の auction_paper_comet で paper 中。
