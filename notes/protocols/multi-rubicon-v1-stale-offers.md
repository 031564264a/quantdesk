# Rubicon v1 の置きっぱなしの注文（optimism・arbitrum、2026-12-25 20:44 JST、scout-fable-pc）

## 仮説
Rubicon v1 は Maker の MatchingMarket 型で、注文が契約の中に残る。板はもう使われていないが契約は止まっていない。3〜5 年前の注文が市場の値段をまたいでいれば、だれでも buy(id, 量) で埋めて DEX で売れる（元手なし・1 取引で取り消せる）。

## 測定（tools/scout_batch_rubicon.py。eth_call だけ：last_offer_id・getFeeBPS・stopped・getBestOffer・getOfferCount・offers・getWorseOffer）
- optimism 0x7a512d3609211e719737E82c7bb7271eC05Da70d：last_offer_id 2,124,529、手数料 2bp、stopped 0、buyEnabled 1。9 通貨 72 向きのうち注文があるのは 15 向き。
- arbitrum 0xC715a30FDe987637A082Cf5F19C74648b67f2db8：last_offer_id 6,357、手数料 2bp、stopped 0。7 通貨 42 向きのうち 3 向き。
- ETH は約 1,583 ドル（同じ時間の CoW の約定 0x0e0a7d98…：0.006506 WETH ⇔ 10.3 USDT から）。

| チェーン | 向き | 本数 | 中身 | 今またいでいるか |
|---|---|---|---|---|
| optimism | WETH を売る（USDC.e・USDC・DAI・USDT） | 7・1・2・1 | 最良でも 1 ETH＝4,000〜45,000 ドルの売り値（0.03〜0.09 WETH） | いいえ |
| optimism | USDC.e で WETH を買う | 28（合計 210 USDC.e） | 買い値 1,000 ドル（25 USDC.e）・857 ドル（56）・100 ドル以下 | いいえ（ETH が 1,000 ドルを割ると開く。額は 25〜56 ドル） |
| optimism | DAI で WETH を買う | 6（合計 1,532 DAI） | 買い値 501 ドル（233 DAI）・500 ドル（290）・13 ドル（1,008） | いいえ |
| optimism | USDT で WBTC を買う | 1 | 543.78 USDT で 0.1826 WBTC（1 BTC＝2,978 ドル） | いいえ |
| arbitrum | USDC.e で WBTC を買う（id 4208、置いて 1,246 日、持ち主 0x3296e3b6） | 1 | **2,322.40 USDC.e で 0.11 WBTC（1 BTC＝21,113 ドル）** | いいえ（BTC の値段は読んでいない＝**未確認**。ETH 1,583 ドルから見て上にあるとみられる） |
| arbitrum | USDC で WETH を買う（id 6331） | 1 | 104.2 USDC で 0.1097 WETH（950 ドル） | いいえ |
| 両方 | OP・SNX・ステーブルどうし | 各 1〜5 | 0〜600 ドル。売り値は市場の数倍 | いいえ |

## 結論
- **まねない（今は取れる注文 0）。** 残っている注文は全部、市場から 4 割以上離れた指値。またいだ注文はとうに埋められている。
- 材料として残す：arbitrum の id 4208（BTC が 21,113 ドルを割ると 0.11 WBTC を 2,322 USDC.e で買ってくれる）と optimism の ETH 1,000 ドル・500 ドルの買い注文。値下がりの日に開く形で、開いた時の残りは「2,322 − 0.11 × BTC の値段」。板を見ている取り手がいるかは**未確認**（過去にまたいだ時の約定を読んでいない）。
- 見ていないもの：base の Rubicon（番地が分からない）、上の 9 通貨・7 通貨の外の組。

## 追記（2026-12-25 20:48）：板を触った人
- arbitrum の板の全部のログ（番地つき・印なし）を末尾 536,574,346 から 2,000,000 ブロック × 12（12/12 区間）読んで **0 件**。値下がりの日（12-05）を含む期間に、注文を置いた人も埋めた人もいない。
- optimism は 100,000 ブロック × 12 のうち 1 区間しか読めず（0 件）、**未確認**。

## 追記（2026-12-25 20:53）：BTC の値段と、同じ型のもとの板（Oasis）
- BTC は 50,271.86 ドル（arbitrum の Chainlink BTC/USD 0x6ce18586… の latestAnswer）。id 4208 の買い値 21,113 ドルまで **−58%**。開けば残りは 2,322 − 0.11 × 値段（20,000 ドルなら 約 122 ドル）。
- Maker の MatchingMarket（Oasis）の ethereum の 2 つ（0x794e6e91…・0x39755357…）は isClosed 1（close_time 2021-02・2020-02）＝ buy できない。PulseChain の写しも同じ値。
- 0x5e3e0548…（last_offer_id 87、close の関数なし）は ethereum 5 向き・pls 3 向きに 2,150 日前の注文が残るが、どれも市場の 50〜2,000 倍の指値＝またいでいない。
