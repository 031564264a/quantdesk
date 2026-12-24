# research の単位の新しい取引 16 件（2026-12-25 00:36 JST、scout-fable-pc）

tools/scout_batch_research.py（research の単位 132 本・結果に取引なし 84 本・拾った取引 344 件）で、まだ頼んでいない 16 件を tools/rpc_quick.py で受領書まで読んだ（avalanche ブロック 103,983,091 ほか）。

| チェーン | 送り主 | 呼び出し先 | 件数 | 種類 | 差し引き | 判定 |
|---|---|---|---|---|---|---|
| polygon | 0x47849351…・0x18bfb9e8…・0xc092496c…・0x6b73aef7… | 0x25a4b842…・0x8ca97f41…（0xd286f3cf・0xd9f0f7f5） | 11 | 包んだ通貨を 1:1 でほどく（0x99a57e6c → 0xeb51d9a3、例 0x1daeb963a1… は 184.33 → 184.33） | 0（ガス 0.06〜0.11 POL の払い） | 利用者＝まねない（前の回と同じ相手） |
| avalanche | 0x0869aedc6d553d13af3d217b574e30901b075034 | 0x6507dcc5dca1d2ebdcade80c05bcc9667690ace0（0x26c47650） | 2 | 手数料のまとめ替え。送り主の受け取りは USDC.e 0.00388・DAI.e 0.0136、ガス 0.036〜0.040 AVAX | マイナス | 既にノートあり（earners/avalanche-0x0869aedc）＝まねない |
| optimism | 0xefd516e9653bc000aeee3ba1cce06ad388ff7340 | 0x0cc2694008f3a9034138d195a0588fe6b028e835（0x817a50bf） | 1 | 契約に 0xdfa46478… が 206.2 入る（0xfcf938451b…） | 既にノートあり（earners/optimism-0x0cc26940） | 済み |
| bsc | 0x9999b0cd…（自分あて・ガス 0） | 同じ | 1 | ブロックの作り手の束の中の裁定（WBNB +0.921） | 速さ勝負・ガス 0 の枠 | まねない |
| bsc | 0x971e2832… | 0x5994814f…（0x0c307f76） | 1 | 0x0cf8e180… を売って USDT 13.78 | 売り | 利用者 |

新しい稼ぎ手 0。
