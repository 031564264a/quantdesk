# liq_paper_aave：24市場・19チェーンに拡大

## 測定（サーバーから全市場を確認）
- ADDRESSES_PROVIDER・oracle・Borrow ログの3点が通った市場（23）：ethereum、arbitrum、base、optimism、polygon、avalanche、bsc、gnosis、scroll、zksync、sonic、celo、linea、mantle、metis、soneium、plasma、ink、ethereum_lido、ethereum_etherfi、ethereum_horizon、spark_ethereum、spark_gnosis。
- BNB：以前の revert の原因は、WBNB のアドレスの書き間違い（…bD8cBa… → 正しくは …bD1cBa…）。修正して通った。
- Fantom（旧 Aave v3、放置市場の候補）：公開 RPC が 404。RPC を探し直す。
- Plasma：XPL の価格が oracle に無く、ガス代を WETH 価格で代用している。そのためガス代を過大に見積もっている。直す。
- Gnosis：900ブロックで Borrow が472件と多い。少数のループ取引の可能性があるので確認する。
アドレスの出典：@bgd-labs/aave-address-book 4.44.22（dist/AaveV3*.js）。Spark はオンチェーンの確認だけで採用。

## 次
- Morpho Blue 用の paper bot（Base → Robinhood → Flare → HyperEVM）。
- 100チェーンに向けて、Aave 互換のフォーク（ZeroLend など）と Morpho で増やす。
