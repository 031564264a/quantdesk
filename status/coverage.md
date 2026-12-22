# 見ている範囲（2026-12-23 04:27 JST）

- 動いている単位 52 本の手法：清算 37、報酬（harvest・keeper） 6、償還・価格差 5、その他 3、循環裁定 1
- 台帳の上位の契約で 7 日に起きた 15256 件のうち、見ている契約の分は 14%。調べて閉じた契約も足すと 86%。20 回以上あるのに見ていない契約 45（うち、まだ調べていない 13）
- 繰り返しの相手の形：inventory 905、unread 146、native_paid 56

## 今回の 3 枠
- まねできる形の相手：None
- 盲点の契約：{"chain": "cro", "sig": "compound_v2", "kind": "liquidation", "addr": "0xa683fdfd9286eedfea81cf6da14703da683c44e5", "n_7d": 44, "actors": 1, "top_share": 1.0}
- 見ていない軸：EVM でないチェーン

## 取引の中で増えている相手
| チェーン | 呼び先 | 関数 | 形 | 回数 | 送り手 | 1 件の中央値（評価額） | 同じ関数のチェーン | 証拠 |
|---|---|---|---|---|---|---|---|---|

## 見ていない契約のうち、まだ調べていないもの（取り手の少ない順。notes/ledger か notes/protocols に、チェーン名と契約のアドレスを書くと外れる）
| チェーン | 種類 | 契約 | 7 日 | 取り手 |
|---|---|---|---|---|
| frax | beefy_harvest | 0x2bf00c441f46fff0c8e7ab730fe332320059db92 | 317 | 1 |
| cro | compound_v2 | 0xa683fdfd9286eedfea81cf6da14703da683c44e5 | 44 | 1 |
| cro | compound_v2 | 0xe1c4c56f772686909c28c319079d41adfd6ec89b | 20 | 1 |
| frax | beefy_harvest | 0x4dfaee200f03c10cfb94c178e01f67a6d9f51f2c | 77 | 2 |
| cro | compound_v2 | 0xafb3258b036f2715de4da6019e3bceddd8b9d55e | 40 | 2 |
| cro | compound_v2 | 0x67fd498e94d95972a4a2a44acce00a000af7fe00 | 31 | 2 |
| base | compound_v2 | 0xb864ba2aab1f53bc3af7ae49a318202dd3fd54c2 | 20 | 2 |
| bsc | beefy_harvest | 0xdc4c4bd3dbdb8e49e41d0f427137040860e5feae | 20 | 2 |
| base | beefy_harvest | 0xb5c2dfcdb21f8fadf8b933b8483d0a8ce32dae22 | 22 | 3 |
| plume-mainnet | aave | 0x2a8d6a5fab9190580006187b6693f4f69ee2b07d | 169 | 4 |
| linea | aave | 0xc6ff96aefd1cc757d56e1e8dcc4633dd7aa5222d | 30 | 4 |
| plume-mainnet | morpho_blue | 0x42b18785ce0aed7bf7ca43a39471ed4c0a3e0bb5 | 42 | 5 |
| base | beefy_harvest | 0xd90ec9e27c47fdf0f766c0d6fc4f0f47376daa47 | 21 | 7 |
