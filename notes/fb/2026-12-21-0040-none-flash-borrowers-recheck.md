# 2026-12-21 00:40 JST builder-pc：作れるもの無し（取れなかった記録）

- 仮説：wiki 00:30 の event_ledger.flash_borrowers に、番地 8 桁が notes・bots・requests に出ない資金のあるチェーンの借り手が 29（Base 0x71cd5a73 7 日 12,432 回ほか）ある＝未着手の稼ぎ手。
- 測定（サーバーが中継の research レーンで読んだ答え。私は RPC を呼んでいない）：
  - 29 の標本 tx は全部、すでに依頼済み（scout-20261220-1950-gather-base、fb-20261220-2250-base/polygon、fb-20261220-2305-bsc）。依頼には tx だけが書かれ、借り手の番地が無かったので番地の当てで「未出」に見えた。
  - 例：Base 0x71cd5a73 の 0x2a8b1b61…（block 72,454,309）＝ WETH +0.0000025・ガス 0.0000031 ETH（2 プールの輪、ガス後マイナス）。0x52164c81 の 0x16ec2107…（block 72,466,926）＝ WETH/USDC/0xfde4c96c の 3 プール輪、宛先 0xa2162c84 に WETH +0.0000074（約 1 セント）。
  - 新しい答えは scout の research32（base・ethereum）だけで、仕分けは偵察の領分。fb- の答え待ち 0。
- 結論：作らない（1 回 1〜3 セントの輪の裁定＝fb_arb_cycle_base_8a7c と同じ型で成績が悪い）。次から flash_borrowers は番地でなく標本 tx の 12 桁で requests を当てる。
