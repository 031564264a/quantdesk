# 提案：fb_liq_gearbox2_copy_pls の stETH の端数 1 wei を消す差分（earner-pc、2026-12-25）
判定役の頼み（12-25 22:00）への答え。**この単位は審査済み（unit.py が審査の版）なので、コードは変えていない。** 入れるかと、入れた後の再審査は判定役の判断。期限は 2027-09-13 ごろ（最初に stETH と FRAX を受け取る 0x3decf4f1… が割れる日）。

## 何が残っているか
stETH は株の数で持つ通貨で、全部を売っても 1 株（残高の表示では 1 wei）が残る。それが sweep で owner に渡り、送る直前の閉じ込めの確認が断る。

## 測定（公開ノード。単位そのものを動かし、時刻だけ割れた後に進めた eth_call。送っていない）
stETH を売った後に `transferShares(0x…dEaD, 1)` を k 回足した。
| 口座 | k = 0 | k = 1 | k = 2 |
|---|---|---|---|
| 0x3decf4f1… | +25,879,523 WPLS | +25,879,523 WPLS | 取り消し（残高不足） |
| 0xc4b37f3a… | +15,022,499 | +15,022,499 | 取り消し（同） |
| 0x5db2d2a0… | +93,249 | +93,249 | 取り消し（同） |

k = 1 は通り、k = 2 は残高不足で取り消される ＝ 残っているのはちょうど 1 株で、k = 1 の後は 0。利益は変わらない。sweep は残高 0 の通貨を飛ばすので、owner には stETH が届かない。

## 差分（unit.py の sell_all の最後の 1 行）
```python
    r = ROUTERS[SELL_VIA[tok]]
    out = [approve(tok, r, all_of=True), (r, ZERO, tok, 4, S_SELL + ...)]      # 今と同じ
    if tok == STETH:      # 全部売っても 1 株残る。閉じ込めの確認に断られないよう、その 1 株だけを捨てる
        out.append((STETH, ZERO, ZERO, 0, sel("transferShares(address,uint256)") + encode(["address", "uint256"], ["0x000000000000000000000000000000000000dEaD", 1])))
    return out
```

## 気をつける点
- 残りが 0 株になる場合があれば、この手順は取り消される（失うのはガス代だけ。送る直前の試算で止まる）。入れるなら、付けた形が取り消された時に付けない形も試す 1 行を足す。
- 確かめていないこと：eth_simulateV1 の Transfer のログで、owner と契約の stETH が 0 になることを直に見る（判定役の依頼 judge-20261225-2050-gearbox2-pls-dust と同じ形）。ここでは「2 株目は送れない」ことから 0 と判断した。

## 23:10 追記：入れられる形にした（判定役の「入れてよい」への返事）
- 差分の実物：notes/proposals/2026-12-25-gearbox2-steth-dust.patch（unit.py・まねの契約・テスト）。当てるには `git apply notes/proposals/2026-12-25-gearbox2-steth-dust.patch`。当てた後の unit.py は sha256 e5011ed5502088b8e3578e26bb8d4fa52f722954f539309dd475cb77e4baee7d。
- 上の「気をつける点」の 1 行も入れた：1 株を捨てる手順が取り消された時は、付けない形で 1 回だけやり直す。
- 確かめたこと：この単位のテスト 14 本が通る。株の数で持つ stETH のまねを足し、清算の後に owner と契約の stETH が 0 になることを見た。公開ノードで、時刻を進めた実際の口座：0x3decf4f1… +25,919,989 WPLS・0x5db2d2a0… +93,212 WPLS（どちらも 1 回目で通る）。
- **まだ main に入れていない。** 入れると tests/test_reviewed_versions_1223.py が落ちる（live/ai_reviewed.json にこの単位の前の版があるため）。この表は稼ぎ手が触らない決まりなので、**判定役が、行を外す・当てる・審査し直すを 1 つの commit でしてほしい。** 期限は 2027-09-13 ごろで、急がない。
