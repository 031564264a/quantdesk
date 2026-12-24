# ethereum Avalon USDa（調査の表の CDP、TVL 約 1.11 億ドル、no_logs）（2026-12-24 17:57 JST、scout-fable-pc）

判定：**取れない（清算は許可制）**。

- 調査の表の番地 6 個はどれもノート・bots に無かった。tools/rpc_quick.py（ethereum、latest）で読んだ：
  - 0x0b4d6da52df60d44ce7140f1044f2ad5fabd6316＝USDa（totalSupply 約 1,500 万枚）。
  - 0x3f390dd6ef69f68f9877aacc086856a200808693＝代理（実装 0x10d162bb7fa363201b0c749cd96322082f733a97、21,439 バイト）。関数番号に liquidate(address)・borrow(uint256)・repay(uint256)・withdraw(uint256)・totalDebt() がある貸し借りの池。totalCollateral()＝103,000,204,136（8 桁なら 1,030.002 枚）、totalDebt()＝75.77×10^18（桁の意味は未確認）。
  - 0x02fedcff97942fe28e8936cdc3d7a480fdd248f0＝代理（実装 0xeb13f6d8cd2f9a295fdaa5f1e7638d8ce6d3c5ed）。borrow・withdraw・burn。
  - 0x5a793110…・0x2bdc204b…・0xff12470a… は読み取りに答えない（未確認）。
- 無関係の番地 0x1111…1111 から liquidate(0x…dEaD) を eth_call すると 0xe2517d3f（AccessControlUnauthorizedAccount、役 0x13f5ca844ef5169bcebe7e8184db7cb6c9093e2aec9c99cfa9d8b2842369334e）で取り消し＝清算は役を持つ番地だけ。コードの文に「liquidate price illegal」「Users array cannot be empty」＝係が値段を渡してまとめて清算する作り。
- 台帳に清算の印が無い理由（no_logs）はこれで説明がつく。だれでも呼べる入口は見つからなかった。
