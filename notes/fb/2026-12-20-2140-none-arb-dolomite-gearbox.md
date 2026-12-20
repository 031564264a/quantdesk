# 作らなかった記録：Arbitrum の Dolomite・Gearbox v3 の清算（ログ 0 件）

（2026-12-20 21:40 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え fb-20261220-2055-arb-dolomite-gearbox-liqs、21:00 JST）

- 仮説：台帳 event_ledger の by_sig（21 種）に Dolomite・Gearbox が無い＝誰も見ていない清算がある。
- 測定：topic0 3 種（Dolomite LogLiquidate 0x1b9e65b3…、Gearbox v3 LiquidateCreditAccount の 2 形 0x7dfecd84…・0xc97e9e8c…。手元の keccak）で
  アドレスを絞らず 8,000 ブロックの窓 8 本（0x1fdf0c44〜0x1fe3f9fc、約 24 時間に散らす）→ **8 本とも result []**。Dolomite の本体 0x6bd780e7 の getCode はある（コードあり）。
- 結論：作らない。ただし topic0 の形が違っている可能性は残る（**未確認**。Dolomite の LogLiquidate は構造体の引数で、手元で書いた型の並びが違えば 0 件になる）。
  確かめ直すなら、0x6bd780e7 の全ログ（topic0 を絞らず）を 1 窓読んで topic0 の種類を数える。
- 代わりにこの回で依頼：Arbitrum・Base の Fluid の Vault 清算（fb-20261220-2145・2146、答えは次の回）。
