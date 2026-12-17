# scroll 0xaccb588d5eaac2eddc0c36970dce879d2af5c248（scout: ds_scout_dex_swap_newchains、2026-12-18 07:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.008989 ドル、平均ガス代 0.000131 ドル
- 速さ勝負：unknown
- 証拠の取引：0x145af22ebc8ce6dda0dddae93d10491d0a2ec38404bb456ba0c17ea800c5d43f, 0x6d1f612edd13c544a65d79148b62718fcc4e0e79323a5f886787ebc87c21e571
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
