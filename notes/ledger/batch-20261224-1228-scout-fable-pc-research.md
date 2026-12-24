判定ごとの組数：値段待ち（swap） 8、値段待ち（未知トークンが増える） 5、まねない（増えない） 6

仕分けた取引 34 件（答え 8 件）、送り主×呼び出し先 19 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（swap） | ink | 0x094176c8 | 0x177778f1 | 1 | swap1 | - | 2.42e-06 | 0x04e45aaf | 0x1633139d6a9b7b27… |
| 値段待ち（swap） | ink | 0xb143f6ca | 0x422615e3 | 1 | swap1 | - | 9.09e-06 | 0x67bf9bac | 0xb65ab6267b415e13… |
| 値段待ち（未知トークンが増える） | mode | 0xac775f18 | 0xe4089b64 | 2 | loop_pos2 | - | 7.01e-08 | 0xbfc5505a | 0x28e8c27556f98693… |
| 値段待ち（未知トークンが増える） | mode | 0xac775f18 | 0x7c82f6a8 | 1 | loop_pos1 | - | 2.11e-08 | 0xeadc5b19 | 0xceceb6b2c481efbf… |
| 値段待ち（未知トークンが増える） | plasma | 0xe41d20cc | 0xd82743cc | 2 | loop_pos2 | - | 1.01e-08 | 0x00000000 | 0x4269c480e33b991d… |
| 値段待ち（未知トークンが増える） | plasma | 0x2331c08b | 0xd82743cc | 2 | loop_pos2 | - | 2.13e-09 | 0x00000000 | 0x4a3ba7a46e038122… |
| 値段待ち（未知トークンが増える） | polygon | 0xc02a11f7 | 0x62d372ba | 1 | loop_pos1 | - | 0.208 | 0x752a0069 | 0xab0af7ca99411fd7… |
| 値段待ち（swap） | scroll | 0xacc18e53 | 0x80e38291 | 2 | swap2 | - | 1.73e-06 | 0x2cc4081e | 0x0167a80427f3d6a6… |
| 値段待ち（swap） | scroll | 0x9f034ddd | 0x80e38291 | 2 | swap2 | - | 1.53e-06 | 0x2cc4081e | 0x2f1d229bce78626b… |
| 値段待ち（swap） | scroll | 0xdfcdc02f | 0x80e38291 | 2 | swap2 | - | 1.36e-06 | 0x2cc4081e | 0x87415b4422bf4c43… |
| 値段待ち（swap） | scroll | 0xdfcdc02f | 0x5ef1d466 | 1 | swap1 | - | 3.67e-07 | 0x00000000 | 0x3c0dbed2e914ecd0… |
| 値段待ち（swap） | sonic | 0x0c56d614 | 0xe4ba0871 | 4 | swap4 | - | 0.0451 | 0xc67fe489 | 0x1c7f2c333c6f5218… |
| 値段待ち（swap） | sonic | 0x86de987c | 0x9282a6c6 | 4 | swap4 | - | 0.035 | 0x414bf389 | 0x59e3076c68226a54… |
| まねない（増えない） | arbitrum | 0x64c0af88 | 0x81d40f21 | 1 | flat1 | - | 7.95e-06 | 0x57ecfd28 | 0xe962ec2862a7ea02… |
| まねない（増えない） | ethereum | 0x777cc339 | 0x9fc77f42 | 1 | loop_pos1 | WETH+8.088e-05 | 4.63e-05 | 0x88c1e895 | 0x99beda5197a43d2e… |
| まねない（増えない） | plasma | 0x2e089b50 | 0x334987c8 | 2 | flat2 | - | 7e-11 | 0xa9059cbb | 0x4dd2864d3e5e6013… |
| まねない（増えない） | plasma | 0xa5318bd9 | 0x334987c8 | 2 | flat2 | - | 8.41e-11 | 0xa9059cbb | 0x536640320bc05b10… |
| まねない（増えない） | plasma | 0x42dafc80 | 0x334987c8 | 2 | flat2 | - | 5.39e-11 | 0xa9059cbb | 0x78d8976c2f04c12a… |
| まねない（増えない） | plasma | 0xc0921638 | 0x334987c8 | 1 | flat1 | - | 4.95e-11 | 0xa9059cbb | 0x6e2907d5f9598055… |
