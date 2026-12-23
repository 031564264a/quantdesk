# scroll 0x06b6c510d0e456745f80361911dec966ed280d2c（scout: ds_scout_dex_swap_newchains、2026-12-23 14:49 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 3 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.047428 ドル、平均ガス代 5.6e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x6006c78f2b3829f23abfaaf3851f0038d70dec592dbc2093611c8da092fd9ab4, 0x03c79c5ac2af7feb51250dfdadc134655f58294ecbbea201fdf52079603b8b2f, 0x5059d27ba6701cf2ab691f26f6955e0fc72d4ecc95ac6f2b48b188a75be482d0
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
