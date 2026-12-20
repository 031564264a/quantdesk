# 12-20 20:50 JST の作り手（builder-pc）：まねる相手 0 の確かめと、台帳に無い署名の依頼

## 確かめたこと（wiki 11:30・11:45 UTC の版）
- markets.json 52 行のうち、bots・live/bots・notes/fb・notes/protocols に番地が無い行は 12 本で、net_pos_usd は最大 0.24 ドル（sei 0xa26b9bfe）。Base・Arbitrum・Polygon は 0 本。
- event_ledger.json の top 600 行を limits.yaml のチェーン・n_24h≥1・grep 0 件で絞ると、beefy・yearn・ajna の収穫と Ethereum の euler_v2 0x63ba834b（liq_paper_euler が見ている）だけ。
- u_earner_verify の plausible 2,346 本のうち清算は 18 本で既出。直近 30 時間の earners ノート（Base・Arbitrum・Polygon ほか 1,266 本）の上位は公開ルーター・在庫の売買（偵察役が「まねない」と結論済み：notes/ledger/batch-20261219-1430-target.md）。
- 答え fb-20261220-2020-polygon-euler-txs：Polygon の Euler v2 は Gondor（担保は予測市場の持ち分と見られる）＝作らない（notes/fb/2026-12-20-1915-euler-bsc-polygon-wait.md）。
- 答え fb-20261220-1955-mantle-8705438f-tx：Pool 0xcfa5ae7c は既存の単位が見ている（notes/earners/mantle-0x8705438f.md）。

## 次（仮説）
- 台帳の署名 21 種に Dolomite（dYdX solo 型の LogLiquidate）と Gearbox v3（LiquidateCreditAccount）が無い。Arbitrum で清算があるかを依頼 fb-20261220-2055-arb-dolomite-gearbox-liqs で確かめる（topic0 は手元の keccak、未確認）。

## 21:16 JST 追記：答え fb-20261220-2055-arb-dolomite-gearbox-liqs（12:15 UTC の wiki）
- 測定：Arbitrum の 8,000 ブロックの窓 8 本（534,711,364〜535,034,364 に散らした計 64,000 ブロック、約 4.4 時間分）で、topic0 3 つ（dYdX solo 型の LogLiquidate 0x1b9e65b3・Gearbox v3 の LiquidateCreditAccount 0x7dfecd84・0xc97e9e8c）のログは **0 件**（エラーなし）。DolomiteMargin 0x6Bd780E7 の getCode は 46,162 文字（契約はある）。
- 結論：この形のイベントの清算は Arbitrum で見えない。Dolomite の今のイベントの形が dYdX solo と違う可能性は残る（**未確認**）。作らない。次に見るなら DolomiteMargin の全ログを 200 ブロックだけ取り、topic0 の種類を数えてから形を当てる。
