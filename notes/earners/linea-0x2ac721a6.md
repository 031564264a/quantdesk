# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_forensics_linea、2026-12-24 15:07 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x00000000 → 呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03。実測 4 件・窓 60 ブロック（約 9.3 分）の標本（呼び出し先 0x2ac721a69082d753db54e3229d82df7619fd1a03）
- 直近24時間：617 回、推定利益 8.1886 ドル、平均ガス代 0.012398 ドル
- 速さ勝負：unknown
- 証拠の取引：0xe2692ca20a49ad8ec7129dda91e2b0e9794d7ab7f2f172000b110759f25e7677, 0x856a1ec5b1d182876dedd58d81ab653aba01a6138a0e2169d4bec350a81a59f7, 0xf8738e253bd86f4159b3a7c5dd6ac73f6df0064632fa683f7f9341587c87cd1c, 0x728fbc75bb60f83c3b94799e52bbc4d34c65837d8744d156ea48dc307c37f51d
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
