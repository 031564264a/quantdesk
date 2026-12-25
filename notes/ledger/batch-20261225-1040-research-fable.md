判定ごとの組数：深掘り候補 1、値段待ち（swap） 12、値段待ち（未知トークンが増える） 5、まねない（増えない） 14

仕分けた取引 47 件（答え 7 件）、送り主×呼び出し先 32 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ethereum | 0x4c521367 | 0x9008d19f | 2 | loop_pos2 | USDC+0.1603 WETH+0.0007139 | 0.000378 | 0x13d79a0b | 0x9382e1b84162fbd0… |
| 値段待ち（swap） | bsc | 0xb6ff6531 | 0xeba92478 | 1 | swap1 | USDT+30.11 | 4.96e-05 | 0x57be4867 | 0x057594ed3d908142… |
| 値段待ち（swap） | ethereum | 0x38e59dcc | 0x9008d19f | 2 | swap2 | USDC-7.636 USDT-17.05 WETH+0.01617 | 6.57e-05 | 0x13d79a0b | 0x175702b392d9807d… |
| 値段待ち（swap） | gnosis | 0x000d114a | 0x1afe4be1 | 1 | swap1 | WETH+0.006409 | 2.28e-05 | 0x680896ed | 0x4e9889bb687fd2cb… |
| 値段待ち（未知トークンが増える） | linea | 0x018fa222 | 0x8bc0399d | 2 | loop_pos2 | - | 0.00144 | 0x8e4e8e0c | 0x10970ea03fc60d8c… |
| 値段待ち（未知トークンが増える） | linea | 0xe5fbdcb6 | 0xbde7c585 | 2 | loop_pos2 | - | 6.49e-05 | 0x25d33898 | 0x42efff338abe12e7… |
| 値段待ち（未知トークンが増える） | linea | 0xfbca79b9 | 0x8bc0399d | 2 | loop_pos2 | - | 0.000293 | 0x8e4e8e0c | 0x4d36e1c4c5ebc870… |
| 値段待ち（swap） | linea | 0xffffc97b | 0x8be024b5 | 1 | swap1 | - | 7.01e-06 | 0xa026383e | 0x1db7bc9690c548c3… |
| 値段待ち（swap） | linea | 0xffffc97b | 0x80e38291 | 1 | swap1 | - | 8.82e-06 | 0x2cc4081e | 0x5d914d78a2987967… |
| 値段待ち（swap） | linea | 0x4065543e | 0x2abf4690 | 1 | swap1 | - | 3.23e-05 | 0x02751cec | 0x606427e47b2cf755… |
| 値段待ち（swap） | linea | 0x18ef6e6b | 0x2abf4690 | 1 | swap1 | - | 2.92e-05 | 0x02751cec | 0x7a7030441de4ca32… |
| 値段待ち（未知トークンが増える） | optimism | 0x869ccb57 | 0xde4de8e4 | 2 | loop_pos2 | - | 1.65e-06 | 0x41215c89 | 0x7b01b6e11510c42c… |
| 値段待ち（swap） | polygon | 0x62e977f2 | 0x25a4b842 | 3 | swap3 | - | 0.187 | 0xd286f3cf | 0x2f1e50d3b9068cdc… |
| 値段待ち（swap） | polygon | 0xc614e993 | 0x25a4b842 | 2 | flat1 swap1 | - | 0.161 | 0xd9f0f7f5 | 0x620b9a636bd8cb24… |
| 値段待ち（swap） | polygon | 0xa43762eb | 0x8ca97f41 | 2 | flat1 swap1 | - | 0.166 | 0xd9f0f7f5 | 0x6cb7400e36d95f0f… |
| 値段待ち（swap） | polygon | 0x99ed311a | 0x25a4b842 | 2 | swap2 | - | 0.183 | 0xd9f0f7f5 | 0x7cb2e14d060997f7… |
| 値段待ち（swap） | polygon | 0xd7772870 | 0x8ca97f41 | 2 | swap2 | - | 0.162 | 0xd9f0f7f5 | 0xd24af3483843c99f… |
| 値段待ち（未知トークンが増える） | polygon | 0xc02a11f7 | 0x62d372ba | 1 | loop_pos1 | - | 0.208 | 0x752a0069 | 0x3ca00e6832f0a4d6… |
| まねない（増えない） | base | 0x08f9d9ed | 0x4337084d | 2 | flat2 | - | 1.59e-06 | 0x765e827f | 0x6b058189485df091… |
| まねない（増えない） | base | 0x501ef174 | 0x5ff137d4 | 1 | flat1 | - | 1.25e-06 | 0x1fad948c | 0x1f0a0ac6c8780cf5… |
| まねない（増えない） | base | 0x1af6dd9f | 0x5ff137d4 | 1 | flat1 | - | 1.47e-06 | 0x1fad948c | 0x8030225af96ef3c9… |
| まねない（増えない） | base | 0x629a38a6 | 0x5ff137d4 | 1 | flat1 | - | 2.81e-06 | 0x1fad948c | 0xbf63838557b11f7c… |
| まねない（増えない） | base | 0xcbd63fc4 | 0x00000000 | 1 | flat1 | - | 2.64e-06 | 0x765e827f | 0xcde9c1ecec3cd4e0… |
| まねない（増えない） | base | 0xca7de74e | 0x5ff137d4 | 1 | flat1 | - | 1.47e-06 | 0x1fad948c | 0xe0f0cc5fc5d70439… |
| まねない（増えない） | ethereum | 0x1b2e668d | 0x9008d19f | 2 | loop_pos2 | DAI+1.498e-05 WETH+8.767e-05 | 0.000126 | 0x13d79a0b | 0x489c074f6f76c535… |
| まねない（増えない） | ethereum | 0x49406f6d | 0x9008d19f | 2 | flat2 | - | 7.19e-05 | 0x13d79a0b | 0x909501a4aa141002… |
| まねない（増えない） | ethereum | 0x7f078b62 | 0x4337084d | 1 | flat1 | - | 2.42e-05 | 0x765e827f | 0x253a79d347f77497… |
| まねない（増えない） | ethereum | 0x4337d53d | 0x4337084d | 1 | flat1 | - | 1.29e-05 | 0x765e827f | 0x2583afd21f6d984e… |
| まねない（増えない） | ethereum | 0x43377e27 | 0x00000000 | 1 | flat1 | - | 3.63e-05 | 0x765e827f | 0xb03a918c85481572… |
| まねない（増えない） | ethereum | 0x433732cb | 0x00000000 | 1 | flat1 | - | 2.16e-05 | 0x765e827f | 0xfb1eb8a90023e164… |
| まねない（増えない） | linea | 0x8e78bf54 | 0xec84fe8e | 1 | flat1 | - | 4.18e-05 | 0x00000000 | 0x043cae2c01af72c8… |
| まねない（増えない） | linea | 0x457cafeb | 0x5aec9ab7 | 1 | flat1 | - | 0.000905 | 0x00000000 | 0x07a2de8811f7a5e4… |

## 手で見た分（2026-12-25 10:39 JST、scout-fable-pc）
- 深掘り候補 ethereum 0x4c521367 → 0x9008d19f（0x13d79a0b）：呼び出し先は CoW の決済の契約（GPv2Settlement の settle）。許可された solver だけが呼べる＝**まねない**。
- linea の 0x018fa222・0xfbca79b9 → 0x8bc0399d（0x8e4e8e0c）と 0xe5fbdcb6 → 0xbde7c585（0x25d33898）：Aave v3（Pool 0xc47b8c00…）の清算。受領書で契約に残ったのは 0x8bc0399d が USDC 5.12・5.59・0.79 と USDT 21.52、0xbde7c585 が USDC 0.033・0.032。ブロック 32,777,480〜32,777,667 は 2026-12-03 18:35 JST ごろ（値下がりの日。ブロック 32,777,428 の時刻から）＝古い証拠。相手のノート（earners/linea-0x8bc0399d・linea-0xbde7c585）も単位（fb_liq_aave3_linea）ももうある。新しく書く相手は無い。
- 値段待ち 17 組は、受け取る通貨に値段が無い片道の両替。受領書で差し引きがプラスと言えるものは 0。
