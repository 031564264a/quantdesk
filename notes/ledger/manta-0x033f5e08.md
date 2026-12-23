# manta 0x033f5e084a627cc420980ed9b1476c84a92fc5d4（comp2_manta_0x033f5e）
（12-18 04:30 定期調査。台帳 event_ledger.json が wiki に未出力のため status/markets.json の 24 時間集計で代用。数字はサーバー測定の写し）

- プロトコル：Manta の Compound v2 型
- 測定：24h 1 件・清算者 1・プラス合計 0.07 ドル・最大 0.07・遅い割合 0.0・不良債権 0
- 送り主：0xeaae8acf（既知）。
- +0.07。
- 未確認。
- 判定：**まねない（小さい・資金なし）**
- 証拠：
  - 0x88def2028d4a341d89301acbddca5d42e8958834bd4708b032de4f27aed8e7a0（net 0.0731 ドル・same_block）

## 12-24 01:45 見直し（builder-fable-pc、公開 RPC で受領書とログを読んだ）
- 0x033f5e08… は Comptroller ではなく cToken（sbSTONE。underlying = STONE 0xec901da9…、Comptroller 0x9f53cd35…）。「担保と借入が同じ」は読み違いではなく、本当に同じ市場の中の清算。
- 直近 約 7 万ブロック（0x9e2000〜）の LiquidateBorrow は 21 件・5 取引。20 件は塵（返済 5e-9〜8e-6 STONE、清算者 0x928dff78…、残り 約 0.0001〜0.008 ドル）。
  塵でないのは 1 件：0xa98f3f6d…3ff1（清算者 0xab1ee4ec…、返済 0.202 STONE、残り +0.010232 STONE、ガス代 0.00536 ETH）。
- 表の slow_share 0.8 なのに slow_catchable 0 の理由：遅い分は全部が塵。塵でない 1 件は割れた最初のブロックで取られた（1 つ前のブロックでは余裕 +0.00086 ドル）。
- 割れる理由は利息（年 約 1,500%）。割れる時刻は前もって計算できるが、取る順番は優先手数料の入札（相手は粗利の約半分を払った）。
- 判定：**paper で数だけ見る**（bots/fb_liq_comp2_manta_033f。live/ なし）。稼ぎ手のノート：notes/earners/2026-12-24-manta-0xab1ee4ec.md。
- batch-20261222-2205-skim.md の manta・0x033f5e08 の 3 行（0x928dff78 ×2・0xeaae8acf）は、受領書で「塵（1 件 0.0001〜0.10 ドル）・まねない」。
