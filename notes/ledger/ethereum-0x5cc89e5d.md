# ethereum-0x5cc89e5d：Yearn v2 の strategy（Curve msETH/WETH を Convex に預ける型）の harvest

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- 送り主 0x746b6dc0… → 0xf4f748d4…（work(address _strategy)、Keep3r 型のジョブ）。KeeperValidation・KeeperWork のログ＝**Keep3r の登録・担保（bond）が要る keeper** の仕事。
- 証拠 0xa3659dad：ガス代 0.001075 ETH（1.60 ドル）。KeeperWork の _payment 5.7848（単位のトークンは未確認、要約経由）。CRV 3,092（397 ドル）を回収。
- 判定：**まねない**（Ethereum・Keep3r の bond が要る・支払いのトークンと換金を確かめていない）。
