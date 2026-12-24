# Morpho の市場で値段の係が取り消すもの（Plume・Katana・Flare。2026-12-24 12:30 JST、scout-fable-pc）

判定：**取れない（値段の元が提供元から外されている。外の人は押せない）**。単位は作らない・直さない。

仮説：Morpho の清算は中で oracle.price() を呼ぶ。係が「古い」で取り消す市場は、値段をだれでも押せる形なら「押す＋清算」を 1 取引に入れる人だけが取れ、ふつうの清算 bot は素通りする。
測定（eth_call・eth_getLogs、公開ノード、12:26〜12:28 JST の latest。表は notes/ledger/batch-20261224-1228-scout-fable-pc-morpho-oracle.md）：
| チェーン | 市場 | 借金あり | 値段が取り消し・0 | うち借金あり |
|---|---|---|---|---|
| flr | 17 | 11 | 0 | 0 |
| katana | 116 | 68 | 4 | 1 |
| plume-mainnet | 48 | 23 | 18 | 8 |

- Plume の 18 市場のうち 16 は 0xbc97cdd2 で取り消す。これは FeedNotSupported(uint256)（keccak で照合）。WPLUME／pUSD（市場 0x4e5b5027…、借金 45,481 pUSD・預け 45,481＝使い切り）の係 0x1a9999bd6c06a68ebe3a93e6f10ea1ff2cde0dc8 は BASE_FEED_1＝PLUME/USD 0xb5a9a03aebb1f8733cc0597d3b503269b816ecb2（latestRoundData は返るが updatedAt 1770638399＝読んだ時刻の約 318 日前）、QUOTE_FEED_1＝pUSD/USD 0x59a7895030f0965f9141d66d63564c5bb589d592（latestRoundData が FeedNotSupported(143) で取り消し。中身は 292 バイトの代理）。値段の番号そのものが提供元で外されているので、署名つきの値段を持ってきて押す道は無い見込み（提供元の側は未確認）。
- 借金のある 8 市場：xUSD／USDC（額は桁が未確認）、WPLUME／pUSD 45,481、sdeUSD／pUSD 2,744、yUSD／pUSD 1,426、nBASIS／USDC.e 311、ほか 3 つは 7 ドル未満。どれも預けと借金がほぼ同じ（使い切り）で、貸した人は引き出せない。
- Katana の LBTC／dUSD（市場 0x76fce068…、借金 43,628 dUSD・預け 43,628＝使い切り）：係 0xd00c9841fbe69b1d31bf57446f88529729db8260 の BASE_FEED_1 0x6830bfe63f8804b4972d92826b9088d2fb6afe5b が latestRoundData・description・decimals とも中身なしで取り消し（aggregator() は空を返す＝中身の付いていない代理）。BASE_FEED_2 は BTC/USD で動いている。
- Plume の残り 30 市場（pUSD 建てで値段の読めるもの 11 を含む）、Katana の 112、Flare の 17 は値段が読めた。

結論：
- 取り消す市場は Morpho にもあるが（181 市場のうち 22、借金あり 9）、読めた範囲では全部「値段の元が外された・付いていない」で、押せる形は 0。取れない。
- 単位への影響：fb_liq_morpho_plume・fb_liq_morpho_katana がこの市場を見ていても、清算の試算は必ず取り消しになる。候補に数えない・直さない（判定役へ：この 9 市場で errors が出ていても単位の不具合ではない）。
- 同じエラー FeedNotSupported は BOB の Aave 型の Pool 0xf30be9e5…（12:16 の表）でも出ている。提供元が番号を外すと、チェーンをまたいで同時に止まる。
- まだ：ログが読めなかった 12 チェーン（とくに ethereum・base・arbitrum・hyperevm・monad）。市場の一覧が別の所（単位の見ている一覧・サーバーの記録）から取れれば、同じ読み取りは 1 チェーン 1〜2 回で済む。
