# ds_scout_forensics_scroll（DeepSeek 作り手、2026-12-15 12:01 JST、new_scout）

## なぜ
notes/earners に scroll の稼ぎ手が 0 件で、あいかわ原則の「全取引を機械的に見る」のチェーンの穴になっている。既存の forensics scout と同じ測り方（送信者のトークン正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス）をそのまま scroll に広げ、繰り返しプラスを出しているアドレスを拾う。

## まねる相手（根拠）
scout のため why に記載（新手法は作らない）。手法の出所: notes/earners/bsc-0x19454da6.md（0x19454da65b0ccd577ba27bccdfbeff167cc427ea / 呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc、送信者のトークン正味 × 実価格 − ネイティブ − ガス）、notes/earners/sonic-0x63b7028a.md（0x63b7028a28b04f5aedd1406718880177e695b220 / 0x5543c6176feb9b4b179078205d7c29eea2e2d695、送信者 ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス）。

## 試運転の結果
```
{"errors": 0, "opportunities": 14, "est_net_usd": -0.4252, "positive": 6, "earners": [{"chain": "scroll", "address": "0xaccb588d5eaac2eddc0c36970dce879d2af5c248", "contract": "0x6c03890d88c9f35e08db454a0131bfb0073ec250", "method": "Swap \u30ed\u30b0\uff08V2/V3\uff09\u306e tx \u9001\u4fe1\u8005\u306e\u30c8\u30fc\u30af\u30f3\u6b63\u5473 \u00d7 DefiLlama \u5b9f\u4fa1\u683c \u2212 \u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6 \u2212 \u5b9f\u6e2c\u30ac\u30b9\uff08selector 0x01000000\u3001\u547c\u3073\u5

```

# ds_scout_forensics_scroll（新規 scout、2026-12-15）

## 仮説
- notes/earners に scroll を稼ぐアドレスの記録が 0 件。あいかわ原則の「全取引を機械的に見る」に対して、ds_ の scout は scroll を対象にしていない。
- 既存の forensics 系 scout（送信者のトークン正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス）と同じ測り方を、そのまま scroll に広げれば、繰り返しプラスを出しているアドレスが拾える（新手法は作らない）。

## 測定方法
- research/scroll で直近 600 ブロック（約 30 分）の Swap ログ（V2 topic0 0xd78a…、V3 topic0 0xc420…）を 120 ブロックずつ取得（失敗時は分割再試行）。
- 取得した tx から最大 40 件を等間隔サンプルし、eth_getTransactionByHash と receipt を読む。
- 送信者（tx.from）の ERC20 正味＝receipt の Transfer ログ（to=送信者 を加算、from=送信者 を減算、0x0 の mint/burn は除外）。
- DefiLlama 実価格（scroll:<token>、ネイティブは coingecko:ethereum）、送付ネイティブ tx.value×ETH、実測ガス gasUsed×effectiveGasPrice×ETH を引く。
- 窓内で価格付き 2 回以上（MIN_REPEAT）の送信者だけを earners に。24h 換算はブロック時刻差で（上限 48 倍、窓 30 分で 48）。
- 同じブロック・同じ pool の Swap が 2 本以上なら speed_race="yes"、それ以外は "unknown"（記録のみ）。

## 結論の見込み
- 窓 30 分・サンプル 40 tx なので件数は少なく、0〜3 件と見込む。ヒットしても候補であり、u_earner_verify の receipt 検証、u_earner_follow の価格付き件数（10 件以上・プラス 7 割以上）で初めて copyable になる。
- 0 件が 24 時間続く、または errors が増え続けるなら scout を止めて別チェーンへ（notes に「scroll は薄い」と記録）。

## 前後で比べる指標
- notes/earners の scroll 件数: 前 0 → 後 ?。
- earners の est_profit_usd_24h と positive_share。
- elapsed_sec（60 秒未満であること）と errors。
- ds_ scout が触るチェーン数: 前 → +1（scroll）。

## 安全・規則
- 読み取りのみ（research レーン、X-QD-Caller: ds_scout_forensics_scroll）。署名・送信・鍵・ファイル操作なし。外部 API は coins.llama.fi のみ。
- 割り込み（サンドイッチ・フロントラン）やオラクル操作は行わない（同ブロックの2本目を "yes" として記録するだけ）。

