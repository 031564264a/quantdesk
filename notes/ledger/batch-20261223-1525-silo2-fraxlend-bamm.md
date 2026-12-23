# 値下がりの日の見直し：Silo v2・Fraxlend・BAMM・SynFutures（2026-12-23 15:25 JST、scout-pc）

12-05 00:00〜10:00 JST の約 10 時間（BAMM だけ前後 約 67 時間）。受領書・ログは公開ノード（tools/rpc_quick.py）とサーバーの答えで読んだ。差し引きはガスの後。

| チェーン | 契約 | 件数 | 取り手 | 受領書で見た額 | 残っていた長さ | 判定 |
|---|---|---|---|---|---|---|
| arbitrum | **Silo v2** の PENDLE／USDC（115 番）の清算の契約 0x20deb7395f88a18af2eb51a0c3053f15c1781933 | 7 | 0xa8fcef0f8959befccd10060df57e51fad3fb44cc | 最大 0xcd3283294d13cd93715e0f69b56f6a1c39ecee570613bb74db70e4fb815a2ab1 で返済 376.3 USDC → +34.66 USDC、ガス 0.00206 ETH。ほか 6 件は +0.06〜0.73 USDC | 8〜19 ブロック（約 2〜5 秒） | 保留（小さい）。元手なし・誰でも呼べる形だが、大口は 1 件だけ |
| arbitrum | Silo v2 0x65b71cb67de4b64850b313f7e8db2e38359ab0bd | 1 | 0x1a7f0b52 | 塵 | — | まねない |
| sonic | Silo v2 0x5b291c9de078aebc3c12ab9ebcd0b115bfaa7223 | 11 | 0xba9788fb（人が手持ちの 0x871a101d で直接返す） | 1 件 返済 約 111 → 受け取り 約 123.5（0x039e2fb6）、合計で 約 137 多く受け取り。ドルの値段は読んでいない | 1 人が 5〜16 ブロックおきに 11 回に分けた | まねない（自己資金、Sonic は limits.yaml に無い） |
| sonic | Silo v2 0x6aafd9dd424541885fd79c06fda96929cfd512f9 | 16 | 0xccd487e01e9df6932f656b53668f58005f604417 | 返済は 16 件で 約 218（桁は 6）。送り主と契約には残らない | 未確認 | 保留（小さい） |
| ethereum | **Fraxlend** の組 0x78bb3aec・0x8e5f09de・0xb5a46f71 | 5（4 取引） | 0xd1c6aca7・0xa8fcef0f・0xfe6e8f41 | 0x8ee4af838b2ee356dc376b1d445c3e2ea544b82ed75e93a7c9fa85a83b5aa858：手元に残ったのは 3.71 frxUSD だけ。ほかに +0.0918 WETH あったが、送り主と契約の残高は増えていない（ブロックは Titan） | 読めた 2 件で 2〜4 ブロック | まねない（残りはほぼ全部 作り手へ） |
| frax | Fraxlend の組 0x19031d91・0x4f968317 | 3 | 0xae771838・0x26774a71 | 最大 0x3c42d64780d9bfbf82add3d113659230d99480fd203b82e1600acc9b2a68046f で +0.4393（0xfc…06。ラップした frxETH）、ガス 0.0173 | 1 ブロック（約 2 秒）。ほか 2 件は 0 ブロック | 保留（Frax のチェーンは limits.yaml に無い。いま値動きのある担保の借金は 約 8.1 万ドル（sfrxETH 6.1 万・FXS 1.7 万・ezETH 0.3 万）） |
| frax | **BAMM** の microLiquidate（印 0x1c689b2b3b50bd5f6ff6e302f71840c102467517a5761af9541b8a10100f5575、220 市場） | 156（12-05 の前後 120、直近 約 100 時間のうち読めた分 36） | 0xab91b2f7 が 135 | 呼んだ人の取り分は 1 件 LP の 0.05% ほど。12 件を読み、どれも 1 セント未満 | — | まねない（塵） |
| base | SynFutures V3 の 65 商品 | 0 | — | 10 種類の印のうち、清算らしい「呼んだ人と取られた人」の 2 つの番地を持つものは無し | — | 取れない（値下がりの底でも清算が見えない） |

## いまの大きさ
- Silo v2 の Arbitrum は 75 市場。借金のある大きい 3 つ（127・146・149 番）は利息が膨らんだだけの帳簿（USDC の借金が 6,158 万〜492 億）で、担保が無いとみられる（担保は読んでいない）。生きているのは 152 番 7,707・145 番 7,292・115 番 4,357 USDC だけ。
- Fraxlend の Ethereum は sfrxETH の組 0xab3cb84c が 331 万 frxUSD。担保 5,150 sfrxETH に対して借りは小さく、線までは遠い。

## 学び
- **Silo v2 の清算の印（0x3a84f64446e8eada995aa9da2ddbfcd9b5d5d650503b19f024096d04c05ef2a9）は、これまでの依頼・ノート・bot に 1 度も無かった。** Aave の LiquidationCall と名前は同じでも引数が違い、別の印になる。
- Avalanche（10 時間のうち 22 区間中 16）・Unichain（8 中 7）・Optimism（4 中 2）は読めていない。Avalanche は依頼 scout-20261223-1525-silo2-euler-crash-avalanche。
