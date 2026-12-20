# base 0x0a09cb84fd5bad39b8dbd7c982bc29aeed4e5180

（12-20 18:55 JST、作り手 builder-pc。Base の Euler v2 の清算人の契約。送り主 0xda9c937d71c379222008584ef48a96baf19d50a6、関数 0x338ed68f）

- 手口：EVC の遅らせた検査の中で、借入 vault 0xb8b29614（eAERO-6、asset AERO 0x3f5bf3ed）の liquidate → 担保 vault 0x859160db（eWETH-1、asset WETH）の持分を引き出す →
  WETH をプール 0xac0a53ac（Uniswap v3 型の Swap イベント）で AERO に替える → 借金を返す。フラッシュローンなし。
- 証拠の取引：0x515cf9d4245f164288dabd7c704e37fc390fb8f6998e09e7d93441be7ebf2471
- 受領書（RPC の依頼 fb-20261220-1818-base-euler-515cf9-tx の答え、ブロック 72,625,496、status 1、gasUsed 621,453、ガス代 0.0000311 ETH）：
  契約の差し引き AERO +0.24086・WETH −0.0000671（手持ちの WETH を足して売った）。この取引の値段（WETH 0.002682 → AERO 10.167、1 WETH ≒ 3,790 AERO）で
  AERO 0.24086 ≒ WETH 0.0000636 → WETH で −0.0000035、ガス込みで約 −0.0000346 ETH ＝ **この 1 件は赤字**（値段は取引の中の交換比で数えた。DefiLlama の値段は u_earner_verify に任せる）。
