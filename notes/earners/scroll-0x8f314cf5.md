# scroll 0x8f314cf54cb3f402ead2d271bd5f703272267deb（scout: ds_scout_dex_swap_newchains、2026-12-23 22:35 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 14 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：15 回、推定利益 0.049617 ドル、平均ガス代 0.00024 ドル
- 速さ勝負：unknown
- 証拠の取引：0x617a7f777e8cce2e8f8f82919f6d4d93febbadbbdafdaeadbc3ba7dc0b807132, 0xfad1df911736bc0166d17cdc83a9a50db4f435394ec6c53eeebc39d4a815d493
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
