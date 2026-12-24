# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-25 00:52 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：8 回、推定利益 432.7116 ドル、平均ガス代 0.0 ドル
- 速さ勝負：unknown
- 証拠の取引：0x6d300651777db4f8702c0504a4179615a5b165b060a37db51380524937afa077, 0x4d731ded06ea7bf5bde62a57da81dee1357e1234d1606acf56afbb07c03b8f38, 0x5bc1ef9730280b6e1c9a9c1a3732caf30ed03ee0aab3483c4796d0ff2fe5ea6d
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
