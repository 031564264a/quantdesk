# 見ている範囲（2026-12-23 06:15 JST）

- 動いている単位 55 本の手法：清算 37、報酬（harvest・keeper） 8、償還・価格差 5、その他 3、循環裁定 1、競売 1
- 台帳の上位の契約で 7 日に起きた 15565 件のうち、見ている契約の分は 14%。調べて閉じた契約も足すと 92%。20 回以上あるのに見ていない契約 48（うち、まだ調べていない 3）
- 繰り返しの相手の形：inventory 965、unread 131、native_paid 60

## 今回の 3 枠
- まねできる形の相手：None
- 盲点の契約：{"chain": "bsc", "sig": "beefy_harvest", "kind": "harvest", "addr": "0xdc4c4bd3dbdb8e49e41d0f427137040860e5feae", "n_7d": 20, "actors": 2, "top_share": 0.92}
- 見ていない軸：native（ETH など）で受け取る利益

## 取引の中で増えている相手
| チェーン | 呼び先 | 関数 | 形 | 回数 | 送り手 | 1 件の中央値（評価額） | 同じ関数のチェーン | 証拠 |
|---|---|---|---|---|---|---|---|---|

## 見ていない契約のうち、まだ調べていないもの（取り手の少ない順。notes/ledger か notes/protocols に、チェーン名と契約のアドレスを書くと外れる）
| チェーン | 種類 | 契約 | 7 日 | 取り手 |
|---|---|---|---|---|
| bsc | beefy_harvest | 0xdc4c4bd3dbdb8e49e41d0f427137040860e5feae | 20 | 2 |
| plume-mainnet | morpho_blue | 0x42b18785ce0aed7bf7ca43a39471ed4c0a3e0bb5 | 42 | 5 |
| optimism | aave | 0x8fd4af47e4e63d1d2d45582c3286b4bd9bb95dfe | 56 | 9 |
