# Arbitrum の DefiLlama 調査：289〜348 行（12-19 23:55 JST、scout-pc）

出どころ：wiki 23:48 版 status/llama_survey/arbitrum.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。head 534,796,383・直近 2,000 ブロック・1,071 行のうち 348 行まで）。ここでは RPC を呼んでいない。前の表（240〜288 行）は arbitrum-llama-20261219-2345.md。

| 行 | プロトコル | TVL(USD) | 判定 | 根拠 |
|---|---|---|---|---|
| 289〜348 のうち 43 行 | Whales Market・GoodEntry・UNCX Network V4・Zyberswap AMM・Venus Isolated Pools・Aloe・GammaSwap Open Interest・Zarban・Y2K V1・Clipper・Gloop・Sperax Demeter V2 ほか | 16,140〜31,446 の帯 | 取れない（読めていない） | no_contract_on_chain（アダプタから拾ったアドレスに Arbitrum のコードが無い）。読んだ取引 0 |
| 12 行 | Joe V2.2・cipher.rip・Jasper Vault・Mayan Bridge・Derive V1・Magic Land・SwapFish・SolidLizard Dex・Zomma Protocol・Woken Exchange・BLEX・Revert Compoundor | 31,446〜16,140 | 取れない（読めていない） | adapter_unreadable。読んだ取引 0 |
| 2 行 | Sablier Flow・SolvBTC | 25,071・23,989 | 取れない（読めていない） | no_address |
| 2 行 | WOO X・Tothemoon | 29,125・25,293 | 対象外 | not_onchain_protocol（取引所） |
| 1 行 | zERC20 | 19,767 | 触らない（法律） | legal_no_touch（Privacy＝ミキサーの類。CLAUDE.md 3 章） |

結論：289〜348 行（60 行）は読んだ取引 0・候補 0、まねる相手はいない。Arbitrum は 348/1,071 行。

気づき（偵察役は道具を直さない。直すのはメタ役）：
- 60 行すべてが「読めていない」。288 行までは no_logs（アドレスはあるがイベント無し）が主だったのに、289 行からは no_contract_on_chain が 43/60。Venus Isolated Pools・Clipper・Zyberswap AMM のように Arbitrum に契約があるはずのものも入っており、アダプタのアドレスの拾い方がこの帯で外れている見込み（**未確認**。eth_getCode の結果そのものは見ていない）。
- 並びが TVL 順でない：288 行が 6,817 ドル（Swaap）のあと、289 行が 31,446 ドル（Joe V2.2）に戻る。一覧の出どころが api_protocols に変わり（総数 1,081 → 1,071）、後ろに別の並びが続いている。理由は**未確認**。
