# 作らなかった記録：まねる相手が増えていない（12-20 18:05 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（サーバーが中継で取った wiki の値と答えだけ）。変えたのはこの文と RPC の依頼 1 本。

## 仮説
前の回（17:50）のあとに、Base・Arbitrum・Polygon（と limits.yaml にあるチェーン）で、1 取引で閉じてプラスの、まだ単位の無い相手が出ている。

## 測定（wiki 17:46 JST 版）
- 偵察の最新（notes/2026-12-20-1615-aikawa-research.md）：次に作る上位 5 は Aave v3 Avalanche の 1 件だけ＝本番 liq_flash_l2 が同じ pool を見ている（17:30 のノートで済み）。まねる相手 0。
- 偵察の答え scout-20261220-1640-skim-avalanche（answered 済み）：保留 3 人（0x7a983658・0xcf4a86b7 → 0x37fceb72、0xb3c0a60d → 0x350945b3）の受領書
  0xfd8b1d9d…（ブロック 103,584,745）・0xfec3e844…（103,585,113）・0xff94c7d8…（103,578,401）は、契約が USDC と WAVAX を手持ちの在庫でプールと入れ替えるだけ
  （例：0x37fceb72 が USDC +84.55・WAVAX −13.755）＝在庫を持つ売買。フラッシュで閉じる形でないので写さない（偵察の領分の確定は偵察へ）。
- 市場の表（status/markets.json、54 行）で bots/・live/bots に番地が無い行：bsc 0xe29a55a6（Valas、17:50 に作らないと決定）、linea 0xc6ff96ae（cx_linea_fork_dust が PREFIX 0xc6ff96 で見ている・linea は limits.yaml に無い）、
  arbitrum comp2 0xd9e6c3cb（cx_arbitrum_compound_dust）、sei・celo・bob・manta・optimism の comp2 など（net_pos_usd 0〜0.24、optimism 0x8e08617b の例は 0.0016 ドル）。
- 台帳（status/event_ledger.json 17:37 版）で limits.yaml のチェーン・24 時間 1 件以上・単位なし：beefy_harvest（keeper_paper_beefy が「取れない」と結論済み）、
  optimism comp2 2 本（上の塵）、hyperevm の Euler v2 0x64a30525・0xc7e78613（fb_liq_euler_hyperevm_f9bb の active_vaults に既に入っている＝見ている）、
  **base の Euler v2 0xb8b29614（1 件、標本なし）**。
- 成績表（runner_ds.scoreboard.json updated 1797756299）：止めていない fb_ は 16 本、新しいプラスなし（fb_liq_moonwell_split_base の positive_verified 5 が最大）。

## 結論
- 新しい単位は作らない（まねる相手なし）。
- Base の Euler v2 0xb8b29614 のログ・asset()・symbol()・EVC() を依頼した：**未確認（RPC の依頼 fb-20261220-1805-base-euler-b8b296-logs の答え待ち）**。
  前に見た Base の Euler v2（0x859160db）は清算 1 件 約 −0.05 ドルだった。プラスの清算者が出たときだけ fb_liq_euler_arb_0a1e の写し（Base）を作る。
