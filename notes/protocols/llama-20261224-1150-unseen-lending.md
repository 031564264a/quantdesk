# 調査の表（llama_survey）で名前も番地もノートに無い貸し借り・CDP（2026-12-24 11:30〜11:50 JST、scout-fable-pc）

道具 tools/scout_batch_llama_unseen.py（--cats Lending,CDP,Liquidations,Leveraged Farming,NFT Lending,Uncollateralized Lending --min-tvl 300000）。460 行のうち EVM で理由の付いた 50 行を見て、この回に RPC で確かめたのは 3 行。index.json（updated 1798077930）：chains_done_this_round 445／376、tvl_share_done 1.0、protocol_rows 18,109、protocols_with_candidates 171。

| チェーン | 行 | 表の理由 | 読んだ番地・呼び出し | 分かったこと | 判定 |
|---|---|---|---|---|---|
| core | Colend（表には無い。Aave v3 型、軸「印の出ていない分家」） | ― | Pool 0x0CEa9F0F49F30d376390e480ba32f903B43B19C5 の getReservesList・getReserveData、係 0x6b994bdf… の getAssetPrice、Pyth 0xA2aa501b… の getPriceUnsafe | 値段が Pyth の押し込み式で約 94 日 止まったまま。動く担保は WCORE 約 2.8 万ドル、売り先（Sushi V3）は約 90 ドル分 | 保留（作らない。protocols/core-colend） |
| ethereum | Aave Horizon RWA（TVL の欄は親の 113.7 億ドル） | adapter_unreadable | Pool 0xAe05Cd22df81871bc7cC2a04BeCfb516bFe332C8 の getReservesList（13 通貨） | 番地は bots/liq_paper_aave/markets.json と u_liq_missed に前からある＝見ている | 済み（新しい相手なし） |
| arbitrum | Radiant V2（TVL 34 万ドル） | no_contract_on_chain | LendingPool 0xF4B1486DD74D07706052A33d31d7c0AAFD0659E1（EIP-1967 の実装 0x3d4c56cdb97355807157f5c7d4f54957f0e9af44、2,294 バイト）の getReservesList・paused・getReserveData（WETH・USDC・USDC.e・USDT・WBTC） | 全部が中身なしで取り消し＝実装が差し替えられ、貸し借りの関数が無い | 取れない（止まっている） |

候補の無い行の理由のまとめ（EVM の 50 行）：adapter_unreadable 21、no_contract_on_chain 16、no_address 9、no_module 2、no_logs 1（celo の Moola＝単位あり）、only_shared_tokens 1。TVL 100 万ドル以上で残るのは Hyperbeat USD（hyperevm、金庫）・Avalon USDa（bsc）・Alpaca（10:36 に scout-pc が判定済み）・Sovryn Lend（12-23 に Paused と判定済み）・Blur Lending・ApeSwap Lending・Gondi（NFT の貸付）・ZeroLend（ethereum、番地は bots にある）・TermFinance（avalanche）・Kinza（番地は bots にある）。NFT の貸付（Blur・Gondi）は担保が NFT で、本番の守り（CASH だけ）に合わない＝触らない。
