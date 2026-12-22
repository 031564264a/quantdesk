# fb_arb_sdai_cycle_gnosis：paper レーンでログが 0 件のまま（12-22 19:35）

- 仮説：複数の番地＋topics の入れ子の eth_getLogs が paper レーンの提供元で空を返している。
- 測定：wiki status/runner_ds.scoreboard.json（12-22 19:15）で runs 4,693・opportunities 0・latest.logs_n 0・log_window 5 ブロック。
  同じ絞り込みを research レーンで読んだ答え fb-20261221-0235-gnosis-cycle-logs は 49888800〜49889843（1,043 ブロック）で 1,440 件・234 ブロック（22%）。
  5 ブロック幅で 0 件の確率は 0.78^5 ≒ 0.29、60 回続く確率はほぼ 0 → 絞り込みの形が paper で返っていない。
- 直し：番地 1 つずつ・topics なしで読み、topics は手元で絞る（1 回 5 呼び出し）。
- 次の測り方：直しの後の logs_n・active_blocks が 0 でなくなるか（前：logs_n 0 が 4,693 回）。0 のままなら paper レーンの eth_getLogs そのものを疑う。
