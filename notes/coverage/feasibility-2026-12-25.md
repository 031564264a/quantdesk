# 清算とアビトラができるチェーンと市場（2026-12-25 の結果）

「できる」は、仕組みとして通るかだけを見た結果。もうかるかは見ていない。

## 結論

| | できる | 確認した数 |
|---|---|---|
| 清算（EVM） | **1,438 市場・91 チェーン** | 6,449 市場 |
| 清算（EVM 以外） | **11 対象** | 26 対象 |
| アビトラ（EVM） | **38,173 組・134 チェーン** | 16 万組以上 |
| アビトラ（EVM 以外） | **42,035 組** | 約 14 万組 |
| 取引所 | 気配を直接読めた 129、2 つ以上で気配がある銘柄 6,146 | 1,572 |

清算とアビトラの両方ができる EVM のチェーンは 69。

## 清算ができない理由（EVM）

| 理由 | 市場 |
|---|---|
| 借入が無い | 4,437 |
| 停止中 | 99 |
| 権限が要る、または値段が読めない | 59 |
| 判定がつかない | 392 |

## 読むときの注意

- アビトラは小さい池が多い。Solana の 30,468 組のうち、2 番目に大きい池に 100 ドル以上あるのは 3,161 組。
- 確かめ方の強さが違う。Solana・Stellar・XRPL と Algorand の大半は、取引の試算ではなく計算式で確かめた。取引所は気配を見ただけ。
- テスト用とみられる 4 チェーン（XDC Apothem・Fuse Sparknet・Pione Zero・Base Vibenet）の、清算 24 市場とアビトラ 79 組は「できる」から外した。「確認した数」と下の「できない理由」には、テスト用のチェーンの分が残っている。
- まだ見つけていない市場がある。過去の記録を最後まで読めた EVM のチェーンは約 6 割。

## EVM のチェーンごとの数（できるものだけ）

| チェーン | 清算（市場） | アビトラ（組） |
|---|---|---|
| Ethereum Mainnet | 374 | 3805 |
| Polygon Mainnet | 168 | 7543 |
| PulseChain | 135 | 15304 |
| Sonic Mainnet | 98 | 408 |
| Aurora Mainnet | 97 | 99 |
| Base | 70 | 1543 |
| Fantom Opera | 59 | 570 |
| Arbitrum One | 53 | 903 |
| Avalanche C-Chain | 30 | 564 |
| Linea | 27 | 103 |
| BNB Smart Chain Mainnet | 17 | 1708 |
| Kaia Mainnet | 17 | 31 |
| Metis Andromeda Mainnet | 16 | 92 |
| zkSync Mainnet | 15 | 207 |
| Scroll | 15 | 78 |
| Tron Nile | 15 | 4 |
| Gnosis | 13 | 514 |
| Ethereum Classic | 12 | 21 |
| Core Blockchain Mainnet | 11 | 148 |
| Rootstock Mainnet | 11 | 9 |
| BOB | 10 | 8 |
| Fuse Mainnet | 9 | 172 |
| Kava | 9 | — |
| OP Mainnet | 8 | 252 |
| KCC Mainnet | 7 | 251 |
| Manta Pacific Mainnet | 7 | 37 |
| Plume Mainnet | 7 | 23 |
| Boba Network | 7 | 17 |
| Hemi | 7 | 14 |
| Ethpar Mainnet | 6 | — |
| Abstract | 5 | 92 |
| Ink | 5 | 26 |
| MegaETH Mainnet | 5 | 16 |
| Taiko | 5 | 12 |
| Bitlayer Mainnet | 4 | 5 |
| XDC Network | 3 | 107 |
| Robinhood Chain | 3 | 27 |
| Fraxtal | 3 | 12 |
| Miexs Smartchain | 3 | 1 |
| Nibiru cataclysm-1 | 3 | — |
| Flare Mainnet | 2 | 142 |
| Telos EVM Mainnet | 2 | 59 |
| Morph | 2 | 37 |
| katana | 2 | 15 |
| Wanchain | 2 | 13 |
| GOAT Network | 2 | 11 |
| Unichain | 2 | 8 |
| Monad | 2 | 8 |
| Unit Zero Mainnet | 2 | 7 |
| Tempo Mainnet Presto | 2 | 6 |
| Elastos Smart Chain | 2 | 5 |
| IOTA EVM | 2 | 3 |
| Mezo | 2 | 1 |
| quarkblockchain | 2 | — |
| Neon EVM Mainnet | 2 | — |
| zkLink Nova Mainnet | 2 | — |
| Elysium | 2 | — |
| Rollux Mainnet | 2 | — |
| Cronos Mainnet | 1 | 536 |
| opBNB Mainnet | 1 | 516 |
| Sei Network | 1 | 49 |
| Soneium | 1 | 41 |
| Chiliz Chain Mainnet | 1 | 39 |
| Astar | 1 | 36 |
| ApeChain | 1 | 22 |
| Flow EVM Mainnet | 1 | 14 |
| Oasys Mainnet | 1 | 13 |
| Plasma Mainnet | 1 | 11 |
| Pharos Mainnet | 1 | 10 |
| WEMIX3.0 Mainnet | 1 | 9 |
| DotOne Smart Chain | 1 | 7 |
| Arc | 1 | 5 |
| Igra Network | 1 | 2 |
| BOT Chain Mainnet | 1 | 2 |
| Mitosis | 1 | 1 |
| Redbelly Network Mainnet | 1 | 1 |
| Incentiv Mainnet | 1 | 1 |
| RISE | 1 | — |
| Gensyn Mainnet | 1 | — |
| Hydration | 1 | — |
| Acala Network | 1 | — |
| World Chain | 1 | — |
| Citrea Mainnet | 1 | — |
| Metal L2 | 1 | — |
| Hela Official Runtime Mainnet | 1 | — |
| eip155:1284 | 1 | — |
| Merlin Mainnet | 1 | — |
| X Layer Mainnet | 1 | — |
| Fluent | 1 | — |
| Stable Mainnet | 1 | — |
| exSat Mainnet | 1 | — |
| Arbitrum Nova | — | 892 |
| Shibarium | — | 249 |
| Sidra Chain | — | 102 |
| OKXChain Mainnet | — | 94 |
| FONChain Mainnet | — | 66 |
| Berachain | — | 61 |
| Zora | — | 43 |
| Cronos zkEVM Mainnet | — | 40 |
| Doma | — | 30 |
| Bitgert Mainnet | — | 24 |
| MultiVAC Mainnet | — | 23 |
| LUKSO Mainnet | — | 20 |
| ANUBIS Mainnet | — | 16 |
| Conflux eSpace | — | 11 |
| Q Mainnet | — | 8 |
| MintMe.com Coin | — | 8 |
| DBK Chain | — | 7 |
| Kasplex zkEVM Mainnet | — | 7 |
| MAP Protocol | — | 6 |
| Celo Mainnet | — | 6 |
| Mars Chain | — | 6 |
| Shape | — | 5 |
| Electroneum Mainnet | — | 4 |
| Syscoin Mainnet | — | 4 |
| Immutable zkEVM | — | 4 |
| JFIN Chain | — | 4 |
| LoraChain Mainnet | — | 4 |
| BitTorrent Chain Mainnet | — | 4 |
| Endurance Smart Chain Mainnet | — | 4 |
| Etica Mainnet | — | 4 |
| ZEUS Mainnet | — | 4 |
| Vana | — | 4 |
| Defi Oracle Meta Mainnet | — | 3 |
| Japan Open Chain Mainnet | — | 3 |
| Prom | — | 3 |
| AlienX Mainnet | — | 3 |
| DNetwork | — | 3 |
| Larissa Chain | — | 2 |
| Apollo Mainnet | — | 2 |
| Xphere Mainnet | — | 2 |
| Somnia Mainnet | — | 2 |
| MemeCore | — | 2 |
| U2U Solaris Mainnet | — | 2 |
| Swan Chain Mainnet | — | 2 |
| peaq | — | 2 |
| 0G Mainnet | — | 2 |
| Camp Network Mainnet | — | 2 |
| Beam | — | 1 |
| Graphlinq Blockchain Mainnet | — | 1 |
| NERO Mainnet | — | 1 |
| Rails | — | 1 |
| PointPay Mainnet | — | 1 |
| Intuition Mainnet | — | 1 |
| Reya Network | — | 1 |
| XRPL EVM Sidechain | — | 1 |
| Gate Layer | — | 1 |
| Autonity Mainnet | — | 1 |
| COTI | — | 1 |
| Neo X Mainnet | — | 1 |
| HSKChain | — | 1 |
| Cyber Mainnet | — | 1 |
| LadyChain | — | 1 |
| Haust Network | — | 1 |
| CTC Chain | — | 1 |
| Hydra Chain | — | 1 |

## 非 EVM のアビトラ

| チェーン | 候補 | 調べた | できる | できない | 判定がつかない | 未調査 |
|---|---|---|---|---|---|---|
| Solana | 120016 | 120016 | 30468 | 87793 | 1755 | 0 |
| TON | 4186 | 4186 | 1824 | 1682 | 680 | 0 |
| NEAR | 260 | 260 | 258 | 2 | 0 | 0 |
| Osmosis（ネイティブの池） | 377 | 377 | 275 | 102 | 0 | 0 |
| CosmWasm の DEX | 493 | 493 | 438 | 45 | 10 | 0 |
| Sui | 7516 | 7516 | 1139 | 6022 | 355 | 0 |
| Aptos | 616 | 616 | 95 | 58 | 463 | 0 |
| Starknet | 86 | 86 | 77 | 4 | 5 | 0 |
| Cardano | 490 | 490 | 298 | 0 | 192 | 0 |
| Stellar | 4812 | 4812 | 4419 | 393 | 200 | 0 |
| XRPL | 1777 | 1777 | 1424 | 353 | 0 | 0 |
| Algorand | 2157 | 2157 | 1262 | 468 | 427 | 0 |
| MultiversX | 33 | 33 | 32 | 0 | 1 | 0 |
| Hedera | 65 | 65 | 26 | 3 | 36 | 0 |
| ICP | 0 | 0 | 0 | 0 | 0 | 0 |

Solana・Stellar・XRPL と、Algorand の大半は取引の試算ではなく、台帳の状態と公式の計算式での計算。

## 非 EVM の清算（署名なしの試算）

| プロトコル | 判定 | 読んだ市場 | 借入のある市場 |
|---|---|---|---|
| JustLend | できる | 24 | 24 |
| Vesu | できる | 37 | 15 |
| Burrow | 判定がつかない | 26 | 22 |
| NAVI | できる | 35 | 32 |
| Scallop | できる | 34 | 26 |
| Save（旧 Solend） | できる | 604 | 319 |
| marginfi（P0） | 判定がつかない |  |  |
| Injective（無期限） | できる | 363 | 288 |
| Umee / UX | 判定がつかない |  |  |
| Echelon | 判定がつかない | 30 | 19 |
| dYdX v4 | できない |  |  |
| Hyperliquid | できない |  |  |
| Kava Lend（Hard） | できる | 17 | 7 |
| Kava CDP | できる | 10 | 8 |
| Mars | 判定がつかない | 6 | 4 |
| Mars red-bank（CosmWasm） | できる | 9 | 4 |
| Neptune（CosmWasm） | 判定がつかない | 3 | 3 |
| moneymarket（Anchor 型・CosmWasm） | できる | 13 | 6 |
| Nolus（CosmWasm） | できない（権限） | 123 | 2 |
| Suilend | できる | 46 | 29 |
| Aries | 判定がつかない |  |  |
| Kamino Lend | 判定がつかない |  |  |
| Drift | 判定がつかない |  |  |
| Folks Finance | 判定がつかない |  |  |
| EVAA | 判定がつかない |  |  |
| Liqwid | 判定がつかない |  |  |

## 取引所（気配の確認だけ。試算ではない）

- 気配を直接読めた 129。2 つ以上で気配がある銘柄 6146。

経緯と直した誤り：[2026-12-24-1400-coverage-enum.md](../2026-12-24-1400-coverage-enum.md)
