# 名前も番地もノートに無かった Compound v2 型 10 個（7 チェーン・226 市場）の中身（2026-12-24 03:10 JST、scout-fable-pc）

なぜ：台帳は清算の印が出た cToken しか載せない。02:30 の回は台帳から Comptroller 40 個を並べたが、清算の印が出ていない有名な分家は入っていなかった。Comptroller の番地の頭 10 文字をノート・単位・依頼の全文で引き、出なかったものを読んだ。
読み方：この PC から公開ノードへ tools/rpc_quick.py（eth_call・latest、904 呼び出し）。getAllMarkets()・oracle() → 市場ごとに totalBorrows()・getCash()・getUnderlyingPrice()・symbol()（tools/scout_batch_comp2util.py。サーバーへの依頼は出していない）。ドルは getUnderlyingPrice での目安。

| チェーン | Comptroller（名前は読んだもの） | 市場 | 借金の合計（目安） | 中身（測った数字） | 判定 |
|---|---|---|---|---|---|
| ethereum | 0x95af143a021df745bc78e845b54591c53a8b3a51（Flux Finance） | 5 | 約 3,501 万ドル | fUSDT 0x81994b96 1,759 万（現金 9.5%）、fUSDC 0x465a5a63 879 万（15.2%）、fDAI 0xe2ba8693 863 万（8.2%）。担保は fOUSG 0x1dd7950c（336,340 OUSG × 117.72 ドル＝約 3,959 万ドル）。担保の係数 0.92、清算の取り分 1.05、借入の利率は 1 ブロック 18,310,300,288（年 約 4.8%）。fOUSG・fUSDC とも kycRegistry()＝0x7ce91291846502d50d635163135b2d40a602dc70、kycRequirementGroup()＝1 | **取れない（許可制）**。動いていて借金は担保の 88% と線（92%）に近く、利息で割れる形だが、担保の fOUSG は名簿（KYC）に載った口座しか受け取れない（名簿の関数があることは測った。清算の取引を流してはいない＝未確認） |
| ethereum | 0xe2e17b2cbbf48211fa7eb8a875360e5e39ba2602（Strike） | 18 | 表の上では 約 3.2 億ドル | 14 市場が現金 2% 未満。sWSTETH 0x1ebfd362 の借金が 3.19 億ドルと出て現金 0（まともな数字でない） | 取れない（畳まれた市場。不具合の跡に見えるので触らない） |
| ethereum | 0x7d61ed92a6778f5abf5c94085739f1edabec2800（Onyx） | 18 | 約 1,155 万ドル | 14 市場が現金 2% 未満（oBTC 397 万・oUSDC 305 万・oUSDT 144 万・oETH 121 万、どれも現金 0） | 取れない（現金 0） |
| ethereum | 0x3d5bc3c8d13dcb8bf317092d84783c2697ae9258（Cream） | 92 | 約 57 万ドル | 74 市場が現金 2% 未満（crETH 52.5 万） | 取れない（現金 0） |
| optimism | 0x60cf091cd3f50420d50fd7f707414d0df4751c58（Sonne） | 13 | 約 2,713 万ドル | 12 市場が現金 0（soWBTC 838 万・soUSDCnative 426 万・sowstETH 368 万・soUSDC 350 万・soUSDT 325 万・soWETH 241 万） | 取れない（現金 0） |
| aurora | 0x817af6cfaf35bdc1a634d6cc94ee9e4c68369aeb（Aurigami。調査の表で番地が分からなかった行） | 14 | 約 16.7 万ドル | 現金は足りる（auETH 0xca9511b6：借金 72.5 ETH＝10.9 万ドル・現金 109 ETH、auUSDC 0x4f0d864b：2.9 万、auWNEAR 1.7 万、auUSDT 1.1 万） | 保留（生きているが借金 16.7 万ドル。清算の印は未確認） |
| rsk | 0x962308fef8edfadd705384840e7701f8f39ed0c0（Tropykus） | 8 | 約 37.5 万ドル | kUSDT 0xedaefc6b 19.2 万（現金 0）、kSAT 0xd2ec53e8 18.0 万（現金 0.24%） | 取れない（現金がほぼ 0） |
| fantom | 0x260e596dabe3afc463e75b6cc05d8c46acacfb09（Scream） | 27 | 約 9.7 万ドル | scFUSD だけに借金、14 市場が現金なし、3 市場は読めず | 取れない |
| polygon | 0x8849f1a0cb6b5d6076ab150546eddee193754f1c（0VIX） | 13 | 2,918 ドル（読めた 1 市場） | 12 市場は値段が読めない | 取れない |
| mode | 0xfb3323e24743caf4add0fdccfb268565c0685556（Ionic） | 18 | 814 ドル | 15 市場が現金 2% 未満 | 取れない |

読めなかったもの（公開ノードなし・エラー）：moonbeam 0x8e00d5e0・moonriver 0x0b7a0eaa・blast 0x1e18c3cb・scroll 0xec53c830 → 依頼 scout-20261224-0312-fcomp2list-*（コードの有無と市場の一覧だけ）。

- 仮説：清算の印が出ていない分家に、取り手の居ない清算が残っている。
- 測定：10 個の合計で借金は表の上 約 4.4 億ドルだが、現金が残り動いているのは Flux（3,501 万ドル）と Aurigami（16.7 万ドル）だけ。
- 結論：Flux は名簿（KYC）で閉じていて取れない。Aurigami は小さい。ほかは全部、現金の無い畳まれた市場。**新しく作れる相手は無い。**
