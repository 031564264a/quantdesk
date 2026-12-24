# scroll 0xdfcdc02fed4827e34922bedb9febfa8e46577bcd（scout: ds_scout_dex_swap_newchains、2026-12-25 05:22 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 1 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 31.727159 ドル、平均ガス代 3.8e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc27786a5bfce1033ce6da3694c717c7702b518293c3ad5af54aa21729ef49566, 0xeb5a2d1ed5b26a9c9b3afd4085c113a41b904495192ba91711f144759443d1ea
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
