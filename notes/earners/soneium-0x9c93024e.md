# soneium 0x9c93024e1dc88d7557075cba3f408c3a8a83e675（scout: ds_scout_dex_swap_newchains、2026-12-16 14:30 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 10 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.003871 ドル、平均ガス代 0.023074 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd3fb378135662ef31af5e8f6f2a8debc83ba26483e77ff3843457df2ee68f70c, 0x4985dc2d96280d80be0c42bd709b95e5e1391d9097bb309ced9831f4515560ea
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
