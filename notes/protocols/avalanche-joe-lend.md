# avalanche Joe Lend（Banker Joe。DefiLlama の行 joe-lend、TVL 1,010 万ドルと出る・調査の表は adapter_unreadable）
2026-12-24 02:20 JST、scout-fable-pc。tools/rpc_quick.py（avalanche、publicnode）で読んだ。ノート・bots に名前も番地も無かった行。

## 読んだ番地
- Joetroller 0xdc13687554205E5b89Ac783db14bb5bba4A1eDaC：getAllMarkets() で jToken 12 個（jAVAX 0xc22f01ddc8010ee05574028528614634684ec29e、jWETH 0x929f5cab61dfec79a5431a7734a68d714c4633fa、jWBTC 0x3fe38b7b610c0acd10296fef69d9b18eb7a9eb1f、jUSDC 0xed6aaf91a2b084bd594dbd1245be3691f9f637ac、jUSDT 0x8b650e26404ac6837539ca96812f0123601e4448、jDAI 0xc988c170d0e38197dc634a45bf00169c7aa7ca19、jLINK 0x585e7bc75089ed111b656faa7aeb1104f5b96c15、jUSDTNative 0x50ac14a3ee0a4cb6ef829f7ad65b2da5493e99d2、jXJOE 0xc146783a59807154f92084f9243eb139d58da696、jUSDCNative 0x29472d511808ce925f501d25f9ee9effd2328db2、jJOE 0xbfdbe35168953c9d29bdf9a0043f902f233c76e0、jBTC 0x13a7a6c167d75badd316ddeef6c526c8463a090f）。
- closeFactor 0.5、liquidationIncentive 1.08、値段の契約 0xd7ae651985a871c1bc254748c40ecc733110bc2e（AVAX＝5.68 ドル）。

## 測った数字（ブロック 約 103,906,000）
| 市場 | 借金（totalBorrows） | 現金（原資産の balanceOf(jToken)・getCash） |
|---|---|---|
| jAVAX | 2,620.9 AVAX（約 1.5 万ドル） | 0 |
| jWETH | 10.52 WETH.e | 0 |
| jWBTC | 0.312 WBTC.e | 0 |
| jUSDC | 247,845 USDC.e | 0 |
| jUSDT | 165,206 USDT.e | 0 |
| jDAI | 24,310 DAI.e | 0 |
| jLINK | 70.3 LINK.e | 0 |
| jUSDTNative | 37,829 USDt | 0 |
| jUSDCNative | 18,070 USDC | 0 |
| jBTC | 0.080 BTC.b | 0 |
| jXJOE・jJOE | 0 | 0 |
- 借金は合わせて 約 53 万ドル。12 市場とも現金が 0（WAVAX.balanceOf(jAVAX)＝0、USDC.balanceOf(jUSDCNative)＝0 を別々に確かめた。jAVAX の native 残高も 0）。

## 判定：取れない（畳まれた市場）
- 清算で受け取るのは jToken で、どの市場も現金が 0 なので引き出せない（自分が返した分しか現金が無い）。CLAUDE.md の「換金できないトークンが手元に残る取引は送らない」に当たる。12-23 の Cronos の Annex と同じ形。
- DefiLlama の TVL 1,010 万ドルは、ここで読んだ現金（0）とは合わない＝未確認（別の契約を数えているか古い値）。
- 清算の印の件数は読んでいない（公開ノードは空の答えの確かめ直しで 2,000 ブロックに 10 秒かかる。現金 0 で結論が出たので依頼は出さない）。
