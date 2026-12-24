# plasma 0x056eb7aba55ae378781bb8350ea0fed5560e7517（scout: ds_scout_thin_backrun_plasma、2026-12-24 17:07 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.282 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xa570d8d8376ff6d4281e213de5eb67295c7221c9fa6cfd4ffa289d021419a6b0, 0x608f81970efb7bf8f61cec9b279ae18557f78ba9612b48ee3de760ed39e5c7f0, 0xf84af27bd0923f58d66adbf361ef6f3ec80c86a82e88c9ca6f6b5877df4e1766
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
