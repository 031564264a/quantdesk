# 値段の更新を呼ぶと動く貸し借り・台帳の新しい行・research（2026-12-25 00:03〜00:18 JST、scout-pc）

## 1. 値段の更新を呼ぶと動く係（新しい道具 tools/scout_batch_pullprice.py）
なぜ：Aurora の Bastion は、保存された値段では健全、更新を呼ぶと割れている（earners/2026-12-25-aurora-bastion-pull-price）。同じ形がほかにあるか。
測り方：調査の表の Lending・CDP の番地と前の回の古い市場 6 つに、「値段 → 更新の関数 → 値段」を 1 回の eth_call で流す（公開 RPC、latest）。
結果：番地 1904 個（64 チェーン）、本体 125 個、値段 1194 本（うち読めない 220）、更新を呼ぶと動く 54 本、読めないチェーン 5（citrea, robinhood, somnia, vc, xdc）。動いたのは 3 つの名前だけ：
| 名前 | 中身 | 判定 |
|---|---|---|
| Bastion（aurora） | 借金 約 1.4 万ドル、担保の現金 約 61.6 万ドル。更新で ETH +18〜19%・BTC +11〜14%（2 回の測定） | まねられる（待つのは BTC の値下がり） |
| Green Planet（bsc、0xf54f9e70…・0x1e0c9d09…） | 値段の係がほとんど値の無いトークンに大きな値段を付けている。protocols/bsc-green-planet で閉じた時から変わらない | 取れない見込み |
| Agora（metis、0x3fe29d74…・0x92dcecea…） | 担保に使える市場の現金は kDAI の 約 3,200 ドルと LP の小口だけ | 作らない（coverage/type_by_chain_skip にある） |

限界：署名つきの値段が要る係（Pyth・RedStone）は動かない＝見えない。読めない値段 220 本。Bastion の更新の関数は番号（0x207c64fb）しか分からず、ほかの係が別の名前の関数を使っていれば見落とす。

## 2. 台帳（event_ledger の top 600 行・借り手 400 件）で番地がノートに無かったもの 15
| チェーン | 番地 | 何か | 判定 |
|---|---|---|---|
| pls | 0x7cd3ab83…・0x3474ad0e…・0x63fad997…（FiRM の写し）、0xcd888c9b…（Silo v1 の写し）、0xf65155c9…・0xd8553552…・0x0d903412…（Compound 型の写し） | 12-24 の夜の掃き取り | 手口はまねられる。[[2026-12-25-pls-forkcopy-firm-silo-sweep]] |
| arbitrum | 0xd059ce50d1f9c745fc353594b0861e89c49cf0e7・0xf001a854d20cd3deea0d56178b391a84daefff83（Aave 型）、0xdd21fd9dbbc81a0194895da7ee604d077ec6c183（Compound 型） | 送り主 0xefd516e9653bc000aeee3ba1cce06ad388ff7340 → 0x139a46da68e88a43922d67eacffd71bc381be45a。受領書 3 件の残りは 0.086 USDC・0.740 USDC.e・0.000086 WETH、ガス 0.00002〜0.00005 ETH | まねない（1 件 0.02〜0.7 ドル。合計 11 回・24 時間）。例 0xb78cd2f8b4b2beb2b078d3d335139eabd5302089253a5e9ce9214311a2e3ffaf |
| robinhood | 0x93ab7982…・0xbcb003b5…・0xfbeed8b2…・0xfedbf687… | Beefy の harvest、7 日で 1 回ずつ | まねない（報酬はガスなみ。受領書は読んでいない＝未確認） |
| ethereum | 借り手 0xbdcef632c613c2787d56b79651060a436485cb74（送り主 0x8da50515a4a0f7c85c86eada04a5a2ec75960377） | Morpho の一時借りでの裁定、3 日で 111 回。例 0xd74750383fb462e8d8fdfbf58114edf6fd93efa4d2cefaa7240a07dc3667ca78 は契約に +0.00027 WETH、ガス 0.000188 ETH | まねない（同じブロックの裁定、1 回 約 0.1 ドル） |

## 3. research の単位
132 本を見た（結果に取引なし 84 本）。拾った取引 354 件、まだ読んでいなかった 5 件を読んだ：
- avalanche 0xf48f506a51f9878c1127653d685a7ad4c3116112bf26cc737fab0b90b14edcf2（0x0869aedc… → 0x6507dcc5…）：DAI.e +0.0136、ガス 0.0358 AVAX＝マイナス。
- bsc 0x4d731ded06ea7bf5bde62a57da81dee1357e1234d1606acf56afbb07c03b8f38（0x9999b0cd…、ガス代 0）：WBNB 0.921 を native に戻している。行き先は読んでいない（未確認）。
- bsc 0xa67577b10eccd08e299eae9a8667d52304340cae65b1e65e87cba3ede31f467e：トークンを売って 13.78 USDT＝在庫の売り。
- optimism 0xfcf938451b1f941f0aefdc117632c9adae9e428a6c5f2eff018c1667c5ca365a（0xefd516e9… → 0x0cc26940…）：MAI +206.2（1 枚 約 0.0096 ドルなら 約 2 ドル）、ガス 0.00042 ETH（約 0.66 ドル）。
- avalanche 0x229fe1ac2a927dd4d2c1b48381e487aaf1e4792ad63f5c2e04e1403a34d651dc（同じ 0x0869aedc… → 0x6507dcc5…）：USDC.e +0.00388、ガス 0.0399 AVAX＝マイナス。
前の回の依頼 32 件（…1940-research-*）も読み直した：まねる相手 0（前の結論と同じ）。

## 4. 流し見の深掘り候補
ink 0xe8066be952c04435bd6526600ebed988463f6583 → 0xf7b2e8470afd73de13b6b7bda25d5ab181ea0400（0x8ae319f7818fd6472a008a51b6d9aa8e24cfed7c8200ea2304ebb6f68fb2ae08）：V4 のプールで片方を渡してもう片方を受け取る両替＝まねない。

## 5. pls の契約の全桁（coverage の突き合わせ用）
pls：0x7cd3ab8354289bef52c84c2bf0a54e3608e66b37・0x3474ad0e3a9775c9f68b415a7a9880b0cab9397a・0x63fad99705a255fe2d500e498dbb3a9ae5aa1ee8・0xcd888c9bd53c1ca49b9251f74cc93c73e22963fa・0xf65155c9595f99bfc193caff0aab6e2a98cf68ae・0xd8553552f8868c1ef160eedf031cf0bcf9686945・0x0d90341220fb052a3c5e79d8fb1c6f26f9c9fdc9
