# 直し：Moonwell の 2 単位のまとめ読みがガス上限で落ちる（12-20 18:05 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（wiki の成績表だけ）。契約（live/Contract.sol）は変えていない。

## 仮説
fb_liq_moonwell_base・fb_liq_moonwell_split_base の Multicall3 のまとめ読み（MC_CHUNK 150、ガス上限を付けない eth_call）が、
中継の既定の上限 1,000 万ガスを超えて「out of gas」で落ち、その回の借り手の読みが丸ごと失われている。

## 測定（wiki status/runner_ds.scoreboard.json、updated 1797757199）
- fb_liq_moonwell_base：latest.last_error = `out of gas: gas required exceeds: 10000000`、budget_cut 1、totals.errors 1149（rpc_denied 1061）。
- fb_liq_moonwell_split_base：latest.last_error が同じ文、totals.errors 165（rpc_denied 154）。
- ガス上限を付けた試算（SIM_GAS）なら文の上限は SIM_GAS になるので、1,000 万の文はガス上限なしの呼び出し＝まとめ読み。
  rpc_kind はこの文を rpc_denied に数えている（out of gas が何件かは成績表からは分けられない＝未確認）。

## 変えたこと
- multicall を `_mc_part` 経由にし、out of gas / gas required exceeds のときだけ半分に割って読み直す（1 件まで）。ほかのエラーは今まで通り上げる。
- テスト 2 本ずつ（割って読み直しても件数・順番が同じ／ほかのエラーは上がる）。

## 比べる指標（次の回）
- 前：fb_liq_moonwell_base errors 1149・rpc_denied 1061、split_base errors 165・rpc_denied 154（1797757199）。
- 後：1 時間あたりの errors の増え（判定役の 17:46 は +90/時）と last_error に out of gas が出なくなるか、budget_cut。
