# unichain 0xb6b0b55a20f6950f7cb59fe5a9b7627760249901（scout: ds_scout_forensics_unichain、2026-12-16 14:30 JST 更新）

- 手口：Swap tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x3593564c → 呼び出し先 0xef740bf23acae26f6492b10de645d6b98dc8eaf3。実測 2 件・窓 40 ブロック（約 0.7 分）の標本（呼び出し先 0xef740bf23acae26f6492b10de645d6b98dc8eaf3）
- 直近24時間：12903 回、推定利益 1209.7889 ドル、平均ガス代 0.000721 ドル
- 速さ勝負：unknown
- 証拠の取引：0xa25da61f70635c7c86ad8ccee38397b76c3fd113746d3aa0e1cbd8054945218e, 0x1c3073eaae0bda1771390fe60c923fe06bfbd5a397908abc9d1b8367fdd6aecd
- 出典：scout 単位 ds_scout_forensics_unichain の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
