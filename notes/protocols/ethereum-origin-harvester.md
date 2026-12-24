# ethereum Origin（OUSD・OETH）の古い Harvester：呼んだ人に売上の 2% が出る設定は残っているが、対象の戦略が 0（取れない）

2026-12-24 17:14 JST、scout-fable-pc。軸「harvest を呼んだ人に売上の一定率が出る金庫」。読んだのは公開 RPC（tools/rpc_quick.py、latest）。

- 仮説：Origin の Harvester は harvestAndSwap(address 戦略) をだれでも呼べて、報酬トークンを売った額の一定率（harvestRewardBps）が呼んだ人に出る。速さを競わない keeper の仕事になりうる。
- 測定（eth_call）：
  - OUSD の Harvester 0x21Fb5812D70B3396880D30e90D9e5C1202266c89：vaultAddress()＝0xE75D77B1…（OUSD の金庫）。rewardTokenConfigs(CRV)＝許容ずれ 300bps・**呼んだ人の取り分 200bps**・Uniswap V3 の入口。CVX は 100bps。COMP・AAVE も 100bps の設定が残る。
  - OETH の Harvester 0x0D017aFA83EAce9F10A8EC5B6E13941664A6785C：vaultAddress()＝0x39254033…（OETH の金庫）。CRV・CVX・BAL・AURA とも 200bps。
  - どちらの Harvester も報酬トークンの残高は 0。
  - 金庫の getAllStrategies()：OUSD 4 個（0x26a02ec4・0x3643cafa・0xb1d624fc・0xe0228db1）、OETH 2 個（0xba0e352a・0x25e1d468）。**6 個とも supportedStrategies(戦略)＝false**、無関係の番地からの harvestAndSwap(戦略) は 0x8892…（対象外の戦略）で取り消し。
  - いまの戦略の harvesterAddress() は 0x4ff1b9d9…（OUSD 側の governor と同じ番地）・0xd400341a…（harvestAndSwap も harvestAndTransfer もコードに無い）・0。古い Harvester を指す戦略は無い。
- 結論：**取れない**。2% の設定は残っているが、売る報酬を持ってくる戦略が 1 つも登録されていない。base の superOETH の側は番地を確かめておらず未確認。
- 同じ軸のほか（Beefy の callFee・Convex／Aura の earmark・Concentrator・Penpie・Yield Yak）は notes に結論があるので読み直していない。
