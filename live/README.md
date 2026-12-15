# live/（本番）
- `limits.yaml`：本番の損失上限。オーナーだけが変える。
- `gate.py`：本番 bot の起動前の関門（停止スイッチ・承認ファイル・上限・保証の名指し）。
- `bots/<name>/`：本番用 bot（paper から書き直したもの）。`requests/<name>.md`：本番化の申請書。
- 手順：`.claude/skills/live-release/SKILL.md`。ルール：`/CLAUDE.md`。

## 本番用の署名鍵とアドレス（公開情報）
- AWS KMS キー：`e84fd293-5ce9-48dc-9238-24420575dbe4`（us-east-1、ECC_SECG_P256K1、SIGN_VERIFY）。秘密鍵は KMS の外に出ない。
- キーユーザー：EC2 のロール `test1`（サーバーだけが署名できる）。キー管理者：オーナー（user1）。
- アドレス（KMS の公開鍵から計算）：`0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3`
- 予定する資金：合計10ドル（Arbitrum・Base・Polygon のガス代）。入金と引き出しはオーナーが行う。

## 本番候補
- `bots/liq_flash_l2/`：Aave v3 の小口の清算（フラッシュローン、Polygon・Arbitrum・Base）。申請書 `requests/liq_flash_l2.md`。
  試し打ち（`deploy/qd-bot-liq-flash-dryrun.service`）で条件 1A の証拠を待っている。
- `bots/liq_morpho_base/`：Morpho Blue（Base）の清算（元手不要、利益不足はリバート）。申請書 `requests/liq_morpho_base.md`。試し打ちは `deploy/qd-bot-liq-morpho-dryrun.service`。
  12-15 23:20：契約 v2（Aerodrome・Slipstream・Uniswap v2 をプール直で最大 3 段）。オーナーの再デプロイ待ち。
- `bots/arb_cycle_polygon/`：Polygon の循環裁定（Uniswap v3 と V2 型、Aave のフラッシュローン、利益不足はリバート）。申請書 `requests/arb_cycle_polygon.md`。試し打ちは `deploy/qd-bot-arb-cycle-dryrun.service`。
