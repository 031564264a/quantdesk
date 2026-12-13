# 稼いでいる主体：Base 0xCa732A3D91AEfDBb89425b632720a05F650c3cF2（Beefy strategy の harvest 呼び出し）

出典：basescan の strategy 0xb5c2dfcdb21f8fadf8b933b8483d0a8ce32dae22・0xe2f0dfb9cb845c56d24606f1ac9910fb73e0232d の取引一覧（2026-12-14 02:10 JST に読んだもの。時刻はページ表示のまま）。

## 手口
- 呼んでいる関数：Beefy strategy の Harvest（harvest(address callFeeRecipient) 系）。対象の 2 つは同じ実装（BeaconProxy、実装 0x0FBf659A…8801、
  Code Reader に StrategyMerkl.sol）＝Merkl の報酬を売って複利に回す型。
- 頻度：0xb5c2 の直近 10 件中 4 件（12-11 11:41、12-11 21:31、12-12 08:23、12-12 23:56）、0xe2f0 の直近 10 件中 7 件（12-07〜12-13 03:00）。
  1 つの strategy にほぼ 10〜14 時間おき。
- 1 回のガス代：0.000014〜0.000024 ETH（約 0.02〜0.035 ドル、ETH 1,468 ドル）。
- 1 回いくら：ページからは分からない。keeper_paper_beefy の callReward() では 0xb5c2 が 0.0797 WETH（約 117 ドル）まで貯まっている（02:00 JST）。
  → u_beefy_check（この回に追加）が harvest の試算と過去の receipt から実額を出す。
- 速さ勝負か：違う。同じ strategy を 7 つの EOA（この主体、0xFFDcFbc4…、0xad1Ab618…、0x56DBA48F…、0xBb99DDe6…、0x24eeeAE8…、0x03d9964f…）が
  交代で呼び、間は数時間〜十数時間。ブロック内の位置は関係ない。

## 結論：未確定（実額の確認待ち）
- 7 つの EOA が交代で呼ぶ形は Beefy 自身の harvester 群とみられる（0x03d9964f は Beefy CLM の moveTicks も呼ぶ）。外部の主体かは未確認。
- callReward が本当に 100 ドル級なら、10 時間以上空く間に先に呼ぶのは取れる（gas_only、ガス 0.03 ドル）。過大なら取れない。
