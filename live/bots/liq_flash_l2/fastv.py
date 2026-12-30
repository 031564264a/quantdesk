"""KMS の署名 (r, s) に付ける v（曲線の点 R の y の奇偶）を、公開鍵の表から速く決める。鍵や秘密は扱わない（公開鍵だけ）。
12-30：eth_keys の復元は coincurve が無いと 1 回 約 10 ミリ秒（最大 2 回）で、同時に署名しても 1 本ずつになる。これは 1 本 約 0.7 ミリ秒（表を作るのは 1 回だけ、約 50 ミリ秒）。
R ＝ (z/s)·G ＋ (r/s)·Q を計算し、x が r と一致したときだけ y の奇偶を返す。一致しなければ ValueError（呼ぶ側が今までの方法に戻る）。"""
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
P = 2 ** 256 - 2 ** 32 - 977
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def add(p, q):
    """p（ヤコビ座標。None は無限遠点）＋ q（ふつうの座標）。同じ x になったら ValueError（表と署名の値からは、まず起きない）。"""
    if p is None:
        return (*q, 1)
    x, y, z = p
    zz = z * z % P
    h = (q[0] * zz - x) % P
    if h == 0:
        raise ValueError("同じ点")
    r, hh = (q[1] * zz * z - y) % P, h * h % P
    hhh, v = h * hh % P, x * hh % P
    a = (r * r - hhh - 2 * v) % P
    return a, (r * (v - a) - y * hhh) % P, z * h % P


def table(pt):
    """pt × 1〜15 × 16 の 0〜63 乗（ふつうの座標）。"""
    def line(a, b, m):
        x = (m * m - a[0] - b[0]) % P
        return x, (m * (a[0] - x) - a[1]) % P

    def twice(a):
        return line(a, a, 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P)
    out = []
    for _ in range(64):
        row = [pt, twice(pt)]
        while len(row) < 15:
            row.append(line(row[-1], pt, (pt[1] - row[-1][1]) * pow(pt[0] - row[-1][0], -1, P) % P))
        out.append(row)
        pt = twice(row[7])
    return out


class FastV:
    def __init__(self, pub):
        self.tables = table(G), table((int.from_bytes(pub[:32], "big"), int.from_bytes(pub[32:64], "big")))

    def __call__(self, digest, r, s):
        w, p = pow(s, -1, N), None
        for rows, k in zip(self.tables, (int.from_bytes(digest, "big") * w % N, r * w % N)):
            for row in rows:
                if k & 15:
                    p = add(p, row[(k & 15) - 1])
                k >>= 4
        zi = pow(p[2], -1, P)
        if p[0] * zi * zi % P % N != r:
            raise ValueError("署名が公開鍵と合わない")
        return p[1] * zi * zi * zi % P & 1
