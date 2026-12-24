# optimism 0xa79c12bcf11133af01b6b20f16f8aafaecdebc93（scout: ds_scout_forensics_optimism、2026-12-25 07:08 JST 更新）

- 手口：Swap tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x42d4eb20 → 呼び出し先 0xbed703ac827c05069e88135bbffbc985876c38fd（pool 0x36b34113cd2daef6782558ac1647b70407afaeb3）（呼び出し先 0xbed703ac827c05069e88135bbffbc985876c38fd）
- 直近24時間：1200 回、推定利益 0.0015 ドル、平均ガス代 1.8e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x330290894491f1093dec5aca2c11c5223041ae7363db680a99e7b254aa6886ab, 0xabac918fcf1aa3ed912ab3adc668cc1c7c357e11440d7dbf4575e22d18ecd9c6, 0x9c6d8630ec77399904094d707b73e6b933a582d1acf1111c0b519732e743e411, 0xecdd43d4ea7c41663ee43da997942e7c48f7c39fce28a0923ebad98e017b2747
- 出典：scout 単位 ds_scout_forensics_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
