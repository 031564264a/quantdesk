# scroll 0x8f314cf54cb3f402ead2d271bd5f703272267deb（scout: ds_scout_dex_swap_newchains、2026-12-23 06:01 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 13 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：9 回、推定利益 0.031092 ドル、平均ガス代 0.000237 ドル
- 速さ勝負：unknown
- 証拠の取引：0x936a221412c518bc8b4a415f67945cddefcf16838aaa27ead74876a472ef085f, 0x0f9f20218ac1e558255f95a3bc0f42f30629bab473d14319bf606dcd6bce7c34, 0x2526a0cb6240ba5233c9e33ae5624f11bc8ac17690151ffe7bb419bfbda22789
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
