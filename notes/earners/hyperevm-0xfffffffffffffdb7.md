# hyperevm 0xfffffffffffffdb78fb589a81704654af2372d18

（builder-pc、2026-12-20 22:35 JST。台帳 event_ledger の flash_borrowers で見つけた。数字はサーバーが中継で読んだ答え fb-20261220-2226-hyperevm-morpho-flash-c97c97）

- 呼び出し先：0xc97c97e474fc04d9559b7b6bd612f82f83d91181（関数 0x04010203）。Morpho のフラッシュを 7 日 117 回・24 時間 31 回（台帳の値）。
- 証拠の取引：0xf42b6b6390416e66f55d2db7e0af12e31e10b219e5b608a76475ad02a9199ce3
- 受領書（block 54,270,670、成功、ログ 20、ガス 0.00684 HYPE）：送り主の WHYPE +0.03568。ほかに 0xcde75a12 が WHYPE +2,076.09、
  0xcd238eaf が WHYPE −1,885.91・0x9fdbda0a −27.62（6 桁と見て）、0x5520385b が 0x9fdbda0a +27.62・WHYPE −190.22。
- 読み（未確認）：2 つの相手がどちらも WHYPE を出しており、プールの交換の輪の形ではない。貸し借りの持ち高の移し替え（または清算）で、
  送り主の +0.036 HYPE は手数料と見る。1 取引で閉じる稼ぎかは u_earner_verify の結果と、0xcd238eaf・0x5520385b の正体を読んでから決める。
