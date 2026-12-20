# 偵察 12-20 20:15〜20:25 のまとめ：8,667 件を仕分け、まねる相手 0

（19:45 のまとめ notes/2026-12-20-1945-aikawa-research.md の続き。数字はすべて wiki 20:00 JST の status とサーバーの答え。自分では RPC を呼んでいない。）

- 仮説：19:50 のまとめ依頼の答え・19:40 の plausible の答え・新しい当たり・Plasma の DefiLlama の候補に、受け取りだけで稼ぐ新しい相手がいる。
- 測定：
  - 答え 2,857 件（1950-gather 2,828・1940-plausible 29）：深掘り候補 5 組はすべてまねない（入金の集め係 bsc 0xadd20dec、税付きトークン bsc 0x0fd5d002、額の小さい裁定 optimism 0xbebdceb7・0xc0da7a67）。notes/ledger/batch-20261220-2015-answers1950.md。
  - 当たり 5,801 件・2,057 組：深掘り候補 0。tx_skim・event_ledger の台帳に無い送り主 0。
  - plausible の残り 9 者：まねない見込み 7・答え待ち 2（依頼 scout-20261220-2015-plausible-*、11 件）。
  - DefiLlama：一覧 9,607/9,607（一巡）、tvl_share_done 96.09%（19:30 は 95.53%）、候補のあるプロトコル 116。Plasma をまとめた（Stargate V2 の 2 者・額ほぼ 0＝まねない。notes/protocols/plasma-llama-20261220-2020.md）。
  - やり直しの依頼：中継の失敗で答えの無い取引 19,541 件のうち、資金のあるチェーンの小さい分だけ（arbitrum 862・avalanche 332・polygon 144・optimism 65・hyperevm 39・mantle 6＝1,448 件、scout-20261220-2025-retry-*）。base 3,422・bsc 8,400 などは列を詰まらせるので出していない（答えの列：pending 13・calls_left 33,833）。
- 結論：この回の **まねる相手は 0**。次に作る上位は 19:45 と同じ（Aave 系のフラッシュ清算、quantdesk にすでにある）。台帳に足すべき署名：無し。
- 答え待ち（**未確認**）：research19（7 チェーン・41 件）、2015-plausible（3 本）、2025-retry（6 本）、1950-gather の残り 1 本。
