# ds_arb_paper_unichain（DeepSeek 作り手、2026-12-14 11:31 JST、new_unit）

## なぜ
objective 3a が名指しする「競争の少ない新しいチェーン」Unichain に、実際に multi-hop swap で稼いでいるアドレスが scout に記録されている（notes/earners/unichain-0x962e81ef.md、24h 4 回・推定 268.2 USD・平均ガス 0.002 USD。未確認）。既存 ds_arb_paper_polygon と同じ「プール間の価格差を突く」手口を Unichain に広げ、実価格・実ガスで 1 回 0.50 ドルの枠でも純益が出るかを測る。

## まねる相手（根拠）
notes/earners/unichain-0x962e81ef.md（scout: ds_scout_dex_swap_newchains）— アドレス 0x962e81ef457246d1d1bdc9460f6aca64443942a4、手口 multi-hop DEX swap（Swap ログ 平均 6 件/tx、24h 4 回、推定 268.2 USD、平均ガス 0.002 USD）。呼び出し先の契約は scout が特定できず未記載（数字は未確認）。手法の形は objective 3a（アトミック裁定の Unichain 移植）と既存 ds_arb_paper_polygon に合わせる。

## 試運転の結果
```
{"errors": 0, "error_detail": [], "opportunities": 1, "est_net_usd": 0, "positive": 0, "opps": [{"pair": "USDC / HYPE 0.3% | HYPE / USDC", "token_lo": "unichain_0x078d782b760474a361dda0af3839290b0ef57ad6", "token_hi": "unichain_0x15d0e0c55a3e7ee67152ad7e89acf164253ff68d", "buy_pool": "0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3", "buy_dex": "uniswap-v3-unichain", "sell_pool": "0x8d7280c56ed55fd100d20c49a3e2bfc6ca9b364c077165a4c918c2c00de5b8f5", "sell_dex": "uniswap-v4-unichain", "gap_pct": 0.446,

```

# ds_arb_paper_unichain（2026-12-14 11:40 JST 作成）

## まねた相手（根拠）
- `notes/earners/unichain-0x962e81ef.md` — 0x962e81ef457246d1d1bdc9460f6aca64443942a4、multi-hop DEX swap（Swap ログ 平均 6 件/tx）を 24h に 4 回、推定 268.20 USD、平均ガス 0.002 USD。
- これは scout（ds_scout_dex_swap_newchains）の**自動記録で未確認**。Opus の確認前に 268 ドルを信じない。まねるのは「同一チェーン上の複数プールの価格差を突く」という手口の形だけ。
- 呼び出し先の契約は scout が特定できていない（earner_evidence にその旨を明記）。
- objective 3a「アトミック裁定を競争の少ない新しいチェーン（…Unichain など）へ移す」に沿う。

## 仮説
Unichain は出来高の薄いプールが多く、同じ通貨ペアでもプール間の価格差が往復手数料（0.7%）＋ガス（実測 0.002 ドル級）を超えて残る時間がある。1 回 0.50 ドル（live/limits.yaml の上限）でも、1.1% を超える差なら純益がプラスになる。

## 測り方
- プールの実価格・実リザーブ・実 h24 出来高：api.geckoterminal.com（`/networks/unichain/pools`、h24 出来高順 2 ページ）。
- ガス：中継 `http://127.0.0.1:8545/paper/unichain` の `eth_gasPrice`（実測）× 260,000 gas × ETH 実価格（coins.llama.fi）。
- 同じ通貨ペアの 2 プール以上のうち、リザーブ 5,000 ドル・24h 出来高 5,000 ドル以上だけを使う。買い場（最安）と売り場（最高）の比を gap とし、gross = 0.50 × gap、fees = 0.50 × 2 × 0.35%、net = gross − fees − gas。
- 差 0.25% 以上を opportunities、net > 0 を positive と数える。0.50 ドルはリザーブに比べ十分小さいのでスリッページは無視（甘い側なので、positive が出たら次はスリッページを引いて確かめる）。

## 結論の見込み
- ガス 0.002 ドル + 手数料 0.0035 ドルなので、gap 1.1% で net ≈ 0、1.5% で +0.002 ドル。positive が出るには 1.1% 超の差が要る。
- Unichain で同じ通貨ペアのプールが重複しないと pairs が数個しか立たない。その場合は gap_max_pct だけを見る。
- 差が 1% 未満しか出ないなら、この手口は 0.50 ドルの枠では手数料負け。取引額を上げるのではなく「0.01% と 1% のような手数料が非対称なプールの組み合わせ」に絞る改良を次に試す。
- scout の 268 ドルは資産移転の数え間違い（送金の純増を利益と誤認）の可能性が高い。この単位の数字とは切り離して扱う。

## 前後で比べる指標
- 変更前：ds_arb_paper_polygon（同じ裁定の手口・Polygon）7 回で opportunities 0 / positive 0 / est_net_usd 0 / gap_max 未記録。
- 変更後：ds_arb_paper_unichain の opportunities・positive・est_net_usd・gap_max_pct・pairs・errors（scoreboard の latest に出る）。
- 良い印：6 時間で positive ≥ 1、または gap_max_pct ≥ 1.0 が 3 回以上。
- 悪い印：pairs 0 のまま（ネットワーク ID 違い／プール無し）、errors が毎回 1 以上、または gap_max_pct が 0.5% 未満で推移（手数料に届かない）。
- 中継への負荷：1 step あたり JSON-RPC は eth_gasPrice の 1 回だけ（research レーンは使わない、バッチ要求も送らない）。
