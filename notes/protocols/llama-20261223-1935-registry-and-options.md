# DefiLlama の行のうち、番地がノートに無いものの続き（2026-12-23 19:35 JST、scout-pc）

番地（頭 8 桁）が notes・bots・requests のどれにも無い行は 4,082（親と子を別に数えた）。そのうち貸し借り・ステーブル・報酬の 8 つを契約まで読んだ。

| 行 | 読んだ契約 | 分かったこと | 判定 |
|---|---|---|---|
| Monolith Market（Ethereum、930 万ドル、no_logs） | 0x6d961c9dcf1ad73566822ba4b087892e3839b849・0xc68f3e777f28c52ff9db0276a14f59d96aa2f931 | 貸し借り 7 つ。だれでも・元手なしで清算できる | **取り手あり**（earners/2026-12-23-ethereum-monolith-swanusd-liquidation、保留） |
| Twyne（Ethereum、840 万ドル） | 0xb5eb1d005e389bef38161691e2083b4d86ff647a・0xa1517cce0be75700a8838ea1cee0dc383cd3a332 | 12-05 の 15 区間中 読めた 8 区間でログ 0 | 未確認（子の金庫の番地が要る） |
| Tangent（Ethereum、180 万ドル） | 0x214c8a1023b30032a2eded109146658c6d6f2781 | 同上 | 未確認 |
| Rezerve Lending・Rezerve Money（Ethereum、190 万ドル） | 0xb4444468e444f89e1c2cac2f1d3ee7e336cbd1f5 ほか 5 つ | 出たのはトークンの移動だけ。清算・報酬の印なし | 取れない（読めた範囲） |
| Alchemix v3（Ethereum、2,340 万ドル） | 0xdd56b00302e91c4c2b8246156bdeaa1cedc58984・0x2584e8b0616b3e750492c9629a3b27679c410cb9 | 表の番地は預かりの金庫で、貸し借りの本体ではない。清算の印なし | 未確認（本体の番地が要る） |
| Hydrex（Base） | 0xa1136031150e50b015b41f1ca6b2e99e49d8cb78（oHYDX） | 行使はだれでもできるが、売り場が無い | 取れない |
| Yearn（Ethereum、veYFI の dYFI） | 0x7dc3a74f0684fc026f9163c6d5c3c99fda2cf60a | 引き換え口の YFI が 0 | 取れない |
| Monad の Aave 型の貸し借り（名前は未確認） | 0x80f00661b13cc5f6ccd3885be7b4c9c67545d585 | 12-05 に 38 件以上、取り手 5 者以上 | 取れない（速さ勝負） |

候補の無い理由の残りは前の回と同じ（no_logs＝表の番地が工場・金庫でイベントを出さないものが大半）。
