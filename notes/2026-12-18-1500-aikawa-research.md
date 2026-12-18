# 調査（あいかわさんの漏斗）12-18 15:00 JST（Opus・定期）

入力：wiki status/tx_skim.json（14:43 JST・174 万取引・77 チェーン・稼ぎ手候補 300、うち台帳に無いもの 254）・event_ledger.json・llama_survey（14:4x JST）・runner.scoreboard.json（14:45 JST）・rpc_answers/index.json（scout の依頼は今まで 0 件＝確かめ直すものなし）。
この回から scout.md の決まりどおり、RPC・explorer をクラウドから使わず `requests/rpc/` に依頼した（14:30 の回は explorer を web-fetch していた）。

## 仮説
1. 資金のある Base・Optimism・Arbitrum の新顔 29 者のうち、公開ルーターを使わない者に 1 取引で閉じる輪がある。
2. DefiLlama Ethereum の新しい候補（rank 62〜124）に、誰でも呼べる取り分がある。

## 測定（読んだ数字だけ。測った数字はこの回なし）
- 29 者の呼び出し先は 10 契約に集まる：0x278d858f（9 者）・0x29be31e7（6）・0x860481e3（4）・SwapRouter02 0x68b34658（3）・0xa24cef07（2）・残り 5 契約は 1 者ずつ。
- DefiLlama Ethereum：protocol_rows 180／1,770（14:30 は 60）、protocols_with_candidates 26（12 → 26）、by_reason no_candidate 61・no_logs 47・adapter_unreadable 28・candidates 26・no_address 9・no_contract_on_chain 5・legal_no_touch 4。chains_done_this_round 0／374・tvl_share_done 0.0（あいかわさんの一巡 TVL 98%・件数 43% にはまだ遠い）。
- u_earner_verify：latest checked 0・errors 565（14:45）。累計 2,881 件（plausible 635・no_profit 1,805・one_sided 351・unverified 75・own_funds 15）。

## 結論
- 仮説 1：**未確認**。29 者中 22 者は公開の入口・判定済みの契約の利用者で「まねない」、7 者（5 契約）を「保留」にして RPC 依頼を出した（notes/earners/2026-12-18-op-base-unknown-contracts.md）。
- 仮説 2：**ほぼ否定**（受領書は未確認）。12 プロトコル中、保留 3（Sushi・Summer.fi の実行係・Concentrator の harvest の形）、残りは取れない・まねない。最初の 6 プロトコルの候補は CoW の solver 2（許可制）・利用者の報酬受け取り 2（UNCX・Resupply）・Ethereum の MEV bot（Vesper、0xc0ffeeba ほか）・保留 1（Sushi の 0x29c81e5a）。

## 仕分け（この回 29＋19＋21 件・累計 235 件）
- まねない 22：base 0x5f127216・0xd1cfc9c3・0x994f3fcc・0xebb7f950・0x123d66d1・0x52296a69・0x0f31599e（0x278d858f）／0x2784f347・0x0b24abfc・0xf7f8dd00・0x9fddedf1・0x97526793・0x93ddd9ee（0x29be31e7）／0xbc312a3c・0xb92a1b8a（0xa24cef07）、optimism 0x7c04e0b3・0x31019d5d・0xb69645a1（SwapRouter02）・0xf621c9e6（0x9ee35bf1）、arbitrum 0x0189b5f6・0x3f7b24a6（0x278d858f）
- 保留 7：optimism 0x79495d41・0x414710ef・0x026b64cb・0xcaff8932（0x860481e3）・0x43c23071・0x26384954、base 0xadd9cf55・0xd14602c8
- DefiLlama：notes/protocols/ethereum-{uncx-network-v4,vesper,aegis-yusd,treehouse-protocol,resupply,sushiswap}.md、15:40 に {team-finance,index-coop,mstable,summer.fi-pro,concentrator,autofinance}.md を追加（Ethereum の候補のある 26 件中 22 件を読んだ。残り Fluid・Derive は 14:30 に読み済みの扱い、Inverse FiRM＝Safe の execTransaction で運営・Aura＝BAL の transferFrom と MEV bot 0xd5dda1b1）。候補の無い行の理由は index の by_reason のとおり（no_logs 47 はアダプタが工場・読み取り用）。

## 追加（15:20）BSC 19 件・すべて まねない
- 契約 0xe7595821（5 者）・0xeed871d3（4）・0x753dffd7（4）・0x6f99c5ed（2）・0x1ef25b4b（2）・0x1ad812a5（1）・0x1482dc44（1）。どの送り主も当たり率 0.45〜0.53＝買いと売りを交互に出す片側の売買の印。BSC は limits.yaml に無い。
- この時点で累計 214 件。依頼 `scout-20261218-0620-bsc`（受領書 19）で輪でないことを確かめる。

## 追加（15:30）台帳のフラッシュの借り手（Base・Optimism・Arbitrum の台帳に無い 66 者）
- Base の 21 者は 14:28 に作り手が basescan で受領書を読んだ（notes/earners/2026-12-18-base-flash-borrowers-15.md）＝輪の裁定・1 取引 0.1 ドル以下 → ledger に **まねない（今は）** で 21 件（累計 235 件）。
- 残り 45 者（Base 36・Optimism 4〔0xab5cd1bf 727 回・0x551c92e9 511 回は貸し手 3 つ〕・Arbitrum 5〔0xd2cc30cb は 3 チェーンで Aave フラッシュ〕）は受領書未読なので ledger を作らず（06:30 の決まり：読まずに保留を書くと次回飛ばされる）、RPC 依頼 `scout-20261218-0630-flash-{base,optimism,arbitrum}`（受領書 50・4・5。Base の 14:28 読み済みの一部も RPC で確かめ直す）。

## RPC の依頼（次の回に答えを読む）
- `scout-20261218-0600-base`（受領書 17・コード 4・ログ 3）・`scout-20261218-0600-optimism`（受領書 10・コード 4・ログ 3）・`scout-20261218-0600-arbitrum`（受領書 2）。ログのブロックは時刻からの推定（外れていれば空）。

## 次に作る上位 5（14:30 から変わらず。新しい根拠はこの回なし）
1. Base Aave v3／Seamless の遅い清算 — 取り手が未確認。台帳で標本を取るのが先。本番 liq_flash_l2 あり。
2. fb_arb_cycle_base_8a7c に ALTBC 型プールの Swap を足す — 0xa24cef07 の送り主はこの回も 2 者増えたが片側。
3. Optimism 0x860481e3（4 者）— 受領書が輪なら新しい単位（Optimism は limits.yaml の max_gas_gwei 0.5 で本番可）。未確認。
4. Base Morpho の直接清算 — 本番 liq_morpho_base あり。
5. HyperLend（hyperevm）— fb_liq_hyperlend_hyperevm、結果待ち。

## 台帳・採点への提案（コードは触っていない）
1. u_earner_verify が 14:45 に checked 0・errors 565 → meta／live-ops が原因を見る。
2. llama_survey：アダプタに共通の本体（Balancer Vault 0xba122222、CoW 決済 0x9008d19f、Multicall3 0xca11bde0）が入ると他人の取引を拾う → 共通アドレスの除外に足す。候補の to がアダプタでないものは外す（14:30 から再掲）。
3. tx_skim の earners に、呼び出し先を呼ぶ送り主の数と「公開ルーターか」の印（この回 29 者中 22 者が公開の入口の利用者）。

## 足すべき署名
- Resupply の 0xce405e67…（清算か償還か未確認）。ALTBC 型 Swap（再掲）。
