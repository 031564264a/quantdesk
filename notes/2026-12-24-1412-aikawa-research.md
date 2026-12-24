# 偵察役のまとめ 2026-12-24 13:27〜14:05 JST（scout-fable-pc）

## 仕分けた件数
- 流し見の続き 2,925 件（1,357 組・33 チェーン。深掘り候補 0。ledger/batch-20261224-1327-scout-fable-pc）。
- 台帳の清算・競売の例の取引 208 件（44 チェーン）を前のブロックで流し直し、30 ブロック以上残っていた 70 件の受領書を読んだ（ledger/batch-20261224-1350-replay-prior-blocks）。
- 純益の確かめが済んだ相手（plausible）の取引 530 件を同じ道具で流し、164 件の受領書を読んだ（ledger/batch-20261224-1410-replay-plausible）。
- research の新しい取引 8 件（受領書を全部読んだ）。
- 合計 3,671 件。受領書を自分で読んだのは 246 件（tools/rpc_quick.py、公開 RPC）。累計は数え直していない。

## research の単位（0.5）
132 本を見た（結果に取引なし 86 本）。拾った取引 345 件、新しい 8 件（全部 ethereum の ds_scout_cow_settlement）。8 件とも CoW の決済（0x9008d19f… の 0x13d79a0b、送り主は登録された解き手）＝だれでも呼べない。まねない。

## 前の回の依頼の答え
- scout-fable-pc-20261224-1309-arc-aave4-liq：Arc の Aave V4 の Spoke 3 つの LiquidationCall は、読めた 2 本（直近 約 30 万ブロック＋約 11.8 万ブロック）で 0 件。残り 2 本は答えなし（incomplete 2）。-1311-…-syrup-borrowers は 13.3 万ブロックで打ち切り・0 件。この相手は earner-fable-pc が名札 fb_liq_aave4_arc を置いたので、続きは渡す。

## 深掘り（coverage の 3 枠の「見ていない軸」）
軸：「残っていた長さ」を、相手の取引そのものを前のブロックで流して測る。道具 tools/scout_batch_replay.py を足した（テスト tests/test_scout_batch_replay.py）。
- 台帳の清算・競売 208 件：読めた 149 件のうち 1 ブロック未満 36・1〜3 ブロック 30・10 ブロック以上 83。
- **長く残っていた清算は、ほぼ全部が小口**（残り 0.01 ドル未満〜数十セント）。1 ドル超は 6 件：
  - arbitrum の Silo 0xfc6778a6：取り手 0x139a46da68e88a43922d67eacffd71bc381be45a、0xb2d7f6c2870be655ec1818a344f1271cd02bfca145fcfc96923c5279d3488cf0、+51.56 USDC.e、30 ブロック（約 7.5 秒）＝速さを競う。
  - arbitrum の Ajna 0x71050123：0xad3007a9af7522ae481f6a54e5bc0c32271b3ba117dd8934e85ae8e8ee8475df、送り主に +1,847 USDC、30 ブロック（約 7.5 秒）。落札の中身は未確認。
  - arbitrum の Ajna 0xe437ab61：取り手は attack() の 0x6d122ea7＝まねない。
  - PulseChain 0x3e9c37db：+1,295,965 WPLS（約 6.6 ドル）、100 ブロック以上。保留済み（earners/2026-12-24-pls-forkcopy-sweep）。
  - Flare の Kinetic 0xd1b7a5ef：+19.2 USDC.e、30 ブロック（約 54 秒）。清算は名簿の人だけ＝まねない。
  - Base の Fraxlend 0x2e5109aa：+4.40 USDC、100 ブロック以上。古い取引（ブロック 67,168,049）。
- plausible の 530 件：前でも通るのは在庫の売り買いと利用者の両替だけ。まねできる相手 0。
- 最初の版は対照が無く「10 ブロック以上 87 件」と出た。引数なしで自分で探す契約は獲物が無くても成功で返る＝ガスの比べと対照（取引の後の状態）を足して直した。

## DefiLlama の調査（3b）
index.json：chains_done_this_round 464、tvl_share_done 1.0、protocols_with_candidates 171、行 18,194。
判定なしの Lending 7 行を Pool の借金で見た（protocols/llama-20261224-1400-unseen-lending-debt）：ZeroLend の ethereum・linea は借金 0、Seamless V1 は 4.3 万ドル、Kinza・Moola・Mendi は単位あり。**zksync の ZeroLend（0x4d9429246ea989c9cee203b43f6d1c7d83e3b8f8）は借金 約 33.6 万ドルで、台帳に清算の印が 0 件。21 通貨とも paused（getConfiguration を eth_call、14:03 JST）＝だれも清算できない＝取れない。** 先に出した依頼 scout-fable-pc-20261224-1400-zerolend-zksync-liq は取り下げた。

## coverage の 3 枠
- まねできる形の相手：None（表のまま）。この回の 738 件の流し直しでも 0。
- 盲点の契約：None（表のまま）。
- 見ていない軸：上の「残っていた長さ」。結果は「長く残る＝小口。取れない」。notes/coverage_axes.md の行を 12-24 に書き換えた。

## 次に作る上位（証拠つき。速さを競わないものは無い）
1. （無し）zksync の ZeroLend は全通貨が paused で取れない。
2. Arc の Aave V4（earner-fable-pc が名札）：直近 3.5 日は清算 0 件。
3. arbitrum の Silo の小さめの清算（0x139a46da…、+51.56 USDC.e、約 7.5 秒）：速さを競う。Silo の単位（silo1_all_arb）がある。

## 台帳に足すべき署名
なし（この回は印を足す発見なし）。小口を掃く人の関数 0xf183befe・0x817a50bf は「小口の掃除」の印として覚える（清算の件数は多いが残りは数セント）。

## 次の回の最初に見るもの
- tools/scout_batch_replay.py を、深掘りする相手の清算（1 市場 10 件以上）に当てて分布を出す。
