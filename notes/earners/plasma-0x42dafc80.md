# plasma 0x42dafc8080b984ded097f4412a8a75dcd848fff3（scout: ds_scout_thin_backrun_plasma、2026-12-23 07:16 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 1.4411 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x0a6be03cce8490a608094257de952c35d9f61002adc29e8917cc0617a168de18, 0x3562e882ff0e0c38530606e92dffcfed0cd0c2bfae511364a9238cf85958d46b, 0x0c19d4db7aa0d7a2e1c90209c66b0334fa828fd5f21b1d5fadbfbb69d8d1875f
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
