# DefiLlama の調査：番地がノートに無い行のうち貸し借り・派生の 9 行（2026-12-23 21:30 JST、scout-fable-pc）

やり方：status/llama_survey の全行（zip でまとめて取り出し）から、contracts_live の番地の頭 8 桁が notes・bots・requests のどこにも無く、名前もノートに無い行を並べた（1,531 行。Dexs 474・Launchpad 168・Bridge 162…、Lending 38・Derivatives 34）。貸し借り・CDP・派生の上から 9 行を、公開ノード（tools/rpc_quick.py）で読んだ。index.json：chains_done_this_round 351／376、tvl_share_done 1.0、protocols_with_candidates 171。

| チェーン | 行 | 読んだ番地 | 測った数字 | 判定 |
|---|---|---|---|---|
| flow-mainnet | MORE Markets（no_logs） | 行の 2 つは残高の読み取り用。ADDRESSES_PROVIDER() → getPool() で本体 0xbc92aac2dbbf42215248b5688eb3d3d2b32f2c8d（市場 9）・0x23946e2fa751f0aecf655a59613bef86e20881b5（市場 3） | 本体は 12-23 の朝に番地で閉じてあった（ledger/batch-20261223-0722-crashwin2：12-05 に清算 10 件、最大 92.6 WFLOW）。直近 1 万ブロックの LiquidationCall は 0 件 | 取れない（小さい。名前で 0 件でも番地では閉じていた） |
| sei | YeiLend（no_logs） | 本体 0x4a4d9abd36f923cba0af62a39c01dec2944fb638（市場 19）・0x7b5b1a719d54664657451db7600fd5c3ca0fa136（市場 2） | 1 つ目は fb_liq_aave3_sei の POOL と同じ＝もう見ている。2 つ目は SolvBTC・xSolvBTC だけで、借金 0.165＋0.012 BTC | 1 つ目：取り手あり（単位あり）。2 つ目：取れない（同じ値動きの 2 枚・借金が小さい） |
| avalanche | Peridot（no_logs） | Comptroller 0xbe938cd7c25e0e4d0604fa3f9f0a8b5b67b3d51a、市場 3（pWAVAX・pUSDC・bpPHAR-USDC） | totalBorrows() は 3 つとも 0。現金は 1.25 WAVAX・274 USDC | 取れない（借り手 0） |
| ethereum | Opyn Squeeth（candidates） | Controller 0x64187ae08781b09368e6253f9e94951243a493d5 | 候補の送り主 0x77b14175 は Uniswap V3 の NFT から手数料を引き出しただけ（decreaseLiquidity・collect）。Controller は isShutDown() = 1。金庫 420 個のうち借りが残るのは 5 個（担保 46.0 ETH）、isVaultSafe は全部 1 | 取れない（停止済み。清算は起きない） |
| ethereum | Derive V3 Options（candidates） | 行の senders だけ（受領書は読んでいない） | 8 者とも DRV（0xb1d1eae6）の送金・受け取りで、契約の報酬ではない | 取れない（自分のトークンの出し入れ。未確認の部分あり） |
| hyperevm | Hyperdrive HL Lending（no_logs、51.7 万ドル） | 0x7fb0d63e…（163 バイト）・0x86ccfbec…（1,665 バイト） | 代理の契約。Aave 型・Compound 型の読み取り関数には答えない | 未確認（型が分からない） |
| avalanche | StackFi・Prime Protocol（no_logs） | 0xbabeb29d…・0xb025c844…・0xd7af4608… | コードはあるが、Aave 型・Compound 型の読み取り関数には答えない | 未確認 |
| arc | Kaleido Lending（no_logs） | 0xe4e7f16d…（244 バイトの代理） | 同上 | 未確認 |
| robinhood | LayerBank（no_logs、115.7 万ドル） | 0x7ed03a85… | 公開ノードが証明書のエラー | 未確認（依頼に回す） |

候補の無い理由のまとめ：9 行のうち no_logs が 7（番地が読み取り用の契約か代理で、イベントを出さない）、candidates の 2 行は LP の手数料の引き出しとトークンの送金。
