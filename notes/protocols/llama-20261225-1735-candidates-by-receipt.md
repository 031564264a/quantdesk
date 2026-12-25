# DefiLlama の調査：候補の付いた行を受領書で読む（2026-12-25 17:35 JST、scout-pc）

- 入力：status/llama_survey（17 時台の版。2 周目の Ethereum、行 18,771・候補つき 142）。候補の送り主 172 組のうち、流し見の当たりにも出る 30 組を突き合わせ、証拠の取引を選んだ。
- 読み方：受領書のトークンの出入りと、送り主・宛先の native の残高（前後のブロック）。tools/rpc_quick.py・tools/net_native.py。

| チェーン・行 | だれが（送り主 → 呼び出し先・関数） | 1 件の受け取り − 支払い − ガス（測った） | 判定 |
|---|---|---|---|
| hyperevm hyward（26.3 万ドル） | 0xfb493d4b → 0xa2940d59・0x79bd98f2 / 0xc0fa3fa6 | KITTEN の報酬を狭い幅の流動性で受け取る。1 日 約 0〜150 ドル（3 標本） | 取り手あり・自分の元手が要る＝保留（earners/2026-12-25-hyperevm-kittenswap-lp-farm） |
| ethereum muffin（10.8 万ドル） | 0x7244a9c5 → 0x2455ef7f・0xa1bf34ef | WETH +0.17〜1.16 に見えるが、v4 の池に native の ETH を同じだけ払っている。手残り +0.000003〜0.000024 ETH（5 件） | 取れない（取り合いで詰まっている。ledger/batch-20261225-1730-native-recheck-top-hits） |
| ethereum delv（62.9 万ドル） | 0x5c096ef8 → 0x00000f91 | WETH +0.00125 に見える。手残り +0.0000174 ETH・ガス 0.000129 ETH（0xc81b554056fbb9c3e29ffdaa27af33d022926bae097c7467eb8ead4a32913bb5） | 取れない（同上） |
| bsc qhooks | 0x7612ae46 → 0x06242176・0x6305b750 | WBNB 0.009〜0.039 に見える。手残り +0.0000001〜0.0000006 BNB（3 件） | 取れない（ledger/bsc-0x7612ae46 の追記） |
| flr team-finance | 0xa13a855b → 0xee5ff5bc・0xac9650d8 | 0xad552a64… を 96.797170 出し、0xe7cd86e1… を 79.697715 受け取る。ガス 0.774 FLR（0x8bd3d1decfa8bff6c2076efc058cb0dec6af9097f0125558483aac6ecc32748d） | 取れない（両替。2 通貨の値段の差を利益と数えている見え方） |
| sonic flying-tulip（177 万ドル） | 0x012bc62b → 0xbdabe5d6・0x09c5eabe | USDC 4.942802 を出し wS 207.84 を受け取る。ガス 0.0075 S（0xe57ec933a48be594f8b31cdda1d8a9606bce9369affd6a5792de5215be987e44） | 取れない（ただの買い） |
| ethereum overlayer（7.3 万ドル） | 0x07632b9a → Aave v3 の Pool・0x69328dec | aUSDT 50,102.85 を引き出して USDT 50,400（0x1945dcbf621ba2793873388f7804f94a8e2e6f5530fdecda9906cde9b3555a3c） | 取れない（自分の預け分と利息） |
| ethereum hector-treasury | 0x0cd7e166 → 0x 交換の入口 | 0x57ab1e00… を 5,588 枚を出し 0xcf62f905… を 4,528.9 枚受け取る。ガス 0.000437 ETH（0x752c90352162d8dc7bd5feb4ccf3a95fddaf07711e01f712732593781ca4bff5） | 取れない（両替。crvUSD の大口の借り手と同じ番地） |
| ethereum tokenworks（167 万ドル） | 0xf11d632d → 交換の入口 | ETH 0.25 で新しい通貨を買う（0x26b6ae8866e6b776ff589e971524e22cf8d6e947f87243078b3c078d59b4a9d1） | 取れない（ただの買い） |

- TVL の大きい順の上位（sky 44.9 億・morpho 39.1 億・spark 35.3 億・Base の Morpho 26.9 億・lista 8.0 億・kinetiq 6.4 億ドル）は、送り主が全部前の回までのノートにあり、読み直していない。
- 候補の無い行の理由（親の行 18,771 の内訳）：adapter_unreadable 3,907・no_logs 3,641・no_module 3,092・chain_unreachable 2,864・not_evm 1,973・no_contract_on_chain 1,048・evm_no_chain_id 547・no_address 501・no_candidate 418・legal_no_touch 338・rpc_error 194。
- 分かったこと：候補の「片側の受け取り」は、9 件のうち 8 件が、native の払いか別の通貨の払いを見落とした見かけだった。
