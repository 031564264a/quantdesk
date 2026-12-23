# plasma 0xdecae63e26ae99e297fa1d307ea91a578d9fd8e6（scout: ds_scout_thin_backrun_plasma、2026-12-24 00:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x8c0d0f3b753be6eefbb9a6b4545955fe465e6e1a）
- 直近24時間：2304.0 回、推定利益 -0.0004 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x6f7fd660de05470aaf8176a7fda2fa29c84aa63d3e30f7c4ff70e41290d55185, 0x3b5178b5866fadc3926d4b34cafeaee6c1b035bd2f630756c2a8355ff8779932, 0x027591b1a6a85ed0baaa6db6d1dc520be24207ed499e65db15726e81633050cf
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
