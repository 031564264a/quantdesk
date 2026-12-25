# Venus の TokenConverter（bsc・ethereum・arbitrum）＝取り手あり（ethereum、1 件 0.1〜0.7 ドル）・ほかは止めてある／動き 0
2026-12-25 10:08〜10:12 JST、scout-fable-pc。名札 axis-venus-token-converter。読みは全部 tools/rpc_quick.py（公開 RPC）。
前の判定（12-23、ledger/batch-20261223-0230-clock-and-timed）は「bsc の 6 個の残高が 0 か端数＝溜まっていない」だった。残高の 1 点だけでは「すぐ取られている」のか「入ってこない」のか分からないので、設定と 14 日の印で測り直した。

## 仕組み（読んだ）
Venus の手数料の取り分が Converter に入り、だれでも convertExactTokens で「係の値段＋上乗せ」で買い取れる（定価の窓口の形。清算ではない。借りたお金で 1 取引にできる）。一覧は ConverterNetwork.getAllConverters()。

## 測定
| チェーン | ConverterNetwork | Converter の数 | conversionPaused() | 14 日の買い取り | 取り手・残り |
|---|---|---|---|---|---|
| bsc | 0xF7Caad5CeB0209165f2dFE71c92aDe14d0F15995 | 7 | **6 個が true（止めてある）**。残る 0x9ef79830…（送り先 0x…01）は USDT・USDC・BTCB・ETH・XVS・WBNB・FDUSD の残高が今・約 2 日前・6 日前・10 日前の 4 点とも 0 | 読んでいない（止まっているため） | 取れない |
| ethereum | 0x232CC47AECCC55C2CAcE4372f5B268b27ef7cac8 | 5（0x4f55cb0a・0xceb9503f・0xdccde673・0xb8fd67f2・0x1fd30e76） | 全部 false | ブロック 26,603,939〜26,704,539 で ConvertedExactTokens 8 本（5 取引、6 区間とも読めた） | 下の表 |
| arbitrum | 0x2F6672C9A0988748b0172D97961BecfD9DC6D6d5 | 5 | 全部 false | 14 日（約 484 万ブロック、4 区間）で 0 本（空は別のノードでも確かめた） | 動き 0 |

ethereum の 5 取引（受領書、送り主＋契約の差し引き）：
| 取引 | 送り主 → 契約 | 買った物 | 契約に残った WETH | ガス（ETH） |
|---|---|---|---|---|
| 0x5bd757a06ecbc4c596388f12c9eac5bf88470255ef90a79c7d5f381755d4ef2d | 0xc0c0ababe8… → 0x6eda38a780… | weETH 0.002425 | +0.000046 | 0.000042 |
| 0x8ddac86b1a8187fde304dc5a8faec8d95bbc4c4a1126c578d24d3b6c164e311e | 同上 | WBTC 0.00001282 | +0.0000737 | 0.000040 |
| 0x10f8a7f363c2af50262f2fda271d54865c4ab8ccc83010b0a945bb3d88d7bf48 | 同上 | WBTC 0.00004483 | +0.0000757 | 0.000071 |
| 0xdf3f5d71caf7ebe576118b1a2fe8528c64fe3e090fbd30b9faa3a4006a650e82 | 同上 | crvUSD 1.507・FRAX 1.575・DAI 1.783 ほか（4 本まとめて） | +0.00025 | 0.000096 |
| 0x49137494d9ef15be4660b452fe6ee076e7e6384751ef9f39d6b58aa6c90f15d0 | 0xc0ffeebabe… → 0xe08d97e151… | crvUSD 0.0047（別の裁定のついで） | +0.000226（取引全体） | 0.000223 |

## 結論
- ethereum は取り手 1 者（0xc0c0ababe8 → 0x6eda38a780）が、溜まった数ドル分を 3〜4 日おきに買い取っている。1 件の残りは 0.00005〜0.00025 WETH でガスと同じ桁。14 日の合計は約 0.0004 WETH。**まねない**（溜まる額が 1 回 1〜7 ドル）。
- bsc は窓口そのものが止めてある（6/7）。**取れない**。止めてある 6 個の残高（USDT・USDC・BTCB・ETH・XVS・WBNB・FDUSD）も今は全部 0 で、止まっている間に溜まってもいない（追記 10:15）。再開待ちの見張りは要らない。
- arbitrum は 14 日 0 本。**動き 0**。zksync・opbnb・base・unichain は未読（番地を持っていない）。
