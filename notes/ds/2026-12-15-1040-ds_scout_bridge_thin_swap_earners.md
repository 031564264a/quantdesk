# ds_scout_bridge_thin_swap_earners（DeepSeek 作り手、2026-12-15 10:40 JST、new_scout）

## なぜ
今回の型（bridged-asset-lag、notes/sources/nomipoyo.md）の手順で、ブリッジ資産の薄いプールを含む Swap ログから、送信者の実測ネットがプラスになる反復アドレスを探す。既存の bridge 系 scout が手薄な linea・scroll・gnosis・celo・metis を research レーンで調べ、earners を notes/earners に供給する（別チェーンの根拠流用ではない discovery なので、判定役の『新規の拡張を見合わせる』に抵触しない範囲）。

## まねる相手（根拠）
scout のため earner_evidence は不要。調べるイベント：V2 Swap 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 / V3 Swap 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67 のログと、その tx の receipt の ERC20 Transfer 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef。型の出典: notes/sources/nomipoyo.md（試験期限 2026-12-15 20:00）。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 0.0104, "positive": 2, "errors": 0, "chains_ok": 5, "tx_checked": 8, "elapsed_sec": 13.04, "earners": [{"chain": "celo", "address": "0x1bd2dc6c90cafb3fb8e77c19042401ea0406e076", "contract": "0xcd04cc0cdac9031cd85f4b54562b5c0bb5b6bf38", "method": "bridged-asset-lag scout: V2/V3 Swap \u30ed\u30b0\u306e tx \u9001\u4fe1\u8005\u306e ERC20 \u6b63\u5473\u5897\u6e1b\u00d7DefiLlama \u5b9f\u4fa1\u683c \u2212 \u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6 \u2212 \u5b9f\u6e2c

```

# ds_scout_bridge_thin_swap_earners（新規 scout、型 bridged-asset-lag）

- 仮説：ブリッジで 1:1 に作られる資産の薄いプールでは、送信者のトークン正味が DefiLlama 実価格でプラスになる反復スワップが存在する（notes/sources/nomipoyo.md の型）。
- 測定：linea・scroll・gnosis・celo・metis で直近 900 ブロックを 300 ブロックずつ research レーンの eth_getLogs（V2 Swap 0xd78ad95f… / V3 Swap 0xc42079f9…）で読み、tx ごとに receipt の ERC20 Transfer（0xddf252ad…）のうち送信者に関わる分を合計。DefiLlama coins API の実価格・decimals で USD 化し、送付ネイティブ（tx.value）と実測ガス（gasUsed×effectiveGasPrice）を差し引く。1チェーン最大 6 tx、締め切り 44 秒。
- 制限：送信者のみ（呼び出し先の契約の利益は数えない）。価格が取れないトークンは未計測。L2 の L1 費用は含まない。窓内実測で 24 時間換算なし（フィールド名は形式）。速さ勝負は判定材料がないので unknown。
- 前後で比べる指標：本 scout の earners 件数（前 0→後 n）、u_earner_verify で plausible/copyable になった件数（前 0→後）、errors、notes/earners の bridge 系ノート数。
- 見込み：既存の bridge 系 scout は optimism など主要 L2 に偏っているので、この 5 チェーンで新しい稼ぎ手（または空振りの記録）が出る。出なければ型の期限 2026-12-15 20:00 で止める。
- 今回 fix を選べない（ds_bridged_usdc_gap は直したばかり）ため、判定役の『新規の拡張を見合わせる』に沿って、別チェーンの根拠流用の bot ではなく型の範囲の discovery（scout）のみとした。清算は対象外。
