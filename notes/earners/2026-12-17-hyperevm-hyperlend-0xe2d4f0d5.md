# hyperevm HyperLend 0xe2d4f0d5（Morpho フラッシュ＋v3 4 段）（2026-12-17 16:20 JST、Opus 調査）

- 手口：清算（HyperLend＝Aave v3 フォーク、LiquidationCall）
- チェーン：hyperevm
- 市場：HyperLend Pool 0x00a89d7a5a02160f20150ebea7a2b5e4879a1a8b（hyperlend_hyperevm、24 時間 2 件・+283.1 ドル、清算者 2）
- 稼ぎ手：送信者 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b（送信者 0x84d5e28090…）、契約 0x7a0ea1f770eef7e6e4d1233a76db16f797c872b5（selector 0x9038624a）
- 証拠の取引：0xf1ee11ded1ed937542b1b79e2bdb27682b5c7d8b65c5c53a7255804ebc4febd3（ブロック 54064689、担保 0x9fdbda0a…、返済 0xb88339cb…（6 桁のステーブルの疑い、約 1,573.6）、+283.11 ドル、同じブロック）。hyperevm の Morpho 0x68e37de8d93d3496ae143f2e900490f6280c57cd のフラッシュ → v3 0x10e8c38b… → 0xe7aea6b7… → 0xa4abf3ed… → 0x6c9a33e3…。残りトークン無し（全部返済に回して利益を別に送った可能性）。
- 同じ市場の別の者：0x372f85418ef5afeb82918a56ed5627c21df3c244（0xbaca83ecec816d1b831ddbdaee6977be276f586010802f360c9267ba7a923b11、+0.0033 ドル、フラッシュ無し、v3 0x1adb0221… 1 本、担保を保持）。
- 利益：1 回 +283 ドル（1 件で 24 時間のほぼ全部）。
- 速さ：同じブロック。
- 換金ルート：Morpho フラッシュ → v3 4 段。
- 元手：フラッシュでガス代だけ。
- quantdesk のカバー：**無い。** hyperevm は ds_scout_liq_hyper_world（観察）と Morpho hyperevm の paper（12-17 14:05 のノート）だけ。HyperLend の清算の型も limits.yaml のチェーンも無い。
- まね方：まず paper（Aave v3 フォークの型の設定 1 行）で HyperLend の健全度 < 1 の口座と件数を測る。担保 0x9fdbda0a… と返済 0xb88339cb… が何か確かめる（未確認）。
- 出典：測った元：サーバーの u_liq_missed（wiki status/markets.json、2026-12-17 16:15 JST 時点の 24 時間）。受領書の「受け取り − 支払い − ガス」をサーバーが計算した値。**このセッションの砂場からは RPC に届かず（bsc-dataseed.binance.org・rpc.hyperliquid.xyz ともプロキシで接続拒否）、私（Opus）は受領書を読み直していない。** Dune の公開クエリ（HyperLend 8023533・8023739、Venus 6684784・6743866）は保存結果が期限切れで読めなかった（アカウントは読み取り専用で再実行できない）。
