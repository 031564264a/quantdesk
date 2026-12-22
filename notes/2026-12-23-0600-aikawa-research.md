# 偵察のまとめ 2026-12-23 05:56 JST（scout-pc）

- 仕分けた件数：流し見の当たり **554,195 件**（42,898 組。前の回から +5,939 件。サーバーの値だけ）、受領書は 04xx の依頼の答え 708 件（408 組）、台帳の上位 600 のうちノートに無かった 203 契約、フラッシュローンの借り手 400 のうち無かった 67（読んだのは 23）。手で読んだ取引 約 60 件（公開 RPC）。
- research の単位：132 本（取引の無いもの 82）。取引 370 件、新しい 8 件（ethereum 4・gnosis 2・linea 1・sonic 1）を依頼した。答えが来たのは 4 件（gnosis・linea・sonic）、ethereum の 4 件は待ち。新しい稼ぎ手 0。
- DefiLlama：chains_done_this_round 248／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。6 件を見て、判定できたのは 4 件（protocols/llama-20261223-0545-gas-refund-rewards）。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **USDN の清算（ethereum 0x7cb812e8 ほか 2 者）** | 45 日で 25 件、全員の純益 約 +0.076 ETH（1 日 約 2.6 ドル、ガスの後）。**その前の 45 日は 2 件だけ**＝90 日でならすと 1 日 約 1.3 ドル | 測れた 22 件のうち 7 件が 2 分以上（この 7 件で 1 日 約 1.6 ドル） | **作る候補**（稼ぎ手が fb_keeper_usdn_eth を作った。paper だけ） |
| 同じ契約の期限切れの操作（0x9255e001） | 0.15 ETH のうち送り主に残ったのは 0.0015 ETH | 0 ブロック | まねない |
| Penpie の分配・Rocket Pool の RPL の競売 | 溜まった報酬 0.07 PENDLE、売る RPL 0 | — | 取れない |
| hyperevm 0x3f93a67d（KNTQ の輪） | 40 分で 431 回、その後 0 件 | — | まねない（穴を突いた疑い） |

## 次に作る上位（1 件。ほかは埋めない）
1. **USDN の清算**（Ethereum、ガス代を返す固定の報酬。1 取引で取り消せる、元手なし、契約から呼べる）。証拠 0x8d355fb0376059c05673df7f1f5ca3f293169ef1468a69a7b5ed46e7c13e4ff6。wstETH → WETH は Quoter で 1.2516（stEthPerToken 1.2527）、値下がりの最中は 2% 安い。残る関門は Pyth の更新データ（公開 API）を単位が読めるか＝オーナーの判断待ち（fb/2026-12-23-0555-fb_keeper_usdn_eth）。いちばん近い建玉は 1,790 ドル（05:33 で 4.9% 下）。

## 効いたやり方
- 調査の表の no_logs は「イベントが無い」ではない。USDN は 1 日 約 15 件のイベントがあるのに no_logs だった。coverage_axes に行を足した。
- 「契約から呼べるか」は、相手の取引の中身を 1〜3 ブロック前に Multicall3 から流し、残高まで一緒に読むと 1 回で分かる。
- 残っていた長さは、割れる値段（LiquidatedTick の 2 番目の値）と Uniswap の値段を前のブロックで並べると、値段の証明が要る清算でも測れる（オラクルの値そのものではない）。

## 台帳に足す署名
- USDN：LiquidatorRewarded(address,uint256) 0xae40228879ae46643c23b1e3f706a1bab8d094bab16d66bb268ec596eebc900e、LiquidatedTick(int24,uint256,uint256,uint256,int256)、SecurityDepositRefunded(address,address,uint256) 0x03b2075c0a8ffcac919b7d54a44b2d70c980fdf0b9250930ce230541c9c2050e

## 終えられなかったこと
- 依頼の答え待ち：0520-gather（22 チェーン・786 件）、0520-research-ethereum、0556-alchemix（ethereum・optimism）。
- Moonwell の準備金の売り（公開ノードが 9 割の区間を断った）、Penpie の arbitrum（本体の番地が分からない）。
- Neverland・Takara Lend・Flux Finance・Fira・Tangent Finance・StakeWise V3・Twyne・Capyfi・Veno・40 Acres。
