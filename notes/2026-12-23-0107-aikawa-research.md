# 偵察のまとめ 2026-12-23 01:07 JST（scout-pc）

- 仕分けた件数：流し見の当たり **517,696 件**（40,329 組。前の回から +約 7,100 件。サーバーの値だけ）、受領書 **337 件**（依頼 0020 の答え）、Base の清算 324 件（受領書は大きい 44 件）。依頼は txs 1,682 件とログ・読み取り 約 1 万 1 千区間を新しく出した。
- research の単位：132 本を見た（取引の無いもの 80）。拾った取引 402 件、新しい 114 件を依頼、稼ぎ手 0。
- DefiLlama：chains_done_this_round 221／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。ノートに無い候補は 0 件。候補の無い 13 プロトコルを「期限・競売」の目で見直した（protocols/llama-20261223-0058-term-and-auctions）。
- 候補の無い理由：adapter_unreadable 3,915・no_logs 3,541・no_module 3,286・not_evm 1,681・chain_unreachable 1,162・no_contract_on_chain 1,077。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **base Morpho Midnight の期限の清算（0x191a6821 ほか 14 者）** | 11-27 15:00 UTC の期限の直後 2 分で 97 件・返済 83,883 USDC。大きい 44 件で残り 128.88 ドル・ガス 25.46 ドル | 大きい分 1 秒以内、36 ドルの分 3 秒以上 | **作る候補**（次は 12-25 15:00 UTC） |
| ethereum Yearn の競売（0xbfdc8a85・0x559cedf0・0xa88e98bb・0xb1e4c92c） | 1 日 約 6 回、1 回 0.05〜2 ドル | 黒字の段（60 秒）の中 | まねない（ガスと同じくらい） |
| ethereum Olympus の Heart（0x2606094d） | 8 時間ごと、報酬 0.00335 ETH・ガス 0.0034 ETH | 最初のブロック | まねない（残り 約 0） |
| ethereum 指数トークンを中身に戻す（0x559cedf0、DPI など） | 5 日で 1 度・4 件 約 178 ドル（流し見の値） | 1 つ前のブロックだけ通る | まねない |

## 次に作る上位（1 件だけ。ほかは埋めない）
1. **Morpho Midnight の期限の清算（Base）**：元手なし・1 取引で取り消せる・USDC で受け取り、担保 cbBTC は同じ取引で売れている（受領書で確認）。quantdesk に無い（bots で midnight 0 件）。12-25 の市場に **2,161,414 USDC** が残る。11 月と同じ割合なら 約 14 万ドルが清算され、残る額は全員で 約 210 ドルの見込み（1 回だけの実績からの計算）。期限は 12-26 00:00 JST なので、間に合わせるなら 2 日。取り合いは 14 者・1 秒以内なので、paper で「その時刻に試算が何ブロック目で黒字になり、誰が何ブロック目で取ったか」を測るだけでも価値がある。

## 台帳に足す署名
- Morpho Midnight の清算 0xb137b989b9fd54b984273db8f16364f52f383aaca56076a320c1896e9fc2dad9
- 借り手の担保入れ 0x968f3d07613cff19e0b1a7b034a330cfc3c90e73c1112e14495b79f436a4a074
- Yearn の競売の始まり AuctionKicked(address,uint256) 0xb3831db58b36bd77258a9cc9589b88fab5d52f7a1814e6f17faec14b149fe084

## 気づき
- 「数時間のログで 0 件」は、月に 1 度の期限を見落とす。12-20 に Midnight を「作らない」としたのはこれ。
- Base は 1 ブロック 0.2 秒。43,200 ブロックは 2.4 時間（12-20 の提案 base-denim-200ms にもある）。

## 終えられなかったこと
- 答え待ち：0055-midnight-base-borrowers1・2 と ethereum-borrowers（12-25 の市場の借り手）、0048-midnight-*（robinhood・arc・tempo）、0029-olympus-monocooler、0020-gather の base・bsc・ethereum、2330-gather の 5 チェーン。
- Fraxlend（Ethereum・Frax）の清算の数え上げは 3 度目も読めず未確認。timeauction の polygon は 65 区間中 27、katana は 52 中 47、optimism は 31 中 18 が読めなかった。
