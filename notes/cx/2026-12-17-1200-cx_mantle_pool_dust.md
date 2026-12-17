# cx_mantle_pool_dust（Codex 作り手、2026-12-17 12:00 JST）

## なぜ
Mantle の対象市場では24時間に219件の清算があり、うち10件は300秒以上残り、市場の推定純益は0.69ドルだった。194件を取った清算者の実取引から担保・債務・返済額・換金プールを復元し、同じ条件でガス後の利益が残る借り手を探す。

## まねる相手（根拠）
notes/earners/mantle-0x9208b0db.md、u_liq_missed の aave_auto_mantle_0xcfa5ae。清算者 0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d、呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3、liquidationCall(address,address,address,uint256,bool)。証拠 0x5f0798ab22ddaeb50c26b37d581d00df02d3eb4e5c6ae24fcca9dd033baa5c8f。根拠(c)は市場集計の194件・市場純益0.69ドル。個別ノートの推定純益はマイナス6.9823ドルであり、本人の黒字は未確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "rpc": 5, "checked": 0, "unsupported": 2, "observed_at": 1797476428, "block": 104673056, "scanned_to": 104673056, "watching": 0, "profiles": 0, "reason": "no_verified_flash_and_route"}}

```

# Mantle 小口清算の追試

## 仮説
対象市場の24時間の清算219件のうち10件は300秒以上残った。清算者0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473dが194件を取っている。同じ借入資産と担保、近い健全度と債務規模で、ガス後に0.01ドル以上残る機会があるか測る。

## 根拠と制約
市場集計はプラス0.69ドル、個別ノートは180件でマイナス6.9823ドル。集計条件が違うため、個人の収益性は未確認。証拠取引のreceiptで同一プールからのフラッシュ借入と直接換金を確認できた場合だけ採用する。複数段の換金、別の貸し手、未対応のコールバックは除外する。

## 測定方法
BorrowとLiquidationCallを対象アドレス付きで取得し、清算直前ブロックの健康度と債務、実際の返済額、担保受取額、Swapの向きを記録する。候補の健康度差は0.05以内、債務は観測値の0.5〜2倍と仮定した。仮アドレスに契約の実行コードと初期ストレージを置き、同じrunのeth_callとガス見積もりを行う。勝敗は検出ブロックと後続の清算ブロック、取引順を保存し、同一ブロック内の先行可能性は確定しない。

## 前後比較
導入前の市場値は219件、300秒超10件、市場推定純益0.69ドル。新単位の導入後は未測定。24時間ごとに経路復元成功数、候補数、sim_ok、ガス後黒字件数、推定純益、RPC回数、勝敗と不明件数を比較する。

## 未検証事項
提示材料だけで作成し、コンパイル・RPC試験・実取引は行っていない。runnerからstate.runtime_codeにコンパイル済み実行コードを渡すか、state.deployed_addressから取得できる必要がある。現行runnerの注入対応は資料から確認できず、未提供時はcompiled_runtime_unavailableとして利益とintentを出さない。Mantleの追加手数料がeth_estimateGasとeth_gasPriceに含まれるかも未確認。既存単位の内部設定は提示されていないため、重複確認は掲載された名称と市場情報の範囲に限る。
