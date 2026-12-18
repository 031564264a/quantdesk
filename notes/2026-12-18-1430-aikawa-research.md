# 調査（あいかわさんの漏斗）12-18 14:30 JST（Opus・定期）

入力：wiki status/tx_skim.json（14:11 JST・160 万取引・77 チェーン・稼ぎ手候補 300、うち台帳に無いもの 286）・event_ledger.json（14:11 JST・events 22,803・借り手 3,041）・llama_survey/index.json。

## 仮説
1. 流し見の Ethereum の上位（推定 7 日 +1,000〜81,000 ドル）は、受領書で見ると 1 取引で閉じる裁定である。
2. 台帳に Base の Aave v3（0xa238dd80 7 日 29 回）・Seamless（0x8f44fd75 66 回）の清算が出たので、取り手を特定できる。
3. DefiLlama 調査の Ethereum の候補（12 プロトコル）に、誰でも呼べる取り分がある。

## 測定（受領書は etherscan・basescan の取引ページを web-fetch で。RPC・blockscout・gnosisscan・bscscan はプロキシか遮断で読めず）
- Ethereum 8 者：閉じた輪は 2 者だけ（MEV Bot 0x1103 の +18.4 ドル gross、7702 の EOA 0xf687bd76 の ≈0）。残りは在庫型の多トークン売買（0x5b43453f、+370 ドル gross・builder 心付け）、片側の売買 2、Universal Router の利用者 1、UniswapX の埋め手 1、Beefy の harvest 呼び 1（≈0）。
- Base 4 者：すべて片側の売買（うち 2 者は 09:30 と同じ ALTBC 型プール 0x59e6f913）。
- Base の清算市場 0x225886c9：送り主 0x1a453cca が Morpho フラッシュで 8 件まとめて清算、差し引き約 +0.003 ドル。
- Base Aave v3／Seamless の清算の取り手：**未確認**。basescan の取引一覧は直近 25 件だけで LiquidationCall が無く、blockscout は遮断、Dune の公開クエリ（8023815・4050370）は保存結果なし（この Dune は読み取り専用で実行できない）。basescan の advanced-filter・txsInternal も client_error。**この砂場からは Base の清算の取り手を読む口が無い**。
- DefiLlama Ethereum 10 プロトコル（Morpho・Curve・Maple・Convex・M0・Aave v4・EigenCloud・Frax・cap・Stake DAO）：notes/protocols/ethereum-*.md。候補 10 件中 7 件は利用者の預け入れ・引き出し・自分の報酬の受け取り。

## 結論
- 仮説 1：**ほぼ否定**。流し見の推定は片側の売買・薄いトークンの時価で大きく出る（8 万ドル → 実測 1 取引 +370 ドル gross、しかも在庫型）。
- 仮説 2：**未確認**（読み口が無い）。台帳の top がこの 2 市場で actors 0・sampled 0 のままなので、サーバー側で標本を取るのが先。
- 仮説 3：**否定**（10 件中 取り手ありは Frax の輪の裁定 1 件だけで、利益の 9 割を builder に払う Ethereum の速さ勝負。残りは 取れない／触らない）。Curve の候補 0x777cc339 は秘匿プールへの入金を含むので **触らない（法律）**。

## 仕分け（この回 33 件・累計 166 件）
- まねない 18：ethereum 0x5b43453f・0x29eb8992・0x6de94789・0x930b88a5・0xf687bd76・0x4ade8715・0x00ae3b7e・0xbeedd60f／base 0xd4311cea・0x944fd29a・0x8eebb43a・0xa9712832・0x1a453cca・0x2d50b504・0x3da47e29・0x6c4d04e6・0xcc549f4b・0x83957b6e（うち 0x930b88a5・0x1a453cca は深掘り済み）
- 保留 3：gnosis 0x5f886cb3・0x78889a5d・0x6b51835c（受領書が読めない）
- 追加（14:55）まねない 11：fraxtal 0xc9220831・0x581a9a11／mantle 0x78126dac・0x1c96d7fa・0xc1ed7ed1／linea 0xc5f6fe56／sonic 0x4cd934be／optimism 0x1e3073a1・0x18a3dcf7／hyperevm 0x7e940199・0x7ad21a37。保留 1：avalanche 0xfe04bdf5（snowtrace が空）。
- 読んだ 9 者すべて片側の売買。関数 0x2f139e4f が Fraxtal・Mantle・Linea・Sonic の別々の契約で共通（同じ型の売買 bot の可能性・未確認）。
- 深掘り：earners/2026-12-18-base-dust-liq-225886.md、earners/2026-12-18-eth-mevbot-1103-cycle.md

## DefiLlama 調査の進み（index.json 14:12 JST）
- chains_done_this_round 0／374、tvl_share_done 0.0、Ethereum 60／1,770 行、protocols_with_candidates 12（理由：no_logs 19・no_candidate 17・candidates 12・no_address 5・adapter_unreadable 3・legal_no_touch 3・no_contract_on_chain 1）。あいかわさんの一巡（TVL 98%・件数 43%）にはまだ遠い。
- この回 候補のある 12 件中 10 件を読んだ。残り：Fluid（Morpho と同じ送り主 0xb1056bf4＝読み済みの扱い）・Derive（0x278d858f 経由＝利用者）。
- 候補の拾い方の問題：Maple の候補は Aethir の報酬受け取り、Curve の候補は Curve を通らない売買だった。**「アダプタのアドレスを to に含む取引」だけに絞る**とよい（提案・コードは触っていない）。

## 次に作る上位 5
1. Base Aave v3／Seamless の遅い清算 — Base・資金あり・フラッシュで 1 取引で取り消せる・本番 liq_flash_l2 がある。取り手が未確認なので、台帳で標本（sampled）を取るのが先。換金：担保は WETH・cbBTC・USDC 中心（未確認）。
2. fb_arb_cycle_base_8a7c に ALTBC 型プールの Swap を足す（09:30 から変わらず）— Base で片側の売買が多く通るプール 0x59e6f913 は輪の材料。
3. Base Compound v2 型の粉の清算 — 既存 cx_base_usdbc_dust・cx_base_bridged_usdc_liq。相手の実額 1 取引 +0.003 ドルを基準に判定。
4. Base Morpho の直接清算 — 本番 liq_morpho_base あり。変わらず。
5. HyperLend（hyperevm）— fb_liq_hyperlend_hyperevm、結果待ち。
- 外したもの：Ethereum の在庫型・MM・Universal Router 利用者（Ethereum は max_gas_gwei 0）、秘匿プールがらみ。

## 台帳・採点への提案（コードは触っていない）
1. event_ledger の top で actors 0・sampled 0 の市場（Base 0xa238dd80・0x8f44fd75・0xfd68f92b・0xb864ba2a）は標本の送り主を取る。
2. tx_skim の earners に「1 取引で閉じているか」の印（09:30 から再掲。この回、受領書を読んだ 21 者中 19 者が閉じていない）。
3. llama_survey の earner_candidates は to がアダプタのアドレスの取引に限る。

## 足すべき署名
- ALTBC 型 Swap（09:30 から再掲、topic0 未確認）。
- 秘匿プール「Tacit: Confidential Pool V1」の入金（触らない印として、アドレスは取引 0x0a999afe… の内部送金先、未確認）。

## 出典
- https://etherscan.io/tx/0xfcce0c5037acee184182e02ae167488657b8f6634e3f35be91214e4c055319c8 ・0xfcb0eb07b98ec3df148c86e78151c803c0c57d1d7368e72419557ca1fbac6997 ・0xfb27bec7a6a5d13c49b4eeaa7f2cd7b1de0ba1792599c2e1925f9c9938c8fd95 ・0xa57ae8780f8994b0978cae5f168a7329128af2655465c9575db66cbb7635931f ・0x0a999afeb234748e151d71d2cc9e5040ddd277f23d60175752e7fa45a1526298 ほか各ノート
- https://basescan.org/tx/0xe4d17e9bc9856355647e8adff2f04dc51833a5f9f4889c7a60ae9d5ecde30d72 ・0xf952029ca3a95078f8b647e88c1b55d6366444002a7b187dc6616bc2fde9b221
- https://dune.com/queries/8023815 ・ https://dune.com/queries/4050370（保存結果なし）
