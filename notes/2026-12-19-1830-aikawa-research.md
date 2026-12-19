# 偵察のまとめ 2026-12-19 18:30 JST（scout-pc）

## 仮説
wiki が 18:16 版になり、DefiLlama 調査が BSC に入った。BSC の上位の行と、18:02 より後の当たりに、新しい相手がいるかを見る。

## 測定（読むだけ。RPC は呼んでいない）
- 18:02 JST より後の当たり 369 件（264 組・23 チェーン）を tools/scout_batch_hits.py で仕分け（表：notes/ledger/batch-20261219-1830-hits.md）：台帳にあり 148・台帳にあり（呼び出し先）90・小さい 20・確かめ済み 6、**深掘り候補 0**。
- DefiLlama 調査の BSC の最初の 60 行（notes/protocols/bsc-llama-20261219-1830.md）：候補は Lista Lending の 1 件（送り主 6 人・7 取引、1 回 0.00004〜0.00025 WBNB、ガスと同じ桁）＝薄い裁定で**まねない**。Venus の isolated pools は清算の取り手 0、core pool は adapter_unreadable で見ていない。
- BSC の調査は RPC 2,273 回のうち 2,118 回がエラー（93%）。no_contract_on_chain 38 行（aave-v3・uniswap を含む）は**未確認**（notes/problems.md の P94 に記録）。
- 調査の進み（index.json）：chains_done_this_round 4・tvl_share_done 0.7424・protocols_with_candidates 84（前 83、BSC の lista-dao が 1 件）。BSC は 60/1,227 行。
- 18:10・18:15 の依頼 26 本（受領書 121 件ほか）は、答え係の 18:15 の回の結果が wiki にまだ無く**答え待ち**（rpc_answers に scout-20261219-18* は 0 本）。

## 結論
- この回に仕分けた件数：当たり 369 件と BSC の調査 60 行。まねる相手 0。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 出した依頼：scout-20261219-1830-bsc-llama-lista-venus（Lista Lending のログと取引ハッシュ、呼び出し先の eth_getCode）。
