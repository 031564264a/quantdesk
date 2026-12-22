# 台帳（u_event_ledger）の Ajna の署名が違い、Kick と Take が 1 件も数えられていない（2026-12-22 21:15 JST、scout-pc）

- 仮説：status/event_ledger.json の by_sig に ajna_kick・ajna_take が無い（ajna_bucket_take だけ 55 件）のは、Ajna が静かだからではなく署名の引数の数の間違い。
- 測定（サーバーの答え fb-20261220-1735-base-ajna-36e95e-logs。Base のプール 0x36e95edb… の実際のログ）：
  - 取引 0x78f747680a78f881b7c5f106955d3a93af57c5710ba7f840f5909b5e43f8d531（ブロック 72,817,032）に topic 0x9f9a32e7f0271518f9b1895d0b1f2f4f73ed305e48b0a3782932094f9d00d948 が 2 本。これは keccak(`Kick(address,uint256,uint256,uint256)`)。データは 3 語。
  - 台帳の署名 `Kick(address,uint256,uint256,uint256,uint256)` は 0xd9413de5…で、このログに合わない。
  - 台帳の `Take(address,uint256,uint256,uint256,uint256,bool)`（0x2bdf39ba…）は BucketTake と同じ引数の並び。BucketTake は index が 1 つ多いので、Take は `Take(address,uint256,uint256,uint256,bool)`（0x4591b2df…）のはず。
- 結論：Kick は間違いと確かめた。Take は**未確認**（RPC の依頼 scout-20261222-2115-ajna-ethereum・base・arbitrum・optimism・polygon の答え待ち）。
- 直すところ（この役は bot に触らないので、判定役・メタ役へ）：bots/u_event_ledger/unit.py の 68〜69 行。
