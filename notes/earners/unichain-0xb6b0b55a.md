# unichain 0xb6b0b55a20f6950f7cb59fe5a9b7627760249901（scout: ds_scout_dex_swap_newchains、2026-12-24 15:52 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 1 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 103.312833 ドル、平均ガス代 0.001189 ドル
- 速さ勝負：unknown
- 証拠の取引：0x2d148e346b0d90fcfa1f75ab12576e08d53dcd7c1bb97f3143c3b54bb91f1860, 0x8a3d0653651c295d4a6f0c32010dd3d4e117034f4547f9b8a6ca61a95ac2af19
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
