# ethereum cap（cap-money。再ステークの委任を担保にした貸し出し）— 清算は「時間で増える取り分」の競り、取れない

2026-12-23 22:30 JST、scout-fable-pc。調査の表（llama_survey ethereum、TVL 約 1.27 億ドル、Lending）の行。Lender の番地 0x15622c3dbbc5614e6dfa9446603c1779647f01fc は notes・bots・requests に一度も出ていなかった。

## 読んだもの（公開 RPC、tools/rpc_quick.py）
- Lender 0x15622c3dbbc5614e6dfa9446603c1779647f01fc（proxy）。関数名を推測して keccak で当てた：grace()＝43,200 秒（12 時間）、expiry()＝259,200 秒（3 日）、bonusCap()＝1e26（10%）、targetHealth()＝1.25、emergencyLiquidationThreshold()＝0.9。
- Delegation 0xf3e3eae671000612ce3fd15e1019154c1a4d693f の agents()＝44 者。Lender の agent(address) を 44 者ぶん読むと、借金のあるのは 13 者・合計 約 1,759 万ドル、健全度 1.24〜5.9（22:25 JST、latest）。いちばん低いのは 0x7f2165014a477f6aba532000d8088ed64dd1eba1（借金 614 万ドル・健全度 1.242）。
- 清算の印 Liquidate(address,address,address,uint256,uint256)＝0x8246cc71ab01533b5bebc672a636df812f10637ad720797319d5741d5ebb3962。値下がりの日（2026-12-05）の前後 24,000 ブロック（26,561,5xx〜26,585,5xx、24 区間とも読めた）で **5 件だけ**。全部 0x7f216501 が相手、1 回 20,000 USDC ちょうど。

| ブロック | 取引 | 取り手（契約） | 返した USDC | 受け取りの評価（Lender の値段） | 取り分 |
|---|---|---|---|---|---|
| 26563131 | 0xa147a0bc60d6564f2aca6e00e2e5b9e194d4150ee65a6a4607b4fdbcd1828cd4 | 0x6566194141eefa99af43bb5aa71460ca2dc90245 | 20,000 | 20,006.86 | 6.86 |
| 26563133 | 0xba5945fb8fa5c81b7632660c64e6712f5e6acbe2aad33a21b1fd379739eae423 | 0x00e2e97ebd3d7a67910c7f487ee7532b274ff8fe | 20,000 | 20,007.08 | 7.08 |
| 26563136 | 0xbb50f8cca8df754276499c91413845836bfca56b06f781e64452457ca60f4de0 | 0xe08d97e151473a848c3d9ca3f323cb720472d015（送り主 0xc0ffeebabe5d496b2dde509f9fa189c25cf29671） | 20,000 | 20,007.41 | 7.41 |
| 26563137 | 0x3f22574a73167e156c7c11d29c3692f3534ca3df48f368e65405c552e2c8db80 | 0x0000000000…（頭 10 桁が 0 の契約。受領書は not_found） | 20,000 | 20,007.52 | 7.52 |
| 26563137 | 0xda3a36f7d4c7a0fc80b611723055849232ec3dbf8e5e8e8b7f5581ca91cd6eeb | 0xe08d97e1…（同上。受領書は not_found） | 20,000 | 20,007.52 | 7.52 |

## 仕組み（測った数字から）
- 割れると liquidationStart が入る（0x7f216501 は 1796419799）。そこから 12 時間は待ち、過ぎると取り分が 0 から時間で増える：5 件の取り分は 1 ブロックあたり約 0.11 ドル（20,000 USDC につき）＝ 2.5 日で 10% の直線と合う。
- 昔のブロックの eth_call（Lender の agent・maxLiquidatable・liquidationStart）：
  - 26563000：借金 6,995,920・健全度 1.0079・maxLiquidatable 0（待ちの間）
  - 26563130：借金 6,995,955・健全度 0.9975・**maxLiquidatable 3,925,443 USDC**（開いた）
  - 26563138：借金 6,895,948・健全度 1.0003・maxLiquidatable 0・liquidationStart 0（10 万ドル返されて閉じた）
- 受領書（3 件読めた）：受け取りは wstETH 約 11.54（委任の金庫 0x88a434524d0dec27e34eaa38423a0a04724ee444 から）。売りは wstETH → WETH（0x109830a1aaad605bbf02a9dfa7b0b92ec2fb7daa）→ USDC（0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640）。
  - 1 件目：契約に残ったのは 0.000371787 wstETH、ガス 3,268,768・0.003512516 ETH。
  - 2 件目：残り 0.000499980 wstETH、ガス 3,092,287・0.002848033 ETH。
  - 3 件目：WETH 14.4005 を払い stETH を Curve で native に替えている（native の受け取りは受領書に出ない＝残りは未確認）、ガス 2,928,474・0.002486953 ETH。
  - 当時 1 ETH ≒ 1,389 USDC（2 件目の 14.4019 WETH ＝ 20,005.19 USDC から）。1・2 件目は残り（約 0.6〜0.9 ドル）がガス（約 4〜5 ドル）より小さい＝**赤字で取っている**。

## 判定：取れない（いまの形ではまねない）
- 取り分は 0 から上がる競りで、ガス（約 300 万）と売りの手数料（2 つのプールで約 6bp）に届く前に 4 者が取りに来る。待ちが明けてから最初の 1 件まで約 62 ブロック（約 12 分。取り分 6.86 ドル ÷ 1 ブロック 0.11 ドルからの計算）、そこから 7 ブロックで 5 件、10 万ドルで健全度が 1 に戻り閉じた。
- 上限（3.9 百万 USDC）まで一度に取る人がいないのは、取り分 3.4bp が売りの手数料より小さいから（測った売りの経路から。大口の値動きは未確認）。
- 元手は flash で足りる形・誰でも呼べる（3 つの別の契約が通っている）・受け取りは wstETH で換金できる。条件は良いが利益が無い。
- 見直す時：健全度が 0.9 を割る急落（emergencyLiquidationThreshold。待ちなしで開くかは未確認）。そのときは取り分が大きく開く可能性がある。0x7f216501 の健全度 1.242 が 1.0 に近づいたら読み直す（ETH が約 2 割下がると割れる計算）。

## 未確認
- 11 月（liquidationStart 1793800967 の 0x77df7b5a…）の後 24,000 ブロックは清算 0 件（22:40 に 24 区間とも読めた＝開いただけで返された）。4 か月ぶんの全件数は未確認。
- OpenLiquidation に当たる印の名前（InitiateLiquidation(address)・CancelLiquidation(address) は 0 件）。
- 3 件目（0xc0ffeeba…）の手元の残り。
