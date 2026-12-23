# まだ使っていなかった清算・競売の印 37 個で 12-05 を見直す：Linea の Davos（DUSD）が出た。いまは空（2026-12-23 20:55 JST、scout-pc）

仮説：Maker 型の競売（Kick・Take）など、依頼で一度も使っていない印で値下がりの日を読むと、ノートに無い市場が出る。
測定：37 個の印を 12-05 の約 10 時間で公開ノードに聞いた（tools/rpc_quick.py、番地は絞らない）。最後まで読めたのは 30 チェーン（berachain・celo・ethereum（2,911 ブロック）・frax・gnosis・hyperevm・ink・linea・manta・mantle・metis・optimism・sonic・abstract・anubi・aurora・bob・boba・core・doma・hdx・hemi・imx・kub・mode・plasma・scroll・shape・tempo-presto・zkcro）。avalanche・eni・monad・plume は一部だけ。
arbitrum・base・bsc は公開ノードで聞かず、polygon・unichain・ronin・soneium・okb・pharos・cro・sei・arc・etlk・rsk・somnia は断られた＝**未確認**。前の 11 チェーンと avalanche・monad は依頼 scout-20261223-2055-newsig-* の答え待ち。

| 出たもの | 測った数字 | 判定 |
|---|---|---|
| **linea の Davos（DUSD、Maker 型）の担保の競売** 競売 0x091cf574dd7b2edefa1e823a92a98fc6bda5946e、台帳 vat 0x9032bda78d8fce219fb0e95b69e54047921bb816 | 競売 13 番の 1 件を 1 者（0x4d396974c5813159c704e96acdada21eb01005ed）が 4 回に分けて買った（ブロック 32,792,688〜32,798,067）。1 回目は 1 USDC で 28.99 DUSD を買い、16.01 DUSD を払って担保を売り 差し引き +13.40 USDC。2〜4 回目は手持ちの 10.01・10.01・5.30 DUSD を払って +9.07・+9.06・+4.76 USDC。ガスは 4 回で 0.000262 ETH。**DUSD は市場で約 3.4 セント**なので、担保がほぼ丸ごと取り分になった | 競売は 5,379 ブロックの間 開いたままだった（ほかに買う人なし）。ただし 1 度きり：いま借金は 0（ilk MVT_weETH の Art＝0、debt＝vice）。**まねない（もう無い）** |
| 同じ Davos のほかのチェーン | polygon：debt＝vice＝30,158＝生きた借金 0。ethereum（vat 0x1c539e755a1bdabb168aa9ad60b31548991981f9）：ankrETH の借金 約 666 DUSD に担保 1.091 ankrETH、1 人なら約 916 ドル／ankrETH まで下がらないと割れない（計算値）。ほかに sfrxETH 約 320・wstETH 約 59 DUSD は担保の量が未確認。bsc（vat 0x2304ce6b42d505141a286b7382d4d515950b1890）：ankrBNB 約 56 DUSD に担保 0.785 | まねない（残りの担保は全チェーンで約 1 万ドル。ethereum・bsc は割れるまで遠い）。arbitrum・optimism・mode の借金は未確認（担保は DefiLlama で合わせて約 620 ドル） |
| ethereum 0xa9ddc8833a7eecbcfd48f6cba17c521099683615 の清算（印 0x325947e8…、名前の分からない ETH 建ての貸し） | 約 9,500 ブロックに 3 件。報酬とみられる値は 0.0016・0.0008・0.0008 ETH、送り主 0x89842c05036cb75728577f7fe3f9a8c1e35681d3 の残高は 1 件ごとに −0.0205・−0.0094・−0.0085 ETH | まねない（赤字。運営側の係とみられる。同じ中身は 1〜100 ブロック前では無関係の番地からも本人からも通らない） |
| LiquidationExecuted の印：ethereum 0x43d7e877dfa4bc9c65964dd32e30529af1502a9a・0xf87c2f3c4126f64df992c91c7fb508bf19f23dc2、mantle 0xd252e70338fd9db01ba6f50a5de14f605ef88bae、optimism 0x94e2a8ff7064c51bb769ced1716d8802502067fe、sonic 0x8e674ea50cf57396306bd4577a331c6a5486853a | 市場ではなく、清算する側の契約が自分で出す印。optimism の 1 件 0xa719ad51a86a745882b9f44d39d9ec96bfc86e3fb2e4e5017a4fca04fedd0bcd は +7.21 USDT、sonic の 1 件は +0.13 USDC | まねない（Aave 型。前から見ている市場） |
| ethereum の Sky の競売 7 契約 | どれも vat は 0x35d1b3f3d7966a1dfe207aa4514c12a259a0492b＝Sky | 閉じてある（earners/2026-12-23-ethereum-sky-clipper-kick-take） |
| ethereum の USDD（Maker 型、3,537 万ドル） | 12-05〜08 の 2 万ブロックに Kick・Take は 0 件（出たのは Sky だけ） | 取れない（動きなし）。bsc の USDD（1,900 万ドル）は未確認（依頼の答え待ち） |
| mantle の INIT Capital（149 万ドル、core 0x972bcb0284cca0152527c4f70f8f689852bcafc5） | 12-05 からの約 10.5 万ブロックに清算 0 件（実装のコードに印があることは確かめた） | 取れない（動きなし） |
| ethereum の ChickenBonds（bLUSD、147 万ドル、0x57619fe9c539f890b19c61812226f9703ce37137） | 引き換えの値段 1.5186 LUSD、手数料 0。市場で買う値段は 100 LUSD3CRV で 58.57 bLUSD＝約 1.78 ドル | 差なし（買う値段のほうが高い）。まねない |

結論：**作る候補は 0**。DUSD の回は「借金のステーブルが 1 ドルでない」軸の 2 例目（1 例目は optimism の MAI）で、数時間あいていても 1 件 約 36 ドルで終わり、いまは中身が無い。
前の値・後の値：依頼で使った清算の印に Maker 型の Kick・Take は 0 個 → この回で 37 個足した。

## 残っていた長さを「黒字かどうか」で見直す（21:00）
- Davos（Linea）：4 回の買いは、どれも受領書で黒字（払った DUSD は約 3.4 セント／枚、受け取りは 1 回 4.76〜14.40 USDC、ガスは 1 回 0.00005〜0.00008 ETH）。2〜4 回目は始まりから 1,600・3,222・5,379 ブロック後で、その時点でも黒字の残りがあった。間のブロックを 1 つずつ売値と並べてはいない（未測定）。
- Stader の SD の貸し出し（ethereum 0xed6ee5049f643289ad52411e9adec698d04a9602、名前も番地もノートに無かった）：貸し出し中 約 640 万 SD、清算の線 70・上乗せ 10（設定の値）。直近 3 万ブロックのうち読めた 1.6 万ブロックにイベント 0 件＝保留（動きなし。残りは未確認）。

## 使った印（次の回は使わなくてよい）
- `0x05e309fd6ce72f2ab888a20056bb4210df08daed86f21f95053deb19964d86b1` Take(uint256,uint256,uint256,uint256,uint256,uint256,address)
- `0x7c5bfdc0a5e8192f6cd4972f382cec69116862fb62e6abff8003874c58e064b8` Kick(uint256,uint256,uint256,uint256,address,address,uint256)
- `0x6df71caf4cddb1620bcf376243248e0077da98913d65a7e9315bc9984e5fff72` Liquidate(uint256,address,address,uint256)
- `0x1e3eba1cbec4c4c5b488a8ebbc0c920fbca1d9d3b1bed492f3168a9c8d4e9ffe` AccountLiquidated(address,address,int256[4])
- `0x0678d01a4d4354dc7b249ea5bc59dcd8ce288bfb79e3522e80134a85807f35a2` ForcedExercised(address,address,uint256,int256)
- `0x187332c5d58db73641e4cf18a17e85e2ee6d193bedb6ad3f2dd1e3f25d5c7859` Liquidation(uint256,uint128,uint128,uint128,uint128,uint128,uint8)
- `0x7aaf5d67e873585df26945cf3094afeb822437733914812cd68c79bbd9a6a0a1` Liquidation(uint256,uint128,uint128,uint128,uint128,uint128,uint128,uint8)
- `0xc0bd8fc9d78f593dd07bf4ff1540ca9b0a803874ffbc2417fff088c9b26507d2` Liquidated(bytes32,bytes32,bytes32,uint256,uint256,uint256,uint256)
- `0x09c223cfcd8c93e245f558f5f8de755fc0930fd9bc257441155ef5d54a170e0f` Liquidated(address,uint256,uint256)
- `0xacd74f5a0eb0d086de0eebe2d1e70d5742838c88cb2cf492fc201d39e056f7e0` Liquidated(address,address)
- `0x6adc799a5c373a92091aa960fdfdef74c73ad4719d54d5498bb91bacc6288605` Liquidated(bytes32,address,uint256)
- `0x325947e8f207a003ed0c45f9ab4b05cca0e05cd2bed7065872e16d5ee247f72c` Liquidation(address,address,address,uint256,uint256,uint256)
- `0xc70fd1eb40d7ae44a5425c09dece5a023b47277356e005b6caef1600cfc7334e` Liquidation(address,address,uint256,uint256,uint256,uint256)
- `0xc2b0f6c4e6c1444507599253b22e251809df620b18cf41612d6bca5a89e92e3e` Liquidation(uint256,address,uint256,uint256)
- `0xd73fc00fc279f9f57de943cf4634aa34d0e80334491c38f247cf51d19602a70f` Liquidation(uint256,address,uint256)
- `0x519231a6c644d0029aa21dcc158d0536f7d452cd99a60fd5fe39c9148643efc0` Liquidation(bytes32,address,uint256,uint256)
- `0x385faac62e36e04554cd60315fc6716eaf7fc15bba95b3790f4b351dfa10bad8` PositionLiquidated(bytes32,address,uint256)
- `0xa9ae24adea380a0aaa5f1e18bfe4427ac76c27d30a0159971c13f930c4d4e5a3` PositionLiquidated(uint256,address)
- `0x8e29a560326e3b18ad798cb9738c130fd273b288f9c6083ace1b6e63f314697b` PositionLiquidated(address,address)
- `0x5b30ef4fbf784379d847501c6107c858f5f6a1a5dc4c8e3dbd828babdf988d77` LiquidatePosition(address,address,uint256)
- `0xc2201e75440faf42d28a61ac711f1b4d9693e6a9f9fbfb15922779777f5f7aaa` LiquidatePosition(address,uint256,uint256)
- `0xa971b70ae67de3479db73603a35ca700d23bc71cc278d91e5eab13e781dea890` VaultLiquidated(uint256,address,uint256)
- `0x85f837e9a8f4209c5d6729c62bbb02144f3904e1e039b7d444110dd96003d626` VaultLiquidated(address,address,uint256)
- `0xcab88a55906c5830a49dddd8b31d115294a5e6c4210f25fe140530a39c51dc74` LoanLiquidated(bytes32,address,uint256)
- `0x13f630e8eb348c74f92bba1f814c3a5bd77e2f865e232437455722af3e2380cd` AuctionTaken(uint256,address,uint256,uint256)
- `0xf050ce102f046eac2f8c3b0d8e8f6b04b0e0270393658211bb673cf5b1572f97` AuctionBought(uint256,address,uint256,uint256)
- `0xe35c0f0841f1eeb22eb754e20fabcdfd5955bb702c9251185e526361f18e1e86` AuctionFilled(uint256,address,uint256,uint256)
- `0x730f2240d495ac23326a84377b898e338b57feddb6bba95ae0dfa2612ded8bca` AuctionBid(uint256,address,uint256,uint256)
- `0x4ad895767f152051c283a7d1c12339cd4c85e464e2ab90cbaddaabd51dfc49d6` TroveLiquidated(uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256)
- `0xf1e6d524378b639ba9c4819443328f5fc93fc1c53cd0a19e1841742bc825e807` LiquidateAccount(address,address,address,uint256,uint256)
- `0x175b0459512b85fa9bd3a33e6bfe9cf66447f5f375c2e57bcbe7df6829a703b5` AccountLiquidated(address,address,uint256,uint256)
- `0xb45e156992a4fbdcc0ac5b35d795eaabed404816fd7b53363a18a5da1ae16a69` AccountLiquidated(address,address,uint256)
- `0x5772495ff38db37961af2f38c81161db3c5c307b306c1674190b65813fa6e8a5` UserLiquidated(address,address,uint256)
- `0x9459a8332762f885ecd10e55595000d48ad3d31187a66259d38102deadc2d629` CollateralLiquidated(address,address,address,uint256,uint256)
- `0x6d3fed3a61f45cd8e1a6360f6d9cd10e11f89e88ee16c1fd6e1e4005e81ea6e0` CollateralLiquidated(address,address,uint256,uint256)
- `0x0a1ab946a52550552de2f4895469329360eb24786092fc373075c98a82a1d846` LiquidationExecuted(address,address,address,uint256,uint256)
- `0xc9dcb1d7f0d52821b284b4463f1e7d007013995f479848c0e09b0cda170fccd0` LiquidationExecuted(uint256,address,uint256,uint256)
