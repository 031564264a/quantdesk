# ethereum-0x97de57ec：Lybra V1（eUSD）の清算。池で eUSD を買って stETH に替える輪

（2026-12-25 16:25〜17:00 JST、earner-fable-pc。公開 RPC の eth_call・eth_simulateV1・受領書 1 件。全期間のログは依頼 earner-fable-20261225-1635-lybra1-logs-ethereum の答え待ち）

型 × チェーンの表の「Lybra V1 ＠ Ethereum」は、別物の単位（fb_redeem_*）の名前で埋まっていた。見る単位は無かった。

## 測った値（17:00 ごろ、Ethereum のブロック 約 26,705,800）
| 項目 | 値 |
|---|---|
| 契約 | 0x97de57ec338ab5d51557da3434828c5dbfada371（eUSD そのもの。コードあり） |
| 預かりの帳簿（totalDepositedEther） | 61.39 ETH。契約の stETH の残高は 142.33 枚（差 約 80.9 枚） |
| eUSD の発行（totalEUSDCirculation） | 88,059.7 枚。feeStored は 約 49,063 枚 |
| 割れの線 | badCollateralRate 150%・safeCollateralRate 160%。keeperRate 1%・redemptionFee 0.5% |
| 値段の元 | Chainlink の ETH/USD（1,571.08）。試算で確かめた（下） |
| eUSD の池 | Curve 0x880f2fb3704f1875361de6ee59629c6c6497a5e3（eUSD 1,303.8 枚・USDC 2,946.9）。USDC 20 → eUSD 16.069（1 枚 1.2446 ドル）、100 → 77.88（1.284）、500 → 327.8（1.525） |

## 実例（6 日前の 1 件。これが契約の最後の動き＝lastReportTime 1797630167）
- 0xf1da9d0d52ba6f15e59c6dc89e5b160cdfaca6400fd9d2a0d76ffdce428616db（ブロック 26659996、送り主 0x28e328e985bcb6112cb39cda8ca96f2ed33141a9 → 契約 0x7a80de9ef010f3a22bcd69e293296b1cd526ce8c、関数 0x0000c006）。
- 流れ：WETH 0.012995 → USDC 19.49 → 池で eUSD 15.608 → superLiquidation（借り手 0x9f551d9eca6e3faade610357adeb8d5822ee0fbe）で stETH 0.013007 → ETH。
- 手残り：WETH +0.0000999（約 0.157 ドル）、ガス 0.0000909 ETH（1,347,727 ガス・約 0.143 ドル）＝ **約 +0.014 ドル**。
- 取れた理由：その時 ETH が 約 1,500 ドルで、借り手の割合がちょうど 125% を下回った。superLiquidation は担保を割合どおりに渡すので、eUSD 1 枚が ETH の値段 ÷ 1,200 ドル分（その時 約 1.25 ドル）の stETH になる。池の値段（約 1.24 ドル）との差の分だけ取れる。

## いま同じことをするとどうなるか（試算。池の番地を eUSD の持ち主に見立てた eth_simulateV1）
- superLiquidation(借り手 0x9f55…, 0.0125 ETH)：取り消し「borrowers collateralRate should below 125%」。借り手は担保 0.659 ETH・借金 790.7 eUSD＝いま 130.9%。
- liquidation（ふつうの清算）：通る。eUSD 19.638 を払って stETH 0.01375（1.1 倍）＝ eUSD 1 枚が 約 1.10 ドル。池で買うと 1 枚 1.2446 ドルなので **赤字**。
- excessIncomeDistribution（余りの stETH 80.9 枚を eUSD で買う口）：取り消し「NA」。使えない。

## 判定：まねない
- 取れるのは「ETH が 約 1,493〜1,500 ドルの間にある時」だけ（1,500 で 125% を割り、1,493 より下では eUSD 1 枚の値打ちが池の値段 1.2446 を下回る）。幅は最大 0.43%、池から安く買える eUSD は 約 16〜20 枚＝ 1 回 約 0.1 ドル。
- 勝者の手残りは 1 件 約 0.014 ドル（ふるい (a) の 14 日 50 ドルに届かない）。6 日で 1 件。
- 清算を呼ぶ人への 1%（keeperRate）は、eUSD を預けた人（provider）の許しが要る。eUSD が 1.24 ドルで売れる今、1.10 ドル分の担保と替える provider がいる理由が無い。provider の有無はログの答えで見る。
- ほかの借り手の割れる値段（借金 88,060 枚・担保 61.39 ETH）は、ログの答え（Mint の印）から借り手の一覧を作って読む。池の eUSD が 1,304 枚しか無いので、全員が割れても買える量は小さい。

## 未確認
- 借り手の一覧・provider の一覧・過去の清算の回数と取り手（依頼の答え待ち）。
- 6 日前の ETH の値段 1,500 ドルは、同じ取引の両替（WETH 0.012995 ＝ USDC 19.49）から逆算した値。
- feeStored が発行の半分を超える理由は読んでいない。
