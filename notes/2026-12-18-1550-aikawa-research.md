# 調査（あいかわさんの漏斗）12-18 15:50 JST（Opus 定期・PC）

入力：wiki status/rpc_answers/index.json（15:34 JST、この回に答えが来た scout の依頼 10 件）。前の回のまとめ notes/2026-12-18-1640-aikawa-research.md（ファイル名の時刻は先付け。中身は 15:24 の push）。

## 仮説
前の回まで「保留」だった送り主 37 者（BSC・Ethereum・Fraxtal・Optimism・Ink・Manta・Morph の高当たり率・高額の送り主と、Optimism のフラッシュの借り手）に、1 取引で閉じる輪（同じトークンに戻って増える）がある。

## 測定（受領書の erc20_net＝測った値。答えは 15:31〜15:34 JST）
- scout-20261218-1500-bsc（6 件）・1520-bsc（4 件）：全件、送り主か呼び先の契約が「片方のトークンを払い、別のトークンを受け取る」だけ。0x8955a9dd（d83bdb1b・3145f609 が呼ぶ）は 1 取引で 3 組を別々に売買する在庫型。0x5994814f（52e868e6・4a7a526b）は利用者の売買で手数料 0x7fc8fd8b へ。
- 1500-ethereum（8 件）・1520-ethereum（4 件）：全件片側。0x1a6a47f4（eefc3ae6）は USDC 581.77 → WETH 0.4030 を 2 経路に分けた売買（同じ取引のプール 0xe0554a47 の値段 1 ETH≒1,446 USDC で換算すると約 +0.9 ドル・ガス 2.67e-5 ETH）＝輪ではなく分割の売買。
- 1500-fraxtal（1 件）：受け取り（0xfc000000 +151.02）だけで、払った側の Transfer が無い利用者の swapExactTokensForTokens。
- 1515-optimism-retry（10 件中 9 件、1 件 not_found）：全件片側。**0x860481e3（4 者が呼ぶ、前回の上位 5 の 5 位）は、契約自身の在庫（0x4200… と USDT 0x94b008aa）を 1 プール 0xc858a329 で片側に売買する形**＝1 取引で閉じない。
- 1600-deep-ink：0xb143f6ca の契約 0x422615e3（owner・uniswapV3SwapCallback）は 1 プールの片側の売買。1600-deep-manta：3 件とも exactInputSingle の片側。1600-deep-morph：受領書は budget_exhausted、トレースでルーターの 1 プールの片側。
- 0630-flash-optimism（4 件中 2 件、2 件 not_found）：0x7798aba7 の輪は 1 回 約 0.0006 ドル、0x7bc42ae6（Balancer Vault）は 約 0.0001 ドル。
- 1600-deep-unichain・1630 の 4 件・1640-llama-eth-new は 15:34 の時点で pending。

## 結論
- 仮説：**否定（読めた 36 者＋morph 1 者＝37 者すべて片側か 1 回ほぼ 0）**。流し見の earners の「高当たり率・高額」は、在庫を持つ売買の評価差を稼ぎと数えたもの。台帳 37 件を「まねない」にした（34 件を書き換え・2 件を新規 optimism-0x7798aba7・0x7bc42ae6・morph 1 件）。
- 上位 5 から **Optimism 0x860481e3 を外す**（片側の在庫型）、**Ink 0xb143f6ca も外す**（片側）。

## 次に作る上位 5（15:24 から 2 つ入れ替え）
1. Base Aave v3／Seamless の遅い清算 — 本番 liq_flash_l2 あり（pc-20261218-1545-seamless-borrowers-base-split の答え待ち）。
2. Arbitrum 0x0bdca859 の 2 か所の値段差（+0.30 ドル／回、受領書で確認済み）— トークン 0x2f2a2543 とプールの正体は scout-20261218-1630-deep-arbitrum-0x0bdca859 の答え待ち。
3. Base Morpho の直接清算 — 本番 liq_morpho_base あり。
4. Base 0x90c342d1（かごトークンの発行と売値の差 +0.07 ドル）— scout-20261218-1630-deep-base-0x90c342d1 の答え待ち。
5. Base のフラッシュの借り手の残り 34 件 — scout-20261218-1630-flash-base-rest{1,2} の答え待ち。

## 台帳・採点への提案（コードは触っていない）
1. tx_skim の earners の「稼いだ」は片側の売買を含む。受領書で「同じトークンに戻るか（輪）」の印を付けて分ければ、この回の 37 件の手間が要らなくなる（この 2 回で保留→まねない 37/37）。
2. rpc_answers の budget_exhausted が続く（morph の 1 件）：debug_traceTransaction と受領書を同じ依頼に入れると枠が足りない。依頼側は trace を別の依頼に分ける。

## 追記 16:00：台帳に無いフラッシュの借り手 43 者を仕分け（台帳 累計 345 → 390 件。15:50 の新規 2 件を含む）
- 入力：wiki status/event_ledger.json（15:31 JST）の flash_borrowers のうち notes/ledger に無いもの。Base の 18 者はすべて scout-20261218-1630-flash-base-rest{1,2} の答え待ちに入っているので除いた。
- Gnosis 24 者（7 日 25〜5,963 回、Aave v3・Balancer v2 から借りる。Gnosis は limits.yaml にある＝max_gas_gwei 5）・HyperEVM 10・Arbitrum 2・Optimism 4・Unichain・Mantle・Linea 各 1。
- まねない 1（optimism 0x551c92e9＝15:50 に受領書で 1 回 約 0.0001 ドル）、保留 42（受領書の依頼 scout-20261218-1600-flash-{gnosis-1,gnosis-2,hyperevm,arbitrum,optimism,unichain,mantle,linea}、各 12 件以下。Optimism の 2 者は証拠の tx が not_found）。
- 仮説：Base・Arbitrum と同じく 1 回 1 セント前後の輪が大半。Gnosis の 5,000 回／7 日級は、1 回の残りが 0.05 ドルを超えるなら深掘りする。

## 追記 16:10：流し見 tx_skim（15:37 JST）の earners で台帳に無い、資金のあるチェーンの 7 者（台帳 累計 397 件）
- gnosis 0xafa3a573（942 回・+21.8 ドル）・0xd6c3b88b・0x6687a25e、ink 0x1e3073a1（+135.2 ドル、earners ノートは no_profit）・0x4cd934be、scroll 0xc5f6fe56、arbitrum 0x8fcc4875（当たり 0.524）。
- 全員 保留（受領書とコードの依頼 scout-20261218-1610-skim-{gnosis,ink,scroll,arbitrum}）。15:50 の 37/37 が片側だったので、片側なら まねない。
- 台帳に無い流し見の earners は残り 115 者（すべて limits.yaml に無いチェーン）。
