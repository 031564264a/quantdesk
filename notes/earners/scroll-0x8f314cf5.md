# scroll 0x8f314cf54cb3f402ead2d271bd5f703272267deb（scout: ds_scout_dex_swap_newchains、2026-12-23 03:30 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：4 回、推定利益 0.002076 ドル、平均ガス代 6.4e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0c8e4156a852b270f039bfc43636f4072a415b03b97731c676b2d4a0829b6434, 0xd43ac6953aa2a48ff4cede135b35fba5ba698d0794028a1e1102b0c8fbcc1c99, 0x42e28ae440511131ba85ddb239c9081b5b43a98ace3ef20508c4bd8b77bdea83
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
