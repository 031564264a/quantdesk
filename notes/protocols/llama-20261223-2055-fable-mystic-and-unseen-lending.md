# DefiLlama の調査：名前がノートに無い貸し借り 6 行（2026-12-23 20:55 JST、scout-fable-pc）

調査の表（status/llama_survey、index.json：chains_done_this_round 344／376・tvl_share_done 1.0・protocol_rows 17,599・protocols_with_candidates 171）から、貸し借り・CDP・デリバティブの行で名前も slug もノート・bots・requests に出てこないものを TVL の順に並べた（EVM で中継のあるチェーン、4 万ドル以上で 230 行）。上から読んだ 6 行：

| 行 | チェーン・TVL | 表の理由 | 読んだ番地・測ったこと（公開ノード、tools/rpc_quick.py） | 判定 |
|---|---|---|---|---|
| Mystic Finance Lending | Flare 1,405 万ドル | no_candidate | 金庫 0x53184adabf312b490bf1ebcfdc896feff6019a14（Core FXRP）・0x1aeada3c251215f1294720b80fcb3d1d005f3585（Core wFLR）・0xe8dd6a1e13244a27bdaa19ccbf33013647c675d1（Core USDT0）。Morpho の Vault V2 で、adapter（0x0a3def1d…・0x09e0b79f…・0xd29e731d…）の marketIds() から Flare の Morpho 0xf4346f51… の市場 9 個。うち 6 個は fb_liq_morpho_flr が見ていない。108 日の清算 551 件を市場ごとに数えた | **取り手あり**（FXRP 借入・stXRP 担保で大口 3 件・手取り 約 5,100 ドル。earners/flr-0x415da9a9） |
| Mystic Finance Lending | Citrea 503 万ドル・Plume | no_logs | 表の番地 0x72f8c254…（Citrea）・0x2525d453…（Plume）は読んでいない | 未確認（Flare と同じなら金庫の adapter から市場が出る。次の回） |
| Templar Lending | Ethereum 441 万ドル | no_candidate | 表の番地 0xce6170ea… はトークン（Transfer・Approval だけ）。本体は Bitcoin・NEAR 側 | 取れない（EVM に貸し借りの本体が無い） |
| INIT Capital | Mantle 149 万ドル | no_address | アダプタに番地が無い。読んでいない | 未確認 |
| Exactly | Base 730 万・OP 240 万ドル | no_logs | 12-18 に確かめ済み（liquidate は NotAllowed(address) で許可された口座だけ。fb/2026-12-18-1530-none-exactly-base） | 取れない（許可制） |
| Abracadabra | Ethereum 162 万・Arbitrum 130 万ドル | no_candidate・no_logs | Ethereum の 12-05 の前後 8,000 ブロック（26,555,000〜26,562,999）で LogRepay（0xc8e512d8…）を番地を絞らずに読んで 0 件（2 つのノードで空）。古い Cauldron は清算の印を出さないので返済の印で見た | 取れない（値下がりの日に返済も清算も 0 件） |

候補の無い行の理由（表の全部、親と子を別に数えた 38,445 行）：adapter_unreadable 8,605・no_module 7,616・no_logs 7,501・no_contract_on_chain 2,346・not_evm 1,776・chain_unreachable 1,667・no_address 1,143・no_candidate 983・legal_no_touch 706。
名前がノートに無い 230 行の大半は、金庫の運用者（Risk Curators）・取引所型のデリバティブ（ApeX・AZverse・Reya など、清算は運営だけ）・EVM でないチェーン。PoolTogether V5 は 12-19 の判定（くじ＝触らない）のまま。

## 学び
- 調査の表の「貸し借り」の行が、別の行（Morpho）の市場を金庫で包んだだけのことがある。金庫の adapter の marketIds() を読むと、**同じ Morpho の中で単位が見ていない市場**が出る（Flare で 9 個中 6 個）。ほかのチェーンの Morpho の単位でも、SEEDS の市場と金庫の市場を突き合わせる価値がある。
