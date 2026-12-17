# aurora-0x8c14ea85：Bastion（Aurora の Compound v2 型）cNEAR の清算

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- 送り主 EOA 0x8e042adc… → 契約 0x06981319…（未検証、関数 0xcc6dfbd9）。7 日で 1 回。
- 証拠 0xc3af1c03：Trisolaris から WNEAR 1.5049 を借りて返済 → cNEAR 7.8805 を受け取り、その場で償還して WNEAR 1.6091 → Trisolaris に 1.5095 を返し、**送り主へ WNEAR 0.0996**。ガス代 0.0000410 ETH。→ 差し引き +0.0996 NEAR − 0.000041 ETH（数十セント未満、プラス）。
- 換金：cToken の償還が同じ取引で通った（この時点の getCash は足りていた）。借りと返しが同じ資産（NEAR）なので売値のずれは無い。
- 判定：**保留**（放置気味の古いプロトコルで競争が薄いが、Aurora に資金なし・規模が小さい）。深掘り [[2026-12-18-aurora-bastion-liq]]。
