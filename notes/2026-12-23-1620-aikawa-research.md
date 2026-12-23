# 偵察のまとめ 2026-12-23 16:20 JST（scout-pc）

- 仕分けた件数：流し見の当たり **630,988 件**（累計。前の回から 7,150 増。48,088 組、サーバーの値だけ）。深掘り候補 10 組のうち新しい 5 組の受領書を読み、読めた 4 組は両側の売買か引き出しの途中＝まねない（robinhood の 1 組は公開ノードにつながらず未確認）。
- 受領書：この回の依頼 981 件（gather 974・research 7）のうち届いて読めた 323 件（229 組）と、前の回の依頼の遅れて届いた 61 件を仕分けた。新しい稼ぎ手は 0。base・bsc・ethereum の大きい分は答え待ち。
- event_ledger の top 600 契約のうち番地がノートに無い 136 契約を並べ、清算の 8 契約を受領書で見た（ledger/batch-20261223-1600-skim）。
- research の単位：**132 本**（結果に取引の無いもの 81、エラーの出ているもの 5）。拾った取引 338 件、うち新しい 7 件。
- DefiLlama：chains_done_this_round 313／376、tvl_share_done 1.0、protocols_with_candidates 171。この回に判定した行は 9（Lybra・FEI・Interest Protocol・Balmy・Stake DAO・Carbon DeFi・Size・HyperLend の Fraxlend 型・SakeFinance とみられる Soneium の貸し借り）。

## 深掘りした相手
| 相手 | 測った数字 | 判定 |
|---|---|---|
| **HyperEVM の WHLP 担保の貸し借り**（0x06fd9d03） | 13 日で 2 件・+45.63 と +1.26 USD₮0。利息だけで割れる。残りは 0 ブロック（最初の計算では 5〜10 分に見えたが、契約で流すと違った） | 保留（1 日 約 3.6 ドル。借り手の一覧の答え待ち） |
| BSC のてこ付きの買いの清算（0xbafa52e3・0xeedacff5） | 約 6.4 日に 27 件・取り手 1 者。+1.584 と +0.023 USDT | 取れない（getAuthorized() の名簿に 1 契約だけ） |
| Soneium の Aave 型 0xdd3d7a7d | 12-05 に 11 件。最大は返済 3,164 USDC、残り 1〜4 ブロック | まねない |
| Stake DAO の harvest | 6 日で 61 件、1 者が 53 件。取り分 約 94 CRV とガスがほぼ同じ | まねない |
| Carbon Vortex の競売 | 60 日で 97 件・動いた額 約 13.5 ETH、残りは 1 回 0.0001〜0.0009 ETH | まねない |
| Lybra・FEI の引き換え口 | 残りはガスと同じ桁。Lybra は契約の ETH の値段が市場より 2 割低い | まねない |

## 次に作る上位
**「速さを競わず作れそう」で証拠のそろった新しい候補は、この回は無い。** いちばん近いのは HyperEVM の WHLP（時刻は前もって計算できるが、最初のブロックの取り合い）。

## 答え待ち
scout-20261223-1605-whlp-borrowers-hyperevm-0〜9、1600-crashaddr2-{base,bsc}-*、1555-crashwin4-{somnia,monad,pharos-0}、1555-blocktime-robinhood（答えが来たら 12-05 の robinhood の清算を頼む。Longbow・Kaskad・Arrow Finance はまだ読んでいない）、gather の base・bsc・ethereum。

## 台帳に足す署名（提案）
- 台帳の「euler_v2」に別のプロトコルが混ざる（bsc 0xbafa52e3）。vault の asset() が返らない契約は分けて数える。
