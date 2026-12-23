# DefiLlama：名前も番地もノートに無い貸し借りの行（2026-12-23 21:35 JST、scout-pc）

調査の表の名前の語と番地を、ノート・bots の全文（2,736 万字）と突き合わせ、どちらも出てこない行から選んだ。数字は公開 RPC の eth_call・eth_getCode。

| チェーン・名前 | 表の TVL | 調査の理由 | 読んだもの | 判定 |
|---|---|---|---|---|
| pharos Avalon Finance（Aave v3 型） | 107 万ドル | no_logs | Pool 0xd9b9e4f8257bff9b1415d74c1ef88d8057f60cba：担保 FBTC 103.8 万ドル、借入 USDC 44.8 万ドル、USDC の現金 5.5 万ドル。直近 約 9 万ブロックの清算 0 件。もう 1 つの Pool 0xdef0eb584700fc81c73accd555cb6cea5fb85c3e は中身 6 ドル | **保留**（借入が 1 組に固まる。借り手ごとの健全度と、Pharos で FBTC が売れるかは未確認） |
| base ZebraDAO（Compound v2 型、本体 0xbea1d596ae022fae90d84ffaf0907e38a25ed6e7） | 11.4 万ドル | no_logs | 6 市場とも現金 0。借入は USDC 約 37,130・USDbC 約 26,281・DAI 約 34,500・cbETH 約 14.1・wstETH 約 3.9・ETH 約 7.8 | 取れない（担保を引き出す現金が無い） |
| arbitrum Savvy | 11.5 万ドル | no_logs | svUSD 170,042 枚・svBTC 4.97・svETH 39.7。借り手の清算の仕組みは読んでいない | 未確認（小さい） |
| hyperevm Delpho | 27.2 万ドル | no_logs | 3 契約とも代理の契約で、清算・償還のよくある関数名 45 個のうち当たったのは paused() だけ | 未確認（入口が分からない） |
| scroll Cog | 13.3 万ドル | no_logs | 番地 2 つは 3KB ほどの工場とみられる契約。よくある関数名の当たり 0 | 未確認（組の番地が分からない） |
| bsc HertzFlow | 34.3 万ドル | no_logs | 0xc244a37a17ce7aa14e1bdd73f6a047ed6b56f6b8：よくある関数名の当たり 0 | 未確認 |

候補の無い理由の書き方：no_logs は「2,000 ブロックに出なかった」だけで、「仕組みが無い」ではない。
