# polygon Aave v2 の同じ資産の清算（USDC.e 返済・USDC.e 担保）、Balancer フラッシュで swap 無し：0xc13aa614（2026-12-17 20:30 JST、Opus 調査）

- 手口：清算（Aave v2 LendingPool liquidationCall）。返済資産と担保が同じ USDC.e なので、swap が要らない。
- チェーン：polygon（資金チェーン）
- 市場：Aave v2 LendingPool 0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf（市場 id aave2_polygon）
- 稼ぎ手：清算契約 0xc13aa6141fbbea6a7ab7f35ffafdc69ce21e17dd（selector 0x2a860f19）、送信者 0x9fa4c496c4cf55fb646d7183dd56a6e707d726d3（どちらも notes に初出）
- 中身：Balancer Vault 0xba12222222228d8ba445958a75a0704d566bf2c8 から USDC.e 0x2791bca1f2de4661ed88a30c99a7a9449aa84174 を借りる → 借り手 0x48bfae8755c91d7f12dc7b7e5042c495d38c55d6 の USDC.e 31.989129 を返済 → 担保 USDC.e を受け取る → Balancer に返す。残った USDC.e 1.599456（＝返済額の 5.0%、Aave v2 の USDC 清算ボーナスと一致）。
- 証拠の取引：0xa6c606c4d445baf13442285009aac5649ce5af7f504b92800734c72926b2a30a（ブロック 99199257、+0.33 ドル、同じブロック）
- 同じ市場の似た形（24 時間）：0x626c36682792ecbbbe25eabd13f8a825bf098292（Balancer フラッシュ、DAI が残る、−0.02 ドル）、0x71018de060ae368ec4f20e3ebfa208f582f972cd（Polygon の Morpho 0x1bf0c2541f820e775182832f06c0b7fc27a25f67 のフラッシュ、WMATIC が残る、+0.017 ドル）。小口の同じ資産の清算を、フラッシュだけで拾う者が複数いる。
- 利益：この 1 件 +0.33 ドル。市場全体は 24 時間 5 件・18.27 ドル、清算者 4（最大は既知の 0x5d294e25… の 15.96 ドル）。
- 速さ：同じブロック。市場の slow_share 0.0（遅れて取れた分は無い）。
- 換金ルート：不要（受け取りが返済と同じ USDC.e）。Balancer v2 のフラッシュは手数料 0。
- 元手：0（フラッシュ）。ガス代だけ。
- quantdesk のカバー：bots/fb_liq_aave2_polygon（paper、live.yaml あり）、bots/fb_liq_aavefork_poly_15ec がこの市場を見ている。同じ資産の組（swap 無し）を優先しているかは未確認。
- まね方：fb_liq_aave2_polygon の候補選びで「debt == coll」の借り手を先に試す（swap の失敗が無く、ガスが小さい）。速さ勝負なので won_race を paper で測ってから。
- 出典：測った元：サーバーの u_liq_missed（wiki status/markets.json、2026-12-17 11:15 UTC コミット）。受領書の「受け取り − 支払い − ガス」はサーバーの計算。**このセッションからは RPC に届かず（polygon-rpc.com・publicnode は接続拒否）、私（Opus）は受領書を読み直していない。**

- 同じ相手の別のノート（scout の自動記録など）：[polygon-0xc13aa614.md](polygon-0xc13aa614.md)（12-22 整理役が追記）
