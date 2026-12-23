# DefiLlama：名前がノートに無い貸し借り・入れ替えの 5 件（2026-12-23 09:36 JST、scout-pc）

候補のあるプロトコル 171 件は、候補の送り主がすべてノートにある（この回に数えた）。そのため no_logs・no_candidate の行から選んだ。

| プロトコル | チェーンと TVL | 読んだ契約 | 誰が・何を・いくら（測った数字） | 判定 |
|---|---|---|---|---|
| **QiDao** | polygon 70.8 万・base 45.8 万・ethereum 11.1 万・optimism 9.0 万・avalanche 9.0 万ほか。表の理由は no_logs | base 0x654a31ba・0x7333fd58・0x8d6cebd7・0x806c0287、optimism 0x062016cd ほか 9、polygon 0x169d4704・0x3bcbac61・0xf1104493 | 12-05 に optimism で 1 者が 0.304 ETH、base で +46.30 USDC・+0.0122 WETH ほか | **取り手あり・作る候補**（earners の 2 本） |
| Seamless v2（Leverage Token） | ethereum 390 万。no_logs | LeverageManager 0x5C37EB148D4a261ACD101e2B997A0F163Fb3E351、入れ替えの契約 0x42fc033435f4640affed1d5cf6f3bbe240d081af（wstETH / ETH 25 倍） | 入れ替えが 6 時間の競売：値段の倍率が 1.010 → 0.998 に下がり、take(uint256) で買う。直近 21 日は 31 区間中 4 区間しか読めず 2 件（0xb9582925afe75807b415e8ee9a4cbc8a1a31cad4a38ad6ffbfd5163c87bddae3・0xe8ee67626af2176322efb55a02576c1c4ece4e442cbb3877e102d86b218caec7、別々の人、2.387・3.859 wstETH）。**取られた時の倍率は 0.99993・1.00039（前のブロックの eth_call）＝下限の 0.998 まで待たれず、採算の線で取られる。** 償還の値段（stEthPerToken 1.25068・1.25092）で比べると、もらえた ETH との差は 約 +0.0003・−0.0018 | まねない（残りが薄い。stETH の市場の割引が取り分とみられる）。件数だけ依頼 scout-20261223-0928-seamless-lt-* の答えで確かめる |
| Balmy（DCA） | ethereum 6.4 万・optimism 3.4 万・polygon 2.8 万・arbitrum 2.3 万 | DCAHub 0xA5AdC5484f9997fBF7D405b9AA62A7d88883C345（4 日分） | optimism・ethereum・gnosis は 0 件、polygon は 0 件（35 区間中 2 は読めず）、arbitrum は 15 件で、中身を読んだ 3 件は引き出し。まとめ買いの約定は見つからない。base・bsc は未確認 | 取れない（動きなし） |
| Impermax・Tarot | どのチェーンも 17 万以下 | 清算の印で 12-05 を全チェーン | 読めたチェーンで avalanche の 1 件だけ | 保留（base・polygon・arbitrum は読めていない） |
| Teller（前の回の続き） | base 36 万・ethereum 14.5 万 | — | 新しく測ったことは無し（前の回：清算の印 0 件） | 取れない（小さい） |

表の進み（index.json）：chains_done_this_round 264／376、tvl_share_done 1.0、protocols_with_candidates 171、chains_total 612。
