# ethereum-0x9f132c6b：Yearn v2 の strategy の harvest（Harvested）

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- 24h に 1 回。送り主 0x5e95dfb4…（1 件）。
- Yearn v2 の harvest は Keep3r のジョブ（work(address)）か Yearn の keeper が呼ぶ型（[[ethereum-0x5cc89e5d]] で確認）。呼び出し自体に報酬は無く、Keep3r の登録と bond が要る。
- 判定：**まねない**（Ethereum・許可制寄り）。
