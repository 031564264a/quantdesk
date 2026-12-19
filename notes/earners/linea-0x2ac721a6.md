# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_liq_emerging、2026-12-20 02:32 JST 更新）

- 手口：清算(LiquidationCall)を繰り返す liquidator。利益＝receipt の liquidator 宛 ERC20 Transfer 純増×価格−実測ガス（呼び出し先 0xc6ff96aefd1cc757d56e1e8dcc4633dd7aa5222d）
- 直近24時間：3 回、推定利益 1.0029 ドル、平均ガス代 0.044823 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4559b9b03a717092f50ff48c4b265f74905ebebccfcead5a116a74dde99e0e5b, 0xeb400c6322ee2b143cdd73c933a6920da1bb2b8543afa6fcaabe518dd4649371
- 出典：scout 単位 ds_scout_liq_emerging の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
