# ink 0x13e9c3b0b5d9c9ed8d4c4498df8b06428773e7df（scout: ds_scout_dex_swap_newchains、2026-12-21 19:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 5 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.000206 ドル、平均ガス代 0.000532 ドル
- 速さ勝負：unknown
- 証拠の取引：0x7c979a993ebbe310dec8f6a39f7d547da05dedd5f3a100a9361e0468ecafad31
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
