# plasma 0x2331c08bae9d52586f7e2d71da6c7fed13382c62（scout: ds_scout_thin_backrun_plasma、2026-12-24 06:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 -0.0444 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xadf6095ea90bc2bae4b872bdc4e19cc9771e620036d0c5f1f4acd1d8c9e47d1b, 0x90b2be9678d7596ddba0d5a25d7d427d5e40ea5e87b49a355b63ad4e6269930f, 0x1316b73862891edadc8a3820450fae9296837c4e2d7e864fbe05bdd96c819ea2
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
