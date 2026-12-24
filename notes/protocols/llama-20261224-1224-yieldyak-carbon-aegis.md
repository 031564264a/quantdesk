# DefiLlama の表から 4 行：Yield Yak・Carbon・Aegis（2026-12-24 12:24 JST、scout-pc）

| プロトコル | チェーン | TVL（表） | 理由（表） | 読んだこと | 判定 |
|---|---|---|---|---|---|
| Yield Yak（reinvest の呼び出し報酬） | avalanche | 571 万ドル | rpc_error | 直近 約 16 万ブロック（32 区間中 31 が読めた）で Reinvest（0xc7606d21ac05cd309191543e409f0845c016120563783d70e4f41419dc0ef234）は 8 件・4 金庫。だれでも `reinvest()`（0xfdb5a03e）を呼べる金庫が 2 つ（無関係の番地の eth_call が通った）。額は下の表 | **まねない**（報酬がガスより小さい） |
| Yield Yak Aggregator | arbitrum | 346 万ドル | no_logs | 表の番地 2 つはトークンと預け入れの契約。Reinvest のログは 32 区間とも読めず | 未確認 |
| Carbon Defi | sei・celo | — | — | 遅い競売（Vortex）を実測（ledger/sei-0x5715203b-carbon-vortex） | 取り手あり・まねない（1 回 約 0.02 ドル） |
| Aegis Markets | unichain | 81 万ドル | candidates 1 | 候補 0x898901c938e4602aa3bc4e5e0f8f3f7a1fd88e76 → 0x27c52abeea146737c72e699d0dacdc1cb9e29cec は前に読んだ相手（earners/unichain-0x27c52abe） | 前の判定のまま |

## Yield Yak の受領書（公開 RPC）
| 取引 | 呼び手 | 受け取り | ガス |
|---|---|---|---|
| 0xac2e54d368b468283ea0b3a00511badef6d9ead507fcb7f8e846a345c26220e0（金庫 0xd409169306f201ba9872ce7cb3d263c3704e568e） | 0xe4f269091158605404b82166aef11c6808db22a1 | 0.0000112 WAVAX | 0.00856 AVAX |
| 0x8221af213e724d02d90d931efafd26be2179d9f136131be079d44d8b37cd1595（金庫 0xfdffdf6dc4fb30bede8af0f78d42c5468f37324b） | 0x4da6fa436965c02fd72088e95eb84038ebc299aa | 396.7 OLIVE（取り分 5%）。プールは 3,230 万 OLIVE 対 39.4 AVAX なので 約 0.0005 AVAX | 0.00289 AVAX |
| 0xcf42fd543899a1ec33fed411b038626e24aa18df1c1aadc5f07c637928956950・0x4419fd2a62c12caff5dc61138434234c061ab970bf89233dad02d180a8c4b344・0x097f808b27f7c27788969621b836748fed57959f5043fed8b51558c1345724e9 | 契約の作成で動く 3 者（0x9cacc286f404fc73284e387df7e83208c9476709・0x3124c16053dda0a9e793e3429c68d247d53fe71f・0x000000733a6e2c3c16c69590983a16ef636e0372） | 作った契約で WAVAX をほどいた額 0.119・0.069・0.042（native の出入りを見ていないので利益ではない） | 0.058・0.023・0.014 |

- 落とし穴：`checkReward()` は当てにならない。0xd4091693… は 1,140.99 と返すが、直前の本物の報酬は 0.00112 WAVAX だった（桁の近さから、預けた JOE の枚数が混ざっている見込み。中身は未確認）。0xfdffdf6d… にはいま 12,827 OLIVE が溜まり、取り分 5% は 約 641 OLIVE ＝ 約 0.0008 AVAX。
- 仮説：放置された小さい金庫には報酬が溜まっている。測定：動いている 4 金庫の溜まり。結論：この 4 つには無い。イベントの出ていない（だれも呼んでいない）金庫は、この読み方では見えない＝未確認。

調査の表の候補 198 組（チェーン × 送り主）を番地の頭 8 桁で全部のノートと突き合わせ、送り主・呼び先のどちらもノートに無い組は 0。
