判定ごとの組数：深掘り候補 1、値段待ち（未知トークンが増える） 4、値段待ち（swap） 13、まねない（増えない） 6、まねない（公開の入口の利用者） 5

仕分けた取引 45 件（答え 8 件）、送り主×呼び出し先 29 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | optimism | 0x06375bb1 | 0xabceebcc | 5 | loop_pos5 | WETH+2.546e-07 | 4.11e-08 | 0x03800000 | 0x155e533894de02b6… |
| 値段待ち（未知トークンが増える） | avalanche | 0xe75834ee | 0xe1e76758 | 1 | loop_pos1 | - | 0.00943 | 0xb0000000 | 0x432d50da6ac61fef… |
| 値段待ち（未知トークンが増える） | avalanche | 0xe0a87b61 | 0xe1e76758 | 1 | loop_pos1 | - | 0.00586 | 0xb0000000 | 0x5141d55131211622… |
| 値段待ち（swap） | base | 0xed7404ac | 0xc64a4b14 | 3 | swap3 | USDC+490.4 WETH-0.3216 | 5.86e-06 | 0xcffe3ba0 | 0x332036faeacccd39… |
| 値段待ち（swap） | base | 0x60da62f7 | 0xc64a4b14 | 2 | swap2 | USDT+452 WETH-0.2961 | 6.62e-06 | 0xcffe3ba0 | 0x84ffad69018d107e… |
| 値段待ち（swap） | base | 0xbb572ed5 | 0xc64a4b14 | 2 | swap2 | USDC+407.6 WETH-0.2673 | 7.03e-06 | 0xcffe3ba0 | 0xaad9429fce99dfa7… |
| 値段待ち（swap） | ethereum | 0x5ef7146a | 0xc93c6a8a | 1 | swap1 | USDT+1e-06 WETH-4.963e-09 | 0.000631 | 0x6a761202 | 0xd67d31d571d84878… |
| 値段待ち（swap） | mantle | 0x655cdce9 | 0x5628a59d | 3 | swap3 | - | 0.0389 | 0x414bf389 | 0x4eb9fcfa934902f7… |
| 値段待ち（未知トークンが増える） | metis | 0x988df094 | 0xba4fe5f2 | 2 | loop_pos2 | - | 0 | 0xa3ba2e12 | 0x4dde8131c5836a03… |
| 値段待ち（swap） | optimism | 0xf621c9e6 | 0x9ee35bf1 | 2 | swap2 | USDC+3.395 | 7.96e-08 | 0xa026383e | 0x0db91961bacdde09… |
| 値段待ち（swap） | optimism | 0x1b824b73 | 0x98374401 | 2 | swap2 | USDC+838.7 WETH-0.5495 | 4.65e-06 | 0x49c36c07 | 0x359959d42b07a2df… |
| 値段待ち（swap） | optimism | 0x110e7618 | 0xb1bf82fc | 1 | swap1 | USDC+499.4 | 5.26e-06 | 0x00000000 | 0x2a76dcecb0cd9ae9… |
| 値段待ち（swap） | optimism | 0x115b45b7 | 0xb1bf82fc | 1 | swap1 | USDC+799 WETH-0.5237 | 6.39e-05 | 0x00000000 | 0x2ce596fca17d0e78… |
| 値段待ち（swap） | optimism | 0x2c516057 | 0x022929cc | 1 | swap1 | USDC+46.82 WETH-0.03072 | 3.96e-07 | 0x0652372b | 0x4ed958ac26dba1d4… |
| 値段待ち（swap） | optimism | 0xdcd7ddf3 | 0x6c250e34 | 1 | swap1 | USDC+81.67 WETH-0.05356 | 3.24e-06 | 0xff693db0 | 0x503d70a7c75c71fe… |
| 値段待ち（swap） | optimism | 0xb9e5a55b | 0x7e3cd74c | 1 | swap1 | USDC+55.26 WETH-0.03627 | 2.42e-07 | 0xa1ca231d | 0xfc10baa179b66321… |
| 値段待ち（未知トークンが増える） | sonic | 0xbd6b8bbd | 0xf2478812 | 1 | loop_pos1 | - | 0.0768 | 0xa66113c8 | 0x6b38b770acdcc6e2… |
| 値段待ち（swap） | zksync | 0xb143f6ca | 0x508381b4 | 3 | swap3 | - | 3.34e-05 | 0x67bf9bac | 0x21f90482b6283738… |
| まねない（増えない） | avalanche | 0x7126ce88 | 0x501fc87d | 1 | flat1 | - | 0.0081 | 0x11060000 | 0x7dba8d4010985d6b… |
| まねない（増えない） | optimism | 0xca791ff1 | 0x70fbad54 | 2 | loop_pos2 | USDC+0.001613 WETH+8.476e-07 | 1.53e-06 | 0x4400099c | 0x14e8c14c0e746133… |
| まねない（公開の入口の利用者） | optimism | 0xe0c6c57a | 0x551c92e9 | 1 | loop_pos1 | WETH+8.215e-09 | 5.23e-09 | 0x00000000 | 0x112dfe649d58348f… |
| まねない（増えない） | optimism | 0x1442511b | 0x1ef354f8 | 1 | flat1 | - | 6.49e-07 | 0x61fe21c0 | 0x12c9320cc630d1f6… |
| まねない（増えない） | optimism | 0xed746297 | 0xf8f14c42 | 1 | flat1 | - | 1.23e-08 | 0x15479b28 | 0x2702de5f8829cfe3… |
| まねない（公開の入口の利用者） | optimism | 0x004ae746 | 0x551c92e9 | 1 | loop_pos1 | WETH+1.29e-07 | 1.9e-08 | 0x00000000 | 0x315cf8ca692f0e50… |
| まねない（増えない） | optimism | 0x161e2844 | 0x70fbad54 | 1 | loop_pos1 | USDC+0.001515 | 7.83e-07 | 0x4400099c | 0x4c764b0fe876db2a… |
| まねない（増えない） | optimism | 0xa14381dc | 0xf8f14c42 | 1 | flat1 | - | 1.8e-08 | 0x15479b28 | 0x5d000b8b4873f96a… |
| まねない（公開の入口の利用者） | optimism | 0x7bd3e670 | 0x551c92e9 | 1 | loop_pos1 | WETH+7.317e-08 | 1.23e-08 | 0x00000000 | 0x8c529b2611bafb50… |
| まねない（公開の入口の利用者） | optimism | 0xa4452b65 | 0x551c92e9 | 1 | loop_pos1 | USDC+0.000181 | 1.78e-08 | 0x00000000 | 0xd75e67761f7c9a25… |
| まねない（公開の入口の利用者） | optimism | 0x60fc9481 | 0x551c92e9 | 1 | loop_pos1 | WETH+1.83e-08 | 6.37e-09 | 0x00000000 | 0xfe374813cb45e3df… |

## 読み（scout-fable-api 10:13 JST）
- 深掘り候補 1 組（optimism 0x06375bb1 → 0xabceebcc、輪 5 回）は残り WETH +2.546e-07（5 回の合計、ガス 4.11e-08 ETH）で 1 回 0.001 ドルに届かない。まねない（小さい）。
- 「値段待ち（swap）」13 組は片側の交換（WETH を出して USDC を受け取る等）で、稼ぎではない。metis 0x988df094 は前の回に確かめた「ガスの値段 0 の清算」（まねない）。
- research の単位からの 45 件で、受領書でプラスと言える相手は 0。
