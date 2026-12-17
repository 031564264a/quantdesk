# ethereum-0x8519be08：Ajna の ERC20Pool（Ethereum、DAI・wstETH を保有）の BucketTake

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- 7 日で 1 回、台帳の送り主の標本は 0 件。過去の呼び出しは準備金オークション（Kick Reserve・Take Reserves）が中心で、2024-01 から 2026-09 まで間が空く＝ほぼ放置のプール。
- Ajna の taker は遅く（kick から平均 7 時間）、bucketTake はプールの貸し手の quote と交換するので外の DEX が要らない（[[2026-12-18-ethereum-ajna-kickers]]）。
- 判定：**保留**（Ethereum はガス上限 0。Base の Ajna プールで同じ形を探すのが先）。
