# zksync 0xffffffffffff33d0427b161a5ff3428a0ed8ca7d（scout: ds_scout_thin_backrun_zksync、2026-12-23 05:46 JST 更新）

- 手口：thin-pool backrun 候補（同一ブロック内で同一プールに反対方向の Swap。送信者/呼び出し先の ERC20 正味×DefiLlama 実価格 − 送付ネイティブ − 実測ガス）（呼び出し先 0x8cc4947ac60260f61d3a3742fe8ed724554c22f9）
- 直近24時間：93 回、推定利益 7.51159304593868e+17 ドル、平均ガス代 0.025802 ドル
- 速さ勝負：yes
- 証拠の取引：0x07e1cfa26e9f620548b92d0fd752bc1b8a1d8d1199b2dd9b153e66761c85d3fd, 0x6c9a9de819abc915cb0e7fd2cfa1d5da4148d29da16b335ef2ca0751570cd6c2
- 出典：scout 単位 ds_scout_thin_backrun_zksync の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
