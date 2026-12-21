# ethereum 0xb2545592a88a0508e26356a0b4c83ed59b5e5a15（scout: ds_scout_liq_ethereum、2026-12-22 07:00 JST 更新）

- 手口：清算 aave（LiquidationCall=Aave v2/v3 型、Liquidate=Morpho Blue）。利益＝その tx の全 ERC20 Transfer 純増×価格＋送信者のネイティブ残高増分（ガス込み）（呼び出し先 0xcb794305595cd1e91eaf3c375f3a35d45af0109d）
- 直近24時間：2 回、推定利益 0.132784 ドル、平均ガス代 0.31216 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf06ab3ad3f511a8436a0195a9982d74232c851c2052327e1f28c6fac095b7f9a, 0xd8672d49cb7b0c9946352a46f26bff817ce442bd820ac128274c43aff0bbcb73
- 出典：scout 単位 ds_scout_liq_ethereum の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
