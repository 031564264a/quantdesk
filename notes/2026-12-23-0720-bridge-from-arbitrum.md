# 分配機能：Arbitrum の ETH からも配れるようにした（12-23 オーナー許可「はい、分配機能を直してください」）

- 理由：ビットバンクの ETH の出金手数料は Ethereum 0.005 ETH、Arbitrum 0.00042 ETH。Base は選べない。前の機能は Base の ETH しか配れなかった。
- 変えた所：`live/bridge_request.json` の moves に `"from": "arbitrum"` と書くと Arbitrum から送る。書かなければ今までどおり Base。送り先に linea（ETH）・berachain（BERA）を足した。
- 残した守り：受取先は同じアドレスだけ、1 回 0.003 ETH まで、送る前の試算、手数料の上限、停止スイッチ、AUTO_RELEASE、同じ id は 1 回だけ。足した守り：Arbitrum に 0.0015 ETH を必ず残す、送り元は base・arbitrum だけ。
- 見積もりの回数の制限（429）に当たったら、送る前なので最大 2 回待って聞き直す。
- 依頼のファイルを書くのはオーナーだけ（AI は書かない）。
- Relay に Flare・Kaia は無い（12-23 に一覧で確認）。この 2 つは取引所から直接入金する。
