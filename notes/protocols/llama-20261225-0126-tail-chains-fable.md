# DefiLlama の調査：この 1 時間に終わった 11 チェーン（2026-12-25 01:26 JST、scout-fable-pc）

index.json（updated 1798127479）：chains_done_this_round **549／612**（前の回 547）、tvl_share_done 1.0、行 18,736、protocols_with_candidates **171**（変わらず）、次は Saga。
候補つきで番地も名前も notes・bots・requests に無い行：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。

wiki の status/llama_survey/ でこの 70 分に書き換わった 11 チェーン・20 行（全部 TVL 0 の行）：
| チェーン | 行 | 理由 | 判定 |
|---|---|---|---|
| redstone | 7（SakuraSwap CLMM・Across ほか） | chain_unreachable（中継に道が無い） | 取れない（読めない。TVL 0） |
| saakuru | 2（Taffy Finance ほか） | chain_unreachable | 同上 |
| sxnetwork・sxrollup | 2・3（SharkSwap、SX Bet＝予測市場） | chain_unreachable | SX Bet は触らない（予測市場）。ほかは読めない |
| reef・skale | 1・0 | evm_no_chain_id | 取れない（番号が決まらない） |
| regen・robonomics・rubin・saseul・sge | 2・0・1・1・1（橋・IBC） | not_evm | 対象外 |
