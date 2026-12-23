# zksync 0x1d358f364f73b86b8a35d94a6909be87f836d16e（scout: ds_scout_liq_minor_l2、2026-12-24 06:04 JST 更新）

- 手口：清算(LiquidationCall/LiquidateBorrow)を繰り返す清算人。利益＝清算人宛 ERC20 純増（llama 実価格・小数桁）−実測ガス。価格/ガス欠損は評価不能に分離。（呼び出し先 0xdb17a3d58bef41783a1fb885be65f324d263bcc2）
- 直近24時間：2 回、推定利益 -0.235 ドル、平均ガス代 0.058733 ドル
- 速さ勝負：unknown
- 証拠の取引：0x9715fa1821e6a340bbd39545f9f0472f43a80c26c66a796132156ff08827a803, 0x78e4f67bd0a0b27da4f52a8c4385a08db1b4219c9770fb463a271dd0772a4929
- 出典：scout 単位 ds_scout_liq_minor_l2 の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
