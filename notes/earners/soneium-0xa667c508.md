# soneium 0xa667c508e52c921c0fea9d663cd09c6763b0507e（scout: ds_scout_dex_swap_newchains、2026-12-24 00:34 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 5 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 1.03589 ドル、平均ガス代 0.007028 ドル
- 速さ勝負：unknown
- 証拠の取引：0x9fdef852cb8632c48977e739a5091b72176424dd0760f185574084166107f841, 0xadcc180577334c2c0dad720b1524e2334a20d0cc8bb5590481a7eb5c164d7243
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
