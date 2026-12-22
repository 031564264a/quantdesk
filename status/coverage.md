# 見ている範囲（2026-12-23 02:45 JST）

- 動いている単位 49 本の手法：清算 36、償還・価格差 5、報酬（harvest・keeper） 4、その他 3、循環裁定 1
- 台帳の上位の契約で 7 日に起きた 13516 件のうち、見ている契約の分は 16%。20 回以上あるのに見ていない契約 45
- 繰り返しの相手の形：inventory 847、unread 144、native_paid 55、まだ 25

## 今回の 3 枠
- まねできる形の相手：None
- 盲点の契約：{"chain": "optimism", "sig": "beefy_harvest", "kind": "harvest", "addr": "0xf1c95dda945c7855f501bb1e9f2658e575bff1ef", "n_7d": 24, "actors": 1, "top_share": 1.0}
- 見ていない軸：ブロックを自前で作る検証者（業者に任せない）のブロックでだけ残る利益（Ethereum）

## 取引の中で増えている相手
| チェーン | 呼び先 | 関数 | 形 | 回数 | 送り手 | 1 件の中央値（評価額） | 同じ関数のチェーン | 証拠 |
|---|---|---|---|---|---|---|---|---|

## 見ていない契約（取り手の少ない順）
| チェーン | 種類 | 契約 | 7 日 | 取り手 |
|---|---|---|---|---|
| frax | beefy_harvest | 0x1459a3060166d4b04cbf84a8340fd37f64c9923a | 1548 | 1 |
| frax | beefy_harvest | 0xe1a644a9941d9ebf71b6ecaacb2d0a3fcf6a57b0 | 1536 | 1 |
| frax | beefy_harvest | 0x90ad5212418fecffea1d211375fe1c38d6823e0d | 615 | 1 |
| frax | beefy_harvest | 0x9e6b9518978bb7caf2ad70778e9aeed9edb3db78 | 412 | 1 |
| hdx | aave | 0x2ce2cfff743cdb6637f4b5d351937a541b8c8923 | 269 | 1 |
| frax | beefy_harvest | 0x2bf00c441f46fff0c8e7ab730fe332320059db92 | 264 | 1 |
| frax | yearn_v2_harvest | 0x9e9fe238e7598ed79d8a1c0a3e0695fbf15bfaae | 142 | 1 |
| astr | aave | 0x90384334333f3356efdd5b20016350843b90f182 | 87 | 1 |
| unichain | compound_v2 | 0xee4292eadae553957475924366621e6db73ede3a | 65 | 1 |
| linea | euler_v2 | 0xa7ada0d422a8b5fa4a7947f2cb0ee2d32435647d | 43 | 1 |
| cro | compound_v2 | 0xff024211741059a2540b01f5be2e75fc0c1b3d82 | 36 | 1 |
| cro | compound_v2 | 0xa683fdfd9286eedfea81cf6da14703da683c44e5 | 26 | 1 |
| base | compound_v2 | 0x225886c9beb5eee254f79d58bbd80cf9f200d4d0 | 24 | 1 |
| optimism | beefy_harvest | 0xf1c95dda945c7855f501bb1e9f2658e575bff1ef | 24 | 1 |
| cro | compound_v2 | 0xe1c4c56f772686909c28c319079d41adfd6ec89b | 20 | 1 |
| plasma | beefy_harvest | 0x266080e589c80a2583b66f2bba7595673e6d621a | 251 | 2 |
| frax | beefy_harvest | 0x4dfaee200f03c10cfb94c178e01f67a6d9f51f2c | 65 | 2 |
| optimism | beefy_harvest | 0x49df641813afb9bd199f95170a42de06e29c79ad | 43 | 2 |
| cro | compound_v2 | 0xafb3258b036f2715de4da6019e3bceddd8b9d55e | 40 | 2 |
| cro | compound_v2 | 0x67fd498e94d95972a4a2a44acce00a000af7fe00 | 31 | 2 |
| ethereum | compound_v2 | 0x5d3a536e4d6dbd6114cc1ead35777bab948e3643 | 23 | 2 |
| bsc | beefy_harvest | 0xdc4c4bd3dbdb8e49e41d0f427137040860e5feae | 21 | 2 |
| base | compound_v2 | 0xb864ba2aab1f53bc3af7ae49a318202dd3fd54c2 | 20 | 2 |
| astr | aave | 0x4df48b292c026f0340b60c582f58aa41e09ff0de | 60 | 3 |
| base | beefy_harvest | 0xb5c2dfcdb21f8fadf8b933b8483d0a8ce32dae22 | 22 | 3 |
