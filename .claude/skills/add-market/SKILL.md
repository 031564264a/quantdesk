---
name: add-market
description: 清算や裁定の bot に新しい市場（チェーン・プロトコル）を足すときに使う。アドレスの確かめ方と RPC の足し方。
---

# 市場を足す

0. 本番に出す市場は、見込みの票が先（12-31 オーナー決定。CLAUDE.md 6 章）。常駐の清算 bot（`live/bots/liq_flash_l2`）の市場は `live/prospects/<市場>.json`、単位は `bots/<単位>/prospect.json` を書き、`python tools/prospect.py <その番地>` が通ってから。調べるだけ・試算だけなら要らない。
1. アドレスは公式の出典から取る（Aave は @bgd-labs/aave-address-book、Morpho は公式ドキュメント、フォークは公式 GitHub）。出典を notes に書く。
2. チェーンが新しければ `config/agentdesk.yaml` の providers に公開 RPC を足す（lanes: [paper, research]）。dRPC は `start_relay.sh` のチェーン一覧にも足す。
3. サーバーで確認する：Pool の `ADDRESSES_PROVIDER()` → `getPriceOracle()`、oracle の価格、直近の Borrow ログが取れること。どれかが通らなければ足さない。
4. `bots/liq_paper_aave/markets.json` に1行足す（id, chain, chain_id, protocol, pool, weth, native, chunk, lookback）。
5. 足したあと1時間の借り手数とエラー数を見る。
