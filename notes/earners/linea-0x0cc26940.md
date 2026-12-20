# linea 0x0cc2694008f3a9034138d195a0588fe6b028e835（scout: ds_scout_leftover_liq、2026-12-21 05:45 JST 更新）

- 手口：Aave v3 互換の清算（LiquidationCall）。利益＝担保受取量×llama 実価格−債務返済量×同実価格−実測ガス / Compound 互換の清算（LiquidateBorrow）。利益＝担保受取量（seizeTokens×exchangeRateStored）×llama 実価格−債務返済量×同実価格−実測ガス（呼び出し先 0xc6ff96aefd1cc757d56e1e8dcc4633dd7aa5222d）
- 直近24時間：2 回、推定利益 247.9951 ドル、平均ガス代 0.414879 ドル
- 速さ勝負：unknown
- 証拠の取引：0x342dac8f952bf5d877c1a2ca4468195e42b54ecb25463c58c1b7be028bfcd143, 0x4983ed6374b28a20da08f1297888065d19bbb2da9ce2ad56df2ab57788dec873
- 出典：scout 単位 ds_scout_leftover_liq の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
