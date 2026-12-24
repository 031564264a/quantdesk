# ethereum Fungify（Compound v2 型・NFT と通貨の貸し借り。2026-12-24 12:25 JST、scout-fable-pc）

判定：**取れない（値段を押せるのは係の許可を持つ人だけ。止まってから約 303 日）**。単位は作らない。

見つけ方：tools/scout_batch_staleoracle_survey.py --comp で、34 市場のうち 28 市場の getUnderlyingPrice が 0x19abf40e（StalePrice）で取り消し。調査の表の行は fungify（TVL 97,778 ドル）。名前も番地もノート・bots に無かった。

読んだもの（すべて eth_call、公開ノード、ブロック 26,697,515・時刻 1798082471 の前後）：
- Comptroller 0xf9c70750bf615de83fe7ff62d30c7faacd8f8ba0、値段の係 0x9b960808875000ac17dfae13b72bbdf69df6e7a7（priceFeeds(元の通貨) → latestRoundData の形）。
- 値段が読める 6 市場：fETH（借金 4.088 ETH・現金 34.05 ETH）、fUSDC（借金 50,573・現金 39,012）、fUSDT（借金 266,206・現金 9,995）、fDAI（現金 17.5）、fwstETH・fwBTC（ほぼ 0）。
- 取り消す 28 市場：NFT（PUNKS 借り 1 個、BAYC 3、MAYC 6、AZUKI 2、DOODLES 4、SAPS 2、HONEYCOMB 5 など）と USDe（借金 17.4）・sUSDe（19.1）・PANDORA（7.4）。
- BAYC の値段の元：0x335f0c780ad2b0b95e8c3d19d5834b0711896080（ETH/USD の Chainlink 0x5f4ec3df… と BAYC/ETH の 0xc74f1485daa11144babf21bf2e39652204e84490 を掛ける）。0xc74f1485… の latestRoundData は 6.074 ETH・updatedAt 1771890071（読んだ時刻の約 303 日前）。中身（実装 0xadf8b760b4646aa33a920babb9a35f621782dd5b）は rely・deny・wards の許可制で、持ち主は 0xb7240b2655d0b1aefab02c47447f74986c6acb3b。Pyth ではなく、外の人は押せない。
- USDe・PANDORA の値段の元（0xe6b04b0d…・0x899753ae…）は値を返すが updatedAt が 0。
- 最後に利息が付いたブロック：fUSDT 26,463,508・fUSDC 26,463,625（約 32 日前）、fETH・fUSDe・fPANDORA 24,078,065（約 1 年前）、fBAYC・fMAYC 23,041,198。

仮説・測定・結論：
- 仮説：取り消しの印が Pyth の StalePrice なので、「値段を押す＋清算」を 1 取引に入れれば、止まっている間に割れた借り手を取れる。
- 測定：印は同じでも値段の元は許可制の押し込みで、303 日止まっている。NFT・USDe・sUSDe・PANDORA に入っている口座は、健全度の計算ごと取り消しになり、清算も引き出しもできない。
- 結論：取れない。通貨だけの口座は今も普通に清算できるが、fUSDT の最後の動きが約 32 日前で、借り手の一覧は読んでいない（未確認）。USDT は借金 26.6 万に対して現金 1.0 万で、預けた人は引き出せない状態。
- 分かったこと：0x19abf40e は Pyth だけの印ではない（同じ名前のエラーを自前で出す係がある）。印だけで「押せる」と決めない。値段の元の updatedAt と、押す関数が許可制かを先に読む。

## 同じ表のほかの行（12:20 の表 batch-20261224-1220-scout-fable-pc-staleoracle-comp、Comptroller 37 個のうち取り消し・0 あり 15）
| チェーン | 行 | 読んだ中身 | 判定 |
|---|---|---|---|
| ethereum | wing-finance（TVL 143,787、Comptroller 0x2f9fa630…） | 18 市場とも Error("priceAddress is invalid")。fWBTC は借金 0.0227・現金 1.232 WBTC、最後の利息はブロック 26,264,712 | 取れない（値段の番地が外されている。外の人は直せない） |
| arbitrum | lodestar-v0（TVL 45,827、0x92a62f8c…） | 10 市場のうち 9 が取り消し。lDPX は借金 0.00043・現金 27.4 | 触らない（2022 年に悪用で止まった市場） |
| bsc | green-planet（TVL 1,463,855、0xf54f9e70…） | 30 市場のうち 1 つだけ取り消し、その市場の借金は 0 | 動いている（ほかの 29 市場は値段が読める。清算は台帳の側で見る） |
| ethereum | inverse-finance-frontier（TVL 14,667,633、0x4dcf7407…） | 24 市場のうち 1 つだけ取り消し、借金 0 | 動いている（同上） |
| bsc | peridot（TVL 298）・cashcow-finance（0） | 値段 0 が 8 市場／取り消し 1 市場 | 取れない（空に近い） |
| bsc・ethereum・polygon・iotex | fortube の 4 行（TVL 0） | 全市場が取り消し（関数名は同じだが作りが別） | 取れない（TVL 0。読み取りの形が合っていない） |
| ontology | wing-finance | 7 市場とも Error(string) | 取れない（未確認：中身。ethereum と同じ形の見込み） |
| fantom | fmoney（TVL 85）・iron-finance（0）、telos の eralend（35） | 一部〜全部が取り消し | 取れない（空に近い） |

残りの 22 個の Comptroller は全市場の値段が読めた。
