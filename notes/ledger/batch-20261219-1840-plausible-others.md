| 判定 | チェーン | 送り主 | 呼び出し先 | 証拠 | 答え | 種類 | 差し引き（安定・WETH） | 他に増えた | ガス(native) | 関数 | ノートの手口・主張 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ink | 0xd6690bbe | 0xd95b9a5f | 1 | 1 | loop_pos1 | - | 0xd95b9a5f | 5.7e-08 | 0xcd6e13f7 | DEX Swap 送信者（V2/V3 Swap ログ→receipt の Tra 96 回 100233.8835$ |
| 深掘り候補 | ink | 0xee48400c | 0x0606fc63 | 1 | 1 | loop_pos1 | - | 0x0606fc63 | 1.3e-08 | 0xcd6e13f7 | DEX Swap 送信者（V2/V3 Swap ログ→receipt の Tra 96 回 1970.4037$ |
| 深掘り候補 | sonic | 0x1a7c82c5 | 0x966de179 | 2 | 2 | loop_pos2 | - | 0x29219dd4 | 0.12 | 0x8dc39d96 | swap(selector 0x8dc39d96)（呼び出し先 0x966de1 2 回 0.3139$ |
| 深掘り候補 | sonic | 0x4c3c2632 | 0x41c08497 | 3 | 3 | loop_pos3 | - | 0x0555e30d | 0.17 | 0x29d05b8b | swap(selector 0x29d05b8b)（呼び出し先 0x41c084 3 回 0.0017$ |
| 深掘り候補 | sonic | 0xba122222 | 0xba122222 | 3 | 3 | flat1 loop_pos2 | - | 0x039e2fb6 | 0.13 | 0x00000000,0x5a71f66a,0x945bcec9 | bridged-asset-lag 型の観測: 同一 tx 内の wS/USDC 14 回 15.2153$ |
| 深掘り候補 | sonic | 0xbd6b8bbd | 0x50c42dea | 1 | 1 | loop_pos1 | - | 0x50c42dea | 0.058 | 0xa66113c8 | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 77 回 5.9311$ |
| 深掘り候補 | sonic | 0xdb0fa9fb | 0xddf26b42 | 1 | 1 | loop_pos1 | - | 0xddf26b42 | 0.015 | 0x67ffb66a | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 01 回 1.1382$ |
| 答え待ち | avalanche | 0x2356f9d1 | 0x00000000 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 217795.3279$ |
| 答え待ち | avalanche | 0x77d06c9e | 0xeb7e0191 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同プールに反対方向の Sw 294 回 11025.585$ |
| 答え待ち | avalanche | 0xb5caca56 | 0x5eba4592 | 3 | 0 | - | - | - | 0 |  | selector 0x49c36c07（呼び出し先 0x5eba45921354 180 回 -1.735015$ |
| 答え待ち | avalanche | 0xb80d90fc | 0xb44446b0 | 1 | 0 | - | - | - | 0 |  | bridged-asset-lag 型の Swap 送信者（0x0 からの mi 0 回 2.1577$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | avalanche | 0xe4572fab | 0x6131b5fa | 3 | 0 | - | - | - | 0 |  | selector 0xe21fd0e9（全取引の流し見で検出）（呼び出し先 0x 4 回 27.47$ |
| まねない見込み（公開の入口：plausible の送り主 2 人） | hyperevm | 0x026e5ff6 | 0x278d858f | 3 | 0 | - | - | - | 0 |  | selector 0xa00597a0（全取引の流し見で検出）（呼び出し先 0x 20 回 23.19$ |
| まねない見込み（公開の入口：plausible の送り主 2 人） | hyperevm | 0x1f37935f | 0x278d858f | 3 | 0 | - | - | - | 0 |  | selector 0xa00597a0（全取引の流し見で検出）（呼び出し先 0x 18 回 22.91$ |
| まねない見込み（公開の入口：plausible の送り主 5 人） | hyperevm | 0x2559f2c1 | 0xafbe3a3c | 3 | 0 | - | - | - | 0 |  | selector 0x00560000（全取引の流し見で検出）（呼び出し先 0x 22 回 1051.23$ |
| まねない見込み（公開の入口：plausible の送り主 5 人） | hyperevm | 0x6d1b9e61 | 0xafbe3a3c | 3 | 0 | - | - | - | 0 |  | selector 0x0000008f（全取引の流し見で検出）（呼び出し先 0x 7 回 2543.82$ |
| まねない見込み（公開の入口：plausible の送り主 5 人） | hyperevm | 0x814de89e | 0xafbe3a3c | 3 | 0 | - | - | - | 0 |  | selector 0x0000008f（全取引の流し見で検出）（呼び出し先 0x 3 回 830.35$ |
| まねない見込み（片方向の売買・値動き持ち） | hyperevm | 0x9e08da54 | 0x88d62543 | 1 | 1 | swap1 | - | 0x55555555 | 0.00053 | 0xe39dc95a | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（公開の入口：plausible の送り主 5 人） | hyperevm | 0xa19dca96 | 0xafbe3a3c | 2 | 0 | - | - | - | 0 |  | selector 0x0000008f（全取引の流し見で検出）（呼び出し先 0x 2 回 1705.49$ |
| まねない見込み（公開の入口：plausible の送り主 5 人） | hyperevm | 0xaef9f672 | 0xafbe3a3c | 2 | 0 | - | - | - | 0 |  | selector 0x0000008f（全取引の流し見で検出）（呼び出し先 0x 2 回 805.24$ |
| 答え待ち | hyperevm | 0xf95c27a5 | 0x00a89d7a | 1 | 0 | - | - | - | 0 |  | selector 0x69328dec（全取引の流し見で検出）（呼び出し先 0x 1 回 30.17$ |
| まねない見込み（片方向の売買・値動き持ち） | ink | 0x094176c8 | 0x177778f1 | 2 | 2 | swap2 | - | 0xe7e553cd | 3.4e-07 | 0x04e45aaf | Swap(V2/V3) ログ送信者のトークン純増×DefiLlama価格−送付ネ 2 回 0.468521$ |
| まねない見込み（片方向の売買・値動き持ち） | ink | 0x0b79d77b | 0x73e0c0d4 | 1 | 1 | swap1 | - | 0x0200c290,0x9e148c57 | 2.2e-07 | 0x34fcd5be | DEX Swap 送信者（V2/V3 Swap ログ→receipt の Tra 96 回 4.2699$ |
| まねない見込み（片方向の売買・値動き持ち） | ink | 0x2ba97829 | 0xe3431676 | 3 | 3 | swap3 | - | 0xe3431676 | 1.3e-06 | 0x3593564c | DEX Swap 送信者（V2/V3 Swap ログ→receipt の Tra 89 回 111.3243$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0x3795acf0 | 0x0b64ba23 | 1 | 1 | swap1 | - | 0x3aab2285 | 3.4e-05 | 0xad271fa3 | bridged-asset-lag: 0x0 mint のブリッジ資産を含む t 0 回 4524.1589$ |
| 答え待ち | linea | 0x3d23ea1b | 0x31a239f3 | 3 | 0 | - | - | - | 0 |  | selector 0x80500d20（全取引の流し見で検出）（呼び出し先 0x 3 回 287.08$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0x3e982097 | 0x0b64ba23 | 1 | 1 | swap1 | - | 0x3aab2285 | 1.9e-05 | 0xad271fa3 | bridged-asset-lag: 0x0 mint のブリッジ資産を含む t 0 回 8042.5961$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0x44d090cb | 0x44d090cb | 2 | 2 | swap2 | - | 0xe5d7c2a4 | 1.6e-05 | 0xee34c92e | swap/arb 系 tx の呼び出し先トークン正味増減（receipt の T 396 回 21.4019$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0x8e35ee64 | 0x44d090cb | 2 | 2 | swap2 | - | 0xe5d7c2a4 | 1.6e-05 | 0xee34c92e | Swap/LiquidationCall の receipt 観測（トークン純増 2 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0x975d81ae | 0x0b64ba23 | 1 | 1 | swap1 | - | 0x3aab2285 | 2.8e-05 | 0xad271fa3 | bridged-asset-lag: 0x0 mint のブリッジ資産を含む t 0 回 4682.7255$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | linea | 0x9c87bb37 | 0x6131b5fa | 1 | 1 | loop_pos1 | - | 0x17621186 | 3e-05 | 0xe21fd0e9 | DEX swap（Swap ログ複数）を同一 tx で実行。利益＝USDC/US 1 回 1.641113$ |
| 答え待ち | linea | 0xbf4ebea7 | 0xc47b8c00 | 1 | 0 | - | - | - | 0 |  | selector 0x69328dec（全取引の流し見で検出）（呼び出し先 0x 1 回 100.76$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0xc4ef1525 | 0x0b64ba23 | 1 | 1 | swap1 | - | 0x3aab2285 | 2.2e-05 | 0xad271fa3 | bridged-asset-lag: 0x0 mint のブリッジ資産を含む t 0 回 4598.9032$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0xf7888df0 | 0xc47b8c00 | 2 | 2 | swap2 | - | 0x17621186,0x374d7860 | 2e-05 | 0x617ba037,0xd7a08473 | selector 0x617ba037（送信者の ERC20 純増×llama  2 回 1.0397$ |
| 答え待ち | linea | 0xfb8e9b06 | 0x31a239f3 | 1 | 0 | - | - | - | 0 |  | selector 0x80500d20（全取引の流し見で検出）（呼び出し先 0x 1 回 284.31$ |
| まねない見込み（片方向の売買・値動き持ち） | linea | 0xffffc97b | 0x80e38291 | 2 | 2 | swap2 | - | 0x17621186 | 2.2e-05 | 0x2cc4081e | DEX swap（Swap ログ複数）を同一 tx で実行。利益＝USDC/US 5 回 541.565307$ |
| 答え待ち | monad | 0x9fb2e866 | 0x9c76e91b | 1 | 0 | - | - | - | 0 |  | selector 0x827d6bd8（全取引の流し見で検出）（呼び出し先 0x 1 回 396.51$ |
| まねない見込み（片方向の売買・値動き持ち） | plasma | 0x3f5eaf3e | 0x807f4e28 | 1 | 1 | swap1 | - | 0xb8ce59fc | 9.9e-07 | 0x04e45aaf | bridged-asset-lag: mint されたブリッジ資産を含む Swa 0 回 33.3931$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | scroll | 0x139b3295 | 0xf55bec9c | 1 | 1 | swap1 | - | 0xf55bec9c | 5.2e-06 | 0x2213bc0b | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 6.0242$ |
| まねない見込み（片方向の売買・値動き持ち） | scroll | 0x4eecdb70 | 0xa81f6c97 | 2 | 2 | swap2 | - | 0x53000000 | 3.5e-06 | 0xb61d27f6 | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 -1.1321$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | scroll | 0x676a1a4e | 0xf55bec9c | 1 | 1 | swap1 | - | 0xf55bec9c | 3.9e-06 | 0x2213bc0b | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 9.9835$ |
| まねない見込み（片方向の売買・値動き持ち） | scroll | 0x7ecae8a7 | 0xa81f6c97 | 1 | 1 | swap1 | - | 0x53000000 | 6.9e-07 | 0xb61d27f6 | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 -0.2253$ |
| まねない見込み（片方向の売買・値動き持ち） | scroll | 0x7eea69e7 | 0xa81f6c97 | 1 | 1 | swap1 | - | 0x53000000 | 1.6e-06 | 0xb61d27f6 | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 -0.5094$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | scroll | 0x98d5de07 | 0xf55bec9c | 1 | 1 | swap1 | - | 0xf55bec9c | 6.6e-06 | 0x2213bc0b | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 2.309$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | scroll | 0x9dded5cc | 0xf55bec9c | 1 | 1 | swap1 | - | 0xf55bec9c | 3.6e-06 | 0x2213bc0b | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 9.8856$ |
| まねない見込み（片方向の売買・値動き持ち） | scroll | 0x9f034ddd | 0xfc30937f | 3 | 3 | swap3 | - | 0x53000000 | 4.1e-06 | 0x2cc4081e,0x5ae401dc | bridged-asset-lag scout: 0x0 mint（ブリッジ資産 0 回 29.0258$ |
| まねない見込み（片方向の売買・値動き持ち） | scroll | 0xc4242174 | 0xa81f6c97 | 1 | 1 | swap1 | - | 0x53000000 | 7.7e-07 | 0xb61d27f6 | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 -0.2513$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | scroll | 0xc4f98090 | 0xf55bec9c | 1 | 1 | swap1 | - | 0xf55bec9c | 6e-06 | 0x2213bc0b | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 3.9731$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | scroll | 0xe891251e | 0xf55bec9c | 1 | 1 | swap1 | - | 0xf55bec9c | 3.8e-06 | 0x2213bc0b | DEX Swap 送信者（tx.from の ERC20 純増×DefiLlam 0 回 9.2473$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x0c56d614 | 0xe4ba0871 | 3 | 3 | swap3 | - | 0x039e2fb6,0x29219dd4 | 0.033 | 0xc67fe489,0xf59a7099 | swap(selector 0xc67fe489) を 0xe4ba08712c 60 回 -17.1242$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x18f64337 | 0xe5da20f1 | 1 | 1 | swap1 | - | 0xe5da20f1 | 0.012 | 0x61d4d5b3 | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 26 回 0.9874$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | sonic | 0x1ace35d5 | 0x6131b5fa | 3 | 3 | swap3 | - | 0xe51ee986 | 0.066 | 0xe21fd0e9 | selector 0xe21fd0e9（全取引の流し見で検出）（呼び出し先 0x 16 回 78.43$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | sonic | 0x1da29ca4 | 0x6131b5fa | 3 | 3 | loop_pos3 | - | 0xddf26b42 | 0.06 | 0xe21fd0e9 | swap(selector 0xe21fd0e9)（呼び出し先 0x6131b5 3 回 65.7674$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x1f52d79e | 0x1f52d79e | 1 | 1 | swap1 | - | 0x50c42dea | 0.01 | 0xb61d27f6 | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 0.3304$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x22c52dd7 | 0xbdabe5d6 | 2 | 2 | swap2 | - | 0x039e2fb6 | 0.015 | 0x09c5eabe | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 477 回 -0.0837$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x34327028 | 0x29219dd4 | 3 | 3 | swap3 | - | 0x79bbf450 | 0.19 | 0x07ed2379 | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 44 回 309.369$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | sonic | 0x3fa0b4ca | 0x6131b5fa | 2 | 2 | loop_pos2 | - | 0x6fb98978,0xddf26b42 | 0.034 | 0xe21fd0e9 | bridge mint 直後の同一 tx 内 DEX Swap（薄いプールで売っ 2 回 0.0$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x417e6fb7 | 0x039e2fb6 | 1 | 1 | swap1 | - | 0x039e2fb6 | 0.013 | 0x61d4d5b3 | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 77 回 13.1864$ |
| 保留 | sonic | 0x6098f91e | 0xcfd41df8 | 1 | 1 | flat1 | - | - | 0.025 | 0x00000000 | thin-pool backrun: pool 0xcfd41df89d060b 1 回 3.3086$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x63b7028a | 0x5543c617 | 3 | 3 | swap3 | - | 0x29219dd4 | 0.027 | 0xa026383e | swap(selector 0xa026383e) を 0x5543c6176f 16 回 -70.7349$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x6abc9355 | 0x6abc9355 | 3 | 3 | swap3 | - | 0x039e2fb6 | 0.082 | 0x2f139e4f | bridged-asset-lag 型の観測: 同一 tx 内の wS/USDC 27 回 62.3312$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x76aaff20 | 0x5543c617 | 1 | 1 | swap1 | - | 0x039e2fb6 | 0.007 | 0xc04b8d59 | executor two-sided net: wS/USDC.e Transf 42 回 34.0678$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | sonic | 0x7878b705 | 0x6131b5fa | 2 | 2 | swap2 | - | 0x9f0df779,0xe5da20f1 | 0.04 | 0xe21fd0e9 | bridge mint 直後の同一 tx 内 DEX Swap（薄いプールで売っ 2 回 0.0$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | sonic | 0x7d306f6a | 0x6131b5fa | 2 | 2 | pay1 loop_pos1 | - | 0x3333b971 | 0.046 | 0xe21fd0e9 | swap(selector 0xe21fd0e9)（呼び出し先 0x6131b5 2 回 27.6326$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0x84d0085a | 0x29219dd4 | 2 | 2 | swap2 | - | 0x50c42dea | 0.027 | 0xe21fd0e9 | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 91 回 64.7648$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0xbdabe5d6 | 0xbdabe5d6 | 3 | 3 | swap3 | - | 0x039e2fb6 | 0.023 | 0x09c5eabe | bridged-asset-lag 型の観測: 同一 tx 内の wS/USDC 45 回 14.953$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0xc2c99ac9 | 0x5543c617 | 1 | 1 | swap1 | - | 0x50c42dea | 0.017 | 0xa026383e | swap(selector 0xa026383e) を 0x5543c617…  6 回 19.4568$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | sonic | 0xd0d08887 | 0x6131b5fa | 2 | 2 | loop_pos1 swap1 | - | 0x29219dd4,0x50c42dea | 0.076 | 0xe21fd0e9 | repeat profitable sender (Swap V2/V3 / L 120 回 12044.020993$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0xd4d0c490 | 0xbdabe5d6 | 2 | 2 | swap2 | - | 0x039e2fb6,0x29219dd4 | 0.015 | 0x09c5eabe | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 477 回 -0.0832$ |
| まねない見込み（片方向の売買・値動き持ち） | sonic | 0xdc0773a6 | 0x29219dd4 | 2 | 2 | swap2 | - | 0x64445f0a | 0.099 | 0xe21fd0e9 | DEX Swap 送信者（Swap V2/V3 ログの router へ tx。 49 回 439.4986$ |
| まねない見込み（片方向の売買・値動き持ち） | unichain | 0xbd345f35 | 0x73855d06 | 2 | 1 | swap1 | - | 0x15d0e0c5 | 2.5e-07 | 0x5023b4df | repeat profitable sender (Swap V2/V3 / L 120 回 1008.042802$ |
| まねない見込み（片方向の売買・値動き持ち） | unichain | 0xc2107b85 | 0x5ba5d507 | 1 | 1 | swap1 | - | 0x15d0e0c5 | 9.8e-08 | 0x0000003f | bridged-asset-lag: 0x0 mint のブリッジ資産を含む t 41 回 -0.1942$ |
| まねない見込み（片方向の売買・値動き持ち） | zksync | 0x07ad4c34 | 0x2c81df4f | 2 | 2 | swap2 | - | 0x5a7d6b2f | 2.4e-05 | 0x8aa74f71 | Swap V2/V3 ログの tx 送信者。送信者の ERC20 正味増減×De 63 回 7.4491$ |
