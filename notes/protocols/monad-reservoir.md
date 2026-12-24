# monad・ethereum Reservoir Protocol（rUSD・srUSD・wsrUSD）

2026-12-24 13:06 JST、scout-fable-pc。判定：**取れない（Monad は橋で届いたトークンだけで窓口が無い。Ethereum の候補 2 者はプロトコルの資金の割り当ての係）**。

前の回までの扱い：調査の表（llama_survey）で Monad の行は rpc_error（TVL 6,964 万ドル、Monad の 8 位）、Ethereum の行は候補 2 者が「保留」のまま。番地はどれもノートに無かった（12-23 14:35・22:52 のまとめで「次」に残っていた）。

## Monad（eth_call・eth_getCode、公開ノード、13:04 JST の latest）
| 番地 | 読めたもの |
|---|---|
| 0x4809010926aec940b550d34a46a52739f996d75d | name「Wrapped Savings rUSD」・symbol wsrUSD・totalSupply 58,847,137 枚。asset()・totalAssets() は取り消し＝金庫ではなく、橋で届いたトークン（Ethereum と同じ番地） |
| 0xeae91b4c84e1edfa5d78dcae40962c7655a549b9 | name「Opportunity Vault」・symbol OV・totalSupply 0・totalAssets 0（asset は 0x754704bc059f8c67012fed69bc8a327a5aafb603） |
| 0x88887be419578051ff9f4eb6c858a951921d8888 | name「Staked Cap USD」・symbol stcUSD・totalSupply 0（別のプロトコルのトークン。行のアダプタが数えているだけ） |

- Monad には発行・償還の窓口（定価で作る・戻す契約）が無い。wsrUSD の値段と Ethereum の償還値の差は、橋をまたぐので 1 取引で取り消せる形にならない。
- 調査の表の「rpc_error」は、読めなかっただけで、イベントを出す仕組みが Monad に無い行だった。

## Ethereum の候補 2 者（調査の表の earner_candidates）
- 0x580cb2bd64bbcecb40eaff341f45a7f641ff3119 → 0x4c5a611694c426cae9335d53e95b885090cf8c31（関数 0xbaae8abf）：
  - 0x4c5a6116… は最小の代理（eth_getCode が 0x363d3d37…967fe60231ea5133f2c6516a3a14ae341c1152865af4…）。直近 5 万ブロックのログ 316 個のうち 40 個が「0x580cb2bd… が実行した」印（0x2af77635）。送り主の nonce は 6,308。
  - 受領書 0xb00dd4ebbfe3606601d13cc98b48b5594e4db8765767b7f182917aea15731739（ブロック 26608142、ガス 0.00203 ETH）：wsrUSD の契約 0x48090109… から USDC 28,500 が出て、Morpho（0xbbbbbbbb…）に 25,628 USDC、管理の契約に 2,872 USDC。送り主には何も来ない。
  - 送り主が USDC を受けたのは直近 5 万ブロックで 1 回（0x07d1fe4f02116ecdcd3b43cf4c6a644d08f63be23f6a14976e9ad487b9a84d89、57.9 USDC、Universal Router での自分の交換）。
  - 読み：プロトコルの資金の割り当ての係（許可つきの実行者）。調査の表の「USDC を受ける 7 回・計 18,944 USDC」は、管理の契約に動いた資金で、稼ぎではない。
- 0x73fe186a62180e720287c95c4034aef989818145 → 0x67567fce…（0x58e8cf03）・0xf8b2c637…（0xcc8832d9）：調査の表の出入りでは、同じ入口 0xf8b2c637… に USDC を払う人（0xb6f32e03、−200,000・−28,029 USDC）と受ける人（0xcc8832d9）が並ぶ＝発行と償還の利用者。受領書は読んでいない（未確認）。

## 結論
作る候補にしない。「番地がノートに無い・TVL が大きい」行の残りのうち、Reservoir（monad・ethereum）はこれで閉じる。
