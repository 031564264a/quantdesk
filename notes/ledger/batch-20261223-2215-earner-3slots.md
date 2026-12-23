# 12-23 22:15 の 3 枠（earner-pc）

- **まねできる形の相手**：coverage.md では該当なし（None）。
- **盲点の契約：manta 0x2f9bb73a8e98793e26cb2f6c4ad037bdf1c6b269**（Aave 型、7 日 108 件・取り手 2 者）→ 閉じる。
  - 直近の清算の例 0xab9dc09c41c392c1f11c370d0ff53cdf2356447fab30ce9d0982acaad749cb9f は USDC・USDT 0.001181 ずつの塵。
  - 割れている大口が 1 人いる：0x38a2c38e6ebf7df2f744e0501e67673ce566e53c（担保 27,779 ドル・借金 23,373 ドル・健全度 0.9805。12-18 の単位の候補にも出ていた）。
    取れない理由：プールの中の WETH・USDC・USDT の残高が 3 つとも 0（balanceOf を読んだ）。担保を引き出せず、同じ取引で現金に戻せない。12-18 の「ERC20: transfer amount exceeds balance」の正体もこれと見られる。
- **見ていない軸：発行と償還の値段の差** → notes/coverage_axes.md（Spark の PSM3、届かない）。
- ついでに見た unichain の Compound v2 型 0xee4292eadae553957475924366621e6db73ede3a（7 日 65 件）と 0x13f3272f64e18932148a34bc4186472e1a3c4db9（16 件）：受領書 5 件で、相手 0x66faa9c8bd613061e89f894f04117012d2d05456 に残るのは UNI 0.004 枚・ETH 0.000001 枚など 1 件 数セント未満＝塵。閉じる。
