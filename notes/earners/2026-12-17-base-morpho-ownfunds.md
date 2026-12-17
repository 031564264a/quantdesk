# base Morpho の自己資金・直接呼び出しの清算者（0xb0a7dec8・0xba277aa7・0x4e40123f・0xbfd2b1f2）（2026-12-17 14:05 JST、Opus 調査）

- 手口：清算（Morpho Blue Liquidate）
- チェーン：base
- 市場：Morpho Blue 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb（市場 id morpho_base）
- 稼ぎ手：EOA 0xb0a7dec8513a8025a16bb7fd529c6208b07a01f9（Morpho を直接、selector 0xd8eabcb8）／0xba277aa7f19b157eb1c21229ea27191cd0e9c9a5（自分の契約、selector 0xbaa3102c）／0x4e40123f2a877b40b626236b3a8fcdf0cf049e79（selector 0x0000043e）／EOA 0xbfd2b1f2c0d46f1057b0089fafd37a1f40e9fa34（直接）
- 中身：フラッシュ無し・スワップ無し。返済資産を自分で払い、担保（0x4e40123f・0xba277aa7 は cbETH 0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22）を持つ。
- 証拠の取引：
  - 0x6ea275f0c8eaa6d210f693b18e13ea274b3b7ec2207010c7ffe3706495495464（0xb0a7dec8、+68.47 ドル）
  - 0x6acfe4aa8dc8e5d2b40643dc1a3cc1eacfb8df24e872a8e7b3dc208680296376（0xb0a7dec8、+84.98 ドル）
  - 0xa9fa02b7b32279ed2ad2f448a2fb14c04a4d6e2df0e84f8797528626d24c33c0（0xba277aa7、+935.60 ドル（cbETH 11.50 を保持））
  - 0x3864f31acbcfefc5e29fd0eb975c4c9708e66cf6c3ec65788fc23065bfa32ace（0x4e40123f、+5.44 ドル）
  - 0x42ced998ad6ef313b6a9614aaf9a35511db8afcfc2dd64a0c2115375cbabf55c（0xbfd2b1f2、+0.056 ドル、>300 秒）
- 利益：24 時間で 0xb0a7dec8 2 回 +153.45、0xba277aa7 1 回 +935.60、0x4e40123f 4 回（例 2 回 +6.59）。速さは 0xbfd2b1f2 以外は不明（evidence の時間区分が無い）。
- 速さ：0xbfd2b1f2 は >300 秒。他は未測定。市場全体の遅い割合は 0.03（多くは速い）。
- 換金ルート：換金しない（担保を持つ）。スワップで負ける危険が無いので、他人がスワップで負けて見送った清算を自己資金なら取れる形。12-16 23:50 のノートの「SwapShort 約 6 万回」への答えの 1 つ。
- 元手：自己資金（1 回 数百〜1 万ドル級）。
- quantdesk のカバー：liq_morpho_base（本番）はフラッシュ＋スワップの形。自己資金で担保を持つ形は無い。
- まね方：paper：liq_morpho_base の試算で SwapShort になった清算のうち、「担保を持つ」なら純益がプラスだったものを数える（担保の価値＝神託の価格）。本番には自己資金が要るのでオーナーの判断。
- 出典：測った元：サーバーの u_liq_missed（wiki status/markets.json、2026-12-17 14:00 JST 時点の 24 時間）。受領書の「受け取り − 支払い − ガス」をサーバーが計算した値。**このセッションの砂場からは RPC に届かず（公開 RPC は接続拒否）、私（Opus）は受領書を読み直していない。** 数字はサーバー測定としてそのまま写した。
