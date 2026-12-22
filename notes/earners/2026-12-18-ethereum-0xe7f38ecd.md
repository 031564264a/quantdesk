# ethereum 0xe7f38ecd の Aave v3 清算（自己資金・同じブロック・多段換金）（2026-12-18 00:30 JST、Opus 調査）

- 手口：清算（Aave v3 liquidationCall）
- チェーン：ethereum
- 市場：Aave v3 Ethereum プール 0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2（表の aave_ethereum）
- 稼ぎ手：契約 0xe7f38ecd651e009a99707fac6477469a30f31bdc（selector 0xad0f33a8。表では 0xaa75fd76 の取引もある）、送信者 0xcd7eab34cde3cf984157427c413fbdeb7832b10c。どちらも notes・bots に初出。表の aave_ethereum の上位清算者の 1 位。
- 中身：フラッシュ無し。USDT 5633.077864 を自分で払い、担保 WBTC を受け取り、Uniswap v3（0x9db9e0e5…・0x11b815ef…・0x6ab3bba2…）・v4（PoolManager 0x000000000004444c…）・Balancer をまたいで WBTC → USDT・WETH に換金。契約に WETH 0.366 を残す。
- 証拠の取引：0xb1c52a5e29fd98054cd859e19534596bd4359b774e5e097196f9f8affd79da00（ブロック 26643828）
- 利益：サーバー測定 net_usd **+218.65 ドル**。
- 速さ：**same_block**（機会と同じブロック）。速さ勝負の相手。
- 換金ルート：v3・v4・Balancer の多段（経路探索型）。
- 元手：自己資金（この 1 件で USDT 約 5600 ドル）。
- quantdesk のカバー：Ethereum は limits.yaml の max_gas_gwei が 0 で本番不可（オーナー判断）。paper の Aave 型（liq_aave_fork の型）で市場自体は見ている。
- まね方：作らない（速さ勝負・自己資金・資金チェーン外）。aave_ethereum の遅い割合 0.21・遅くても取れた純益 0.01 ドル＝遅い者の取り分はほぼ無い、の裏付けとして記録。
- 出典：測った元：サーバーの u_liq_missed（wiki status/markets.json、2026-12-18 00:15 JST のコミット）。**私（Opus）は受領書を読み直していない**（etherscan の取引ページは取得の許可待ちで読めなかった）。

- 同じ相手の別のノート（scout の自動記録など）：[ethereum-0xe7f38ecd.md](ethereum-0xe7f38ecd.md)・[2026-12-22-eth-morpho-faba-liq.md](2026-12-22-eth-morpho-faba-liq.md)（12-22 整理役が追記）
