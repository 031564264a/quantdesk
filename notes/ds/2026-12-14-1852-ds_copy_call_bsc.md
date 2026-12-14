# ds_copy_call_bsc（DeepSeek 作り手、2026-12-14 18:52 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 18:20）の指示どおり、BSC の getLogs が「直近250ブロックのみ」で 4 回とも txs_checked 0 だった ds_copy_call_bsc を、走査を 200 ブロック窓に分ける形に直す。稼ぎ手 bsc-0x0a0f9f7b（plausible・両側決済 12/12 プラス）の手口をまね、receipt の実測純益と eth_call の再生可否で測る。

## まねる相手（根拠）
notes/earners/bsc-0x0a0f9f7b.md（本物と確認済み・plausible、u_earner_follow で 12/12 件がプラス・合計 +1.46・中央値 +0.0348 ドル/件）／送信者 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126／呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2／selector 0x0dac3134

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "head": 139277047, "cursor": 139276848, "logs": 0, "txs_checked": 0, "earner_txs": 0, "native_price_usd": 443.921715, "latest": []}

```

# ds_copy_call_bsc の fix（2026-12-14、判定役 18:20 の指示）

## 仮説
notes/earners/bsc-0x0a0f9f7b.md（本物と確認済み・plausible・両側決済 12/12 プラス、中央値 +0.0348 ドル/件、合計 +1.46）の稼ぎ手 0x0a0f9f7b…（対象 0x278d858f…、selector 0x0dac3134）の手口は、対象コントラクトのログを 200 ブロック窓で拾えば BSC の 250 ブロック制限に当たらず、receipt の実測純益と eth_call の再生可否で測れる。

## 測定方法
- 対象コントラクト 0x278d858f… のログを 200 ブロック窓で取得（BSC の getLogs は直近 250 ブロック制限）。失敗したら窓を半分に。cursor で進め、最新付近に戻す。
- tx の from が稼ぎ手のものだけ拾い、receipt の ERC20 Transfer から送信者宛の純増を llama 実価格（bsc:0x…、confidence は llama 側）で評価し、実測ガス（gasUsed × effectiveGasPrice × BNB 実価格）を引く。
- 同じ calldata を eth_call（gasPrice なし。失敗時は残高を上書きした eth_call）で再生し sim_ok を測る。送金・署名はしない。
- race は検出ブロックと稼ぎ手のブロックを比べ、事後検出なら lost（won は理論上のみ）。

## 結論の見込み
- 前（17:xx まで）：4 回とも「128/250 ブロックより古い」で getLogs が失敗し txs_checked 0、errors が増えた。
- 後：200 ブロック窓で txs_checked >= 1、稼ぎ手の tx がログに出れば earner_txs >= 1、価格付き net_usd と sim_ok が出る。ログに出ない手口なら earner_txs 0 のまま → その時点で「ログに出ない」ことを記録して次の手を探す（作り直さない）。

## 前後で比べる指標
opportunities / est_net_usd / positive / errors、txs_checked、earner_txs、価格付き net_usd 件数、sim_ok 件数。errors が 0 で txs_checked >= 1 なら fix 成功とみなす。
