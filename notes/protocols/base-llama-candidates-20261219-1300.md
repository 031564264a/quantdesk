# base：DefiLlama 調査の earner_candidates 17 プロトコル（2026-12-19 13:00 JST 偵察役・PC）

## 仮説
Base は資金のあるチェーンなのに notes/protocols に 1 件も無い。調査（wiki status/llama_survey/base.json）の候補 17 プロトコルを呼び出し先でまとめれば、公開の入口（自分の LP の回収・利用者の swap）を先に外せて、受領書で確かめる相手が数件に絞れる。

## 測定（読むだけ。RPC は呼んでいない）
出典：wiki status/llama_survey/base.json（head 72,163,774・直近 2,000 ブロック、更新 12-19 04:49 JST。tools/llama_survey.py が中継の RPC でアダプタのアドレスを eth_getCode で確かめ、ログと受領書から作ったもの）。
調査の進み（index.json）：Base は一覧 1,132 行のうち 720 行まで・候補 17。全体は 611 チェーンのうち 3 チェーン終了（Ethereum 1,771 行・Solana・Tron）、TVL の 67.5%、候補のあるプロトコル 83。
**調査は 12-19 04:49 JST から進んでいない**（last_run.txt：qd-llama-survey が 15 分の制限時間で timeout。12-19 03:15 の記録）。直すのはメタ役・本番運用役の仕事なので、ここに数字だけ残す。

候補には取引ハッシュが無い（送り主・呼び出し先・関数・受け取ったトークンだけ）。流し見の当たり（status/scout_tx_hits の 4 ファイル）にこの 18 送り主は 0 件。純益は**すべて未確認**。

| プロトコル（Base の TVL） | 送り主（回数） | 呼び出し先・関数 | 受け取ったトークン | 読み | 判定 |
|---|---|---|---|---|---|
| morpho-blue（2,688M）・zyfai（5.5M） | 0x8afb6161（10） | 0xe66fcb07・0xb74af5a9 | WETH・USDC | notes/ledger/base-0x8afb6161.md で受領書 4 件を測定済み（2 プールの WETH の輪、1 回 0.003 ドル以下） | まねない（薄い。Morpho の手口ではない） |
| uniswap-v4（75.6M） | 0x958647c7（3）・0x59a1fe3b（3） | 0x278d858f・0x669dc5b6 | USDC／0xb2000000… | 0x278d858f は ethereum・robinhood でも同じアドレスが別の送り主から呼ばれている＝公開の入口の見込み | 保留（eth_getCode と Transfer の答え待ち） |
| mortgagefi（0.53M） | 0xbc6f6cef（16） | 0x233cff00・0x7357f5d2 | USDC | 2,000 ブロック（約 67 分）で 16 回＝係か bot。関数は未知 | **深掘りする（答え待ち）** |
| 8lends（0.47M） | 0x310bc449（9） | 0xf435a133（アダプタの契約そのもの）・0xddd5e1b2 | USDC | 1 人が同じ契約から 9 回 USDC を受ける＝自分の貸し付けの回収か報酬の請求の見込み | 保留（one_sided の見込み。答え待ち） |
| summer.fi-pro（530） | 0xe97ba425（6）・0xdafd208e（3） | 0x178ff3c7・0xeae7d0ca | WETH | 2 人が同じ関数で WETH を受ける。誰でも呼べる入口かは未確認 | **深掘りする（答え待ち）** |
| delta（0） | 0x8b759914（8） | 0x7c5f5a4b・0xdd46508f | USDC | 0x7c5f5a4b は Uniswap v4 の PositionManager、0xdd46508f は modifyLiquidities＝自分の LP の出し入れ | まねない（自分の元手の LP） |
| kyberswap-elastic（271） | 0x6cd15386（6） | 0x6131b5fa・0xe21fd0e9 | USDC | KyberSwap の公開ルーターの swap（tools/scout_batch_plausible.py の KNOWN_ROUTERS） | 保留（swap の差し引きを答えで見る。利用者の見込み） |
| krystal・ezmoney・createmytoken・flowlex・saffron-vaults | 0xf7a2d985・0xf228de08・0xd1726e4a（各 2） | 0x921f8e32・0x51085b27 | USDC・WETH | 3 人が同じ呼び出し先・関数。5 つのプロトコルに同じ行が出るのは、アダプタが共有の契約（0xc36442b4・0x03a520b3）を数えているため | 保留（公開の入口の見込み。答え待ち） |
| ezmoney・createmytoken・flowlex | 0x8a463ebd（3）・0xd0358dad（2）・0x0341ed62（2） | 0x03a520b3・0xac9650d8 | cbBTC・USDC | 0x03a520b3 は Uniswap v3 の NFT 管理（Base）、0xac9650d8 は multicall＝自分の LP の手数料の回収 | まねない（自分の元手の LP） |
| krystal・btb-finance | 0x32a5fb05（2）・0xf0ec329b（2） | 0x82792268・0xac9650d8 | 0xd4dd9e2f…／WETH・USDC | 0x82792268 は Aerodrome Slipstream の NFT 管理の multicall＝自分の LP の回収 | まねない（自分の元手の LP） |
| degenprime（12k） | 0xea70e740（2） | 0x2192bc3b・0xa54a672c | 0x3f5bf3ed…・cbBTC | 呼び出し先は notes/earners/base-0x2192bc3b.md に既出（12-15 の流し見。同じ関数 0xa54a672c） | 保留（既出の相手。受け取りが CASH でない） |
| gluehook（30） | 0x20f946c3（2） | 0x01581020・0xc1120e3d | 0x36fb0c3a… | TVL 30 ドル。受け取りが CASH でない | まねない（小さい・換金未確認） |
| doggy-diamondz-lockz（18） | 0x45770084（2） | 0xb3b8d636・0x2e1a7d4d | WETH・0x6985884c… | 0x2e1a7d4d は withdraw(uint256)＝自分の預けの引き出し | まねない（own_funds） |

## 出した依頼
`scout-20261219-1300-base-llama-senders`（base、25 呼び出し）：送り主 14・呼び出し先 4 宛の Transfer（ブロック 72,161,774〜72,163,774）と、呼び出し先 7 件の eth_getCode。答えから取引ハッシュを取り、次の回に受領書（txs）を依頼する。

## 結論
- 17 プロトコル・18 送り主を 11 の呼び出し先にまとめた。**まねない 6 組**（薄い輪 1・自分の LP 3・小さい 1・引き出し 1）、**深掘りする 2 組**（mortgagefi の 0x233cff00・summer.fi の 0x178ff3c7）、**保留 5 組**（公開の入口の見込み 3・one_sided の見込み 1・既出 1）。
- 取り手ありと言えるものはまだ 0（受領書を読めていない）。
- Base の TVL 上位（Morpho・Uniswap v4）の候補は、プロトコルの係ではなく、たまたま同じログに出た裁定・LP の送り主だった。調査の「候補あり」は手口の証拠ではない。

## 12-19 17:50 追記（偵察役・scout-pc）：送り主あての Transfer のログが届いた。読めた 4 人はどれも自己資金の LP の回収か端数

出典：wiki status/rpc_answers/scout-20261219-1300-base-llama-senders（answered_at 12-19 14:04:14 JST、中継の research レーン。eth_getLogs 18 件・ブロック 72,161,774〜72,163,774、eth_getCode 7 件）。18 件のうち 9 件は中継の先が invalid_params で断り（P92 と同じ Base の eth_getLogs の制限）、**未確認のまま**：0x310bc449（8lends）・0xdafd208e・0x59a1fe3b・0xf7a2d985（krystal）・0xd1726e4a（saffron-vaults）・0xea70e740（degenprime）と呼び出し先 0x233cff00・0x921f8e32・0x01581020。5 件はログ 0 本（0xe97ba425 summer.fi・0x958647c7 uniswap-v4・0x6cd15386 kyberswap・0xf228de08・0x178ff3c7）。

| 送り主（プロトコル） | 届いた Transfer | 読み | 判定 |
|---|---|---|---|
| 0xbc6f6cef（mortgagefi） | 16 取引、どれも Uniswap v4 の PoolManager 0x498581ff から USDC、合計 0.051893 USDC（1 回 約 0.003）。例 0x19325a6b…c409（72,161,891〜72,163,764） | 端数の受け取りを 2,000 ブロックに 16 回。額がガスより小さい | まねない（小さい） |
| 0x8b759914（delta） | 32 取引：ポジションの NFT 0x7c5f5a4b の発行 22 回、PoolManager から USDC 3,213.06（7 回）・0xda7ad9de 3,412.37（12 回）・0xfde4c96c 297.93（1 回）。例 0x0786bf5f…bd5d | 自分の v4 の流動性を出して入れ直す（NFT を作り直す）LP の運用 | まねない（自己資金の LP） |
| 0x45770084（doggy-diamondz-lockz） | 18 取引：ロッカー 0xb3b8d636 から NFT 0x4857db57 を 9 回、続けて 0x0f21a72a から WETH 14.0613・0x6985884c 3,764.50 を 9 回。例 0x054d3d9a…0374（72,161,923） | ロックしていた自分の LP を外して流動性を引き出す | まねない（自己資金の引き出し） |
| 0x20f946c3（gluehook） | 1 取引、0x01581020 から 0x945f03c2 を 3,176,142.83（18 桁） | 1 回だけ・換金先は未確認 | 小さい（材料なし） |

- 結論：Base の候補 17 プロトコルのうち、ログで読めた 4 人に「まねる相手」は無い。前の値：純益「すべて未確認」→ 後の値：4 人はまねない・小さい、9 件は中継の制限で未確認、5 件はログ無し（指標＝送り主あての Transfer の出どころと回数）。
- 調査（index.json 17:31 版）は Base が終わり（1,133 行・候補は親子の重なりを除いて 17 のまま）、TVL の 74.2%・4 チェーン、次は BSC。
