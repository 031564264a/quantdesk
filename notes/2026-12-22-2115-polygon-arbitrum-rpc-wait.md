# Polygon・Arbitrum の本番の RPC の待ちを減らす（12-22 オーナー指示）

- 仮説：本番の待ちは提供元の数ではなく配り方で起きている。
- 測定（前、21:00 の relay_stats・relay_health）：live:polygon は 958 回中 623 待ち（65%）、live:arbitrum は 1,884 回中 534（28%）。
  - Arbitrum：丈夫な arb_publicnode（5,291 回、混雑の断り 6）・arb_public・drpc_arbitrum が paper・research 専用。本番は公開ノード（多くが断られて毎秒 1 回）と、休み中の alchemy だけ。
  - Polygon：polygon_public を paper と取り合い（paper 2,874 回・live 816 回）、毎秒 3 回に落ちていた。
  - 本番と同じ bot の試し打ち（liq_flash_l2 の dryrun）が arbitrum 5,114 回・polygon 2,982 回で、本番（3,270・2,193）より多い。
  - この PC から毎秒 8 件を 6 秒：arb_publicnode・arb_public・polygon_public・dRPC（鍵なし）2 本とも 48/48 成功。
- 直し：上の 4 本を本番にも使う／主な 4 本は毎秒の 4 割を本番に残す（live_share）／本番の空き待ちを 0.2 → 0.05 秒刻み（待ちの数え方と上限の長さは同じ）／試し打ちは arbitrum・polygon だけ 1 秒ごと。
- 結論：サーバーでの後の値は未測定。比べる指標は relay_health の live:polygon・live:arbitrum の wait_rate と、paper の待ち（増えすぎていないか）。
