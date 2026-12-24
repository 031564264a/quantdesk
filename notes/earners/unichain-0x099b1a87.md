# unichain 0x099b1a87ded758e99d5a33a7df5ba9cf3a0907c9（scout: ds_scout_forensics_unichain、2026-12-25 05:37 JST 更新）

- 手口：Swap tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x6bfd6286 → 呼び出し先 0x099b1a87ded758e99d5a33a7df5ba9cf3a0907c9。実測 2 件・窓 40 ブロック（約 0.7 分）の標本（呼び出し先 0x099b1a87ded758e99d5a33a7df5ba9cf3a0907c9）
- 直近24時間：8614 回、推定利益 896149.815 ドル、平均ガス代 0.000674 ドル
- 速さ勝負：unknown
- 証拠の取引：0xfff03b69e4cdfa8b0736a2b94776ecaaea591db3fce23f1ee7dcffc7a7a23bf8, 0x96762b19bc7a4de1c81985702d7cdb18785e5d0036141da7ce9ec63b20618725
- 出典：scout 単位 ds_scout_forensics_unichain の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
