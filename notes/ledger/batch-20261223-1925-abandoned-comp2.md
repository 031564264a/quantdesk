# 残りかすのまとめ清算の候補：古い Compound v2 型に、引き出せる現金が残っているか（2026-12-23 19:25 JST、earner-pc）

**仮説**：Polygon の Cream を掃除した相手（earners/2026-12-23-polygon-dust-sweep-9cacc286）と同じ形が、清算の続く別の系にも残っている。担保を差し押さえても市場に現金が無ければ引き出せないので、まず現金を見る。
**測定**：公開ノードの eth_call（getAllMarkets・getCash・totalBorrows・getUnderlyingPrice）。値段は各プロトコルの窓口の値で、正しいかは確かめていない。借り手の健全度は読んでいない。

| チェーン | Comptroller | 市場 | 現金の合計 | 貸し出し | 判定 |
|---|---|---|---|---|---|
| cro | 0xdd8c94211dd19155effbd57eab6d4e0de31a3b9e（Mimas） | 8 | 約 4.0 万ドル（MMF・SVN の 1.2 万ドルを含む） | USDC・USDT・BTC・ETH・CRO で 約 54.6 万ドル | **保留**。借り手の一覧の答え待ち（earners/cro-0x59c76ef8） |
| cro | 0xbc1f72e751de303ff545d2e348fef2e84d493645（Annex） | 17 以上 | 読んだ 16 市場で 約 2,261 ドル（ほぼ 1 市場） | 窓口の値段がこわれていて合計は無意味 | 閉じる |
| bsc | 0x44f2a790acb1be42d3f7864e9f73762556eb895e | 19 | 745 ドル | 約 884 万ドル（不良債権とみられる） | 閉じる |
| bsc | 0xfd36e2c2a6789db23113685031d7f16329158384（Venus） | 55 | 約 7.8 億ドル | 約 1.9 億ドル | 対象外（生きている大きい市場。fb_liq_venus_bsc は停止済み） |
| sei | 0x71034bf5ec0fad7aee81a213403c8892f3d8caee（Takara とみられる） | 21 | 約 2,795 万ドル | 約 284 万ドル | 対象外（生きている市場。fb_hold_comp2_sei は停止済み） |

**結論**：いま作る根拠があるのは Mimas だけで、額は答え待ち。現金の合計を先に見ると、1 つの系を 3〜4 回の呼び出しで落とせる。
まだ見ていない：core 0x21a75630・manta 0x033f5e08・unichain 0x13f3272f・ethereum の 10 市場ほか。
