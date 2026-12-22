# 報酬のイベントの名前から逆に探す：5 契約が見つかり、どれも残りはほぼ 0（2026-12-23 05:32 JST、earner-pc）

## 仮説
呼んだ人に報酬を払う契約は、KeeperPaid・Incentivization のような名前のイベントを出す。名前の印だけで全チェーンのログを探せば、台帳にも流し見にも無い仕組みが見つかる。

## 測定（公開 RPC。40 個の名前を 1 本の eth_getLogs にまとめる。tools/scout_batch_reward_names.py）
読めた区間：ethereum 14／14（1,000 ブロックずつ）、gnosis 9／9、optimism 19／22、arbitrum 10／22、base 8／22、polygon 6／22、avalanche 6／20、**bsc 0／20**。

| チェーン | 契約 | 何をしているか | 測った数字 | 判定 |
|---|---|---|---|---|
| arbitrum | 0xd1a0060ba708bc4bcd3da6c37efa8dedf015fb70（Beanstalk、関数 gm 0x64ee4b80） | 1 時間に 1 回の締め。報酬は 1 秒に 1% ずつ増える | 4 時間続けて 0x355909c30e68b79479f79b8c3ba848ce66989a02 が毎時 116〜117 秒後に取る＝**誰でも取れる時間が約 2 分ある**。報酬 3.17 BEAN は売り場の中身の比で 約 0.155 ドル、ガス 0.0000964 ETH＝0.143 ドル。残り 約 0.01 ドル | まねない（待つのは損得が合うまで待っているため。BEAN の値段かガスが 2 倍以上動いたら見直す） |
| ethereum | 0x4316f36f6081c10da1cb4ecb7bee82997d326084（NFT の買い付けの代行。何の計画かは未確認） | 買い付けを進めた人にガス代＋少しを native で払う | 約 2 日で 69 取引・80 回・8 者以上。受領書 28 件の合計は受け取り 0.00639 ETH、ガス 0.00529 ETH＝残り 0.0011 ETH（1 件 約 0.06 ドル）。同じブロックに何者も並ぶ | まねない |
| ethereum | 0x805befce3546948f64418d939fbf8bf57a9152da | 呼ぶと 40 トークン（0xff6bdb2cc116791c5c0163979b8bdf225ddd95e4）が出る | 0x7a80de9ef010f3a22bcd69e293296b1cd526ce8c が 8 回とも取る。売ると 0.0243 USDC、ガス 0.0000158 ETH＝0.023 ドル | まねない |
| ethereum | 0x5824850d8a6e46a473445a5af214c7ebd46c5ecb（Olympus の Heart） | 前に閉じたもの | 6 回 | 閉じたまま |
| base | 0xd1a0d188e861ed9d15773a2f3574a2e94134ba8f（Pinto） | 前に閉じたもの | 1 回 | 閉じたまま |

- 証拠の取引：arbitrum 0xa3c28cf47e6ce014ecdd39b37ae9f5340d043f265aacad99e5460f5ad4824aeb・0xf964dac2b945af861b3f462cb729637c4c307fc4e9076ce829be463d05febc2e、ethereum 0x2b77245d598aef60de90bbea03e350556c7dd9341a83b9a818bfd7b136fd84fe・0x19a3267f561da67912ff0ce870f3e01b53ae77789c76ce621bb2bca8f3bc074c

## 結論
- 探し方は効く（知っている 2 件も拾えたので、印の計算は正しい）。見つかったものは作らない。
- 名前は推測なので、0 件でも「無い」とは言えない。bsc は 1 区間も読めていない。
- 残り：19 チェーン・15 万ブロックずつを依頼した。次の回に `python tools/scout_batch_reward_names.py read <答え>` で読む。

## 追記（05:35）：競売・期限切れの名前（42 個）でも探した
読めた区間：ethereum 28／28（約 3.9 日）、gnosis 20／20、mantle 20／20、base 20／22、optimism 18／22、polygon 8／22、arbitrum 6／22、avalanche 6／22。gnosis・mantle・base・arbitrum・avalanche は 0 件。ethereum は 40 契約あまり。

| 契約（ethereum） | 何をしているか | 測った数字 | 判定 |
|---|---|---|---|
| 0xb45ad160634c528cc3d2926d9807104fa3157305・0x933cbe81313d9dd523df6dc9b899a7af8ba073e3（Inverse の sDOLA・DBR の売り出し。DOLA を払って DBR を受け取る） | 時間とともに DBR が溜まり、市場より安くなった所で誰でも買える | 3.9 日で 160 件・136 件。主な相手 0x4a645ac8ae6be4cc7b6fd704dc9930889555819a（送り主 0x8e886afa48c74afedd7a44e7e7dad85dfe619341）が 102・93 件。受領書 5 件で残り 0.075〜0.277 DOLA、ガス 0.000043〜0.000146 ETH（0.06〜0.22 ドル）＝1 件 約 0.01〜0.06 ドル | まねない（損得の境目で取られている。1 日 約 1 ドル以下とみる＝推定） |
| 0x7cac7f6be1f74d00d874bbacb98b531fa889d613・0x6f80a22a57c7f0257094ea8d426af3f747defbc7（同じ形の売り出し。中身は未確認） | 同上 | 41 件・18 件。0xc0c0ababe80d8f2664d953cfb2c8e664b4d29b3d の 1 件は残り 0.00016 WETH・ガス 0.000137 ETH | まねない |
| 0xf41b389e0c1950dc0b16c9498eae77131cc08a56（Gondi の差し押さえ） | 貸し手が担保の NFT を引き取る | 16 件、読んだ 4 件とも送り主は別々で ERC20 の出入り 0 | まねない（貸し手本人のものとみる） |
| AuctionKicked を出す 0x73b2962d ほか 約 25 契約（Yearn の Auction と同じ形） | 前に閉じたもの | — | 閉じたまま |
| polygon 0xe3df997cad0476954196fdfe94a9bc090365cad9 | 溜まったトークンの競売 | 1 件 +0.029 USDT、ガス 0.21 POL | まねない |

証拠の取引：0xcb56d125cd8b6d5aa12e30e87a38fc02dbf992913f357b8438c748b0b0b0f9a7・0x61c472511778a5aa7dc8793016b2fa3432c7f8fa5e8b51034dc317dd3695e769・0x178ee64cceabbc1195ad2ba93428f37357289d41abfc2800b39c8353b678158c
NFT の日ごとの競売（AuctionCreated・AuctionSettled、Nouns の形）は、買った物が換金できないので見ない。
18 チェーンの依頼は earner-20261223-0535-auction-names-*。

## 追記（05:56）：3 組目の名前（30 個。LiquidatorRewarded・PositionLiquidated・Compounded・Poked など）
読めた区間：ethereum 22／24（2,000 ブロックずつ）、base 22／22（1,000 ずつ）、optimism 22／22、arbitrum 6／22。

| チェーン | 契約 | 測った数字 | 判定 |
|---|---|---|---|
| base | 0x3db771b933ac5d824a2411866f1a395dbb026528（Harvest） | イベント 30 件だが取引は 2 本（1 時間に 1 本）。0xcb567e26837d027f59ca0babec5e76e1517d116f が +0.0216・+0.0207 USDC、ガス 約 0.006 ドル。Harvest の受け取り主は相手の契約 0x6cf972c4abcf28036448049abac1c7c9bc59a8f9 | まねない（自分の預け入れの利息の回収とみる。1 日 約 0.4 ドル） |
| base | 0x0e0b9d9c467eb1ff1286cad675fc887ad2712b78（Poked） | 読んだ 1 件は呼んだ人の受け取り 0、ガス 0.0000028 ETH | まねない |
| ethereum | 0x6af2052495963cd8100a418bf0387f8d8248aacc（Poked、12 件） | 相手は 0x559cedf0・0x7a80de9e など。読んだ 1 件は ERC20 の受け取り 0・ガス 0.0000627 ETH。native の受け取りは未確認 | 保留 |
| ethereum | Compounded を出す 0x11f7d74d62b7cdfa94408a183b0aab9d25de76e1・0xbfd58449d3b5ead47a02514f222361f6968f07b2 ほか 8 契約 | 約 4.4 万ブロックで計 100 件超。イベントの 1 つ目の番地は 0x96e5912b と 0xe952eab9 の 2 つだけ | 未確認（公開ノードに受領書が無い。依頼 earner-20261223-0556-compounded-ethereum） |
