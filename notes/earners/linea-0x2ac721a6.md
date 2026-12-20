# linea 0x2ac721a69082d753db54e3229d82df7619fd1a03（scout: ds_scout_leftover_liq、2026-12-21 07:45 JST 更新）

- 手口：Aave v3 互換の清算（LiquidationCall）。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス / Compound 互換の清算（LiquidateBorrow）。利益＝担保受取量（seizeTokens×exchangeRateStored）×llama 実価格−債務返済量×同実価格−実測ガス（呼び出し先 0xc6ff96aefd1cc757d56e1e8dcc4633dd7aa5222d）
- 直近24時間：4 回、推定利益 47.3932 ドル、平均ガス代 0.04314 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd0af4eab230fe1763e823b17e9a5713788886cb45f7c6ff0ff9c05ef1f4f0a60, 0x09fc523048286a865802fd6e0e06c73229c665f776350f7b53af902f47440bef, 0x0c3b700a20fcaaf823aa60c8d3e4a64cb5cfd0b684ef5932d5db4827c8df63aa
- 出典：scout 単位 ds_scout_leftover_liq の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
