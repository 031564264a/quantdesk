# 提案：中継が別の提供元へ回さずに返している 9 種類の断りの文面を回す（費用 0）

研究役 2026-12-18（wiki status 16:30 JST の値）。Claude-Session: researcher-pc

## 仮説
paper の失敗の最大の理由は `rpc_denied`（status/runner_ds.scoreboard.json の fail_by_kind 合計 4,597。2 位の sim_revert_protocol 4,350、race_lost 157 より多い）。
その多くは「提供元 1 つの都合」の断りなのに、中継（quantdesk/agentdesk/rpc_relay.py）が別の提供元へ回さず bot へそのまま返しているため。

## 測定 1：rpc_denied の多い単位と、最後に返ったエラーの文面（scoreboard の latest）
| 単位 | rpc_denied | 文面 |
|---|---|---|
| fb_liq_aave2_polygon | 928 | `invalid block range params`（logs_fwd）／`out of gas`（eth_call） |
| fb_liq_aavefork_poly_15ec | 591 | `Historical queries outside the latest 128 blocks require an API key`（logs_back） |
| fb_hold_comp2_sei | 530 | `requested fromBlock … is before earliest available block …`（530/532 回、ほぼ全部） |
| fb_hold_aavefork_gnosis | 476 | `out of gas`（-32003） |
| fb_liq_hyperlend_hyperevm | 473 | `execution aborted (timeout = 5s)`（logs_back） |
| fb_liq_aave2_avax + fb_liq_aavefork_avax_b702 | 346+193 | `method_not_supported`（eth_getLogs） |
| fb_liq_moonwell_base | 286 | 中継への接続断＋ -32602 invalid_params（blockvectra） |
| fb_liq_aave_mantle・lendle_mantle・aavefork_mantle_d9a4 | 117+66+85 | `API key is not allowed to access blockchain, json-rpc code: -32052, rest code: 403`（Infura の Mantle） |
| fb_moonwell_hold_base・fb_liq_venus_bsc・fb_liq_moonwell_dust_base | 71+48+49 | `out of gas: gas required exceeds: 10000000`（公開ノードの eth_call のガス上限） |
| fb_liq_moonwell_dust_base | — | `block range extends beyond current head block`（遅れた提供元） |

チェーン別：Polygon 1,519、Avalanche 539、Sei 530、Gnosis 476、HyperEVM 473、Mantle 268（上の表の合計 約 4,200 / 4,597）。

## 測定 2：中継の判定に当てた（この clone で rpc_relay の関数を直接呼んだ）
`range_limit`・`REQUEST_SHAPE_ERR`/`REQUEST_SHAPE_CODES`・`is_plan_error` の 3 つに上の 9 文面を当てた結果、**9 件すべて False（どれにも当たらない）**。
当たらないエラーは `return res` で bot へ返るので、同じチェーンに動く提供元があっても試されない。
- 「require an API key」は `requires an api key`（s 付き）にしか当たらない。
- `method_not_supported` は下線なので `not supported` に当たらない。
- `-32052`・`not allowed` は PLAN_CODES・PLAN_ERR に無い（Infura が JSON の中に 403 を書いて返す）。
- `earliest available block`・`timeout = 5s`・`out of gas`（ガス上限）・`beyond current head`・`invalid block range params` はどこにも無い。

## 案（費用 0、中継の 1 ファイル）
1. REQUEST_SHAPE_ERR（その要求だけ別の提供元へ、提供元は止めない）に足す：
   `require an api key|earliest available block|before earliest|beyond current head|invalid block range params|execution aborted \(timeout|gas required exceeds|^out of gas$`
   - out of gas は本当にガスが足りない呼び出しでも出るが、別の提供元（Alchemy などはガス上限が大きい）で 1 回試すだけなので損は 1 往復。全部の提供元が同じなら最後のエラーが返るので今と同じ。
2. PLAN_ERR に `not[_ ]supported|not allowed to access` を足し、PLAN_CODES に -32052 を足す（そのメソッド／提供元を 1 時間外す）。
   - Infura の Mantle はキーで有効になっていないので、毎回同じ 403。提供元ごと 1 時間外せば次から公開の Mantle へ回る。
3. tests/ に上の 9 文面を判定に当てるテストを足す（今は 9 件とも False なのを確かめた。直した後は True）。

中継は live レーンも通るので、入れるのは live-ops か Opus（改善ループ）。この役は入れない（役の決まり：提案の採用を前提にした変更を入れない）。

## 期待効果
- 上の単位の rpc_denied 約 4,200 件のうち、同じチェーンに別の提供元がある分が成功に変わる。Polygon・Avalanche・Gnosis・BSC・Base は relay_stats で 5〜10 本の提供元があるので大半が消える見込み。Sei（pub_sei 5 本、うち 2 本は log_range 2000）と HyperEVM（hyperevm_pub0 ほか）は提供元が少なく、残る可能性がある。
- 見える借り手・清算の候補が増える（例：fb_liq_aave2_polygon は unhealthy 266 人を見ているのに errors 930/1,899 回）。お金は増えない（paper の観測が増えるだけ）。

## 測り方
- 入れる前：status/runner_ds.scoreboard.json の上の 10 単位の fail_by_kind.rpc_denied と runs（16:30 JST の値を上の表に記録）。
- 入れた後 6 時間：同じ単位で「rpc_denied の増え方 ÷ runs の増え方」を比べる。今は fb_liq_aave2_polygon 928/1,899＝49%、fb_hold_comp2_sei 530/532＝100%、fb_liq_hyperlend_hyperevm 473/1,314＝36%。
- relay_stats.json の request_shape・plan_limited の数が増える（回した記録）ことも見る。

## やめる条件
- 6 時間たって上の単位の rpc_denied の割合が半分にならなければ、そのチェーンは提供元が足りない。そのときだけ有料の提供元（そのチェーンを持つもの）の料金を調べ、オーナーに出す（今は出さない）。
- live レーンの pick_miss や遅さ（status/relay_stats.json の pick_miss_by の live:*）が増えたら戻す。

## 未確認
- 数字は scoreboard の「最後の 1 回」の文面からの割り当てで、rpc_denied の 1 件ごとの文面は記録されていない（scoreboard に無い）。単位ごとの最後の文面が全体を代表するとは限らない。
