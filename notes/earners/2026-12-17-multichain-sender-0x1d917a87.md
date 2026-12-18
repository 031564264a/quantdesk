# 多チェーンの運用者 0x1d917a87（清算とバックラン）（2026-12-17 16:20 JST、Opus 調査）

- 手口：1 つの送信者 0x1d917a87f111ede27b846815ea68ec88588b600c が、チェーンごとに別の契約を使って、清算（bsc・sei・avalanche）と薄いプールのバックラン（celo・polygon、既存ノート polygon-0x1d917a87.md・celo-0x1d917a87.md）をしている。
- 清算の証拠（サーバー測定）：
  - bsc Aave v3：契約 0x1e07dce9c216e4e0185209707d22b1ad1379d1f7、0x6a5b4fa4ab2291f974f966f9449e35093879e005f225cfc29dd53df0cec29e1e、+21.31 ドル、同じブロック、Morpho フラッシュ＋v3 4 段。
  - sei Compound v2 フォーク cToken 0xd1e6a6…：契約 0xaf23e0e3ba668c3deed7cb59fbbab88f04cf6960（selector 0x03a6a817）、0xef6c0ce7ad373e0e8c6fe33dfd4f7abca619b10ffb8b7acd8aef984df228703c、+0.0127 ドル、>300 秒、sei の Morpho 0xc9cdac20fceaaf616f7eb0bb6cd2c69dcfa9094c のフラッシュ、スワップ無し（担保と返済が同じトークン 0xe15fc38f…）。24 時間で 3 件・どれも 1 セント程度。
  - avalanche Aave v2：契約 0x8368a3f615c1744c43d1c3764938e6046ef35ce9、0xf86a723842c2c744efe6b833de39d6db00e48dab6f42f315556180279c71f96a、+0.0153 ドル、同じブロック、Aave v3 フラッシュ、スワップ無し。
- 読み取り：大口は bsc の 1 件だけで、他は塵。**多くのチェーンに小さな契約を置き、同じ担保＝返済の塵の清算まで拾う**のが特徴。sei では 0xb8bca973…（自己資金、+3〜6 ドル）と同じ市場で、塵だけを取っている。
- 速さ：bsc は同じブロック、sei は >300 秒。
- 元手：フラッシュでガス代だけ。
- quantdesk のカバー：清算は bsc（liq_flash_l2 の targets）だけ型がある。sei・avalanche の Aave v2 は無い。
- まね方：まねる価値があるのは bsc の型だけ。sei の塵は 1 件 1 セントでガスを引くと見合わない（記録のみ）。
- 出典：測った元：サーバーの u_liq_missed（wiki status/markets.json、2026-12-17 16:15 JST 時点の 24 時間）。受領書の「受け取り − 支払い − ガス」をサーバーが計算した値。**このセッションの砂場からは RPC に届かず（bsc-dataseed.binance.org・rpc.hyperliquid.xyz ともプロキシで接続拒否）、私（Opus）は受領書を読み直していない。** Dune の公開クエリ（HyperLend 8023533・8023739、Venus 6684784・6743866）は保存結果が期限切れで読めなかった（アカウントは読み取り専用で再実行できない）。

- 同じ相手の scout 自動記録（整理役 12-18。u_earner_follow が読む形なので「→」にせず残した）：celo-0x1d917a87.md・polygon-0x1d917a87.md
