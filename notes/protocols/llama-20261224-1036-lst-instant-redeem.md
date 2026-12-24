# 即時に引き出せる LST・LRT と、調査の表の残り（2026-12-24 10:12〜10:36 JST、scout-pc）

仮説：LST・LRT を「その場で元の通貨に戻せる窓口」と DEX の値段の差は、値下がりの日に開く。軸の「発行と償還の値段の差」で LST の側はまだ見ていなかった（RedemptionManager・instantWithdraw などの言葉がノートに 0 件）。
測定：公開 RPC（tools/rpc_quick.py）で窓口の残り・手数料・記録を読んだ。番地は記憶から並べ、読み取り関数が答えたものだけを書く。

| チェーン | 仕組み・窓口 | 測ったこと | 判定 |
|---|---|---|---|
| ethereum | ether.fi 0xDadEf1fFBFeaAB4f68A9fD181395F68b4e4E7Ae0（weETH → stETH、手数料 0.1%、残り 18,770 stETH。ETH での引き出しの残りは 0） | 19 日の引き出し 271 件のうち 45 件が輪の裁定。12-05 に集中 | **取り手あり**（earners/2026-12-24-ethereum-etherfi-instant-redeem-arb） |
| ethereum | Rocket Pool の rETH 0xae78736Cd615f374D3085123A210448E74Fc6393 | getTotalCollateral()＝1 wei | 取れない（戻す ETH が無い） |
| ethereum | Pirex（pxETH）0xD664b74274DfEB538d9baC494F3a4760828B02b0 | buffer()＝0 | 取れない |
| ethereum | Kelp（rsETH）0x62De59c08eB5dAE4b7E6F7a8cAd3006d6965ec16 | isInstantWithdrawalEnabled は ETH・stETH・ETHx とも 0 | 取れない（即時の引き出しが切ってある） |
| ethereum | Puffer（pufETH）0xD9A442856C234a39a81a089C06451EBAa4306a72 | 出る手数料 1%。12-05 に 5 件、全部 0xd1c6aca7（多くの場所を 1 回で回る大口の bot）の道の一部 | まねない |
| ethereum | Renzo（ezETH）0x5efc9D10E42FB517456f4ac41EB5e2eBe42C8918 | 引き出せる ETH 37.48。12-05 07:05 からの 22,000 ブロック（44 区間中 21 が読めない。ほかの窓口の分も含む）で 8 件、読んだ受領書は予約と受け取り | まねない（裁定の形は見えない） |
| avalanche | Hypha（stAVAX、旧 ggAVAX）0xA25EaF2906FA1a3a13EdAc9B9657108Af7B703e3：手数料なし、残り 33,032 AVAX | 12-05 21:14 から 約 9 万ブロックで引き出し 7 件。4 件が同じ bot（0xafd6d126bfe4d985a1dc0a221749c76c96e2779e）、受領書を読んだ 3 件はガスの後で +0.0035〜0.0062 AVAX（約 0.02〜0.03 ドル） | まねない（小さい。使ったプールの 1 回の量が 約 3.5〜4.5 ドル） |
| hyperevm | stHYPE の Overseer 0xB96f07367e69e86d6e9C3F29215885104813eeAE：手数料なし、残り 10,000.2 HYPE | 12-05 09:00 から 55 区間中 17 が読めず、読めた分の引き出し 24 回。15 件は 0x5365b6ef09253c7abc0a9286ec578a9f4b413b7d の stHYPE を係 0x6fa0b094b71ef7fca715177242682bdf1954e2e8 が戻す取引、ほかに読んだ 4 件は持ち主が自分で戻すだけ | まねない（差は交換の場の係が先に戻している） |
| monad | shMON 0x1B68626dCa36c7fE922fD2d55E4f631d962dE19c：その場で戻すと 約 0.94% 引き（1.654125 と 1.669892） | 直近 4 万ブロックのうち読めた 12 区間で引き出し 0 件、28 区間は読めない | 保留 |
| bsc | Lista（slisBNB）0x1adB950d8bB3dA4bE104211D5AB038628e477fE6 の `instantWithdraw(uint256)` | 持っている 3 つの番地からでも無関係の番地からでも、NotWhitelisted()（0x584a7938）で取り消し | 取れない（許可制） |
| bsc | Alpaca の Leveraged Yield Farming（表の TVL 1,934 万ドル）WBNB の金庫 0xd7D069493685A581d27824Fc46EdA46B7EfC0063 | 借金のある位置は 50,683 個中 3 個・計 約 14.0 BNB。1 個（17108）は担保 9.93・借金 9.18 BNB。**kill は「!whitelisted liquidator」で断られ、値段の係も「no valid source」** | 取れない（許可制） |
| bsc | 同 BUSD の金庫 0x7C9e73d4C71dae564d41F78d56439bB4ba87592f | vaultDebtVal は 830 万と出るが、58,513 個の位置の借金は全部 0 | 取れない（帳簿だけ） |

（shMON の値は `previewRedeem` と `convertToAssets` の差。）

結論：LST・LRT の窓口 10 のうち、動く裁定があったのは 2（ether.fi・Hypha）。額があるのは ether.fi だけで、値下がりの日に限る。
