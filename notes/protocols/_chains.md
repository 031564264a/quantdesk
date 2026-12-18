# DefiLlama の全チェーン 611 と、各チェーンのページの一覧の行数（12-18 15:00 JST、tools/llama_survey.py の対象）

出どころ：チェーン＝api.llama.fi/chains2 の chainsUnique（611）。行数＝defillama.com/api/public/protocol-rankings の total（チェーンのページ defillama.com/chain/<名前> の「N protocols」と同じ。例 Arbitrum 1,079）。
chainId：DefiLlama の config・v2 → 無ければ chainlist（chainid.network）の正式名 → 確かな別名表。調べる前に eth_chainId で確かめる。

| # | チェーン | 行数 | chainId | 扱い |
|---|---|---|---|---|
| 1 | Ethereum | 1770 | 1 | RPC で確かめる |
| 2 | Solana | 634 |  | EVM でない（一覧だけ） |
| 3 | Tron | 75 | 728126428 | RPC で確かめる |
| 4 | Base | 1130 | 8453 | RPC で確かめる |
| 5 | BSC | 1223 | 56 | RPC で確かめる |
| 6 | Hyperliquid L1 | 426 |  | EVM だが chainId 不明（一覧だけ） |
| 7 | Arbitrum | 1079 | 42161 | RPC で確かめる |
| 8 | Robinhood Chain | 469 | 4663 | RPC で確かめる |
| 9 | Ink | 100 | 57073 | RPC で確かめる |
| 10 | Monad | 233 | 143 | RPC で確かめる |
| 11 | Polygon | 822 | 137 | RPC で確かめる |
| 12 | Arc | 137 | 5042 | RPC で確かめる |
| 13 | Bitcoin | 111 | 2203 | RPC で確かめる |
| 14 | Anubis | 7 |  | EVM だが chainId 不明（一覧だけ） |
| 15 | Avalanche | 612 | 43114 | RPC で確かめる |
| 16 | Stable | 39 | 988 | RPC で確かめる |
| 17 | OP Mainnet | 474 | 10 | RPC で確かめる |
| 18 | Plasma | 121 | 9745 | RPC で確かめる |
| 19 | Sui | 122 |  | EVM でない（一覧だけ） |
| 20 | X Layer | 99 | 196 | RPC で確かめる |
| 21 | Stellar | 46 |  | EVM でない（一覧だけ） |
| 22 | Pharos | 26 | 1672 | RPC で確かめる |
| 23 | Provenance | 3 |  | EVM でない（一覧だけ） |
| 24 | Near | 45 |  | EVM でない（一覧だけ） |
| 25 | Flare | 57 | 14 | RPC で確かめる |
| 26 | Gnosis | 138 | 100 | RPC で確かめる |
| 27 | Tempo | 33 | 4217 | RPC で確かめる |
| 28 | Cronos | 169 | 25 | RPC で確かめる |
| 29 | Mixin | 7 |  | EVM でない（一覧だけ） |
| 30 | dYdX | 5 |  | EVM でない（一覧だけ） |
| 31 | PulseChain | 56 | 369 | RPC で確かめる |
| 32 | Mantle | 178 | 5000 | RPC で確かめる |
| 33 | Rootstock | 47 | 30 | RPC で確かめる |
| 34 | Stacks | 16 |  | EVM でない（一覧だけ） |
| 35 | Cardano | 68 |  | EVM でない（一覧だけ） |
| 36 | TON | 100 |  | EVM でない（一覧だけ） |
| 37 | Starknet | 64 |  | EVM でない（一覧だけ） |
| 38 | RISE | 8 | 4153 | RPC で確かめる |
| 39 | Algorand | 35 | 4160 | RPC で確かめる |
| 40 | XPR Network | 3 |  | EVM でない（一覧だけ） |
| 41 | Hydration | 2 | 222222 | RPC で確かめる |
| 42 | Vaulta | 24 |  | EVM でない（一覧だけ） |
| 43 | Aptos | 89 |  | EVM でない（一覧だけ） |
| 44 | XRPL | 32 |  | EVM でない（一覧だけ） |
| 45 | THORChain | 12 |  | EVM でない（一覧だけ） |
| 46 | World Chain | 64 | 480 | RPC で確かめる |
| 47 | Berachain | 169 | 80094 | RPC で確かめる |
| 48 | Katana | 59 | 747474 | RPC で確かめる |
| 49 | Morph | 43 | 2818 | RPC で確かめる |
| 50 | Hedera | 30 | 295 | RPC で確かめる |
| 51 | Unichain | 133 | 130 | RPC で確かめる |
| 52 | Elysium | 64 | 99901 | RPC で確かめる |
| 53 | Linea | 229 | 59144 | RPC で確かめる |
| 54 | Sei | 109 | 1329 | RPC で確かめる |
| 55 | Fraxtal | 43 | 252 | RPC で確かめる |
| 56 | Canton | 9 |  | EVM でない（一覧だけ） |
| 57 | Etherlink | 27 | 42793 | RPC で確かめる |
| 58 | Strato Chain | 2 | 123354377739506 | RPC で確かめる |
| 59 | Injective | 46 | 1776 | RPC で確かめる |
| 60 | Celo | 114 | 42220 | RPC で確かめる |
| 61 | Immutable zkEVM | 17 | 13371 | RPC で確かめる |
| 62 | MultiversX | 19 |  | EVM でない（一覧だけ） |
| 63 | ReyaChain | 4 | 1729 | RPC で確かめる |
| 64 | Sonic | 212 | 146 | RPC で確かめる |
| 65 | Soneium | 72 | 1868 | RPC で確かめる |
| 66 | MegaETH | 96 | 4326 | RPC で確かめる |
| 67 | Kava | 137 | 2222 | RPC で確かめる |
| 68 | ZKsync Era | 188 | 324 | RPC で確かめる |
| 69 | Flow | 24 | 747 | RPC で確かめる |
| 70 | Ronin | 35 | 2020 | RPC で確かめる |
| 71 | Bifrost Network | 4 | 3068 | RPC で確かめる |
| 72 | Merlin | 32 | 4200 | RPC で確かめる |
| 73 | Citrea | 22 | 4114 | RPC で確かめる |
| 74 | Fluent | 5 | 25363 | RPC で確かめる |
| 75 | ICP | 17 |  | EVM でない（一覧だけ） |
| 76 | Kaia | 86 | 8217 | RPC で確かめる |
| 77 | Waves | 12 |  | EVM でない（一覧だけ） |
| 78 | Osmosis | 25 |  | EVM でない（一覧だけ） |
| 79 | Fuel Ignition | 14 |  | EVM だが chainId 不明（一覧だけ） |
| 80 | Tezos | 20 |  | EVM でない（一覧だけ） |
| 81 | Bitcoincash | 12 |  | EVM でない（一覧だけ） |
| 82 | KUB | 14 | 96 | RPC で確かめる |
| 83 | Initia | 3 |  | EVM でない（一覧だけ） |
| 84 | Ontology | 2 |  | 同じ chainId の別名（一覧だけ） |
| 85 | Scroll | 199 | 534352 | RPC で確かめる |
| 86 | BOB | 54 | 60808 | RPC で確かめる |
| 87 | Conflux | 23 |  | EVM でない（一覧だけ） |
| 88 | Verus | 1 |  | EVM でない（一覧だけ） |
| 89 | Manta | 89 | 169 | RPC で確かめる |
| 90 | Aurora | 80 | 1313161554 | RPC で確かめる |
| 91 | Movement | 19 | 3073 | RPC で確かめる |
| 92 | Somnia Tokyo | 1 | 50321 | RPC で確かめる |
| 93 | GateLayer | 4 | 10088 | RPC で確かめる |
| 94 | Gala | 1 |  | EVM でない（一覧だけ） |
| 95 | Fantom | 342 | 250 | RPC で確かめる |
| 96 | ALEO | 5 |  | EVM でない（一覧だけ） |
| 97 | Zcash | 8 |  | EVM でない（一覧だけ） |
| 98 | Bifrost | 2 |  | 同じ chainId の別名（一覧だけ） |
| 99 | WEMIX3.0 | 13 | 1111 | RPC で確かめる |
| 100 | Terra2 | 19 |  | EVM でない（一覧だけ） |
| 101 | XDC | 34 | 50 | RPC で確かめる |
| 102 | ZIG Chain | 6 | 944 | RPC で確かめる |
| 103 | BSquared | 28 |  | EVM だが chainId 不明（一覧だけ） |
| 104 | Filecoin | 23 | 314 | RPC で確かめる |
| 105 | Metis | 82 | 1088 | RPC で確かめる |
| 106 | Abstract | 58 | 2741 | RPC で確かめる |
| 107 | Boba | 48 | 288 | RPC で確かめる |
| 108 | Beam | 4 | 4337 | RPC で確かめる |
| 109 | ApeChain | 49 | 33139 | RPC で確かめる |
| 110 | Dexalot | 1 | 432204 | RPC で確かめる |
| 111 | Telos | 53 | 40 | RPC で確かめる |
| 112 | ENI | 5 | 173 | RPC で確かめる |
| 113 | Somnia | 20 | 5031 | RPC で確かめる |
| 114 | Doge | 14 |  | EVM でない（一覧だけ） |
| 115 | Doma | 5 | 97477 | RPC で確かめる |
| 116 | 0G | 24 | 16661 | RPC で確かめる |
| 117 | opBNB | 69 | 204 | RPC で確かめる |
| 118 | NEO | 7 |  | EVM でない（一覧だけ） |
| 119 | IoTeX | 29 | 4689 | RPC で確かめる |
| 120 | Hemi | 67 | 43111 | RPC で確かめる |
| 121 | Litecoin | 18 |  | EVM でない（一覧だけ） |
| 122 | Astar | 48 | 592 | RPC で確かめる |
| 123 | ADI | 5 | 36900 | RPC で確かめる |
| 124 | Wanchain | 12 | 888 | RPC で確かめる |
| 125 | Obyte | 8 |  | EVM でない（一覧だけ） |
| 126 | Chiliz | 13 | 88888 | RPC で確かめる |
| 127 | Plume Mainnet | 68 | 98866 | RPC で確かめる |
| 128 | Prom | 3 | 277 | RPC で確かめる |
| 129 | Ergo | 12 |  | EVM でない（一覧だけ） |
| 130 | Starcoin | 3 |  | EVM でない（一覧だけ） |
| 131 | KCC | 29 | 321 | RPC で確かめる |
| 132 | Terra Classic | 41 |  | EVM でない（一覧だけ） |
| 133 | Mode | 110 | 34443 | RPC で確かめる |
| 134 | Supra | 9 | 535558 | RPC で確かめる |
| 135 | Inertia | 1 |  | EVM でない（一覧だけ） |
| 136 | Xphere | 3 | 20250217 | RPC で確かめる |
| 137 | Peaq | 5 | 3338 | RPC で確かめる |
| 138 | Bitlayer | 42 | 200901 | RPC で確かめる |
| 139 | IOTA | 7 |  | 同じ chainId の別名（一覧だけ） |
| 140 | MANTRA | 8 | 5887 | RPC で確かめる |
| 141 | Krown Network | 3 | 1983 | RPC で確かめる |
| 142 | Nibiru | 19 | 6900 | RPC で確かめる |
| 143 | Cronos zkEVM | 18 | 388 | RPC で確かめる |
| 144 | CORE | 75 | 1116 | RPC で確かめる |
| 145 | MAP Protocol | 8 | 22776 | RPC で確かめる |
| 146 | Arbitrum Nova | 18 | 42170 | RPC で確かめる |
| 147 | Axiome | 1 |  | EVM でない（一覧だけ） |
| 148 | Gno.land | 1 |  | EVM でない（一覧だけ） |
| 149 | Igra | 5 | 38833 | RPC で確かめる |
| 150 | Wax | 16 |  | EVM でない（一覧だけ） |
| 151 | Alephium | 10 |  | EVM でない（一覧だけ） |
| 152 | Fuse | 35 | 122 | RPC で確かめる |
| 153 | AB | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 154 | Theta | 5 | 361 | RPC で確かめる |
| 155 | EthereumPoW | 17 | 10001 | RPC で確かめる |
| 156 | Nolus | 2 |  | EVM でない（一覧だけ） |
| 157 | Oasis Emerald | 19 | 42262 | RPC で確かめる |
| 158 | Elastos | 3 | 20 | RPC で確かめる |
| 159 | Shape | 10 | 360 | RPC で確かめる |
| 160 | Chainflip | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 161 | Oasis Sapphire | 7 | 23294 | RPC で確かめる |
| 162 | Oasys | 5 | 248 | RPC で確かめる |
| 163 | Bittorrent | 14 | 199 | RPC で確かめる |
| 164 | VeChain | 7 | 100009 | RPC で確かめる |
| 165 | XO | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 166 | Taiko | 77 | 167000 | RPC で確かめる |
| 167 | Quai | 2 | 9 | RPC で確かめる |
| 168 | Archway | 10 |  | EVM でない（一覧だけ） |
| 169 | Acala | 8 | 787 | RPC で確かめる |
| 170 | Shido | 2 | 9008 | RPC で確かめる |
| 171 | Electroneum | 3 | 52014 | RPC で確かめる |
| 172 | Radix | 20 |  | EVM でない（一覧だけ） |
| 173 | XPLA | 5 |  | EVM でない（一覧だけ） |
| 174 | Dymension | 6 | 1100 | RPC で確かめる |
| 175 | Zkfair | 16 | 42766 | RPC で確かめる |
| 176 | Kasplex | 4 |  | EVM でない（一覧だけ） |
| 177 | Zircuit | 30 | 48900 | RPC で確かめる |
| 178 | CosmosHub | 16 |  | EVM でない（一覧だけ） |
| 179 | W Chain | 1 | 171717 | RPC で確かめる |
| 180 | Asset Chain | 4 | 42420 | RPC で確かめる |
| 181 | Mezo | 14 | 31612 | RPC で確かめる |
| 182 | QIE | 2 | 1990 | RPC で確かめる |
| 183 | Viction | 10 | 88 | RPC で確かめる |
| 184 | RENEC | 2 |  | EVM でない（一覧だけ） |
| 185 | Oraichain | 5 | 108160679 | RPC で確かめる |
| 186 | Chia | 1 |  | EVM でない（一覧だけ） |
| 187 | Pepu | 2 | 97741 | RPC で確かめる |
| 188 | QOM | 1 | 33303 | RPC で確かめる |
| 189 | Coti | 8 | 2632500 | RPC で確かめる |
| 190 | Data Network | 22 | 1514 | RPC で確かめる |
| 191 | Zilliqa | 7 |  | EVM でない（一覧だけ） |
| 192 | Agoric | 3 |  | EVM でない（一覧だけ） |
| 193 | Songbird | 6 | 19 | RPC で確かめる |
| 194 | EthereumClassic | 12 | 61 | RPC で確かめる |
| 195 | Dash | 6 |  | EVM でない（一覧だけ） |
| 196 | Dungeon | 2 |  | EVM でない（一覧だけ） |
| 197 | LaChain Network | 2 | 274 | RPC で確かめる |
| 198 | Voi Network | 2 |  | EVM でない（一覧だけ） |
| 199 | Ultron | 3 | 1231 | RPC で確かめる |
| 200 | Rollux | 6 | 570 | RPC で確かめる |
| 201 | Fogo | 7 |  | EVM でない（一覧だけ） |
| 202 | smartBCH | 23 | 10000 | RPC で確かめる |
| 203 | Qubic | 2 |  | EVM でない（一覧だけ） |
| 204 | Lens | 11 | 232 | RPC で確かめる |
| 205 | TAC | 18 | 239 | RPC で確かめる |
| 206 | Eclipse | 15 |  | EVM でない（一覧だけ） |
| 207 | Kadena | 8 |  | EVM でない（一覧だけ） |
| 208 | EnergyWeb | 1 | 246 | RPC で確かめる |
| 209 | SKALE Europa | 4 | 2046399126 | RPC で確かめる |
| 210 | Juno | 11 |  | EVM でない（一覧だけ） |
| 211 | Redbelly | 3 | 151 | RPC で確かめる |
| 212 | Chromia | 2 |  | EVM でない（一覧だけ） |
| 213 | Energi | 2 | 39797 | RPC で確かめる |
| 214 | Shibarium | 21 | 109 | RPC で確かめる |
| 215 | GOAT | 16 | 2345 | RPC で確かめる |
| 216 | Zora | 24 | 7777777 | RPC で確かめる |
| 217 | Hydra Chain | 1 | 4488 | RPC で確かめる |
| 218 | Meter | 14 | 82 | RPC で確かめる |
| 219 | BESC Hyperchain | 2 | 2372 | RPC で確かめる |
| 220 | Libre | 1 |  | EVM でない（一覧だけ） |
| 221 | Keeta | 2 |  | EVM でない（一覧だけ） |
| 222 | OpenGPU | 1 | 1071 | RPC で確かめる |
| 223 | Karura | 3 | 686 | RPC で確かめる |
| 224 | XRPL EVM | 9 | 1440000 | RPC で確かめる |
| 225 | Persistence One | 4 |  | EVM でない（一覧だけ） |
| 226 | VirBiCoin | 1 | 329 | RPC で確かめる |
| 227 | LightLink | 10 | 1890 | RPC で確かめる |
| 228 | Areum Network | 1 | 463 | RPC で確かめる |
| 229 | Bittensor EVM | 5 | 964 | RPC で確かめる |
| 230 | Matchain | 6 | 698 | RPC で確かめる |
| 231 | Stratis | 3 | 105105 | RPC で確かめる |
| 232 | zkLink Nova | 31 | 810180 | RPC で確かめる |
| 233 | svmBNB | 1 |  | EVM でない（一覧だけ） |
| 234 | GANchain | 1 | 4048 | RPC で確かめる |
| 235 | aelf | 1 |  | EVM でない（一覧だけ） |
| 236 | Zeniq | 1 | 383414847825 | RPC で確かめる |
| 237 | Aura Network | 2 | 6322 | RPC で確かめる |
| 238 | Chihuahua | 6 |  | EVM でない（一覧だけ） |
| 239 | Unit Zero | 6 | 88811 | RPC で確かめる |
| 240 | GoChain | 1 | 60 | RPC で確かめる |
| 241 | Q Protocol | 4 | 35441 | RPC で確かめる |
| 242 | Rayls | 3 | 72957 | RPC で確かめる |
| 243 | VinuChain | 4 | 207 | RPC で確かめる |
| 244 | Xai | 5 | 660279 | RPC で確かめる |
| 245 | Vara | 3 |  | EVM でない（一覧だけ） |
| 246 | MultiVAC | 1 | 62621 | RPC で確かめる |
| 247 | XION | 2 |  | EVM でない（一覧だけ） |
| 248 | Kaspa | 1 |  | EVM でない（一覧だけ） |
| 249 | Babylon Genesis | 6 |  | EVM でない（一覧だけ） |
| 250 | Neo X Mainnet | 3 | 47763 | RPC で確かめる |
| 251 | Eden | 1 | 714 | RPC で確かめる |
| 252 | Cyber | 6 | 7560 | RPC で確かめる |
| 253 | Soon Network | 2 |  | EVM でない（一覧だけ） |
| 254 | GGCHAIN | 1 | 2121217 | RPC で確かめる |
| 255 | Bitgert | 12 | 32520 | RPC で確かめる |
| 256 | Swan | 1 | 254 | RPC で確かめる |
| 257 | HSK Chain | 9 | 177 | RPC で確かめる |
| 258 | Maya L2 | 1 | 6292 | RPC で確かめる |
| 259 | Bostrom | 2 |  | EVM でない（一覧だけ） |
| 260 | OntologyEVM | 5 | 58 | RPC で確かめる |
| 261 | Etica | 1 | 61803 | RPC で確かめる |
| 262 | EDU Chain | 8 | 41923 | RPC で確かめる |
| 263 | Althea | 1 | 258432 | RPC で確かめる |
| 264 | CookieChain | 7 |  | EVM でない（一覧だけ） |
| 265 | Namada | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 266 | Aeternity | 1 |  | EVM でない（一覧だけ） |
| 267 | Bitcoin Swap | 1 | 482120 | RPC で確かめる |
| 268 | HeLa | 3 | 8668 | RPC で確かめる |
| 269 | Camp Network | 4 | 484 | RPC で確かめる |
| 270 | Vana | 9 | 1480 | RPC で確かめる |
| 271 | Endurance | 5 | 648 | RPC で確かめる |
| 272 | Darwinia | 2 | 46 | RPC で確かめる |
| 273 | Luxa | 1 |  | EVM でない（一覧だけ） |
| 274 | JOC | 1 | 81 | RPC で確かめる |
| 275 | MTT Network | 1 | 6880 | RPC で確かめる |
| 276 | HAQQ | 5 | 11235 | RPC で確かめる |
| 277 | Shiden | 7 | 336 | RPC で確かめる |
| 278 | AB Chain | 1 |  | EVM でない（一覧だけ） |
| 279 | AFX L1 | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 280 | AILayer | 6 | 2649 | RPC で確かめる |
| 281 | ALV | 3 |  | EVM だが chainId 不明（一覧だけ） |
| 282 | AO | 1 |  | EVM でない（一覧だけ） |
| 283 | Adventure Layer | 0 |  | EVM だが chainId 不明（一覧だけ） |
| 284 | AirDAO | 4 | 16718 | RPC で確かめる |
| 285 | Akash | 2 |  | EVM でない（一覧だけ） |
| 286 | Aleph Zero EVM | 2 | 41455 | RPC で確かめる |
| 287 | AlienX | 0 | 10241024 | RPC で確かめる |
| 288 | Allora | 1 |  | EVM でない（一覧だけ） |
| 289 | AlphaSec | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 290 | Amadeus | 1 |  | EVM でない（一覧だけ） |
| 291 | Ancient8 | 7 | 888888888 | RPC で確かめる |
| 292 | Andromeda | 1 |  | EVM でない（一覧だけ） |
| 293 | Apex Fusion | 1 | 9069 | RPC で確かめる |
| 294 | Appchain | 2 | 466 | RPC で確かめる |
| 295 | Artela | 4 | 11820 | RPC で確かめる |
| 296 | Arweave | 0 |  | EVM でない（一覧だけ） |
| 297 | AssetMantle | 1 |  | EVM でない（一覧だけ） |
| 298 | Astar zkEVM | 10 | 3776 | RPC で確かめる |
| 299 | Aster | 4 |  | EVM でない（一覧だけ） |
| 300 | Axelar | 1 |  | EVM でない（一覧だけ） |
| 301 | B3 | 3 | 8333 | RPC で確かめる |
| 302 | BCHyper | 1 | 3030 | RPC で確かめる |
| 303 | BEVM | 8 | 11501 | RPC で確かめる |
| 304 | BEVM Canary | 1 | 1501 | RPC で確かめる |
| 305 | BOT Chain | 4 | 677 | RPC で確かめる |
| 306 | BSV Blockchain | 0 |  | EVM でない（一覧だけ） |
| 307 | BULK | 1 |  | EVM でない（一覧だけ） |
| 308 | Bahamut | 9 | 5165 | RPC で確かめる |
| 309 | BandChain | 2 |  | EVM でない（一覧だけ） |
| 310 | Bitcichain | 1 | 1907 | RPC で確かめる |
| 311 | Bitindi | 2 | 4099 | RPC で確かめる |
| 312 | Bitnet | 1 | 210 | RPC で確かめる |
| 313 | Bitrock | 2 | 7171 | RPC で確かめる |
| 314 | Bittensor | 7 |  | EVM でない（一覧だけ） |
| 315 | Blast | 203 | 81457 | RPC で確かめる |
| 316 | Boba_Avax | 1 | 43288 | RPC で確かめる |
| 317 | Boba_Bnb | 3 | 56288 | RPC で確かめる |
| 318 | Bone | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 319 | Botanix | 18 | 3637 | RPC で確かめる |
| 320 | BounceBit | 9 | 6001 | RPC で確かめる |
| 321 | Bullet | 1 |  | EVM でない（一覧だけ） |
| 322 | Bytomsidechain | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 323 | CLV | 6 | 1024 | RPC で確かめる |
| 324 | CMP | 1 | 256256 | RPC で確かめる |
| 325 | CSC | 5 | 52 | RPC で確かめる |
| 326 | Cabal | 1 |  | EVM でない（一覧だけ） |
| 327 | Callisto | 1 | 820 | RPC で確かめる |
| 328 | Canto | 27 | 7700 | RPC で確かめる |
| 329 | Capx Chain | 1 | 757 | RPC で確かめる |
| 330 | Carbon | 5 | 9790 | RPC で確かめる |
| 331 | Casper | 0 |  | EVM でない（一覧だけ） |
| 332 | Celestia | 8 |  | EVM でない（一覧だけ） |
| 333 | Cheqd | 1 |  | EVM でない（一覧だけ） |
| 334 | Civitia | 1 |  | EVM でない（一覧だけ） |
| 335 | Codex | 2 | 81224 | RPC で確かめる |
| 336 | Comdex | 6 |  | EVM でない（一覧だけ） |
| 337 | Concordium | 1 |  | EVM でない（一覧だけ） |
| 338 | Constellation | 1 |  | EVM でない（一覧だけ） |
| 339 | Coreum | 1 |  | EVM でない（一覧だけ） |
| 340 | Corn | 14 | 21000000 | RPC で確かめる |
| 341 | Crab | 1 | 44 | RPC で確かめる |
| 342 | Crescent | 1 |  | EVM でない（一覧だけ） |
| 343 | Cronos POS | 1 |  | EVM でない（一覧だけ） |
| 344 | CrossFi | 3 | 4158 | RPC で確かめる |
| 345 | Cube | 3 | 1818 | RPC で確かめる |
| 346 | Cudos | 1 |  | EVM でない（一覧だけ） |
| 347 | Curio | 1 | 836542336838601 | RPC で確かめる |
| 348 | DChain | 1 | 2716446429837000 | RPC で確かめる |
| 349 | DFK | 3 | 53935 | RPC で確かめる |
| 350 | DFS Network | 1 |  | EVM でない（一覧だけ） |
| 351 | DSC | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 352 | Dango Mainnet | 1 |  | EVM でない（一覧だけ） |
| 353 | DeFiChain EVM | 2 | 1130 | RPC で確かめる |
| 354 | DeFiVerse | 1 | 16116 | RPC で確かめる |
| 355 | Decentr | 1 |  | EVM でない（一覧だけ） |
| 356 | Decred | 0 |  | EVM でない（一覧だけ） |
| 357 | Defi Oracle Meta | 1 | 138 | RPC で確かめる |
| 358 | DefiChain | 3 |  | 同じ chainId の別名（一覧だけ） |
| 359 | Degen | 12 | 666666666 | RPC で確かめる |
| 360 | Deri Chain | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 361 | Derive Chain | 2 | 957 | RPC で確かめる |
| 362 | Derive V3 | 2 |  | EVM だが chainId 不明（一覧だけ） |
| 363 | Dexit | 3 | 877 | RPC で確かめる |
| 364 | Dogechain | 51 | 2000 | RPC で確かめる |
| 365 | DuckChain | 4 | 5545 | RPC で確かめる |
| 366 | Dusk | 2 |  | EVM でない（一覧だけ） |
| 367 | ENULS | 3 | 119 | RPC で確かめる |
| 368 | EOS EVM | 9 | 17777 | RPC で確かめる |
| 369 | ETHF | 1 | 513100 | RPC で確かめる |
| 370 | Earnm | 0 |  | EVM だが chainId 不明（一覧だけ） |
| 371 | Echelon | 3 |  | EVM だが chainId 不明（一覧だけ） |
| 372 | Echelon Initia | 1 |  | EVM でない（一覧だけ） |
| 373 | Elys | 3 |  | EVM でない（一覧だけ） |
| 374 | Elysium Blockchain | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 375 | Embr | 0 |  | EVM だが chainId 不明（一覧だけ） |
| 376 | Empire | 1 | 3693 | RPC で確かめる |
| 377 | Equilibrium | 1 |  | EVM でない（一覧だけ） |
| 378 | Eteria | 1 | 140 | RPC で確かめる |
| 379 | Ethereal | 4 | 5064014 | RPC で確かめる |
| 380 | Eventum | 2 | 161803 | RPC で確かめる |
| 381 | Everclear | 3 | 25327 | RPC で確かめる |
| 382 | Everscale | 2 |  | EVM でない（一覧だけ） |
| 383 | Evmos | 27 | 9001 | RPC で確かめる |
| 384 | FSC | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 385 | Fetch Hub | 1 |  | EVM でない（一覧だけ） |
| 386 | Findora | 4 | 2152 | RPC で確かめる |
| 387 | Fluence | 2 | 9999999 | RPC で確かめる |
| 388 | Flux | 0 |  | EVM でない（一覧だけ） |
| 389 | Flynet | 0 |  | EVM だが chainId 不明（一覧だけ） |
| 390 | Form Network | 4 | 478 | RPC で確かめる |
| 391 | Forma | 1 | 984122 | RPC で確かめる |
| 392 | FunctionX | 4 | 530 | RPC で確かめる |
| 393 | Funki | 2 | 33979 | RPC で確かめる |
| 394 | Fusion | 3 | 32659 | RPC で確かめる |
| 395 | GRVT | 2 |  | EVM だが chainId 不明（一覧だけ） |
| 396 | GRX Chain | 1 | 1110 | RPC で確かめる |
| 397 | Genesys | 2 | 16507 | RPC で確かめる |
| 398 | Genshiro | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 399 | Gensyn | 5 | 685689 | RPC で確かめる |
| 400 | Glue | 1 | 1300 | RPC で確かめる |
| 401 | Godwoken | 3 | 71394 | RPC で確かめる |
| 402 | GodwokenV1 | 6 | 71402 | RPC で確かめる |
| 403 | Goerli | 2 | 5 | RPC で確かめる |
| 404 | Gravity by Galxe | 23 | 1625 | RPC で確かめる |
| 405 | GravityBridge | 3 |  | EVM でない（一覧だけ） |
| 406 | Grove | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 407 | HPB | 1 | 269 | RPC で確かめる |
| 408 | HPP | 0 | 190415 | RPC で確かめる |
| 409 | Ham | 1 | 5112 | RPC で確かめる |
| 410 | Harmony | 65 | 1666600000 | RPC で確かめる |
| 411 | Haven1 | 2 | 8811 | RPC で確かめる |
| 412 | Heco | 50 | 128 | RPC で確かめる |
| 413 | Heiko | 1 |  | EVM でない（一覧だけ） |
| 414 | Heima | 0 | 212013 | RPC で確かめる |
| 415 | Hibachi | 2 |  | EVM だが chainId 不明（一覧だけ） |
| 416 | Hoo | 4 | 70 | RPC で確かめる |
| 417 | Horizen EON | 8 | 7332 | RPC で確かめる |
| 418 | Horizen L3 | 0 | 26514 | RPC で確かめる |
| 419 | Hotstuff | 1 |  | EVM でない（一覧だけ） |
| 420 | Hydra | 2 |  | 同じ chainId の別名（一覧だけ） |
| 421 | INRI | 1 | 3777 | RPC で確かめる |
| 422 | IOTA EVM | 13 | 8822 | RPC で確かめる |
| 423 | IRISnet | 1 |  | EVM でない（一覧だけ） |
| 424 | Icon | 5 |  | EVM でない（一覧だけ） |
| 425 | Immutable X | 0 |  | EVM でない（一覧だけ） |
| 426 | Impact Hub | 1 |  | EVM でない（一覧だけ） |
| 427 | Interlay | 1 |  | EVM でない（一覧だけ） |
| 428 | Intuition | 1 | 1155 | RPC で確かめる |
| 429 | Irys | 1 | 3282 | RPC で確かめる |
| 430 | JBC | 4 | 8899 | RPC で確かめる |
| 431 | Jackal | 1 |  | EVM でない（一覧だけ） |
| 432 | Joltify | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 433 | Jupnet | 1 |  | EVM でない（一覧だけ） |
| 434 | K2 | 2 | 2410 | RPC で確かめる |
| 435 | KYVE | 2 |  | EVM でない（一覧だけ） |
| 436 | Kardia | 7 | 24 | RPC で確かめる |
| 437 | Kekchain | 3 | 420420 | RPC で確かめる |
| 438 | Kintsugi | 1 | 1337702 | RPC で確かめる |
| 439 | KiteAI | 1 | 2366 | RPC で確かめる |
| 440 | Kopi | 1 |  | EVM でない（一覧だけ） |
| 441 | Kroma | 10 | 255 | RPC で確かめる |
| 442 | Kujira | 11 |  | EVM でない（一覧だけ） |
| 443 | Kusama | 1 | 420420418 | RPC で確かめる |
| 444 | LUKSO | 6 | 42 | RPC で確かめる |
| 445 | Lachain | 3 | 225 | RPC で確かめる |
| 446 | Lamden | 1 |  | EVM でない（一覧だけ） |
| 447 | Lisk | 26 | 1135 | RPC で確かめる |
| 448 | LogX Network | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 449 | Loop | 2 | 15551 | RPC で確かめる |
| 450 | Lumia | 2 | 994873017 | RPC で確かめる |
| 451 | Lung | 1 | 78887 | RPC で確かめる |
| 452 | MEER | 2 | 813 | RPC で確かめる |
| 453 | MUUCHAIN | 1 | 20402 | RPC で確かめる |
| 454 | MVC | 1 |  | EVM でない（一覧だけ） |
| 455 | Manta Atlantic | 1 |  | EVM でない（一覧だけ） |
| 456 | Massa | 2 |  | EVM でない（一覧だけ） |
| 457 | Mayachain | 5 |  | 同じ chainId の別名（一覧だけ） |
| 458 | MediBloc | 1 |  | EVM でない（一覧だけ） |
| 459 | MemeCore | 0 | 4352 | RPC で確かめる |
| 460 | Meta | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 461 | MetalL2 | 3 | 1750 | RPC で確かめる |
| 462 | Migaloo | 6 |  | EVM でない（一覧だけ） |
| 463 | Milkomeda A1 | 3 | 2002 | RPC で確かめる |
| 464 | Milkomeda C1 | 20 | 2001 | RPC で確かめる |
| 465 | MilkyWay Rollup | 1 |  | EVM でない（一覧だけ） |
| 466 | Milkyway | 2 |  | EVM でない（一覧だけ） |
| 467 | Mina | 0 |  | EVM でない（一覧だけ） |
| 468 | Mind Network | 2 | 228 | RPC で確かめる |
| 469 | Mint | 8 | 185 | RPC で確かめる |
| 470 | Moca | 0 | 2288 | RPC で確かめる |
| 471 | Molten Network | 0 |  | EVM だが chainId 不明（一覧だけ） |
| 472 | Monero | 1 |  | EVM でない（一覧だけ） |
| 473 | Moonbeam | 75 | 1284 | RPC で確かめる |
| 474 | Moonchain | 1 | 18686 | RPC で確かめる |
| 475 | Moonriver | 68 | 1285 | RPC で確かめる |
| 476 | Morph Tachyon | 2 | 2184 | RPC で確かめる |
| 477 | Mythos | 2 |  | EVM でない（一覧だけ） |
| 478 | N1 | 2 |  | EVM でない（一覧だけ） |
| 479 | NOS | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 480 | Nahmii | 1 | 5551 | RPC で確かめる |
| 481 | Naka | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 482 | Native Core | 1 | 696969 | RPC で確かめる |
| 483 | Neo3 | 1 |  | EVM でない（一覧だけ） |
| 484 | Neon | 11 | 245022934 | RPC で確かめる |
| 485 | Neony | 1 |  | EVM でない（一覧だけ） |
| 486 | Nervos | 0 |  | EVM でない（一覧だけ） |
| 487 | NeuroWeb | 0 | 2043 | RPC で確かめる |
| 488 | Neutron | 24 |  | EVM でない（一覧だけ） |
| 489 | Noble | 7 |  | EVM でない（一覧だけ） |
| 490 | Nova Network | 2 | 87 | RPC で確かめる |
| 491 | Nuls | 4 |  | EVM でない（一覧だけ） |
| 492 | Numbers | 1 | 10507 | RPC で確かめる |
| 493 | Nym | 1 |  | EVM でない（一覧だけ） |
| 494 | OKTChain | 41 | 66 | RPC で確かめる |
| 495 | ONEchain | 1 | 612055 | RPC で確かめる |
| 496 | OXFUN | 1 | 6699 | RPC で確かめる |
| 497 | Octra | 0 |  | EVM でない（一覧だけ） |
| 498 | Odyssey | 3 | 153153 | RPC で確かめる |
| 499 | Omax | 2 | 311 | RPC で確かめる |
| 500 | OmniFlix | 1 |  | EVM でない（一覧だけ） |
| 501 | Omnicoin | 1 | 88008 | RPC で確かめる |
| 502 | Onus | 5 | 1975 | RPC で確かめる |
| 503 | Open | 1 |  | EVM でない（一覧だけ） |
| 504 | Orderly Network | 29 | 291 | RPC で確かめる |
| 505 | PGN | 0 | 424 | RPC で確かめる |
| 506 | Pacaswap | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 507 | Palm | 2 | 11297108109 | RPC で確かめる |
| 508 | Paradex | 5 |  | EVM だが chainId 不明（一覧だけ） |
| 509 | Parallel | 1 |  | EVM でない（一覧だけ） |
| 510 | Parex | 2 | 322202 | RPC で確かめる |
| 511 | Passage | 1 |  | EVM でない（一覧だけ） |
| 512 | Pearl | 0 |  | EVM でない（一覧だけ） |
| 513 | Pego | 1 | 20201022 | RPC で確かめる |
| 514 | Pendulum | 0 |  | EVM だが chainId 不明（一覧だけ） |
| 515 | Pentagon Chain | 1 | 3344 | RPC で確かめる |
| 516 | Penumbra | 1 |  | EVM でない（一覧だけ） |
| 517 | Perennial | 1 | 1424 | RPC で確かめる |
| 518 | Phantasma | 2 |  | EVM だが chainId 不明（一覧だけ） |
| 519 | Pi Network | 0 |  | EVM でない（一覧だけ） |
| 520 | Planq | 3 | 7070 | RPC で確かめる |
| 521 | PlatON | 0 | 210425 | RPC で確かめる |
| 522 | Plume | 16 | 98865 | RPC で確かめる |
| 523 | Pokt | 1 |  | EVM でない（一覧だけ） |
| 524 | Polis | 1 | 333999 | RPC で確かめる |
| 525 | Polkadex | 2 |  | EVM でない（一覧だけ） |
| 526 | Polkadot | 3 | 420420419 | RPC で確かめる |
| 527 | Polygon zkEVM | 101 | 1101 | RPC で確かめる |
| 528 | Polynomial | 2 | 8008 | RPC で確かめる |
| 529 | Pryzm | 1 |  | EVM でない（一覧だけ） |
| 530 | Quasar | 1 |  | EVM でない（一覧だけ） |
| 531 | Quicksilver | 2 |  | EVM でない（一覧だけ） |
| 532 | REI | 6 | 47805 | RPC で確かめる |
| 533 | REIchain | 1 | 55555 | RPC で確かめる |
| 534 | RSS3 | 1 | 12553 | RPC で確かめる |
| 535 | Rangers | 2 | 2025 | RPC で確かめる |
| 536 | Rari | 8 | 1380012617 | RPC で確かめる |
| 537 | Realio | 1 | 3301 | RPC で確かめる |
| 538 | Redstone | 6 | 690 | RPC で確かめる |
| 539 | Reef | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 540 | Regen | 2 |  | EVM でない（一覧だけ） |
| 541 | Robonomics | 0 |  | EVM でない（一覧だけ） |
| 542 | Rubin | 1 |  | EVM でない（一覧だけ） |
| 543 | SASEUL | 1 |  | EVM でない（一覧だけ） |
| 544 | SGE | 1 |  | EVM でない（一覧だけ） |
| 545 | SKALE | 0 |  | EVM だが chainId 不明（一覧だけ） |
| 546 | SX Network | 1 | 416 | RPC で確かめる |
| 547 | SX Rollup | 2 | 4162 | RPC で確かめる |
| 548 | Saakuru | 1 | 7225878 | RPC で確かめる |
| 549 | Saga | 8 | 5464 | RPC で確かめる |
| 550 | Sanko | 3 | 1996 | RPC で確かめる |
| 551 | Satori | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 552 | SatoshiVM | 1 | 3109 | RPC で確かめる |
| 553 | Secret | 7 |  | EVM でない（一覧だけ） |
| 554 | Seda | 1 |  | EVM でない（一覧だけ） |
| 555 | Sentinel | 1 |  | EVM でない（一覧だけ） |
| 556 | Sentrix | 1 | 7119 | RPC で確かめる |
| 557 | Shentu | 1 |  | EVM でない（一覧だけ） |
| 558 | ShimmerEVM | 9 | 148 | RPC で確かめる |
| 559 | Sifchain | 2 |  | EVM でない（一覧だけ） |
| 560 | Silicon zkEVM | 2 | 2355 | RPC で確かめる |
| 561 | Sis | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 562 | Sommelier | 2 |  | EVM でない（一覧だけ） |
| 563 | Sophon | 13 | 50104 | RPC で確かめる |
| 564 | Sora | 1 |  | EVM でない（一覧だけ） |
| 565 | Source | 1 |  | EVM でない（一覧だけ） |
| 566 | Spark | 1 |  | EVM でない（一覧だけ） |
| 567 | Stafi | 1 |  | EVM でない（一覧だけ） |
| 568 | StandX | 1 |  | EVM でない（一覧だけ） |
| 569 | Stargaze | 4 |  | EVM でない（一覧だけ） |
| 570 | Step | 3 | 1234 | RPC で確かめる |
| 571 | Strat | 2 |  | EVM でない（一覧だけ） |
| 572 | Stride | 5 |  | EVM でない（一覧だけ） |
| 573 | Superposition | 9 | 55244 | RPC で確かめる |
| 574 | Superseed | 8 | 5330 | RPC で確かめる |
| 575 | Swellchain | 20 | 1923 | RPC で確かめる |
| 576 | Syndicate | 0 | 510 | RPC で確かめる |
| 577 | Syscoin | 5 | 57 | RPC で確かめる |
| 578 | Taraxa | 8 | 841 | RPC で確かめる |
| 579 | Tenet | 3 | 1559 | RPC で確かめる |
| 580 | ThunderCore | 9 | 108 | RPC で確かめる |
| 581 | Titan | 2 | 18888 | RPC で確かめる |
| 582 | Tlchain | 1 | 5177 | RPC で確かめる |
| 583 | Tombchain | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 584 | TxFlow | 3 |  | EVM でない（一覧だけ） |
| 585 | UX | 4 |  | EVM でない（一覧だけ） |
| 586 | Ubiq | 1 | 8 | RPC で確かめる |
| 587 | Ultra | 1 | 19991 | RPC で確かめる |
| 588 | Union | 1 |  | EVM でない（一覧だけ） |
| 589 | ValueChain | 1 | 286623 | RPC で確かめる |
| 590 | Velas | 16 | 106 | RPC で確かめる |
| 591 | Venom | 3 |  | EVM でない（一覧だけ） |
| 592 | Vision | 2 | 888888 | RPC で確かめる |
| 593 | Vite | 4 |  | EVM でない（一覧だけ） |
| 594 | WINR Chain | 2 | 777777 | RPC で確かめる |
| 595 | Waterfall | 1 | 181 | RPC で確かめる |
| 596 | Wormchain | 1 |  | EVM でない（一覧だけ） |
| 597 | XCHAIN | 2 | 94524 | RPC で確かめる |
| 598 | Xone Chain | 1 | 3721 | RPC で確かめる |
| 599 | Yominet | 1 | 428962654539583 | RPC で確かめる |
| 600 | ZKsync Lite | 18 |  | EVM でない（一覧だけ） |
| 601 | ZYX | 1 | 55 | RPC で確かめる |
| 602 | Zero | 1 | 33000 | RPC で確かめる |
| 603 | Zero Network | 3 | 543210 | RPC で確かめる |
| 604 | ZetaChain | 41 | 7000 | RPC で確かめる |
| 605 | edgeX L1 | 1 |  | EVM だが chainId 不明（一覧だけ） |
| 606 | exSat | 2 | 7200 | RPC で確かめる |
| 607 | inEVM | 6 | 2525 | RPC で確かめる |
| 608 | re.al | 10 | 111188 | RPC で確かめる |
| 609 | soonBase | 1 |  | EVM でない（一覧だけ） |
| 610 | zkLighter | 21 |  | EVM だが chainId 不明（一覧だけ） |
| 611 | zkVerify | 1 |  | EVM だが chainId 不明（一覧だけ） |
