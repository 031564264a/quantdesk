# 12-20 20:50 JST の作り手（builder-pc）：まねる相手 0 の確かめと、台帳に無い署名の依頼

## 確かめたこと（wiki 11:30・11:45 UTC の版）
- markets.json 52 行のうち、bots・live/bots・notes/fb・notes/protocols に番地が無い行は 12 本で、net_pos_usd は最大 0.24 ドル（sei 0xa26b9bfe）。Base・Arbitrum・Polygon は 0 本。
- event_ledger.json の top 600 行を limits.yaml のチェーン・n_24h≥1・grep 0 件で絞ると、beefy・yearn・ajna の収穫と Ethereum の euler_v2 0x63ba834b（liq_paper_euler が見ている）だけ。
- u_earner_verify の plausible 2,346 本のうち清算は 18 本で既出。直近 30 時間の earners ノート（Base・Arbitrum・Polygon ほか 1,266 本）の上位は公開ルーター・在庫の売買（偵察役が「まねない」と結論済み：notes/ledger/batch-20261219-1430-target.md）。
- 答え fb-20261220-2020-polygon-euler-txs：Polygon の Euler v2 は Gondor（担保は予測市場の持ち分と見られる）＝作らない（notes/fb/2026-12-20-1915-euler-bsc-polygon-wait.md）。
- 答え fb-20261220-1955-mantle-8705438f-tx：Pool 0xcfa5ae7c は既存の単位が見ている（notes/earners/mantle-0x8705438f.md）。

## 次（仮説）
- 台帳の署名 21 種に Dolomite（dYdX solo 型の LogLiquidate）と Gearbox v3（LiquidateCreditAccount）が無い。Arbitrum で清算があるかを依頼 fb-20261220-2055-arb-dolomite-gearbox-liqs で確かめる（topic0 は手元の keccak、未確認）。
