# linea 0x3b952bf81419338900edf1fd43ad4e52cf96a068（scout: ds_scout_dex_swap_newchains、2026-12-23 20:34 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.74097 ドル、平均ガス代 0.022963 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd36555abc86df65c427aef978ed7033ae656dc33b6c136f7e3ec00c1d47108cc, 0xc05609d176c96ba8343eb9dbecf1028e8dfbc50d17c92c0b2200b81adb03436f, 0x1128f819631175d0e1dd97eceb49f86e18f15b995b5313b2f5a6209ef831aab5
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
