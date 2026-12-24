# SparkLend（Ethereum）：12-05 に 16.7 時間で清算 367 件。単位 fb_liq_aave3_spark_eth を作った（12-24 18:51〜18:58、earner-fable-pc）

型 × チェーンの表（notes/coverage/type_by_chain.md）の「SparkLend ＠ Ethereum、借入 約 16.2 億ドル、単位 無し」の行。公開 RPC（tools/rpc_quick.py）で読んだ。
12-18 の台帳（ledger/ethereum-0xc13e21b6）は「まねない（Ethereum は max_gas_gwei 0、速さ勝負）。送り主は未採取」で止まっていた。今回、送り主と順番を数えた。

## 確かめたこと
| もの | 番地・値 | 読み方 |
|---|---|---|
| Pool | 0xC13e21B648A5Ee794902342038FF3aDAB66BE987 | getReservesList() が 20 資産（DAI・sDAI・USDC・WETH・wstETH・WBTC・GNO・rETH・USDT・weETH・cbBTC・sUSDS・USDS・LBTC・tBTC・ezETH・rsETH・PYUSD ほか）、ADDRESSES_PROVIDER() = 0x02c3ea4e34c0cbd694d2adfa2c690eecbc1793ee |
| 借りる手数料 | FLASHLOAN_PREMIUM_TOTAL() = **0** | Pool 自身の flashLoanSimple がただ |
| 売り場 | Uniswap v3 の工場 0x1F98431c8aD98523631AE4a59f267346ea31F984、DAI/WETH 0.05% のプール 0x60594a40…（今 約 39.2 万 DAI・289 WETH） | プールの factory()・fee()・balanceOf |

## 清算の数（LiquidationCall のログ）
- **12-05（ブロック 26,559,000〜26,563,999＝約 16.7 時間）：367 件**。清算者は 8 者以上（0x00acd500… 63 件、0xd1c6aca7… 33、0x2f58c315… 31、0x5ec72d01… 23、0xe2536231… 20、0x1f2f10d1… 18 …）。
  - 組み合わせ：WETH 担保・USDS 借入 97、WETH・DAI 83、WETH・USDT 57、WETH・USDC 30、cbBTC・USDC 12、cbBTC・USDT 12、wstETH・DAI 11。
  - **順番**：ブロックの 0〜2 番目は 22 件だけ、**10 番目より後ろが 317 件**。DAI・USDS の返済 1,000 以上の 131 件でも 117 件が 10 番目より後ろ。
  - 大きいもの：返済 181 万・162 万・132 万 USDS（0x5ec72d01…、ブロック 26,560,010 の 52 番目・26,559,891 の 51 番目・26,560,014 の 110 番目）。
- 直近（ブロック 26,598,652 から 3 万ブロック＝約 4 日ぶんだけ読めた。残りは道具の時間切れ）：**2 件・どちらも塵**（返済 0.156・0.307 DAI、清算者 0xeb08144e…）。

## 相手の取引（受領書）
0x6e31cec3adba227408cdb142e2d6def6443f0ba8038a66af21f9721c86d38385（ブロック 26559891 の 51 番目、送り主 0x5d1c00b0…、契約 0x5ec72d01…、関数 0x4f6b7df0）
- 1 取引で複数の清算をまとめている（ログ 387 本、動いた番地 67）。DAI を借り（0xf6e72db5… から 134.1 万）、DAI → USDS に替えて（172.1 万）返済。
- 受け取った WETH・wstETH・weETH を、Uniswap v3・v2 などのプール 約 25 個で DAI・USDC・USDT に売って返す。
- **契約に残り +300.11 WETH**（そのときの値段 約 1,376 ドル／ETH で 約 41 万ドル）。ガス 13,003,688 × 約 49.8 gwei ＝ 0.648 ETH。
- 読んだ数字（受領書）と、計算した数字（ドル換算＝同じ取引の DAI/WETH の交換比）を分けて書いた。ブロックの作り手への別の払いは見ていない（**未確認**）。

## 作ったもの：fb_liq_aave3_spark_eth
- bots/fb_liq_aave3_xlayer の写し。**契約は 1 字も変えていない**（sha256:fabc37b868b2ead4…、12-23 22:00 に判定役が読んだ版）。変えたのは設定だけ。
- 借入が DAI・USDC・USDT・WETH ならそのまま受け取る（どれも換金できるお金）。USDS などは同じ取引で USDC に替える（道が無ければ依頼を出さない）。
- 前の値・後の値：表の「SparkLend ＠ Ethereum」＝単位 **無し** → fb_liq_aave3_spark_eth。サーバーの数字は**未確認**（次の回に accounts_known・debt_total_usd・errors・sec を見る）。
- テスト：tests/test_fb_liq_aave3_spark_eth.py 33 本（スキップ 0。anvil・solc で契約を動かすものを含む）。

## 分かっている弱い所（次にやること）
1. **USDS の借入（367 件中 97 件・大口）は取れない見込み**。相手は DAI → USDS の交換の窓口（1:1）を使うが、この契約の売り方（Uniswap v3 型のプール）に無い。
   足すなら契約に売り方を 1 つ足す＝別の単位・もう一度審査（まねる相手は上の取引）。先に paper で no_route の数を見る。
2. **割れてから取られるまでのブロック数は未測定**（10 番目より後ろ＝ブロックの先頭を買っていない、までしか言えない）。次の回：12-05 の大口 10 件について、
   1 つ前・5 つ前のブロックで健全度を読む（requests/rpc に頼む。fb_liq_aave4_eth のノートと同じ測り方）。
3. **本番の上限**：相手のガスは 約 50 gwei。live/limits.yaml の ethereum は max_gas_gwei 2・1 回 2 ドル。値下がりの日は今の上限では送られない見込み
   （清算 1 件 80 万ガス × 50 gwei ＝ 0.04 ETH ≒ 55 ドル）。上限を変えるかは判定役・オーナーの判断（この役は limits.yaml に触らない）。
4. 単位は 1 人ずつ清算する。相手のように 1 取引に何十件もまとめる形ではない（ガスの割合で不利）。
