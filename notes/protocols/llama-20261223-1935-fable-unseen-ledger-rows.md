# DefiLlama の調査：台帳・借り手の名簿から番地がノートに無い行（2026-12-23 19:35 JST、scout-fable-pc）

index.json（wiki、updated 1798021098）：chains_total 612、chains_surveyable 376、chains_done_this_round 338（前の回 317）、tvl_share_done 1.0、protocol_rows 17,586（前の回 17,547）、protocols_with_candidates 171。候補つきの 171 行の番地は全部 notes・bots・requests にあった（新しい候補 0。zip で全部の行を読んで番地で引いた）。

この回に契約・受領書まで読んだ行（6）。取引と数字は ledger/batch-20261223-1935-fable-answers-hits の表。
| チェーン | プロトコル（読んだ番地） | 誰が・どの関数で | 受け取り − 支払い（ガス） | 判定 |
|---|---|---|---|---|
| base | alphagrowth（Euler v2 の金庫 0x5fe2de3e565a6a501a4ec44aab8664b1d674ac25。調査の表は no_candidate） | 0xe98daeb4… が 0xfb710775… の 0x137a9c3b | +0.0800 AERO（ガス 0.0000052 ETH） | 取れない（端数。3 日で 4 件・取り手 1 者） |
| kaia-mainnet | Aave 型の Pool 0x4659f938458afb37f3340270fc9cdfe665809c1b（調査の表に行なし） | 0x164ae798… が 0x87c0833a… の 0xc597a61b | WKAIA +0.238（ガス 0.0242 KAIA） | 取れない（7 日で 1 件・端数。getReservesList は WKAIA 0x19aac5f612f524b754ca7e7c41cbfa2e981a4432 と 0x42952b873ed6f7f0a7e4992e2a9818e3a9001995 の 2 つだけ、ADDRESSES_PROVIDER は 0x32c2ba7a9302dd661342a8b247dcb1afc524cfe2。清算のログ 25 万ブロックは公開ノードで読み切れず、件数は台帳の値） |
| bsc | Compound v2 型の市場 0x6604c314・0x5e307230・0xf9269626・0x0c1da220・0x8bb0d002（調査の表に行なし） | 0x6dd356c7…・0xe92f911a…・0x9fe5f3ee… | 1 回 +0.02〜0.03 ドル（ガス 0.00004〜0.0003 BNB） | 取れない（端数。取り手 3 者） |
| arbitrum | 0x4cde3ae7a75f2d0b61ba0fce9ce19c1c3f574d06（silo_or_firm の印。調査の表に行なし） | 0xfe836081… が 0xf68bf16a… の 0xf183befe | 0x3082cc23… +160.77（値段は読んでいない。ガス 0.0000108 ETH） | 保留（1 件だけ） |
| arbitrum | RANT の償還の窓口 0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973（同じ番地が ethereum の Sky・Treehouse などの行にも出る＝共通の見積もりの入口） | 0xf62b10b2… が 0x541e800c… の 0xae3c988d | +0.0408 USDC（ガス 0.0000192 ETH） | 取れない（署名つきの見積もりが要る）／触らない（株を写したトークン） |
| bsc | FQI（Flap Quantum Index 0xf9973eb58045da17066bc8fc4807602852547777。調査の表に行なし） | 0x5abc7e3b… が 0xab04c1e2… の 0x01040866 | 契約に +0.0000251 BNB（ガス 0.0000596 BNB） | 取れない（1 回 3 セント以下） |

候補の無い行の理由は前の回のノート（protocols/llama-20261223-1915-fable-unseen-ledger-rows）から変わらない（no_logs＝読んだ範囲が短い・アダプタの番地が工場、adapter_unreadable、no_contract_on_chain）。
