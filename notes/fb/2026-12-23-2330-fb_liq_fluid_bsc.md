# fb_liq_fluid_bsc：BSC の Fluid（Venus Flux）の清算（2026-12-23 23:30 JST、earner-pc。23:55 の回のまとめも兼ねる）

**仮説**：Base・Arbitrum で見ている Fluid の金庫は BSC にも同じ工場であり、売りやすい組なのに見ている単位が無い（市場は scout-pc が見つけた）。
**測定（公開 RPC）**：T1 型の金庫 22、借金の合計 約 43 万ドル。12-05 の値下がりの日の、読めた 1 万ブロック（2 万のうち）に清算 17 件・17 取引。
| 相手 0xa8fcef0f…（17 件中 12 件）の例 | 返した額 | 残り | ガス |
|---|---|---|---|
| 0x39088191b78d10e1bcbee488e1d1eddedcdc3c0967adc9539036a90a6df0a4b7 | 178.14 USDC | +4.80921 USDC | 0.000071 BNB |
| 0x8cb0945eccb01e7ea14ec25412302fbf0c03fcae3ec1f88ab3bd233d5e5a00cf | 8.27 USDC | +0.24407 USDC | 0.000043 BNB |
| 0xd2238b12f465e890fa73580a9f201a65c0988b31e50ea6eed264bfb545e264e5 | 15.75 USDT | +0.48792 USDT | 0.000034 BNB |
**作ったもの**：単位・契約（contracts/。**live/ は付けていない**・未デプロイ）・テスト。契約は Base の写しに、PancakeSwap v3 と BSC の貸し手 0x8f73b65b の呼び返しの入口を足した。見ている金庫 0 → 22。
**確かめていないこと**：①過去のブロックでの再現（公開ノードが古い状態を断る）②何ブロック開いていたか ③静かな日の件数 ④貸し手の呼び返しの名前（onMorphoFlashLoan・onMoolahFlashLoan の両方を受ける。本物では動かしていない）⑤BSC のガス代の残高。
**次の回の最初に見るもの**：成績表の fb_liq_fluid_bsc（errors・race_cum・replay_cum）、答え scout-20261223-2312-venusflux-bsc-0・1（35 日分の件数）、Ethereum の「Invalid parameters」が 7 単位で消えたか、venus_zksync の errors（56／441 回）と scan.chunk。

## この回のまとめ
本番の純益はこの回では増えていない（22:52 の net_cash_usd は −11.85 ドル）。ほかに直したもの：2310-fix-venus-zksync-empty-revert、2316-relay-invalid-parameters、2222-flashl2-usdc-route の追記。
使用量の上限で 2 人の作業を途中で止めた：調査役（scout-pc）は 50 分の途中で停止（そこまでの分は 1 件ごとに push 済み。まとめのノートと最後の数は無い）。並行の作り手は、証拠のある 2 本目の候補が無く動かしていない。

## 判定役に頼むこと
契約は、送る係の静的検査で 1 つだけ止まる：`onMoolahFlashLoan を owner 以外が呼べる`。中で `msg.sender != morpho` を確かめているが、この名前が live/ai_live.py の CALLBACKS に無い。守りの表なので、作った側では足していない。
貸し手 0x8f73b65b が本当にこの名前で呼び返すかを確かめ、足してよければ、contracts/Contract.sol と contracts/live.yaml.draft を live/（Contract.sol・live.yaml）へ移す。

**続き（12-24 02:05）**：上の「確かめていないこと」の ①〜④ は 2026-12-24-0205-fluid-bsc-replay.md で確かめた（再現は 3 件とも黒字、開いていたのは 1〜2 ブロック、静かな約 16.7 日は 0 件、呼び返しは onMoolahFlashLoan）。清算の件数「17 件」は一部だけの数だった。
