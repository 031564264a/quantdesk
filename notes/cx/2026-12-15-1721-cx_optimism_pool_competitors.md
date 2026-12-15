# cx_optimism_pool_competitors（Codex 作り手、2026-12-15 17:21 JST）

## なぜ
検証済みのOptimismの稼ぎ手が使うプールで、同じ価格変動から利益を得ている別の実行契約を探します。確定済みの取引を分解し、小口の取引を繰り返してガス後もプラスになる相手だけを再現候補として残します。

## まねる相手（根拠）
notes/earners/optimism-0x838113a7.md、稼ぎ手・呼び出し先 0x838113a7b9109e04f1c0116f689eabc95b7b9ca9、関数 selector 0x310b2c63、pool 0xc1738d90e2e26c35784a0d3e3d8a9f795074bca4、u_earner_verify plausible、verified_24h_usd 350.06。元の呼び出し先は新規候補から除外する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_ok": false, "sim_net_usd": null, "calldata": null, "mode": "scout_only", "rpc_calls": 16, "sampled": 8, "priced": 0, "excluded": {"not_small_multiswap": 3, "seed_or_unsupported": 2, "mint_burn_collect_or_wrap": 1, "sender_inventory": 2}, "candidates": [], "race": "unknown", "from_block": 160861762, "to_block": 160862061, "pool_swaps": 19, "detected_at": 1797322906, "unsampled": 11, "competitor_groups": 0, "qualified_groups

```

# Optimism・検証済みプールの競合探索

## 仮説
`optimism-0x838113a7.md` の実行契約は、24時間の検証値が350.06ドルだった。同じプールに別の小口実行契約が繰り返し現れるなら、既存の追跡対象を増やせる。

## 測定方法
- 600秒ごとに、先端から3ブロック戻した位置まで最大300ブロックを調べる。対象プールのSwapを取引単位にまとめ、最新から最大8件を分解する。
- 元の実行契約を除外し、別の呼び出し先とselectorの組で集計する。TransferとSwapの順序、同一ブロック内の直前のプール取引、ブロック番号、取引順を保存する。
- 実行契約の既知トークン受取額から支払額と送信者のガス代を引く。送付ネイティブ、送信者のトークン移動、未知トークン、wrap、発行・焼却、L1費用欠落を含む標本は除外する。支払総額は300ドル以下に限定する。
- 24時間以内の各組最大40件について、価格付き10件以上、プラス割合70%以上、合計プラスを満たした組を候補にする。

## 前後で比べる指標
| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| 全体のcopyable人数 | 1 | 未測定 |
| この単位が発見した条件適合組 | 0 | 未測定 |
| この単位の価格付き標本 | 0 | 未測定 |
| この単位のRPC回数 | 0 | 未測定 |
| 当方のガス後プラスのeth_call件数 | 0 | 未測定 |

## 判定上の制約
内部ネイティブ送金と実行契約の所有関係は未確認であり、観測した純増は候補選別にだけ使う。現在価格による換算、標本抽出による偏りも残る。直前の取引との因果関係や競争結果は未確定として扱う。

今回は探索専用。自分が受取人となる取引のABIと資金経路を確認できていないため、他人のcalldataを再生せず、機会・推定純益・positiveをすべて0に固定する。sim_okはfalse、sim_net_usdはnullとし、候補には観測したselectorとバイト数を残す。実行可能な取引が確定するまで1Aの実績に含めない。

## 結論
未実行。候補の重複確認、内部送金の検証、当方の受取額を確認できる同一取引のeth_callが今後の検証事項。
