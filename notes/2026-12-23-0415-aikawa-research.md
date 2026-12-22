# 偵察のまとめ 2026-12-23 04:15 JST（scout-pc）

- 仕分けた件数：流し見の当たり **541,269 件**（41,996 組。前の回から +6,799 件。サーバーの値だけ）、受領書は依頼 0335 と 0240 の答え 1,153 件、手で読んだ受領書 約 300 件（公開 RPC）。
- research の単位：132 本（取引の無いもの 85）。取引 373 件、新しい 30 件を依頼。稼ぎ手 0。
- DefiLlama：chains_done_this_round 237／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。名前がノートに無いものから 6 プロトコルを見た（protocols/llama-20261223-0415-auctions-and-keepers）。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **base Reserve の Folio の競売（0x99b3724f・0x35943e19・0x09beccb2）** | 12 月の 8 回・落札 85 件で全員の手取り 約 277 ドル（ガスの後）。最大 1 件 約 109 ドル（うち 0.0496 WETH、残りは ALTT） | 黒字の線を越えてから 3〜20 秒。黒字の秒は 約 15 分前から計算できる | **作る候補** |
| optimism HAI の値段の更新（0xf62b10b2 ほか） | 1 日 336 回 × 0.05 HAI、ガスが報酬の 8 割以上 | — | まねない |
| optimism HAI の借金の取り出し（0x21bedc14） | 7 日で 6 回 × 1 HAI（0.00101 WETH）、ガス 4〜22% | 0 秒（期限のその秒） | 保留（これから 14 日は 0 件） |
| ethereum SSV の時間切れの清算（0x24e9a54d） | 30 日で 25 件、読んだ 4 件のうち 3 件は持ち主が自分で閉じたもの | — | まねない |

## 次に作る上位（1 件。ほかは埋めない）
1. **Reserve の Folio の競売**（時間で値段が下がる競売。Base と BSC。1 取引で取り消せる。quantdesk に無い。換金は 0x35943e19 の受領書 22 件で WETH まで確かめた）。60 秒以上残る条件は満たさない。動いているのは ABX・LCAP（Base）と CMC20（BSC）の 3 つだけ。ABX は 90 日 6 回で 約 253 ドル（全員の手取り、ALTT は今の値段）＝1 日 約 3 ドル、取れる分は 約 1 ドルの見込み（推定）。まず見張りだけの paper（nextAuctionId を 1 分に 1 回）から。
- 前の回の Sovryn・RAIN・Midnight・vlCVX はこの回では見直していない。

## 効いたやり方
- 調査の表から名前がノートに無いものを「誰でも呼べて報酬か競売がある」種類で選ぶ。金庫から払い出すログ（PullFunds）を送り先ごとに数えると、keeper の人数と回数が 1 分で出る。
- 競売の番号と開始時刻は契約に残る。ログを広く探さず、auctions(番号) の時刻からブロックを出して、その 30 分だけ読む。時刻は年まで出す（VTF の 12-08 は 2025 年だった）。

## 台帳に足す署名
- Folio：AuctionBid 0x8eda72ced8404ff0ffda416826fcbaed9d7326fbbc62f3bfbfb3b048f8bfe481、競売の開始 0x24c9d9f1ca3e1d57b1fe4445280ced7eb621e75b079f2b23ec634a1072c92e24
- HAI：PushDebtToQueue 0xe92891ade9a090ee87df4ab2aaa0b6ee7df7fd2445cab665c1149c9d8ab79f28（会計の契約 0xa4900795ebffadc12790f05f7c4ac42cd765bd10、optimism）

## 終えられなかったこと
- BSC の CMC20 の落札：ログを断られて読めず（直近 250 ブロックまで）。Ethereum の落札は 1 件 約 1 ドルで小さい（10 件のうち 5 件は受領書が読めず）。
- 答え待ち：0405-reserve-folio-ethereum、0408-reserve-dutchtrade-1・2、0413-ssv-liquidations、0335-gather の ethereum、0240-gather の ethereum。
- Folio の全部の名簿（この回は知っている 13 個だけ）。ALTT を WETH に替えたときの額。LCAP の 11-10 の落札。
