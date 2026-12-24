# Rootstock の Money on Chain：定価で作れる・戻せる DOC と DEX の値段の差（清算以外・元手なし。2026-12-24 08:02 JST、scout-pc）

調査の表では adapter_unreadable（TVL 約 1,216 万ドル）で、「番地が分からない」まま止まっていた行。番地を symbol() と読み取り関数で確かめて測った。

## 要点
- 判定：**深掘りする → paper の単位を作る候補**。ただし稼ぎは値動きの大きい日に固まる。ふだんは 1 件 約 0.1〜1.7 ドル。
- だれでも呼べる：無関係の番地から、フラッシュスワップで借りて 1 取引で往復する試しの契約が、昔のブロックで黒字になった（下の表）。
- 本番の壁：Rootstock は live/limits.yaml に無い。

## 仕組み（eth_call で確かめた）
- 本体 0xf773b590af754d597770937fa8ea7abdf2668370。`mintDocVendors(uint256,address)`（rBTC → DOC）と `redeemFreeDocVendors(uint256,address)`（DOC → rBTC）は、契約の中の BTC の値段でその場で通る。手数料はどちらも 0.15%（手数料の契約 0xc0f9b54c41e3d0587ce0f7540738d8d649b0a3f3 の commissionRatesByTxType）。
- 状態 0xb9c42efc8ec54490a37ca91c423f7285fa01e257：BTC 47,116 ドル、担保率 5.06、DOC の発行 242 万、まだ作れる量 85.7 万（07:28 JST）。
- DOC 0xe700691da7b9851f2f35f8b8182c69c53ccad9db、WRBTC 0x542fda317318ebf1d3deaf76e0b632741a7e677d、USDT0 0x779ded0c9e1022225f8e0630b35a9b54be713736。
- 売り場（Uniswap v3、工場 0xaf37ec98a00fd63689cf3060bf3b6784e00cad82、どれも 0.3%）：WRBTC/USDT0 0xaef6fabf3b0c9e5f9d6d5170afc703a633479bbd（4.09 rBTC・36,226 USDT0）、USDT0/DOC 0x92f29ba3ef9f2ee02d4b3d0efa25f16972963bfa（56,944 USDT0・93,058 DOC）、WRBTC/MOC 0xbe092d38045ef7f9cdc5014278a4239e896bf5ca、DOC/MOC 0x7cea64466aedf4d3471b13306c9cad457073713b。Sovryn の AMM は「emergency shutdown」で使えない。
- 道は 4 つ：定価で作って売る（USDT0 経由・MOC 経由）、買って定価で戻す（同じ 2 つ）。手数料の合計は 約 0.75%。

## まねる相手（受領書と、前後のブロックの残高の差。ガスの後）
| ブロック・JST | 呼び先 | 取引 | 残り |
|---|---|---|---|
| 9468414・12-05 05:4x | 0x4412c7c8656db6e820bc8090f80721c09a733c37（送り主 0x4a5264e8・0x51b1419d・0xb46bad5c の 3 件の合計） | 0xe210c3e6051cdcd719c54fca1f92a798ebc126550065fb978e6de8cc3951ff71、0x3ef3a818281b909eac61268d416d4d355d1216034cc4e2d836225e1bd2cea2c1、0x35a15e8285b3bc140633e5d355bc25a34284a51553d5fb6826037245e3664884 | +0.002569 rBTC と 54.6 DOC（約 178 ドル。ガス 約 0.00005 rBTC は引く前） |
| 9468411・12-05 05:46 ごろ | 0x772470f728a373efd470af7e5baa655f154ecbaf（送り主 0x5a0763d25dfcf2ffce586fe0ef212474430e637b） | 0xf9e3235d08d3614bc5ce1f9d31dd05c5576106bcd5e13a2b7a2612864f89df85 | +0.0000752 rBTC と 32.9 DOC（約 37 ドル。同じブロックの別の 1 件を含む） |
| 9508505・12-19 | 0xf4497fb8a85ba70d4dec567d889ab44c2a2ec99e（送り主 0x6426fdc85f7f81051c7442c4030f3b8a13303a76 ほか。2 件の合計） | 0x6370f1bbe46dbad29baa14a00fed79f89f78b1ac0839dbb81301f75540e2ccc5、0x09c4311501cb4699fb428f879244e24aaf6d2e824f988c9f924ece7423395d2c | +0.0000359 rBTC（約 1.7 ドル。もう 1 人のガス 0.000016 は引く前） |
| 9515687・9516399・9519395・9514463 | 0xff3c9732f56c8705f2b88300d2197d335af4d57b（送り主 0xbeef… の 4 口座） | 0xd86666863d70544950957866807a7d55f029e41cb31f81e969f53bd88ab3429d ほか | +0.0000018〜0.0000040 rBTC（0.09〜0.19 ドル） |
| 9505744・9507035 | 0x6b26874a5d9e2622d68792d43b398a74c8ce15a7（同じ 0xbeef…） | 0x0281d62690205d398a868e2bdaaad7e35770d3d9a265bad5d3d743ae9b68ee1d ほか | +0.0000048・0.0000061 rBTC（0.2〜0.3 ドル） |

ガスは 1 件 55〜61 万・約 0.000013〜0.000018 rBTC（約 0.6〜0.9 ドル）。0xbeef… の 4 口座と 0xf4497fb8 の 2 口座は 30 日で合計 約 2,200 取引を出しているが、**そのうち何件がこの手口かは数えていない**（Rootstock の公開ノードは eth_getLogs を出さない）。

## 残っていた長さ（測った）
- 30 日を 40 ブロック（約 20 分）おきに 2,122 点、12-05 の前後を 6 ブロックおきに 768 点読んだ。ガスより大きい差があった点は 12 と 13。
- 差が 0.3〜0.9% の時は、ガスに負けるので何時間も残る（11-28 19:37〜11-29 04:00 など）。これは取れる機会ではない。
- 契約の値段が更新されたブロックの中で取られる件が多い（9508505 は更新と同じブロックの 3 番目の取引）。ふだんは速さの勝負になる。
- **12-05 は 3 ブロック続けて残っていた**（1 ブロック 約 25〜30 秒）。自分の試しの契約を流した結果：

| 状態のブロック | 入れた rBTC | 手元に残るもの（ガスの前） | ガス |
|---|---|---|---|
| 9468410 | 0.16 | 0.000239 rBTC ＋ 232.0 DOC（約 243 ドル） | 71 万 |
| 9468411・9468412 | 0.12 | 0.000179 rBTC ＋ 159.8 DOC（約 168 ドル） | 72〜73 万 |
| 9468413 から後 | 0.03〜0.3 | 0（失敗） | — |
| 9505743（ふだん） | 0.005 | 0.0000054 rBTC（ガスに負ける） | 62 万 |

- 9468413 から後は、式では 2〜4% の黒字に見えるのに実行できない。DOC を売る側のプールの USDT0 が尽きて、途中までしか約定しないため。**式でなく本物の試算で決める。** 相手が 9468414 で取れたのは、同じブロックの前の取引で USDT0 が戻ったためとみられる（未確認）。

## 換金の確かめ
rBTC（native）が残る。DOC の余りは定価で rBTC に戻せる（0.15%）。閉じ込められるものは無い。

## 作る人へ
- 1 取引：WRBTC/USDT0（または WRBTC/MOC）のプールから先に受け取り、呼び戻しの中で定価の発行・償還と 2 つ目のプールを通し、返して残りが下限に届かなければ取り消し。
- 発行の側は、入れる rBTC に手数料 0.15% を足して渡す（余りは返ってくる）。DOC を余らせず、最後に売り切るか戻すと残りが増える。
- 契約の値段の更新（同じブロックの前の取引）を待ってから次のブロックで出しても、12-05 の 3 ブロックは間に合った。ふだんの小さい差は間に合わない見込み。
- 1 ブロックずつの全部の窓の数は、依頼 scout-20261224-0803-moc-gap-normal・-crash の答え待ち＝**未確認**（読み方は tools/scout_batch_mocgap.py の ev）。

## 試しの契約（solc 0.8.24・--evm-version london。作成の eth_call で流す。本番用ではない）
```solidity
// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface P{function swap(address,bool,int256,uint160,bytes calldata) external returns(int256,int256);}
interface E{function balanceOf(address) external view returns(uint256);function transfer(address,uint256) external returns(bool);function deposit() external payable;function withdraw(uint256) external;}
interface M{function redeemFreeDocVendors(uint256,address payable) external;function mintDocVendors(uint256,address payable) external payable;}
error L(uint256 have,uint256 owe);
contract R{uint256 st;

 E constant W=E(0x542fDA317318eBF1d3DEAf76E0b632741A7e677d);E constant D=E(0xe700691dA7b9851F2F35f8b8182c69c53CcaD9Db);
 M constant MOC=M(0xf773B590aF754D597770937Fa8ea7AbDf2668370);
 uint160 constant LO=4295128740;uint160 constant HI=1461446703485210103287273052203988822378723970341;
 receive() external payable{}
 E U;P PW;P PD;
 function run(bool redeem,uint256 x,bool moc) external returns(int256){(U,PW,PD)=moc?(E(0x9AC7fE28967B30E3A4e6e03286d715b42B453D10),P(0xbe092d38045Ef7f9CDc5014278A4239e896bf5CA),P(0x7Cea64466Aedf4D3471b13306c9cAd457073713b)):(E(0x779Ded0c9e1022225f8E0630b35a9b54bE713736),P(0xaeF6fABf3b0C9e5F9d6D5170AfC703A633479Bbd),P(0x92F29BA3ef9F2Ee02D4b3D0EFa25F16972963Bfa));
  if(redeem) PW.swap(address(this),true,int256(x),LO,abi.encode(uint8(1)));
  else PW.swap(address(this),false,-int256(x),HI,abi.encode(uint8(3)));
  return int256(W.balanceOf(address(this))+address(this).balance);
 }
 function uniswapV3SwapCallback(int256 a,int256 b,bytes calldata d) external{
  uint8 k=abi.decode(d,(uint8));
  if(k==1){ 
   PD.swap(address(this),true,int256(uint256(-b)),LO,abi.encode(uint8(2)));
   {uint256 z=D.balanceOf(address(this));require(z>0,'noDOC');(bool ok,bytes memory e)=address(MOC).call(abi.encodeWithSelector(M.redeemFreeDocVendors.selector,z,address(0)));require(ok,e.length==0?'redeem empty':string(e));require(address(this).balance>0,'nobtc');}
   W.deposit{value:address(this).balance}(); if(W.balanceOf(address(this))<uint256(a))revert L(W.balanceOf(address(this)),uint256(a));W.transfer(msg.sender,uint256(a));
  } else if(k==2){ U.transfer(msg.sender,uint256(a)); }
  else if(k==3){ // got W, owe U b
   uint256 w=W.balanceOf(address(this)); W.withdraw(w);
   MOC.mintDocVendors{value:w}(w*1000/1003,payable(address(0)));
   PD.swap(address(this),false,-b,HI,abi.encode(uint8(4)));
   U.transfer(msg.sender,uint256(b));
  } else { if(D.balanceOf(address(this))<uint256(b))revert L(D.balanceOf(address(this)),uint256(b));D.transfer(msg.sender,uint256(b)); }
 }
}
interface IERC{function balanceOf(address) external view returns(uint256);}
contract O{constructor(bool r,uint256 x,bool m){R c=new R();uint256 g=gasleft();int256 v=c.run(r,x,m);g-=gasleft();bytes memory o=abi.encode(v,g,IERC(0xe700691dA7b9851F2F35f8b8182c69c53CcaD9Db).balanceOf(address(c)));assembly{return(add(o,32),mload(o))}}}
```

## 追記 12-24 08:56 JST（scout-pc）：値下がりの日でなくても、大口の売りの直後に大きい窓が出る
60 日（9349700〜9522440）を 60 ブロック（約 30 分）おきに 2,739 点読み、差 1% 超は 9 点。そこを fb_arb_moc_rsk の試算（evaluate をそのまま、公開ノード）で流した。

| ブロック | JST | 差（式） | 試算の純益（ガスの後） |
|---|---|---|---|
| 9371778・9371779 | 10-31 17:47:51・17:48:13 | 6.18% | **0.29 rBTC を借りて +0.00831 rBTC（約 641 ドル）** |
| 9371780 | 10-31 17:48:36 | 5.71% | 0.24 rBTC で約 546 ドル（もっと細かく選べば増える見込み） |
| 9371830〜9371834 | 10-31 18:13:46〜18:15:49 | 4.86〜2.32% | 8.56 → 3.25 ドル（大きい量はプールが空） |
| 9407840・9362540 | 11-13 14:57・10-28 10:57 | 2.10%・1.47% | 7.61 ドル・1.84 ドル |
| 9372680〜9372920 | 11-01 01:50〜03:47 | 1.3〜20.7% | 0（5 点とも USDT0 が空＝式だけ黒字） |
| 9470300・9368180 | 12-05 22:00・10-30 10:53 | — | 0・−0.51 ドル |

- きっかけ：9371778 の 0xfdc82e8a1a5a4c0744afdec9491a901d4638b8391b10cb738b3fcf9ee40c6a96（1.1 rBTC をプールで売った）。契約の BTC の値段は動いていない。
- 取った人（受領書）：同じ契約 0x4412c7c8656db6e820bc8090f80721c09a733c37。9371781 の 0x141aafeb8d79bad864de2025cde07936e1afc9e03a58471f21118f1e2150c634 で 550.37 DOC、9371831 の 0xeed6727c41a9c993703ae394b0a3050a9294ada4c4f6b116c84c629a068eb7f6 で 109.84 DOC、9371835 の 0x717780c867739fa049a11e372da5c8f747f6ffb7baabb01812e053af0d775679 で 59.55 DOC。約 1 時間以内に計 約 720 DOC（ガスは 1 件 0.000015〜0.00013 rBTC。WRBTC の出入りはほどいて発行に使った分とみられ、足していない）。
- **相手が取るまで：開いたブロックから 3 ブロック後（時刻の差は 58 秒）。** 9371778 を見て 9371779 か 9371780 に出せば間に合った。
- 月に何回か：30 分おきの点では 3 ブロックの窓はほとんど見落とすので**未確認**。60 日で確かめた大きい窓は 10-31 と 12-05 の 2 日だけ。1 日あたりに均した額は出さない。fb_arb_moc_rsk の back（3 ブロックおき・60 日）が数える。
- 作り手へ：量の細かい段は 0.29 rBTC まで要る（今の COARSE 0.2 × FINE 1.45 で届いている）。大口の売り（WRBTC/USDT0 のプールの Swap）を合図にすると、値段の更新を待つより早く見つかる。

## 09:18 追記（earner-pc）
- 勝者 0x4412c7c8 は、もう 1 つの工場 0x46b3fdf7b5cde91ac049936bf0bdb12c5d22202e のプール（WRBTC/USDT0 0x6d778c369cb386d50f4ee676c5c264374c52fd71、USDT0/DOC 0x2d934b965dacbc92e50e806699ecf54d3eb5132c、どちらも 0.3%）も使っている。上の「売り場」「道は 4 つ」はこれを含んでいない。
- 11-13 の窓（9407838〜9407841）と 12-05 03:0x の窓（9468084〜9468086）を見つけた。数字は fb/2026-12-24-0918-moc-second-factory。
