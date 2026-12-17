# 調査（あいかわさんの漏斗）12-18 08:30 JST（Opus・定期）

台帳：wiki status/event_ledger.json（updated 2026-12-18 07:58 JST。events 20710（前回 5025）・sources 526・flash_events 204562・借り手 2814 中 400 件を名簿に）。

## 仮説
1. 前回までに scout が「大きく稼いでいる」と書いた Base・Polygon の Moonwell 以外の相手（thin-pool backrun、legacy-stable lag）は、受領書で見ても稼いでいる。
2. Base の Beefy harvest は callReward の表示額（最大 101 ドル）どおりに取れる。
3. Base の Morpho フラッシュの上位の借り手は、受領書を読めば種類が分かる。

## 測定
- この砂場からチェーンは読めなかった（3 回続けて）：Base・Arbitrum の公開 RPC・blockscout・basescan はプロキシで 403、web-fetch の blockscout 5 本は許可待ちで時間切れ（回り込んでいない）。Dune は読み取り専用で実行できない。
- 代わりに**サーバーが受領書から計算した値**（wiki status/u_earner_follow.tail.jsonl・beefy_check.json・keeper_paper_beefy.stats.json）を使った。私が受領書を直接読んだ数字ではない。
  - Base 0x9ee35bf1（thin backrun、scout の推定 29.6 万ドル／日）：10 取引の合計 **−5.11 ドル**、プラス 3 件。
  - Polygon 0xf1d13aa3（legacy-stable、scout の推定 2.8 万ドル／日）：4 取引の合計 +3.91 ドル。ただし相手は自分の契約だけ＝入出金で、利益の測定になっていない。
  - Base Beefy：callReward の表示額と simulateV1 の call fee の比は約 0.00024（101.51 ドル表示 → 実 0.024 ドル）。本物の受領書 0x1e79eef2（0xCa732A3D・Multicall3 で 2 本）は差し引き約 +0.000011 ETH（約 0.016 ドル）。
  - 参考：Linea 0x0b64ba23 は 40 行（27 行は重複）で合計 −20.05 ドル、Ethereum 0x66a9893c（Universal Router 経由）は 36 行で合計 −2205 ドル。
- 台帳：by_chain は ethereum 20156・base 261・arbitrum 12・**polygon 0**（前回から変わらず）。by_sig で aave 11298 は大半が Ethereum。

## 結論
- 仮説 1：**否定**。scout の推定額は受領書で 1 万〜10 万倍の過大。片側の受け取りや自分の契約からの引き出しを利益と数えているとみる（推測）。→ scout の推定額は「まねる根拠」に使わない。根拠は u_earner_follow／u_earner_verify の受領書の値だけにする。
- 仮説 2：**否定**。表示額は実額の約 4000 倍。keeper_paper_beefy の best_net_usd 166.76・seen_reward_usd 4602 は表示額由来で、換金の確認（評価と実額のずれ）に落ちる。まねない。
- 仮説 3：**未検証**（読めず）。13 者を保留で記録。同じアドレス 0xd2cc30cb が Ethereum・Base・Arbitrum で Aave v3 フラッシュを使う＝プロトコルの道具契約の疑い。

## 仕分け（この回 27 件・累計 109 件）
- top 14 件：Ethereum の Beefy harvest 9 件（0x7ad9606d・0xad4e2c97・0xbfa5c7b2・0x38930eea・0x2f40aeb1・0xf61f22a1・0x16f18a82・0x175f5061・0x367a0970、まねない：純益ほぼ 0・Ethereum）／ethereum-0xe3974e44 Yearn v2（まねない・許可制の疑い）／ethereum-0x8e4e0257 Compound v2 型（まねない）／hyperevm-0x00a89d7a HyperLend（保留・資金チェーン外）／arbitrum-0x0a1ecc5f Euler v2（まねない・1 セント）／base-0xca26f7bf Beefy（まねない・評価ずれ）。
- flash_borrowers 13 件（全部 保留・受領書未読）：base 0x53d4fd8c・0x2737ecde・0x651d7543・0xe3fe5c05・0xfcdf0891・0x7f05e33f・0x0fe4f94a・0x9c104d0c（Morpho＋v3 flash）・0xd2cc30cb（3 チェーン）／arbitrum 0x1931d839・0x479b2d4c（fb_arb_cycle_arb_479b あり）・0xf3c3f14d（Aave v3）／optimism 0xbed703ac（Balancer）。
- 深掘り 3 件（サーバーの受領書の値で）：earners/2026-12-18-base-beefy-callreward-gap.md、earners/2026-12-18-polygon-legacy-stable-e66b.md、earners/2026-12-18-base-thin-backrun-9ee3.md。3 件とも「まねない」。
- by_sig で 0 件のまま：ajna_kick・ajna_take（引数が 1 つ多い写し間違いの疑い。資料は今回も読めず）、maker_clip_take 以外の gearbox_v3・geb・yearn_v3_report・morpho_optimizer は by_sig に出てこない（0 件）。

## 次に作る上位 5
1. Base の Morpho フラッシュの上位の借り手の種類を決める（0x53d4fd8c・0x2737ecde・0x9c104d0c）— Base・資金あり・1 取引で取り消せる・quantdesk には fb_arb_cycle_base_8a7c のみ。換金：未確認。**u_earner_follow の追跡に足せばサーバーで受領書が取れる**（調査役の砂場からは 3 回続けて読めない）。
2. Base の Aave v3 本家・Seamless など Aave 型の遅い清算 — Base・資金あり・1 取引で取り消せる・型あり（fb_liq_aavefork_arb と同じ作り）。換金：主要資産は Aerodrome・v3 で深い（一般論、未測定）。台帳が Base の LiquidationCall を拾えるのが先（Base の aave 0 件のまま）。
3. Base の Liquity v1 型の償還（0x6b2983e7）— paper fb_redeem_base_6b29 が 07:30 に入った。換金：ステーブルの DEX の深さ未確認。結果待ち。
4. Base Morpho の自己資金・直接呼び出し清算 — 前回から変わらず。換金：WETH 市場は v3・v4 で売れる実例あり。
5. HyperLend（hyperevm）— 相手 0xe2d4f0d5 の +283 ドルの実例あり・1 取引で取り消せる・quantdesk に無し。資金チェーン外なので本番はオーナー判断。
- 外したもの：Base Beefy harvest・Polygon legacy-stable・Base thin backrun（上の結論）。

## 台帳・採点への提案（コードは触っていない）
1. **scout の推定額を判定に使わない**：ds_scout_* が notes/earners に書く「推定利益」は受領書と合わない。u_earner_follow の net_usd（契約の残高も含めて）を正とする。u_earner_follow の wallet に「呼び出し先の契約」も入れると、入出金を利益と数える誤りが消える。
2. keeper_paper_beefy の採点は callReward() ではなく simulateV1 の call fee を使う（sim_ratio 0.00024）。
3. u_earner_follow の追跡対象に Base の Morpho 借り手の上位 5（0x8a7c2f01・0x53d4fd8c・0x2737ecde・0x651d7543・0x9c104d0c）と 0xd2cc30cb を足す。
4. beefy_check の by_sender は同じ取引のガスを行ごとに重ねている（0xca732a3d の gas_eth 0.0000720 は 1 取引 0.0000360 の 2 倍）。
5. 前回からの繰り返し：Polygon 0 件・Base の Aave v3 0 件の原因（研究レーンの区間）を確かめる。ajna_kick・ajna_take の引数。

## 足すべき署名
- 新しい提案なし（資料を読めず、引数の型を確かめられなかった）。前回の Fluid `LogLiquidate(address,uint256,uint256,address)` は未確認のまま。

## 届かなかった宛先
- mainnet.base.org・base.llamarpc.com・api.basescan.org・base.blockscout.com・arbitrum.blockscout.com（プロキシで 403）。web-fetch の blockscout の取引ページ 5 本（許可待ちで時間切れ）。
- Web 検索：0xd2cc30cb・0x8a7c2f01 のラベルは出ず。Ajna の Kick の定義は検索結果に出たが読めていない。

## 出典
- wiki status/event_ledger.json（07:58 JST）・status/u_earner_follow.tail.jsonl・status/beefy_check.json（08:01 JST）・status/keeper_paper_beefy.stats.json・status/markets.json
- bots/u_earner_follow/unit.py（net_usd の計算）
- Web 検索：https://github.com/ajna-finance/ajna-core （中は未読）
