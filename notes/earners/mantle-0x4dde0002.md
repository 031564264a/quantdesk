# mantle 0x4dde0002ec71e8c7d0cbc51b5e8c1adcaedfbe2a（scout: ds_scout_liq_aave_wide、2026-12-23 13:49 JST 更新）

- 手口：Aave v3 互換の清算（LiquidationCall）を実行。利益＝receipt の送信者宛 ERC20 純増×実価格−実測ガス（呼び出し先 0x45f738ff1a525fac9933307ae7eb8648d5893433）
- 直近24時間：86 回、推定利益 -12.39962 ドル、平均ガス代 0.143514 ドル
- 速さ勝負：unknown
- 証拠の取引：0x75527244d26f9262eb00493c7f4ce40557c9d29c2256ab930707f8290e41d58c, 0x50965605e739c584920f2e5b7ecd8f3876939f66b632c4b998d6e7d94e74454a
- 出典：scout 単位 ds_scout_liq_aave_wide の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
