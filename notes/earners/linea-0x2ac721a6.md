# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_leftover_liq、2026-12-21 17:45 JST 更新）

- 手口：Compound 互換の清算（LiquidateBorrow）。利益＝担保受取量（seizeTokens×exchangeRateStored）×llama 実価格−債務返済量×同実価格−実測ガス（呼び出し先 0xceed853798ff1c95ceb4dc48f68394eb7a86a782）
- 直近24時間：2 回、推定利益 0.1403 ドル、平均ガス代 0.051519 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0c3b700a20fcaaf823aa60c8d3e4a64cb5cfd0b684ef5932d5db4827c8df63aa, 0x9d36126fcc8b22155b64dfa1b2c33198e949ffb38619b445a11c2a5f27979649
- 出典：scout 単位 ds_scout_leftover_liq の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
