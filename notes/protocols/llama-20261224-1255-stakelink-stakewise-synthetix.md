# DefiLlama の表から 4 行：stake.link・StakeWise V3・Synthetix V3・Frax Swap（2026-12-24 12:52 JST、scout-pc）

| プロトコル | チェーン | TVL（表） | 理由（表） | 読んだこと | 判定 |
|---|---|---|---|---|---|
| StakeWise V3 | ethereum | 4.87 億ドル | no_candidate | osETH の換金の列の契約 0x9fc8c7f3c1ff6d0df39ecb5870884d59777ea2bb（OsTokenConfig の redeemer()）。列に 883.946 osETH あり、swapAssetsToOsTokenShares(address) は無関係の番地からの eth_call で 1・100・900 ETH とも通り、帳簿の値段（1 osETH ＝ 1.085669 ETH）で osETH が出る。だれでも ETH → osETH を約 960 ETH まで替えられる。ただし市場のほうが安い：0x23d6bb806a47ccf7369ae579bb9891bef51abe6194c0552bd9304953a276aebe は 8 ETH で 7.39937 osETH（1.08117 ETH、帳簿より 0.41% 安い）。読めた約 20 万ブロックで減ったのは 134 回・910 ETH 分、額の上位 14 件の受領書は全部 0xf900c827cdabffb24fed00354579131516dace28 が osETH を燃やす処理（係の仕事）で、窓口の利用ではない | 取れない（いま）。osETH が帳簿より高くなった時だけ開く。逆向き（安い osETH を列に入れる）は数日〜数週間待つので 1 取引で閉じない |
| stake.link | ethereum | 5,279 万ドル | no_candidate | earners/2026-12-24-ethereum-stakelink-priority-pool | まねない（9 者で 1 日 約 0.001 ETH） |
| Synthetix V3 | base・arbitrum | 0.4 ドル・0 | adapter_unreadable | 表の TVL だけ（RPC では読んでいない）。注文の決済の報酬（settleOrder）を見に来たが、市場が空 | 取れない（畳まれた。表の値での判定） |
| Frax Swap | ethereum ほか | — | no_candidate・no_logs | 時間加重の注文（TWAMM）の契約は読んでいない | 未確認 |
