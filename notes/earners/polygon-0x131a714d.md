> **2026-12-14 19:50 判定：本物の稼ぎではない（own_funds）。** 呼び出し先 0x25a4b842… は預け入れ型の契約（Proxy、操作は Claim と Unstake Principal）で、この関数は自分の預け入れの報酬の受け取り。まねる対象にしない。

# polygon 0x131a714d9c4170a6cd94ae8ff51e8066adca81d4（scout: ds_scout_polygon_earners、2026-12-14 16:50 JST 更新）

- 手口：selector 0xd9f0f7f5（from と to を区別。receipt の ERC20 純増×実価格 − 実測ガス）（呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07）
- 直近24時間：120 回、推定利益 9.512121 ドル、平均ガス代 0.003417 ドル
- 速さ勝負：unknown
- 証拠の取引：0x501201e96f1d670bf13d4bddd62fe6e761d62e7e7c3cd971df83bf100c2714b8, 0x8af43ffc937a7daad348eb27f78472936eca732655921a965c07b247f14775c4
- 出典：scout 単位 ds_scout_polygon_earners の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証する）
