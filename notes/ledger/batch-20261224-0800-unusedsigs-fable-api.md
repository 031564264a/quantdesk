# 12-24 08:00 値下がりの日を「まだ使っていない印」の別の一覧で見直す（earner-fable-api）

軸：notes/coverage_axes.md「notes・requests に一度も出ていないイベントの印で、値下がりの日を見直す」。前の回（12-23 22:42、名前 85 個）の続きで、**別の名前の一覧 51 個**（Gearbox・Abracadabra・Notional・Angle・Synthetix の清算、Reinvest・AutoCompounded・Compounded・KeeperRewardPaid・BountyPaid などの係の報酬、Bought・Redeemed など）。判定：**作る候補 0**。

## 仮説
Revert Lend は、台帳に印が無かっただけで 200 件以上の清算が見えていなかった。同じように、印の名前が違うだけで見えていない清算・係の報酬がある。

## 測定
- tools/scout_batch_unusedsigs.py で 51 個のうち未使用 26 個。中継の research レーンに、番地を絞らない eth_getLogs（topics[0] に 26 個、2,000 ブロックずつ）を直接流した。窓は 12-04 19:51 UTC（Ethereum 26559000 の時刻）の前後。
- 窓：ethereum 26555000〜26563000（4 本中 3 本が「log range 2000 needs more than 40 chunks of 25」で断られ、読めたのは 1 本＝**大半は未確認**）、base 66115797〜66119397、arbitrum 530192461〜530220461、optimism 160405759〜160409359（3 つは全部読めた。各 約 2 時間）。

| チェーン | 印 | 契約 | 窓の件数 | 受領書（tools/rpc_quick.py）で見た中身 | 判定 |
|---|---|---|---|---|---|
| base | AutoCompounded(address,uint256,uint256,uint256,uint256,uint256,address,address) | 0x0bf485bd7ebb82e282f72e7d14822c680e3f7bec | 4 | 0xf5c43afe38433c479c89f5bf4cdfb01f759b9cf948b9e299999d747d9123a2d7：送り主 0x83681c14770b44361e21faf91d8325423365ea5c が関数 0xe6daaf9c。取り分 0.00000596 WETH＋0.00003 USDC は**契約に残り、送り主には何も入らない**。ガス 0.00000225 ETH | まねない（運営の係・取り分は契約へ・1 件 1 セント未満） |
| arbitrum | 同じ | 0x9d97c76102e72883cd25fa60e0f4143516d5b6db | 6 | 0xb7878eef914641eefc3127ead57d8382d36e646409628b60165ea0cb7f822671：同じ送り主 0x83681c14…・同じ関数。契約に +0.0000505 WETH＋0.0059 USDC | まねない（同じ） |
| base・arbitrum・optimism | 同じ | 0xc5d8fa6439a5a8caa4ab24025751255296f1551a・0xb43a613f0dd19af1cb1f5d03d8e8e5af04d9f0a1・0x3c0fd0b42aa46f03f6cf5e305ed9b2ce402847ef | 各 1 | LP の持ち主が NFT を預けた取引（safeTransferFrom 0xb88d4fde）の中で出た印 | まねない（利用者の操作） |
| arbitrum | Bought(address,address,uint256,uint256) | 0x28201c152dc5b69a86fa54fcfd21bca4c0eff3ba | 6 | 0x2214222ea90af9507e168bedf61cfc11e1c8297aa17ab05e9d07962edbdaf1a9：0x44ff20cf… → 0x182ab881c3b5dc39c1f415e07be4e9bd1c32a02f（0x7d54a921）。契約が持つ Aave の預かり証 3 種と USDC 1.54 を出して組み替える。送り主の増えは 0 | まねない（自分の持ち高の組み替え） |
| base・arbitrum | 同じ | 0x63dfa7c09dc2ff4030d6b8dc2ce6262bf898c8a4 | 1・2 | 0x481d7770a5238a83285234057b713671efac80fe9d0955cbac3e43fe4a5009b4：送り主が 10.22（6 桁）を払い、別のトークン 4,981 が発行される | まねない（買い物） |
| optimism | 同じ | 0x5d4d4007a4c6336550ddaa2a7c0d5e7972eebd16・0xe28e2c8d240dd5ebd0adcab86fbd79df7a052034 | 5・3 | 0xf72b19eb7a6f8fa60e79706aab081eba4b4600135deb91e174f4445b9d2b60b5：Aave の flashLoanSimple を使う利用者の持ち高の組み替え（送り主の預かり証が減るだけ）。0x2fe9b5afa0bf6141ea3ac5033a0fd108f3702199425e7402960a641c36ef2369：39.0（6 桁）を払って別のトークンを買う | まねない |
| ethereum | 同じ | 0xcdf832d2c11da16055bb6c6145cf38edd7233767（10、ノートにあり）・0xd7852e139a7097e119623de0751ae53a61efb442（5、ノートにあり）・0x35bb522b102326ea3f1141661df4626c87000e3e（2） | 17 | 0xf4c60d1514ba54326e0811e24891a52fc2d7cfa790a7e61b593bae5d958da58d：Aave の flashLoanSimple で USDT 500 を USDC に替える利用者の組み替え | まねない |
| ethereum | RewardPaid(address,address,uint256)・Compounded(address,uint256,uint256) | 0xec60cd4a…（9）・0xb1f13143…（4）・0xbfd58449…（3）ほか 各 1〜2 | 27 | 読んでいない（名前は預けた人への報酬の払い出しと複利。件数が少ない） | 未確認 |

- **清算の名前 16 個（Gearbox の LiquidateCreditAccount・Abracadabra の LogLiquidation・Notional・Angle・Synthetix・Kill ほか）は、4 チェーンの読めた窓で 0 件。**

## 結論
係の報酬に見えた AutoCompounded は、運営の送り主 1 者（0x83681c14…）が呼び、取り分は契約に入る形で、12-23 に閉じた Revert Compoundor（呼んだ人の報酬率 0）と同じ結果。Bought は全部、利用者の売買・組み替え。作る候補 0。Ethereum の窓は 4 分の 3 が未確認のまま（番地なしの広い読みは中継が断る）。

## 作らなかった理由も残す：Abracadabra（arbitrum 0xc89958b0…、値下がりの日だけ 10 件・1 件 約 2 ドル）
見張るには借り手の一覧が要るが、古い Cauldron は一覧を持たず、LogBorrow を約 5 億ブロックさかのぼる必要がある（中継は 1 回 2,000〜4,000 ブロック）。保留のまま。
