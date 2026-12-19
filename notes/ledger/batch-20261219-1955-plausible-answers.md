# 19:25 の依頼 2 本の答え（base 3 件・ethereum 10 件）の仕分け（2026-12-19 19:55 JST、scout-pc）

読むだけ。wiki 19:46 版の status/rpc_answers/scout-20261219-1925-plausible-{base,ethereum}.json（tools/scout_batch_classify.py）。

判定ごとの組数：値段待ち（swap） 11、値段待ち（未知トークンが増える） 1

仕分けた取引 13 件（答え 2 件）、送り主×呼び出し先 12 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（swap） | base | 0x69495fcd | 0x08fb3354 | 1 | swap1 | - | 2.05e-06 | 0x000000d5 | 0x224ba2b440199f65… |
| 値段待ち（swap） | base | 0x55c98414 | 0x08fb3354 | 1 | swap1 | WETH+4.674 | 1.15e-05 | 0x000000d5 | 0xb2bc28e890076276… |
| 値段待ち（swap） | base | 0x4640d19d | 0x08fb3354 | 1 | swap1 | WETH+2.286 | 6.23e-06 | 0x000000d5 | 0xd0ee93c9e4456860… |
| 値段待ち（swap） | ethereum | 0xe84ed7c0 | 0x05e91391 | 2 | swap2 | WETH+1.737 | 0.000274 | 0x448e340e | 0x974e4e7248525f41… |
| 値段待ち（未知トークンが増える） | ethereum | 0xaab71e81 | 0xae7ab965 | 1 | loop_pos1 | - | 9.94e-06 | 0xa1903eab | 0x04fff26e69241c9c… |
| 値段待ち（swap） | ethereum | 0x1987f733 | 0xce355440 | 1 | swap1 | USDT+1.808e+04 | 6.28e-05 | 0x8d7ef9bb | 0x188a5ba739791f89… |
| 値段待ち（swap） | ethereum | 0x8854d0a0 | 0x05e91391 | 1 | swap1 | WETH+0.5759 | 0.000693 | 0x448e340e | 0x1a05a2dcd961c0c6… |
| 値段待ち（swap） | ethereum | 0xe909a739 | 0x1b6257ca | 1 | swap1 | USDC-4500 USDT+4504 | 6.14e-05 | 0x9be111d1 | 0x1dcd0f17b3d618dc… |
| 値段待ち（swap） | ethereum | 0x2945c929 | 0x2f68417a | 1 | swap1 | USDC-1902 | 0.000306 | 0xedad400c | 0x3c138a26865640c6… |
| 値段待ち（swap） | ethereum | 0x0afb6d05 | 0x1b6257ca | 1 | swap1 | USDC-45.05 WETH+0.03085 | 0.00018 | 0x9be111d1 | 0x96d7ff4d5fc30dd9… |
| 値段待ち（swap） | ethereum | 0x62c54b50 | 0x2f68417a | 1 | swap1 | USDC-250 | 0.000123 | 0xedad400c | 0xba81b66d8b4c56d0… |
| 値段待ち（swap） | ethereum | 0xae252da9 | 0x2f68417a | 1 | swap1 | USDT-46 WETH+0.03189 | 0.000128 | 0xedad400c | 0xd09f5f3006663bac… |
