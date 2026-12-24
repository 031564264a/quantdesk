# ethereum Asymmetry USDaf（Liquity v2 型）：shutdown した枝の urgentRedemption（2026-12-24 17:43 JST、scout-fable-pc）

判定：**取り手あり・作らない**（直近 14 日の手残りは 2 者の合計で 1 ドル未満。残りの担保も 約 1,270 ドル分＝取り分の上限 約 25 ドルの 1 回きり）。

## 仮説
Liquity v2 型は、枝（TroveManager）が shutdown すると urgentRedemption が開く（だれでも・手数料なし・担保を 2% 多く受け取る）。清算でも普通の償還でもないので台帳の印では見えない。shutdown した枝に借金が残っていれば、「安定通貨を買う → urgentRedemption → 担保を売る」が元手なしの 1 取引で閉じる。

## 測定（tools/scout_batch_liquity2_shutdown.py と tools/rpc_quick.py。公開ノード、ethereum のブロック 26,699,102 時点）
- 読んだ枝：調査の表の CDP・Lending の番地 1,921 個（63 チェーン。読めない 6：citrea・filecoin・robinhood・somnia・vc・xdc）と、手で足した番地（Liquity 本家の 3 枝、USDaf・Felix の feUSD・Nerite の USND の安定通貨 → collateralRegistryAddress() → getTroveManager(i)）。Liquity v2 型の枝は 38 本（base-dollar 5・Liquity 本家 3・USDaf 14・Felix 4・Nerite 8・Enosys 4）、shutdown 済み 9。
- shutdown 済みで借金が残る枝は 2 本だけ：
  - ethereum 0x085abee74f74e343647bdd2d68927e59163a0904（registry 0xcff0dcab01563e5324ef9d0adb0677d9c167d791、担保は 18 桁に包んだ WBTC 0xf53bb90bd20c2a3eb3eb01e8233130a69db58324）。shutdownTime 1796565299（12-06）。Trove 1 個（zombie）、借金 1,591.06 USDaf・担保 0.029206 WBTC。担保 ÷ 借金は BTC 43,400 ドルで 約 80%＝割れたまま残っている。
  - arbitrum 0xcfc1b1098d53951811210b6b88feb6a8572267fe（Nerite の COMP の枝）。借金 136.68・担保 1 wei＝取る物が無い。
  - 同じ registry の残り 6 枝（2025-06〜07 に shutdown）は借金 0。
- 枝の歴史（昔のブロックの eth_call、14 点中 12 点が読めた）：借金 1,878.74（26,570,942）→ 1,678.83（26,571,662、shutdown と同じ区間で 199.9 が戻された）→ 1,611.82（26,655,902 まで）→ 1,591.06（26,677,502 まで）。
- 直近 約 6 日（26,655,902〜26,699,101、44 区間中 30 区間が読めた＝残り 14 区間は未確認）の枝のログ：2 取引、続きのブロック。
  - 0x8dda02206f8bac7c33d7702e6cc68dca3f0f11ad10b6ddc06a8e98453463dacc（26,668,415。送り主 0x112e1223a9d731b83bd5fb9b312bce22ad2da78c → 0xb6ded2bf6cc9e62a36cca3e17ab2b95ba022946b、関数 0x000196ed）：USDC 16.86 → USDaf（0x85e30b8b263bc64d94b827ed450f2edfee8579da）16.215 → urgentRedemption → WBTC 36,649 sats → WETH 0.011017 → USDC を返し、残り WETH 0.000225766 を 0xd90a0eaa86a9b0b4d46362106852da7dc85e6630 へ。ガス 0.000199518 ETH。**残り 約 0.000026 ETH**。
  - 0xe22eef0739c8ff3328a88dfb84e6c71cecb3797adc3bede194b5f086b93233b5（26,668,416。送り主 0xbe866376356ca42c4ae406291199c6e0feda73a0 → 0x559cedf006cd7753bdc6fcc674611c458c92ce4a、関数 0x03061e4d）：USDaf 4.547 を戻して WBTC 10,276 sats、契約に残った WETH 0.000078489、ガス 0.000027832 ETH。**残り 約 0.000051 ETH**。
- 1 回の量が 4〜16 USDaf と小さいのは、USDaf を買う池が浅く、買うほど値段が上がるため（16.86 USDC で 16.2 USDaf＝1 枚 約 1.04 ドル）。値段の係の BTC が市場より数 % 低い時だけ差が出て、2 者が続きのブロックで取り合っている。

## 結論
- 優先順 0 のふるい：(a) 直近 14 日の手残り 2 件で 約 0.00008 ETH（1 ドル未満）＝落ちる。(c) 14 日に読めた分で 2 回。**作らない**。
- 軸としては閉じる：Liquity v2 型で shutdown した枝に実のある借金は今は無い。値下がりの日に新しく shutdown した枝が出たら、その日のうちに tools/scout_batch_liquity2_shutdown.py を流す（12-06 は shutdown と同じ区間で 199.9 枚が戻された＝最初の取り分 約 4 ドル）。
- 17:52 追記：Flare の Enosys の 4 枝（0xc46e7d05…・0xb7997ecd…・0xb6cb0c53…・0x3866d5ea…、借金 計 約 142 万枚・Trove 169 個）は shutdown 0（チェーン名 flr で読み直した）。
- 未確認：Swellchain（Orki）・Scroll（Quill）は番地が分からず読めていない。Ebisu・Liquity の古い版（legacy）の registry の番地は分からず未読。
