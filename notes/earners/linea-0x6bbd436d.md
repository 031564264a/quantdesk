# linea 0x6bbd436d4c44b60b4fcbe16a2bc29e532d24247c（scout: ds_scout_dex_swap_newchains、2026-12-21 03:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 4 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：3 回、推定利益 97.858934 ドル、平均ガス代 0.105971 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc6b817490506664158c1ac21b2f2c13bbe21a3e15821e355b61313dcafaace04, 0x855bd6a7afe72a7f5a7de075d015c413353defd26ce770094fdf4bba67421384, 0xfac8467d95941208a79c56e87cc8dc8b204fbc3679cef6e5fbee5705847268ff
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
