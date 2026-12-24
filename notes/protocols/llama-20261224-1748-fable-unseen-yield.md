# 調査の表：番地も名前もノートに無い「貸し借り以外」の行を 12 件読んだ（2026-12-24 17:48 JST、scout-fable-pc）

- 候補つき（earner_candidates あり）の行で、番地・名前がノートに無いものは 0 件（tools/scout_batch_llama_unseen.py --with-candidates --cats ""。index.json：protocols_with_candidates 171・tvl_share_done 1.0・chains_done_this_round 495）。
- そこで、候補の無い行のうち Yield・Yield Aggregator・Farm・Algo-Stables・Launchpad・Derivatives ほか（TVL 30 万ドル以上・番地も名前もノートに無い 355 行、うち番地のあるもの 29 行）から、harvest・複利・エポックの締めに「呼んだ人の取り分」がありそうな 12 行を選び、契約のコード（tools/rpc_quick.py の eth_getCode）に関数番号があるかを見た。
- 探した関数番号：harvest()・harvest(address)・callReward()・callFee()・rewardsAvailable()・earn()・compound()・reinvest()・checkReward()・REINVEST_REWARD_BIPS()・tend()・report()・allocateSeigniorage()・poke()・rebalance()・harvestAll()・claimAndCompound()。

| チェーン | 行（理由） | TVL（ドル） | 読んだ番地（コードの大きさ） | 見つかった関数 | 判定 |
|---|---|---|---|---|---|
| kaia | superearn（no_candidate） | 906 万 | 0x2e4e573d86c70688cd97d76bc5ddc1bb265bf5d6・0x1dc3de9f…（16,667 バイト）ほか 2 | totalAssets() だけ | 取れない（呼んだ人の取り分の入口なし） |
| hyperevm | harmonix-finance（no_logs） | 380 万 | 0x8085c67f122b7c7c7ab06864ac359536640f5e28（1,159 バイト＝代理） | なし | 未確認（代理の中身は読んでいない） |
| mezo | mezo-vaults（no_logs） | 193 万 | 0xb4d498029af77680cd1ef828b967f010d06c51cc（代理）・0x06291b67…（21,808 バイト） | totalAssets()・asset() | 取れない（入口なし） |
| hyperevm | pear-vaults（no_logs） | 179 万 | 0x038b9e0eef0f926682d3a9b1918611efec9cc741（121 バイト＝代理） | なし | 未確認（代理） |
| ethereum | gro（no_candidate） | 174 万 | 0x3ec8798b81485a254928b70cda1cf0a2bb0b74d7 ほか 3 | totalAssets() だけ | 取れない（入口なし） |
| monad | blueberry（no_logs） | 135 万 | 0xc2ddc1004ca0d6cc4bfd1dcd03dcf855bed8e670 ほか 1（45 バイト＝写し） | なし | 未確認（写しの元は読んでいない） |
| cronos | savanna-finance（no_logs、Algo-Stables） | 88 万 | 0xf8b9facb7b4410f5703eb29093302f2933d6e1aa ほか 3 | なし（allocateSeigniorage も無い） | 取れない（入口なし） |
| cronos | cgo-finance（no_logs） | 62 万 | 0x5795be23a2c330209849e0d1d19cc05755e23ca2（poolLength()＝預け場）・0x869c3e35… | poolLength() だけ | 取れない（預け場だけ） |
| polygon | autofarm（no_logs） | 48 万 | 0x9c57658139afb41949cebc07d806f37d29d13eea（earn() あり）・0x89d06557…（預け場） | earn() | 取れない（callFee・callReward の番号が無い＝呼んだ人の取り分なし。earn() をだれでも呼べるかは未確認） |
| xdc | fathom-vault（no_logs） | 47 万 | 0x0c6e3fd64d5f33eac0dccdd887a8c7512bcdb7d6（3,434 バイト） | なし | 取れない（入口なし） |
| fuse | solid-yield（no_candidate） | 42 万 | 0x75333830e7014e909535389a6e5b0c02aa62ca27 ほか 3 | なし | 取れない（入口なし） |
| cronos | autofarm（no_logs） | 33 万 | 0x864a0b7f8466247a0e44558d29cdc37d4623f213（earn() あり）・0x76b8c3ec… | earn() | 取れない（polygon と同じ） |

結論：12 行のうち、呼んだ人に取り分の出る形（Beefy の callFee・Yield Yak の REINVEST_REWARD_BIPS）は 0。代理・写しの 3 行は中身を読んでいないので未確認のまま。番地のある残り 17 行は Launchpad（pinksale・dxsale・legion・bio-protocol ほか）と Derivatives で、定価の窓口・競売の形ではないため読んでいない。
