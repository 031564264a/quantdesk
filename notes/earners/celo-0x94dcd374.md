# celo 0x94dcd374511ae9372196d58a8bdf488d20976c4a（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-22 02:15 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xa6f999336dde2df3b69b1140063a8009b67409c1）
- 直近24時間：432.72 回、推定利益 5.9564 ドル、平均ガス代 0.001115 ドル
- 速さ勝負：unknown
- 証拠の取引：0xfcc83f66cec54aa0817ab107122696b7707ba994a1e56cc6fc80534a8729b747, 0xf20a68066488852f50865f590308df782ee2203784c81ca830266893a3bf5138, 0x78429ac7f9cac5f981e54a267bdb89dbe9c4a0c5cf523581dfa6968e825b868a
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
