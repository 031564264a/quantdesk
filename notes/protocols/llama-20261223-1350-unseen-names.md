# DefiLlama：番地も名前もノートに無い貸し借り・ステーブルの 5 件（2026-12-23 13:50 JST、scout-pc）

index.json（13:33 JST の版）：chains_done_this_round 299／376、tvl_share_done 1.0、protocols_with_candidates 171。
選び方：調査の表の行のうち、契約の番地が notes・bots・requests に 1 つも出てこないもの 1,529 行（貸し借り・CDP・証拠金など 602 行）を TVL の順に並べた。
注意：同じ道具で、プロトコル名が「ノートに 0 回」と出ても、番地で書いてあることがある（Curve の FeeCollector がそうだった）。

| プロトコル | チェーン・TVL | 調査の理由 | 読んだもの（すべて公開ノードの eth_call・受領書） | 判定 |
|---|---|---|---|---|
| USDFC（Secured Finance） | filecoin 43 万 | rpc_error | TroveManager 0x5ab87c23。償還 68 件・約 14 日 | 取り手あり・小さい（earners/2026-12-23-filecoin-usdfc-redemption） |
| **Flex**（時間で値段が下がる競売で担保を売る貸し借り） | ethereum 1,185 万 | no_logs | 一覧 0x9117440a7d03238905d1c8908157bd7a547c77c8 の 10 市場。競売は全部で 219 回、いま動いているものは読んだ 28 回の中に 0。始めの値段は評価額の 100%、60 秒ごとに 0.01% ずつ下がり、99% で止まる。最後の競売を 4 市場で探し、読めた 3 市場は**始めと買い取りが同じ取引**（貸し手が引き出しと一緒に自分で買う）：0xc0f30f9f81e7320d11c65a774f2eb99b202654e28d4c92c414f96b0102abfee9、0xf77086ef2feae76aa3f2f33e4c9647c9f3d9b5664b0d2e462459829e59dd1088、0x5f0fadeb459edabcfaab32af06b22692820d472499bffb5b8f74b84fb8217992。読んだ 28 回のうち 27 回は受け取り額が始めの値段どおり（残り 1 回は 27 ドル分で 0.07% 安い） | 取れない（外の人に残らない）。清算から始まる競売があったかは未確認 |
| Ethos Reserve（ERN、Liquity 型） | optimism 109 万 | no_logs | TroveManager 0xd584a5e9・0x06cbd15d・0x75c72f45。建玉は 1〜10 個ずつ、ERN の発行は 40,448。清算の固定分は 10 ERN。償還の手数料 0.5%、ERN は約 1 ドル（Velodrome の USDC・WETH の組） | 取れない（小さい）。ERN の発行が増えたら見直す |
| Gravita | ethereum 23 万 | no_logs | VesselManager 0xdb5dacb1dfbe16326c3656a88017f0cb4ece0977 の 9 担保とも建玉 0・借金 0 | 取れない（終わっている） |
| Moonwell の準備金の売り出し（WELL で割引で買う競売） | base | 貸し借り自体は既知 | mUSDC の準備金の減りを 2,600 万ブロック目から 100 万ブロックおきに見た。最近の大きい減りは 04-27（0x1b29437d816bc643f000c1d9292611835ae321edbd12afd492000425823c10a4）と 06-16（0xa4bc0a15aca739d4edf4029af25ed75d7b2cee3b27352cb809fcc13f999a4360）で、どちらも運営が貸し倒れを埋めた取引。その後は 85,736（45 日前）→ 128,835 USDC と増えるだけ | 取れない（いま売り出しが無い）。準備金が一度に減ったら見直す |
