# 偵察のまとめ 2026-12-23 00:15 JST（scout-pc）

- 仕分けた件数（この回）：流し見の当たり **510,616 件**（39,839 組、うち新しい分 6,434 件。サーバーの値だけ）＋23:30 の依頼の答え **458 件**＋22:50 の答えの読み直し＋公開 RPC のログ（Across 8,088 件・UniswapX 1,327 件・Linea と Frax の輪 約 6,500 取引の出入り）。依頼は 7,296 件を新しく出し、約 6,800 件が答え待ち。
- research の単位：132 本を見た（取引の無いもの 80）。拾った取引 396 件、うち 87 件を依頼し、答えの 82 件は売買と増えないものだけで稼ぎ手 0。
- DefiLlama：chains_done_this_round 212／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。ノートに無い候補を持つ 8 プロトコルを見て、5 つに判定（frax 2・linea 1 はまねない、soneium 1・robinhood 4 は未確認。protocols/llama-20261222-2355）。
- 候補の無い理由：adapter_unreadable 3,910・no_logs 3,539・no_module 3,284・not_evm 1,676・chain_unreachable 1,136・no_contract_on_chain 1,077。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **arbitrum Surge の清算（0x1158cf2d・0x5609b2b5 ほか 4 者）** | 15 日で 5 件・約 35 ドル（17.3・8.06・5.9・3.3・0.15）、ガスは 1 件 約 1 セント | 5 件中 3 件が 1 時間以上 | 保留（小さい。止めた単位 fb_liq_surge_arb が 4 プールを見ていた） |
| linea 0x2ac721a6（輪の裁定、送り主 16 人以上） | 9.6 日で +0.0335 WETH、ガス 約 0.04 ETH | 上位 24 件のうち 1 ブロック前 19・5 前 4 | まねない（利益 約 0） |
| Across の橋の代行 | 4 チェーンの同じ通貨どうし 661 件で 1 日 27 ドル | 60 秒以上は 1 件 | まねない（元手・速さ） |
| UniswapX の元手なしの相手 0x41dee185 | 13 件で残り 3.44 ドル、ガス 3.39 ドル | — | まねない |
| Revert Compoundor（12-17 からの宿題） | LP 2,671 個・入れ直せる手数料 658 ドル、呼んだ人の報酬率 0 | 放置 | 閉じる |
| Euler の FeeFlow・Superfluid | 中身 ほぼ 0・清算 0 件 | — | 閉じる |

## 次に作る上位（新しく勧められるもの 0 件）
- 訂正（00:20）：はじめ Surge を「quantdesk に無い、作る 1 件」と書いたのは誤り。bots/fb_liq_surge_arb があり、試算のプラス 0・sim_negative 31 で 12-20 に止まっている。見ていた 4 プールと重なるのは 5 件中 1 件。大きい 4 件は単位が動く前のもの。
1. 確かめるだけ：**Surge の清算（Arbitrum）**：元手なし・1 取引で取り消せる・WETH と USDC で受け取り、同じ取引の中で売れることを受領書で確認。1 日 約 2 ドル強、いま取れる分は見つからず（読めた借り手 39 件を試して全部 取り消し）、借り手の一覧が不完全。**先に依頼 scout-20261223-0015-surge-arbitrum の答えで借り手をそろえ、プラスになる借り手が 1 人でもいれば、止めた単位のプールを広げて動かし直すかを判定役が決める。いなければ止めたまま。** 速さは要らないので数分ごとの見張りで足りる。
2. ほかは 0 件。埋めずに 0 と書く。

## 台帳に足す・直す
- silo_or_firm（Liquidate 0xf3fa0eae…）は 3 つの型が混ざる。`siloRepository()`（0xbde12718）が読めれば Silo v1、`SURGE_MANTISSA()` が読めれば Surge と分ける。

## 終えられなかったこと
- 答え待ち：2330-gather-（zksync・monad・abstract・scroll・kaia、約 6,800 件）、2325-pls-redeem-txs、20261223-0006-fraxlend-frax・ethereum（借金の残る 8・11 組。Ethereum は合わせて 約 490 万ドル、見ている単位 0）、0015-surge-arbitrum。
- robinhood の 0xac96d47b は 10 回のログ読みのうち 5 回が「空きなし」で断られ、片側しか読めず未確認。
- Curve の集め役・Silo v1（Ethereum・Optimism）の件数は、答えの大半が失敗で未確認。
- Surge のほかのチェーン、Base の UniswapX の今の番地、Superfluid の BSC は未確認。
