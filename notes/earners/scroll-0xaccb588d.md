# scroll 0xaccb588d5eaac2eddc0c36970dce879d2af5c248（scout: ds_scout_dex_swap_newchains、2026-12-22 13:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：4 回、推定利益 0.020324 ドル、平均ガス代 0.000121 ドル
- 速さ勝負：no
- 証拠の取引：0xb936d1ca785a94ff4887f0fd9012751d5e9bdd3989eab1fd25fdc73148c47665, 0x78710b8628dbb806a89f138825175a9a5d0697073440326179d695f765556fd3
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
