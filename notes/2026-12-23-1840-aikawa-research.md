# 偵察のまとめ 2026-12-23 18:40 JST（scout-pc）

- 仕分けた件数：流し見の当たり **649,891 件**（累計。前の回から 7,108 増。49,389 組、サーバーの値だけ）。深掘り候補は 5 組。0xc484211d（トークンを売って WETH）は自己資金の売り＝まねない。0xe0424b2c（base、+1.00 USDC、1 日 1 回未満）は端数＝まねない。0xb24c0214・0xc5e2bff4・robinhood 0x7459958b は公開ノードで受領書が読めず **未確認**（依頼 1845-cands-*、54 件）。
- 受領書：この回の依頼 932 件のうち答えの届いた 161 件・121 組（ledger/batch-20261223-1840-gather-research）。深掘り候補 1 組は gnosis 0xdb913583（RealT RMM。前に見つけた相手）。ほかに足あと 2 回目の 264 件と fxUSD の 41 件中 16 件を読んだ。bsc・ethereum の分は答え待ち。
- research の単位：**132 本**（結果に取引の無いもの 82）。拾った取引 322 件、うち新しい 3 件（bsc・optimism・sonic）。稼ぎ手は 0。
- DefiLlama：chains_done_this_round 326／376、tvl_share_done 1.0、protocols_with_candidates 171。この回に契約まで読んだ行は **8**（protocols/llama-20261223-1840-names-never-seen）。

## 深掘りした相手
| 相手 | 測った数字 | 判定 |
|---|---|---|
| **fxUSD（f(x) Protocol）の組み替え**、ethereum | 12-05 の約 23 時間に 41 件・約 113.4 万ドル。だれでも・元手なし・1 取引。大きい 9 件のうち読めた 8 件で残ったのは計 +0.773 ETH（いちばん大きいもので +0.487）。1 つ前のブロックで黒字だったのは 39 中 6、最長 3 ブロック | **保留**（速さ勝負。取り手 10 契約以上） |
| **thUSD の清算**（Liquity v1 の分家）、ethereum | 12-06 に 2 件。大きい方は +0.4945 ETH、残りは 0 ブロック | 保留（次は BTC が 23,345 ドルを割った時だけ） |
| **LCNY の清算**（同じ型）、ethereum | 1 件、清算の後の償還と合わせて約 +0.22 ETH。**約 30 分残っていた**。1 人が手で呼んだ形 | 相手はもう取れない（借り手が 1 人）。同じ型のほかの分家を探す |
| Angle の EURA の 1:1 の引き換え、ethereum | 約 3.9 日に約 40 回、1 回 0.0001〜0.0008 WETH | まねない（端数・取り合い） |

## 今回の 3 枠（status/coverage.md 17:24 の版）
- まねできる形の相手：表に無し（None）。盲点の契約：表に無し（None）。
- 見ていない軸「橋・注文の代行」：進んでいない。UniswapX の受領書の依頼（1750）の答えがまだ無い。
- 新しい軸を 2 行足した（古い Liquity 型の小さい分家、割引で売る組み替え）。

## 次に作る上位（証拠のある順）
1. **古い Liquity 型の分家をまとめて見る清算の単位**（全チェーン、元手なし・1 取引）。同じ関数 liquidate(address) と同じ報酬の形なので 1 本で回せる。ただし**見つかった分家 5 つ（ethereum 2・base・bsc・astr）はどれも今の借り手が 1〜7 人で小さい**。依頼 1840-trove1-* の答えで借り手の居る分家が出てから作る。
2. **fxUSD の組み替え**（ethereum、元手なし・1 取引・換金は同じ取引で確かめ済み・quantdesk に無い）。値下がりの日の速さ勝負なので後回し。
3〜5 は無し（証拠のそろった候補がほかに無い）。

## 答え待ち
1840-trove1-*（42 チェーン）、1845-fp2-receipts-*（4 チェーン）、1845-cands-*（3 チェーン）、1830-fxusd-hist-ethereum-0〜4、1810・1715・1628-gather-{bsc,ethereum}、1720・1732-yamato*、1750-uniswapx-crash-fills。1825-summer-raft は中継の予算切れで空（やり直していない）。

## 台帳に足す署名（提案）
fxUSD の組み替え Rebalance(address,uint256,uint256,uint256)、Liquity v1 の Liquidation(uint256,uint256,uint256,uint256) と TroveLiquidated(address,uint256,uint256,uint8)。
