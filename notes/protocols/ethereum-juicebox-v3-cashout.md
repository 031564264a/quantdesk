# ethereum Juicebox v3 の払い戻し（金庫の余りを持ち分で受け取る窓口）と DEX の差

2026-12-24 16:38 JST、scout-fable-pc。判定：**取れない（余りが小さく、持ち分のトークンに売り場が無い）**。

## 仮説
Juicebox の事業は、持ち分を燃やすと金庫の余り（overflow）を決まった式で受け取れる（だれでも・その場で）。持ち分が DEX で払い戻しの額より安ければ、買って払い戻すだけで差が残る（定価の窓口と同じ形。速さは要らない）。調査の表では Juicebox（ethereum、740 万ドル）は adapter_unreadable のままで、ノートに名前が無かった。

## 測定（公開 RPC、Multicall3、ブロック 26,698,7xx）
- 読んだ番地：JBProjects 0xD8B4359143eda5B2d763E127Ed27c77addBc47d3（count()＝863）、JBDirectory 0x65572FB928b46f9aDB7cfe5A4c41226F636161ea、JBTokenStore 0x6FA996581D7edaABE62C15eaE19fEeD4F1DdDfE7、ETH の窓口 0x1d9619e10086fdc1065b114298384aae3f680cc0（store() 0x82129d41…）ほか 2 つ。
- 863 事業のうち、窓口と発行済みの持ち分があるのは 241、ERC20 を出しているのは 47。
- currentEthOverflowOf が 0 より大きい事業は 40 で、**合計 27.56 ETH**。大きい順に #44＝9.11 ETH（ERC20 なし・払い戻し率 0）、#1 JuiceboxDAO＝5.39 ETH（1 JBX あたり 1.82e-9 ETH）、#762＝4.96 ETH（ERC20 なし）、#653＝2.72 ETH（1 枚 0.001 ETH）。
- 余りがあって ERC20 のある 7 事業（#1・#653・#860・#476・#756・#483・#820）の持ち分を、Uniswap V3（手数料 4 種）と V2 の工場で WETH との組を引くと **プールは 0 個**。

## 結論
- v3 の ethereum は、払い戻せる余りが全部で 27.6 ETH、売り場のある持ち分は 0。まねる相手も、取れる差も無い。作らない。
- 読んでいない：v4（revnet。番地を確かめていない）、v1・v2 の古い窓口、ethereum 以外。調査の表の 740 万ドルは、余りではなく金庫の残高全体か v4 の分とみられる（未確認）。
