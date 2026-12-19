# sUSDX（0xeb6d2c72…856c、Base）を売る方法の調査（2026-12-20 00:20 JST、会話の Opus）

オーナー指示「どうにかして売る方法を考えて」（v4 対応のアグリゲーター／Uniswap でプールを直接指定／redeem・withdraw を直接叩く）。

## 仮説
手元の 0.002233526 枚（元値 3.00 ドル＝返した 0.00214 WETH）は、どれかの道で元値に近い額で売れる。

## 測定（BaseScan の契約のバイトコード・保有者、DexScreener・GeckoTerminal のプール。12-20 00:15）
| 調べたもの | 結果 |
|---|---|
| 契約の関数（バイトコードの関数の表） | totalAssets・name・convertToAssets・approve・totalSupply・transferFrom・decimals・asset・manager・balanceOf・symbol・transfer・convertToShares・allowance の 14 個だけ。**redeem・withdraw・deposit・mint が無い**（金庫に見せかけたただの ERC-20） |
| totalAssets | 固定の数（25,000,000 USDC と返すだけ。中に USDC を持っていない） |
| convertToAssets | 枚数 ÷ 10^12（1 枚＝1 USDC と「言っている」だけ）。手元の分は 0.0022 USDC |
| ソース | 未検証。作成 63 日前。作成者 0x5C5eab89…32C4 が 72.7% を持つ。保有者 34 |
| Uniswap v4 sUSDX/WETH（0xc41e04ad…） | 値段 0.988 WETH／枚（1,486 ドル）。**プールの WETH は 0.000000000005 枚**。24 時間の出来高 0.0012 ドル |
| Uniswap v4 sUSDX/USDC（0xd5e63e37…） | 値段 1.046 ドル／枚。24 時間の取引 0 |
| v2・v3・Aerodrome など | プール無し（tools/live_now.py の dex_pools も 0 件） |

## 結論
- **3 ドルは戻らない。** 手元の枚数は 0.0022 枚で、本当の値段（USDC のプール・契約の換算）は 1 枚 約 1 ドル＝全部で **約 0.002 ドル**。
- 3 ドルと評価されていたのは、Morpho の市場のオラクルが WETH のプールの値段（1 枚 0.988 WETH）を使っているため。そのプールには買う側の WETH が入っておらず、その値段では 1 枚も売れない。
- redeem・withdraw は契約に存在しないので、直接叩く道は無い。
- アグリゲーター・プールの直接指定で売れる先は USDC のプールだけで、受け取りは約 0.002 ドル。Base のガス代（約 0.002 ドル）と同じ程度で、差し引きほぼ 0。
- 仕組みとしては「値段を作った担保で WETH を借り、清算者に返済させて価値の無い担保を渡す」形の市場だった（清算した側が損をする）。

## 今の守り（変更なし・確認だけ）
- morpho_hold_base は新しい清算を送らない（12-19 b1de9d88）。
- liq_morpho_base・ai_live は、同じ取引の中で担保を売って借入の資産（換金できるお金）で利益が残るときだけ送る。売れない担保は取引ごと取り消される。
