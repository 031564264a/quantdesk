# DefiLlama の、ノートに名前の無かった行：定価で作る・戻す仕組み（2026-12-24 08:38 JST、scout-pc）

ノートに名前の無い 3,400 行（橋・DEX などを除く）のうち、定価の発行・償還がありそうなものを番地で確かめた。

| 行 | チェーン・番地 | 測ったもの | 判定 |
|---|---|---|---|
| Parallel Protocol V3 | hyperevm 0x1250304f66404cd153fa39388ddcdaec7e0f1707 | 1:1・手数料 0。全員で 1 日 約 0.13 ドル（earners/hyperevm-0xc0ce37f8） | 取り手あり・まねない（小さい） |
| LOCKON（指数、Set 型。償還はだれでも呼べる作り） | polygon 0x153e739b8823b277844ad885a30ac5bd9dfb6e83。LBI 0xbe9a09dff5aef8d7411d799bbbaee2e471e30f63・LPI 0xd32dfefd9d00f772db460a3b542f0a736d80662f・LAI 0xadb6d62e142a2f911fb3c9ca1c1d0fe5d9437252 | Uniswap v3・QuickSwap v2・v3 で、中身のある売り場が 0 | 取れない（DEX に無い） |
| Eggs Finance（契約が定価で売買） | sonic 0xf26ff70573ddc8a90bd7865af8d7d70b8ff019bc | 契約の手数料 2.5% ずつ、DEX の側は 0.12 wS だけ（0x87e2832a7a2570178aba31e592b212b671aa23b3） | 取れない（小さい） |
| HYDT Protocol（BSC の 1 ドルの通貨） | bsc 0x9810512be701801954449408966c630595d0cd51、準備金 0xc5161ae3437c08036b98bdb58cfe6bbff876c177 に 136.35 BNB | 発行 89,340、市場は Pancake v3 で 0.798。準備金の引き出しは役の付いた口だけに見える（だれでも戻せる関数は見つけていない＝関数の名前は未確認） | 保留（償還の口が分からない） |

本物の Transmuter 型を番地なしで探した結果（Swap の印、base・bsc・polygon・ethereum・arbitrum・optimism・avalanche・gnosis・sonic・linea・berachain の約 1 日）：使われているのは既に閉じた Angle（ethereum）だけ。

## RIF on Chain（Rootstock、前の回の「保留」を閉じる。08:42 JST）
注文の待ち行列 0x47f5014115d3bb29b20b5168ee75050d6f8c3bf1 の注文は累計 2,775 件（直近 28,800 ブロック＝約 10 日で 15 件、待ち 0）。最後の実行はブロック 9520856 の 0xf59735d9e9d034806bafe0b1c7cedce76816b9614095e7a104c7ab7c8ae8df92 で、値段の係の投票 0xd99a43ba443068ea539ceb623ae24e6c9910b975（0x6d605c98）の中で一緒に実行される。同じ中身を無関係の番地から eth_call すると「Voter oracle is not part of this round」で断られ、実行した 0x3b37b993398bcc5157d2ac4df256b4185ad165cb の残高はガスの分だけ減った。
判定：**取れない**（この入口は選ばれた値段の係だけ。別の入口は見つけていない）。注文は待ち行列に入ってから実行されるので、1 取引で往復する裁定もできない＝fb_arb_moc_rsk に USDRIF の側は足せない見込み。
