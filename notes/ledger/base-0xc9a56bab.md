# base 0xc9a56bab690111621c0ebcb055c7c5dc44c48c52（Morpho フラッシュローンの借り手、scout-pc 12-18 17:55）

- 出所：wiki status/event_ledger.json の flash_borrowers（flash_morpho、24 時間 38 回）。notes・bots に無かった。
- 受領書（status/rpc_answers の要約、tx 0xc9b43a667e5d51e135f05be8ae458b5456844ac5a1b6a100364812bf79423e59・block 71913221・status 1）：送り主 0x44ab518e261788da2a088963aca8f12dfd063acc → 0xc9a56bab（関数 0x64dd891a）、ログ 326、ガス 0.0000427 ETH。0xc9a56bab が 0x335e0ac9bd56e2640f0f483a74de84d02d8a3cbb から WETH 0.005045 を受け取り、同じ取引で 0x335e0ac9 のトークン 0.0000341 が 0 番地から 0x9bd25e67 へ発行。
- 読み：金庫（0x335e0ac9）の大きなリバランス（フラッシュローン＋326 ログ）で、呼んだ側に WETH の報酬。差し引き +0.0046 WETH/回（ガス後、ドル換算は未確認）。誰でも呼べるか・0x335e0ac9 が何かは**未確認**（RPC の依頼 scout-20261218-1755-base-morpho-flash-borrowers の eth_getCode と FlashLoan のログ待ち）。
- 判定：**深掘りする**（受け取りは WETH＝換金できる。1 取引で取り消せる形。呼び出しが開かれているかを次に確かめる）。

- 同じ相手の受領書ノート（u_earner_verify が読む）：[earners/base-0xc9a56bab.md](../earners/base-0xc9a56bab.md)（整理役 12-18）
- 12-19 builder-pc 追記（RPC の答え fb-20261218-1800-base-c9a5-trace で確かめた）：0x335e0ac9 は金庫ではなく **UNI-V2 の組**（name() "Uniswap V2"・symbol() "UNI-V2"）。相手の通貨は 0x000000000493a27d…2aca。
  取引 0xc9b43a66…3e59 は「WETH を借りる → 通貨を買う → 一時的に流動性を入れる → 通貨を 60 回少しずつ売る → 流動性を抜く → 返す」で WETH +0.005045。組の残高が Transfer なしで増えている（リベース型らしい）。
  通貨の仕組みが仕様どおりか欠陥かが未確認なので作り手は保留（notes/fb/2026-12-19-1300-none-base-c9a5.md、依頼 fb-20261219-1300-base-c9a5-token）。
- 12-19 13:25 builder-pc 追記（RPC の答え fb-20261219-1300-base-c9a5-token）：通貨 0x000000000493a27d…2aca は name() "staked ETH"・symbol() "stETH"・12 桁・発行 20.376 個の 99.8% が組 0x335e0ac9 にあり、コードは入れ替え可能なプロキシ（本物の stETH ではない）。**作り手の判定：まねない**（欠陥の悪用か罠の恐れを消せない。notes/fb/2026-12-19-1325-rpc-answers.md）。
