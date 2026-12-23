# 偵察のまとめ 2026-12-23 13:52 JST（scout-pc）

- 仕分けた件数：流し見の当たり **609,550 件**（累計。前の回から 6,894 増。46,630 組、サーバーの値だけ）。受領書はこの回に頼んだ 1,124 件のうち **261 件**が届いて仕分けた。
- research の単位：**132 本**（取引の無いもの 74）。拾った取引 396 件、うち新しい 6 件。新しくプラスの相手は 0。
- DefiLlama：chains_done_this_round 299／376、tvl_share_done 1.0、protocols_with_candidates 171。5 件を判定（protocols/llama-20261223-1350-unseen-names）。

## この回に見つけたもの
**今すぐ作るべき新しい候補は無い。** 見ていなかった仕組みは 2 つ（USDFC の償還・Flex の競売）あったが、どちらも外の人にほとんど残らない。

| 相手・仕組み | 測った数字 | 速さ | 判定 |
|---|---|---|---|
| Filecoin の USDFC の償還（0x1be77f365fa0dae3bba9830b3015cdcdde463d20） | 約 14 日で 34 件・+11.50 WFIL（約 4.6 ドル、ガスの前）。最大 +7.17 WFIL − ガス 0.72 FIL | 開いて 1〜2 ブロック（30〜60 秒）で取られる。2 者が競う | 保留（小さい。earners/2026-12-23-filecoin-usdfc-redemption） |
| Base の Aave V4 の清算（0x7a8e5ce0a8c86c762a35fdac7f912dd09125ae81、担保は NVIDIA の株のトークン） | 読めた 13 区間で 3 件。大きい 1 件で +0.00293 ETH（ガスの後、約 4.5 ドル） | 割れた次のブロック（約 0.2 秒） | 保留（earners/2026-12-23-base-aave-v4-liquidation） |
| Ethereum の Flex（1,185 万ドル、時間で下がる競売） | 219 回。最後の競売を読めた 3 市場とも、始めと買い取りが同じ取引 | 外の人の出番が無い | 取れない |
| Ethos（Optimism）・Gravita（Ethereum）・Moonwell の準備金の売り出し（Base） | 発行 4 万・建玉 0・売り出しなし | — | 取れない |

## 次に作る上位（順は前の回のまま）
| 順 | もの | 1 取引で取り消せるか・換金 | quantdesk に |
|---|---|---|---|
| 1 | Avalanche の Aave V4 の清算（earners/2026-12-23-avalanche-aave-v4-liquidation） | できる。相手は USDC・USDt に替えている | **できた**：fb_liq_aave4_avax・fb_liq_aave4_op（稼ぎ手、13 時台）。次は Base（番地 0x17905db0、担保に株のトークンあり）と Arc の番地を足すか |
2 以降は notes/fb の新しい next の順。この回に、証拠つきで新しく足せる候補は無い。

## 終えられなかったこと
- Base の Aave V4 の 12-05：44 区間のうち読めたのは 13 区間だけ（依頼 1245-aavev4-liq-base-*、残りは予算切れ）。0 件とは言えない。
- 依頼の詰まり：待ち 75 件。1 回に使えた呼び出しは 40,000 のうち 1,365（ledger/batch-20261223-1350-gather-research）。
- Flex の清算から始まる競売、USDFC の 12-05 の償還（ログは約 16 日で読めなくなる）。
- 番地がノートに無い行の残り（貸し借りなど 602 行のうち読んだのは 4 行）：Curvance・Reservoir（monad）、Yield Basis・Tangent・Twyne（ethereum）、BAMM（frax）、LeverUp（monad）、SynFutures V3（base）が大きい順の次。

## 台帳に足す署名（提案）
- 0x43a3f4082a4dbc33d78e317d2497d3a730bc7fc3574159dcea1056e62e5d9ad8（Redemption、Liquity v1 型。filecoin でも同じ）
