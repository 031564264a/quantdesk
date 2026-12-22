# 見ている範囲（2026-12-22 22:00 JST）

- 動いている単位 38 本の手法：清算 21、循環裁定 6、償還・価格差 6、その他 3、報酬（harvest・keeper） 2
- 台帳の上位の契約で 7 日に起きた 12274 件のうち、見ている契約の分は 15%。20 回以上あるのに見ていない契約 49
- 繰り返しの相手の形：まだ 1262、inventory 178、unread 13、one_sided 7、roundtrip 2

## 今回の 3 枠
- まねできる形の相手：{"chain": "fantom", "to": "0xd72f9af181a0eb1b8550a00124ecdb71bb758c89", "sel": "0x08298b5a", "kind": "roundtrip", "n": 7, "senders": 2, "med_usd": 10.3502, "tx": "0x0667f5e3f5307ae5cc0db0131de2ce1f8e1a354c48edca31528d654705eee7e8", "gain": {"0x1b6382dbdea11d97f24495c9a90b7c88469134a4": "10352818"}, "same_sel_chains": 1}
- 盲点の契約：{"chain": "linea", "sig": "euler_v2", "kind": "liquidation", "addr": "0xa7ada0d422a8b5fa4a7947f2cb0ee2d32435647d", "n_7d": 43, "actors": 1, "top_share": 1.0}
- 見ていない軸：EVM でないチェーン

## 取引の中で増えている相手
| チェーン | 呼び先 | 関数 | 形 | 回数 | 送り手 | 1 件の中央値（評価額） | 同じ関数のチェーン | 証拠 |
|---|---|---|---|---|---|---|---|---|
| polygon | 0xd1e9ff33ec28f9dd8d99e685a2b0f29dcaa095a3 | 0x2554a14c | roundtrip | 58 | 1 | 161.3925 | 1 | 0xc6398758787d05f765db7d9954b929f5ab753b23470b0bcdb8a8a0219e3ea2ed |
| fantom | 0xd72f9af181a0eb1b8550a00124ecdb71bb758c89 | 0x08298b5a | roundtrip | 7 | 2 | 10.3502 | 1 | 0x0667f5e3f5307ae5cc0db0131de2ce1f8e1a354c48edca31528d654705eee7e8 |
| arbitrum-nova | 0x422615e302eb064a440f5be03400e03b6655abb6 | 0x67bf9bac | one_sided | 110 | 1 | 36.9617 | 9 | 0xb47861099d0fa5428df70f7c087a11e18edde6df1f8438fe068ec1e0f1bfa8ec |
| arbitrum-nova | 0xc87de04e2ec1f4282dff2933a2d58199f688fc3d | 0x3f0bde25 | one_sided | 92 | 4 | 10.0977 | 9 | 0x0cd1dd0ff62617d550ad3b5dde9660f7bfe30cf3189b33fe3d4698e656b43bd1 |
| mode | 0x1231deb6f5749ef6ce6943a275a1d3e7486f4eae | 0x736eac0b | one_sided | 6 | 4 | 21.6912 | 3 | 0x8951a302da424bf15e9e555d8926543860071a44cc5bc60fe801e7eea124ad44 |
| sonic | 0x111111125421ca6dc452d289314280a0f8842a65 | 0x07ed2379 | one_sided | 20 | 8 | 4.4474 | 5 | 0x6f243c9f2e23d30216ccc7a42ee7823012fdc982d0ba2c55b672613722855d48 |
| kaia-mainnet | 0xe0fbb27d0e7f3a397a67a9d4864d4f4dd7cf8cb9 | 0xce17ae3e | one_sided | 23 | 1 | 1.5973 | 1 | 0x5bfa098a73d21a8982aa8f71e78e229eda29b475ed9ea1e52c4a5de1883121ac |
| katana | 0x422615e302eb064a440f5be03400e03b6655abb6 | 0x67bf9bac | one_sided | 13 | 1 | 0.9474 | 9 | 0x6748fbb8056183b09b2fe7dabaf8e5f56a72975f952fdacdba127f5fce503f58 |
| imx | 0xd67cc11151dbcccc424a16f8963ece3d0539bd61 | 0x5ae401dc | one_sided | 8 | 8 | 0.0429 | 19 | 0xf11bd96972f04aa9d91c6cea4d5fb693460052c614edaf8920c430097c6ea55f |

## 見ていない契約（取り手の少ない順）
| チェーン | 種類 | 契約 | 7 日 | 取り手 |
|---|---|---|---|---|
| frax | beefy_harvest | 0x1459a3060166d4b04cbf84a8340fd37f64c9923a | 979 | 1 |
| frax | beefy_harvest | 0xe1a644a9941d9ebf71b6ecaacb2d0a3fcf6a57b0 | 979 | 1 |
| frax | beefy_harvest | 0x90ad5212418fecffea1d211375fe1c38d6823e0d | 464 | 1 |
| frax | beefy_harvest | 0x9e6b9518978bb7caf2ad70778e9aeed9edb3db78 | 331 | 1 |
| hdx | aave | 0x2ce2cfff743cdb6637f4b5d351937a541b8c8923 | 238 | 1 |
| frax | beefy_harvest | 0x2bf00c441f46fff0c8e7ab730fe332320059db92 | 196 | 1 |
| astr | aave | 0x90384334333f3356efdd5b20016350843b90f182 | 86 | 1 |
| frax | yearn_v2_harvest | 0x9e9fe238e7598ed79d8a1c0a3e0695fbf15bfaae | 75 | 1 |
| unichain | compound_v2 | 0xee4292eadae553957475924366621e6db73ede3a | 65 | 1 |
| linea | euler_v2 | 0xa7ada0d422a8b5fa4a7947f2cb0ee2d32435647d | 43 | 1 |
| cro | compound_v2 | 0xff024211741059a2540b01f5be2e75fc0c1b3d82 | 36 | 1 |
| cro | compound_v2 | 0xa683fdfd9286eedfea81cf6da14703da683c44e5 | 26 | 1 |
| base | compound_v2 | 0x225886c9beb5eee254f79d58bbd80cf9f200d4d0 | 24 | 1 |
| ethereum | compound_v2 | 0x5d3a536e4d6dbd6114cc1ead35777bab948e3643 | 23 | 1 |
| optimism | beefy_harvest | 0xf1c95dda945c7855f501bb1e9f2658e575bff1ef | 22 | 1 |
| cro | compound_v2 | 0xe1c4c56f772686909c28c319079d41adfd6ec89b | 20 | 1 |
| plasma | beefy_harvest | 0x266080e589c80a2583b66f2bba7595673e6d621a | 248 | 2 |
| frax | beefy_harvest | 0x4dfaee200f03c10cfb94c178e01f67a6d9f51f2c | 47 | 2 |
| cro | compound_v2 | 0xafb3258b036f2715de4da6019e3bceddd8b9d55e | 40 | 2 |
| optimism | beefy_harvest | 0x49df641813afb9bd199f95170a42de06e29c79ad | 35 | 2 |
| cro | compound_v2 | 0x67fd498e94d95972a4a2a44acce00a000af7fe00 | 31 | 2 |
| bsc | beefy_harvest | 0xdc4c4bd3dbdb8e49e41d0f427137040860e5feae | 22 | 2 |
| base | compound_v2 | 0xb864ba2aab1f53bc3af7ae49a318202dd3fd54c2 | 20 | 2 |
| ethereum | beefy_harvest | 0xee9b2932cd66ea7089eba67099d0c1c610519595 | 93 | 3 |
| astr | aave | 0x4df48b292c026f0340b60c582f58aa41e09ff0de | 59 | 3 |
