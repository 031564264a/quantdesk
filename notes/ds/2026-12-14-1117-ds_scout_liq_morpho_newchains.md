# ds_scout_liq_morpho_newchains（DeepSeek 作り手、2026-12-14 11:17 JST、new_scout）

## なぜ
清算で稼ぐ主体の記録は mode の 0x96fc3ca1（24h 20 回・合計 0.045 ドル）のように金額が小さい例しかなく、unichain・katana・worldchain・soneium・ink など中継が届く新チェーンの清算者はまだ 1 件も記録されていない。Morpho Blue は全チェーン同一アドレスなので、同じ Liquidate の手口を未見チェーンに広げて清算者を調べる。

## まねる相手（根拠）
scout のため why を根拠にする。notes/earners/mode-0x96fc3ca1.md（mode の清算者 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80、LiquidationCall を 24h 20 回、合計 0.045 ドル、平均ガス 0.00061 ドル）と notes/earners/unichain-0x962e81ef.md（unichain の実測ガス 0.002024 ドル/件）で、清算が新チェーンでもガス数セント未満で回ることを確認済み。既存の ds_scout_liq_morpho_l2 は Morpho Blue 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb の Liquidate を base・optimism・polygon だけで読んでおり、本 scout は同じ関数を未見チェーンで読む（新しい手法の発明はしない）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "chains": ["unichain", "katana", "soneium", "ink"], "scanned": {"unichain": {"from": 66465686, "to": 66466286, "logs": 0}, "katana": {"from": 50471435, "to": 50471835, "logs": 0}, "soneium": {"from": 32039547, "to": 32039947, "logs": 0}, "ink": {"from": 63715835, "to": 63716235, "logs": 0}}, "error_detail": [], "note": "Morpho Blue \u306e Liquidate \u3092 topic0 \u3060\u3051\u3067\u7d5e\u308a\u3001caller \u306e\u5b

```

# ds_scout_liq_morpho_newchains（2026-12-14 作成・DeepSeek・scout）

## 仮説
清算で稼いでいる主体の記録はいま mode の 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80 だけが実測つきで（notes/earners/mode-0x96fc3ca1.md：24h 20 回・合計 0.045 ドル・平均ガス 0.00061 ドル）、競争が激しく 1 件の金額も小さい。一方、unichain・katana・worldchain・soneium・ink は中継が届いていてガスも数セント未満（notes/earners/unichain-0x962e81ef.md の実測 0.002024 ドル/件）なのに、清算者の記録が 1 件も無い。Morpho Blue は全チェーンで同じアドレス 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb なので、同じ Liquidate の手口を未見チェーンに広げるだけで調べられる。

## 測定方法
1. 中継の GET / で chains の一覧を取り、CANDIDATES のうち実在するチェーンを 1 回 4 つずつ回す（名前違いのエラーを出さない）。
2. 各チェーンで eth_blockNumber → 直近 300〜800 ブロックの eth_getLogs を address=Morpho・topics=[keccak('Liquidate(...)')] だけで読む（block range 超過のエラーは窓を 1/4 に縮めて 2 回までやり直す）。
3. 清算 tx の receipt を取り、Morpho を直接呼んだ caller の ERC20 受取（to==caller）−支払（from==caller）を実 Transfer で集計し、llama の実価格（coins.llama.fi/prices/current）と decimals() で円換算。ガスは gasUsed×effectiveGasPrice×ETH 実価格で引く。
4. 値の取れないトークン・decimals の取れないトークンが絡む tx は数えない（利益は下限寄り）。同じ tx は state の seen_tx で 2 度数えない。
5. 同じ市場(id)を同じブロックで 2 人以上が清算していれば speed_race=yes、それ以外は unknown。

## 結論の見込み
- 新チェーンは清算そのものがまだ少ないので、24 時間で earners 0〜5 件・opportunities 0〜10 件程度と見る。
- 見つかった earner は 1 件あたりの純益がガス数セントを上回るかを notes/earners/ の自動記録で確かめ、上回るものが 2 件以上出たら同じ清算の手口で ds_liq_paper_* の単位を作る（本 scout の数字は Opus が確かめる前の下限値）。
- 利益が出ない場合も「新チェーンには清算者がまだ居ない」という判断材料になる。

## 前後で比べる指標
- 見ているチェーン数：0 → 4/run（既存 ds_scout_liq_morpho_l2 は base/optimism/polygon のみ）。
- errors/run：morpho_l2 は base の block range で 1 件 → 0 を狙う（batch 要求を送らない・窓を縮めて再試行）。
- 24h の清算件数・earners 件数：0 → 実測。
- 1 件あたりの純益（実 Transfer×実価格−実測ガス）：実測。

## 注意
- 割り込み（サンドイッチ・フロントラン）・脆弱性の悪用・オラクル操作はしない。読むだけ。
- メモリを増やさないよう 1 回 4 チェーン・チェーンあたり最大 4 tx・decimals 呼び出しは 16 件までに制限。
