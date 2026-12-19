# polygon 0x3f4a1a5a1a5ca6bc35aeef99112056182c36945b

- 何をしているか：Aave v2（Polygon、LendingPool 0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf）の清算。Balancer の Vault（0xBA12…2C8）のフラッシュで借りて liquidationCall（担保 WETH・借入 WETH、換金なし）。契約 0x3f4a1a5a…945b・関数 0x0605eb0b、送り主 0x256a80940296ccfcc1599e819735cbdaf06e231d。
- 数字（wiki status/markets.json 12-19 17:46 JST 版の aave2_polygon。サーバーの u_liq_missed が受領書から出した値）：ブロック 99,289,978、借り手 0x2f182ee28bf649d0a23a30ffceb99b0501ad541a、返済 1.041865 WETH、純益 +79.29 ドル、同じブロック（same_block）。24 時間でこの市場の清算は 1 件・清算者 1 人。
- 証拠の取引：0xd3aa1ccd8cc6a8dd83002a39738fdd88d917519d9c0c1e30421c8d40c7aeeb61
- 受領書での確かめ：未確認（u_earner_verify とRPC の依頼 fb-20261219-1810-aave2-poly-3f4a-race の答え待ち）。
- まねる単位：bots/fb_liq_aave2_poly_3f4a（paper）。
