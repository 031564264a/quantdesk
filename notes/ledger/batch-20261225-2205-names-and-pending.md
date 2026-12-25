# ノートに名前の無かった仕組みと、まだ効いていない設定の変更（2026-12-25 22:05 JST、scout-pc）

探し方：仕組みの名前 約 130 個を notes 全部と突き合わせ、0 件のものから読んだ（公開 RPC、tools/rpc_quick.py）。

| チェーン | 契約 | 仕組み | 測った数字 | 判定 |
|---|---|---|---|---|
| ethereum | Olympus の引き出しの金庫 0x20a3d8510f2e1176e8db4cea9883a8287a9029db（Kernel 0x2286d7f9639e8158fad1169e76d1fbc38247f54b の policy 27 個から） | 期限切れの貸し付けの後始末 claimDefaultedLoan(address,uint16)。前に見た Cooler の次の版 | 呼んだ人の取り分 getClaimDefaultRewardPercentage()＝**0** | まねない（報酬なし） |
| ethereum | 同じ系統の預かり証 cdfUSDS-1m・2m・3m・6m（0x3c448e59…・0x69264db2…・0x03d95a2f…・0x82ba1a5c9164bba88cbc219a7e7a99c21beb2f09） | 0xebde552d851dd6dfd3d360c596d3f4af6e5f9678 の reclaim は 6 か月ものを 99%、3 か月ものを 97.5% ですぐ戻す。池で安ければ買って戻せる | 発行は 6 か月もの 約 2,111 万枚だが、売り買いできる形（包み）の発行は 4 つとも **0**＝池が無い | まねない。包みの発行が出たら見直す |
| ethereum | 同じ系統の競売 0xf35193da8c10e44af10853ba5a3a1a6f7529e39a | USDS を預けて OHM に替える権利を買う | 6 か月ものの値段 20.21 USDS、市場は 約 14.0 ドル（100 OHM → 1,400.6 USDC、QuoterV2）。目標 0＝いま止まっている | まねない |

動いていない：Level USD・Float・Zivoe・LBP（Fjord）は名前が 0 件と分かっただけで、**読んでいない**。

決まっているがまだ効いていない変更は earners/2026-12-25-governance-execute-and-liquidate。

## DefiLlama の調査で、ノートに無かった候補（調査の表の数字。受領書はサーバーが読んだもの）
| プロトコル | 相手 | 見たもの | 判定 |
|---|---|---|---|
| tprotocol（ethereum） | 0xc404994a85db4a8301d41bef784b994cc5f8e773 → 0xd3cbdc13da47743f9f262da9deb4dfac82ec20e5（0x09c5eabe） | 3 件で WETH +0.00022155、ガス 0.00017879 ETH ＝ 差し引き 約 +0.00004 ETH（0.07 ドル） | まねない（小さい） |
| keep-network（ethereum） | 0x256b94a9a437980ff6a6bc8e1dabc97374836bc7 → Seaport（0xf2d12b12） | 2 件で WETH を受け取り、ガス 0.00107 ETH。NFT の売り買いの組み合わせとみられる（中身は**未確認**） | 取れない見込み |
| rigoblock（bsc） | 0x547af64c617bee1e420a81e4fd8e62e64da4f583・0xdcaa72b92044a64e4604494e21ce8c0fd061cd43 → 0x7a4a5c919ae2541aed11041a1aeee68f1287f95b | 5 件・2 件とも safeTransferFrom（0xb88d4fde）＝自分の NFT を渡して、いろいろなコインを少しずつ受け取る。流動性の NFT の手数料の受け取りとみられる（取引は見つけられず**未確認**） | 取れない見込み（自分の持ち物） |
| tifi（bsc） | 0x4b70763e38116f4306708b2b09357349954d56b6 ほか 3 者 → 0x407993575c91ce7643a4d4ccacc9a98c36ee1bbe（0x6198e339） | 前の回の pinksale と同じ契約・同じ関数（預けたコインが本人に戻る） | 取れない（自分の資金） |

## 調査専用の単位の新しい取引 43 件（受領書を公開 RPC で読んだ）
輪（同じコインが出て戻る）は 0。片道の両替・CoW と ERC-4337 の決済の係・一方だけの受け取り（polygon 0x5d03a3f8 の +1.79 WPOL は前のノートにあり）＝まねる相手 0。
