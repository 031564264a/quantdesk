# linea 0xde0a99fb39e78efd3529e31d78434f7645601163（scout: ds_scout_dex_swap_newchains、2026-12-24 00:34 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 3 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：5 回、推定利益 0.019695 ドル、平均ガス代 0.024996 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf00ff1f8b0770b78c07d76b91914166f14f74a86a4276b91f3e8a449b662cf14, 0x01d9639bc4d8c469137f25cc34478e8fe5bdf10d04cacf60ff012092c904b848
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
