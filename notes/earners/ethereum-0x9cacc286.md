# ethereum 0x9cacc286f404fc73284e387df7e83208c9476709（scout: ds_scout_dex_swap_ethereum、2026-12-21 17:00 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 平均 7.5 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 0x8fa59dd5f4b470aeb8489711473632d2429b2a7c）
- 直近24時間：2 回、推定利益 1.542469 ドル、平均ガス代 0.43459 ドル
- 速さ勝負：unknown
- 証拠の取引：0x89c26984ed6334f4991c8abf1970558c49020183b27aef92ca4fe75cc0449677, 0x246541e492758f692b09385797a29edf8ee792a04a67ed8506b1e2b506f29e68
- 出典：scout 単位 ds_scout_dex_swap_ethereum の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
