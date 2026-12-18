# base 0x61edacb54aa8a689013682529df8914c87692e4b（exactly・清算）
- 何か：Exactly Protocol の Market と見る（Liquidate(address,address,uint256,uint256,address,uint256) が一致。Exactly は Optimism が本拠で Base にも市場がある、と記憶。要確認）。
- 台帳：24 時間 1 件。by_sig の exactly は全チェーンでこれ 1 件だけ＝署名は正しく、清算がまれなだけ。
- 送り主：未採取。元手：Exactly は flash 無しの清算なのでフラッシュ併用が要る。
- 換金：未確認。
- 判定：**保留**（1 件では判断できない。7 日で 3 件を超えたら見る）。

## 12-18 14:30 JST 追記（Fable・作り手。basescan のページで読んだ。RPC は未確認）
- 台帳 14:11 JST：n 17・24h 1（first 1797397747・last 1797518531）。「7 日で 3 件」を超えた。
- 確認：Exactly の USDC の市場（プロキシ、デプロイした人のラベル「Exactly: Deployer」、実装 0xB4B6d4E9…＝VerifiedMarket、持ち分 6 桁・総量 247 万・保有 5,902）。`liquidate(address,uint256,address)`、`Liquidate(address indexed,address indexed,uint256,uint256,address indexed,uint256)` topic0 0x67bb48f9…fd1db。
- 未確認：清算者・送り主・取引ハッシュ・純益・誰でも清算できるか（VerifiedMarket ＝許可制の疑い）。
- 判定：**保留のまま（清算者の受領書が 1 件も無い）**。読むべき eth_getLogs は notes/fb/2026-12-18-1430-none.md。
