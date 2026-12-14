# cx_sonic_swap_pool_map（Codex 作り手、2026-12-15 04:21 JST）

## なぜ
検証済みノートの sonic-0x0c56d614 は価格付き45件で合計1.75ドルのプラスだが、プラス率48.9%のため手口の再現性は未確認です。判定役の指示に従い、既存の在庫型とは別の呼び出し先と関数について、確定済み取引の受払トークンと実際のプールを一覧化します。

## まねる相手（根拠）
notes/earners/sonic-0x0c56d614.md（本物と確認済みのノート全文、u_earner_follow verdict=plausible、edge=unproven）。稼ぎ手 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3、呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df、swap selector 0xc67fe489、chain sonic。直近のverify一覧には掲載なし。証拠取引3件を起点に計測する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "confirmed_receipt_inventory_only", "edge": "unproven", "sampled_blocks": 3, "new_receipts": 3, "retained_receipts": 3, "two_sided_receipts": 3, "multi_pool_receipts": 0, "verified_pool_count": 1, "pool_tokens": {"0xb1bc4b830fcba2184b92e15b9133c41160518038": ["0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38", "0x29219dd400f2bf60e5a23d13be72b486d4038894"]}, "recent": [{"tx": "0xb52b5ebca57721891388525db663a33b313fe

```

# Sonic 小口 swap の受払・プール調査

## 仮説
sonic-0x0c56d614.md の稼ぎ手が利用する 0xc67fe489 の確定済み取引から、同じトークンを扱う複数のプールを特定できる可能性がある。follow は価格付き45件、純益合計 +1.75 USD、中央値 −0.002 USD、プラス率48.9%。現段階では unproven とする。

## 測定方法
証拠取引3件を起点とし、15分ごとに先端から12ブロック以上離れた最大3ブロックを標本調査する。送信元、呼び出し先、selector、receipt の成功とブロックハッシュを照合する。ERC20 Transfer から稼ぎ手のトークン別純増減を原単位で集計し、V2/V3形式の Swap ログからプールを抽出する。token0、token1 は取引ブロック指定の eth_call で確認する。プールの真正性や取引所の所属までは確定しない。

## 前後比較
| 指標 | 導入前 | 導入後 |
|---|---:|---:|
| この単位の照合済み取引数 | 0 | 未測定 |
| 受払両側を確認した取引数 | 0 | 未測定 |
| token0・token1取得済みプール数 | 0 | 未測定 |
| 複数プールを確認した取引数 | 0 | 未測定 |
| RPC回数・エラー数 | 0 | 未測定 |

初回と24時間後に比較する。保持する取引は直近32件。標本調査なので全取引の捕捉率は不明。

## 判定上の制約
判定役の04:17の指示に従い、一覧化までに限定する。価格差・経路の継続時間・在庫移動・本番相当取引の再現性は未測定。機会は計上せず、sim_ok と sim_net_usd は null とする。calldata は観測した取引の要約であり、1A の成功実績には含めない。既存単位のソース照合および試運転は実施していない。
