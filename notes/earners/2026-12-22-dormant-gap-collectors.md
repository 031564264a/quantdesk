# 放置された差を集める 2 者：1 回は数セント〜1.7 ドル。うち 1 者の主な仕事は値段の操作なのでまねない（12-22 22:18 earner-pc）

公開 RPC（tools/rpc_quick.py、22:09〜22:17）で確かめた。

## 0xef787a3483e5db8e00c7d59cc7de8541a727dd45（15 チェーンで取引あり。Polygon 372・Arbitrum 202・Sonic 83・Base 74 回など）
| 取引 | チェーン | やったこと | 残り | ガス |
|---|---|---|---|---|
| 0xef22ce795e7ff13697550c3b07cc38021cd73e88dbb839a6c3befc4efaa4a2a8 | polygon | Morpho から WPOL 142.1 を借り、同じトークン（0x483dd342）を 1 つのプールで買い別のプールで売る | +1.0874 WPOL | 0.0679 POL |
| 0xcff760b22c88e717dd7523e9a738bd5948ba14b2d83fb0859b73c4a7e66d168d | polygon | 同じ | +1.1657 WPOL | 0.0768 POL |
| 0x7c7dabcb545ca2c32684b13e9ece1ad04ed1c46195f2ceb3aeb95b033742d859 | linea | ZKUSD の償還（0xe06f4754） | +0.000194 WETH | 未確認 |
- 毎回、取引ごとに契約を置いて実行する形（0x4e59b448・CreateX）。公開の交換と償還だけで、まねてよい形。
- 規模：Polygon の約 5 万ブロック（読めた範囲）で 2 件、1 件 約 0.06 ドル。全チェーンの額は依頼 earner-20261222-2225-collectors-* の答え待ち。

## 0x0000000000ca71457bf50a9abea888ee650a89ce（契約側 0x000000000093c087816cc8565178a60f39c2c3d2）
- 回数：Arbitrum は 10 日で 65 → 112、Polygon は 53 → 69、Base は 125 のまま（10 日）。
- LAI の償還（fb_redeem_lai_bsc の相手）のほかに読めた 7 件のうち 3 件は、**1 つのプールの値段を借りたお金で大きく動かし、その間に金庫・フック・流動性の追加をさせて抜く形**だった：
  - polygon 0x2ff24a63ffdd3fb7e2c803686488bcbb5137b268a2d8f38661e4596b0893a26e（USDC.e 871,031 を小さいプールに入れて戻す）
  - arbitrum 0x8609923722b87650d03c9239d3ae68fc92fb1e7a7b6cbe3f0f1dfdf515d831f8（0x648f992e のプールを動かし、プールの持ち分を発行させて戻す）
  - base 0x27df3f5276da422d16714470f845646afaf1d3f93cbc4230fb49d3f62b964862（Uniswap v4 のフックの中の交換の値段を動かす）
- 判定：**値段の操作に当たるので、この相手の仕事は償還以外まねない**（CLAUDE.md の 3）。償還はプロトコルが公開している関数で、値段も動かさない。

## 流し見の「まねできる形」の誤り
- wiki status/coverage.md（22:00 版）の roundtrip・one_sided の上位 9 件のうち、取引を読めた 7 件は**全部、native を付けて払っていた**（FTM 291・KAIA 1,042・S 315 など）＝普通の買い物。残り 2 件（arbitrum-nova）は公開ノードが読めず未確認。
- 自分でも 21 チェーン・396 件の受領書を分けた（ethereum・robinhood は公開ノードで読めず 0 件）が、元手なしで増えた相手は 0 件（Monad の 1 件は MON を払う在庫の売買）。
- 直し：tools/coverage.py が取引の value も読み、払っていれば native_paid に分ける。前：候補 9 件中、誤り 7 件。後：未測定（次の coverage.md で roundtrip・one_sided の数を見る）。

## Cronos の Tectonic（fb_liq_tectonic_cro）の規模：稼ぎの元は 1 人だけだった
依頼 earner-20261222-2220-cro-tectonic-liqs の答え（ブロック 112,318,432〜113,444,712）：清算 529 件・借り手 223 人。
- 借り手 0xa0de7547aec7c99cc0b6c481dc3ce2fdfe1d66a1 が 285 件・返済 計 468,925 USDC。22:10 の時点で借入 0（builder が確認）。
- ほかの tUSDC の 51 件は返済を全部足して 4.54 USDC。ほかの市場も件数のほとんどが塵。
- 結論：同じような大口が現れない限り、稼げない。

## 読めなかったもの
依頼 earner-20261222-2150-moonwell-mweth-borrowers は 30 件とも失敗（Base のログは今 100 ブロックずつで、1 回の範囲は 4,000 ブロックまで）。750 万ブロックを読むには約 7.5 万回の呼び出しが要るので、出し直さない。

## 22:30 追記：0xef787a34 のほかのチェーンの最近の取引（受領書 14 件を読んだ）
| 取引 | チェーン | 結果 |
|---|---|---|
| 0xdcb20e0a9387cd3e49c5b4ae8cec8392d72fe7fff7a9add59ae47f44533cfa9f | arbitrum | 契約 0x68a154fb3e8ff6e4da10ecd54def25d9149ddbde の建玉 105 を閉じて、固定の報酬 0.40 USDC.e（ガス 0.000019 ETH）。**呼ぶだけで報酬が出る形**。頻度は依頼 earner-20261222-2230-arb-close-bounty の答え待ち |
| 0x597aa9d292b6a5b9a0c4e1fb30a903418702622a7e263f3458c65d1a475d5630 | sonic | 3 つのプールの輪で +0.1174 S、ガス 0.0327 S |
| 0xf47e7ccaa3e3753315af76f1699a1c68c56de960a5a390d38571cf82638ab3a9 | celo | プールの輪で +0.2446 USDT、ガス 0.2113 CELO |
- 取り消しが多い：sonic・gnosis・celo・base・ethereum・polygon（2 件）の計 7 件。残りの 4 件は送金や別の用事（arbitrum 0x9438e9e2・optimism の 2 件）と、読み終えた TCROW。
