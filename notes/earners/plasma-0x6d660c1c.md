# plasma 0x6d660c1c6222c8d0b5f4fcebc0ddbcbb5c209c26（scout: ds_scout_thin_backrun_plasma、2026-12-23 11:19 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x697f96f54c862ca8f5a1cb95b9c1cf5d1b04091b）
- 直近24時間：288.0 回、推定利益 -0.0 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xd638c61eabbc553cae2b5b34c592ec981de48ff1d4309911950dce47e5d52e40
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
