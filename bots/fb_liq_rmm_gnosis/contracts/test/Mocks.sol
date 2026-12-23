// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_rmm_gnosis.py 用の偽物。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address a, uint256 x) external { balanceOf[a] += x; }

    function burn(address a, uint256 x) external { balanceOf[a] -= x; }

    function approve(address s, uint256 x) external returns (bool) { allowance[msg.sender][s] = x; return true; }

    function transfer(address to, uint256 x) external returns (bool) { balanceOf[msg.sender] -= x; balanceOf[to] += x; return true; }

    function transferFrom(address f, address to, uint256 x) external returns (bool) {
        allowance[f][msg.sender] -= x;
        balanceOf[f] -= x;
        balanceOf[to] += x;
        return true;
    }

    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
}

interface ICb {
    function receiveFlashLoan(address[] calldata, uint256[] calldata, uint256[] calldata, bytes calldata) external;
}

/// Balancer v2 の Vault。fee は 1 万分のいくつ（ふだんは 0）。
contract Vault {
    uint256 public fee;

    function setFee(uint256 f) external { fee = f; }

    function flashLoan(address to, address[] calldata t, uint256[] calldata x, bytes calldata d) external {
        uint256 b = Token(t[0]).balanceOf(address(this));
        uint256[] memory f = new uint256[](1);
        f[0] = x[0] * fee / 10000;
        Token(t[0]).transfer(to, x[0]);
        ICb(to).receiveFlashLoan(t, x, f, d);
        require(Token(t[0]).balanceOf(address(this)) >= b + f[0], "BAL#515");
    }
}

/// Uniswap v2 型。手数料を引いた後で x*y=k を確かめる（本物と同じ順）。
contract V2 {
    address public token0;
    address public token1;
    uint256 public r0;
    uint256 public r1;
    uint256 public constant FEE = 30;

    constructor(address a, address b) { (token0, token1) = (a, b); }

    function sync() public { (r0, r1) = (Token(token0).balanceOf(address(this)), Token(token1).balanceOf(address(this))); }

    function getReserves() external view returns (uint256, uint256, uint256) { return (r0, r1, block.timestamp); }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        require(o0 < r0 && o1 < r1);
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - i0 * 3) * (b1 * 1000 - i1 * 3) >= r0 * r1 * 1e6, "K");
        sync();
    }
}

contract Factory {
    mapping(address => mapping(address => address)) public getPair;

    function set(address a, address b, address p) external { (getPair[a][b], getPair[b][a]) = (p, p); }
}

/// 0 番 WXDAI（18 桁）・1 番 USDC（6 桁）を 1 対 1 で替える。cost は 100 万分のいくつ。
contract Curve {
    Token public x;
    Token public y;
    uint256 public cost;

    constructor(Token a, Token b) { (x, y) = (a, b); }

    function setCost(uint256 c) external { cost = c; }

    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256 dy) {
        require(i != j);
        dy = (i == 0 ? dx / 1e12 : dx * 1e12) * (1e6 - cost) / 1e6;
        require(dy >= minDy);
        (i == 0 ? x : y).transferFrom(msg.sender, address(this), dx);
        (i == 0 ? y : x).transfer(msg.sender, dy);
    }
}

/// YAM の板。値段は売る通貨 1 枚あたりの USDC（6 桁）。値段が変わっていれば取り消す。
contract Yam {
    struct O { address offerToken; address buyerToken; address seller; address buyer; uint256 price; uint256 amount; }
    mapping(uint256 => O) public showOffer;
    mapping(uint256 => uint256) public unit;

    function set(uint256 id, address a, address b, address buyer, uint256 price, uint256 amount, uint256 u) external {
        showOffer[id] = O(a, b, address(0x5E11), buyer, price, amount);
        unit[id] = u;
    }

    function buy(uint256 id, uint256 price, uint256 amount) external {
        O storage o = showOffer[id];
        require(o.price == price && o.amount >= amount && o.buyer == address(0), "offer");
        o.amount -= amount;
        Token(o.buyerToken).transferFrom(msg.sender, address(this), price * amount / unit[id]);
        Token(o.offerToken).transfer(msg.sender, amount);
    }
}

/// RMM の Pool ＋ 値段の表。手元の流動性までしか引き出せない（ふだんは空）。
contract Lending {
    mapping(address => Token) public aToken;
    mapping(address => uint256) public getAssetPrice;
    mapping(address => uint256) public hf;
    mapping(address => uint256) public getReserveNormalizedIncome;

    function set(address t, Token a, uint256 price) external { (aToken[t], getAssetPrice[t]) = (a, price); getReserveNormalizedIncome[t] = 1e27; }

    function setIndex(address t, uint256 i) external { getReserveNormalizedIncome[t] = i; }

    function setHf(address u, uint256 h) external { hf[u] = h; }

    function getUserAccountData(address u) external view returns (uint256, uint256, uint256, uint256, uint256, uint256) {
        return (0, 0, 0, 7000, 0, hf[u]);
    }

    function withdraw(address t, uint256 x, address to) external returns (uint256) {
        Token a = aToken[t];
        if (x == type(uint256).max) x = a.balanceOf(msg.sender);
        a.burn(msg.sender, x);
        require(Token(t).balanceOf(address(this)) >= x, "no liquidity");
        Token(t).transfer(to, x);
        return x;
    }
}

/// 清算の係。番地の昇順でない・量の合計が受け取る額に届かない・割れていないときは取り消す（12-23 に本物で確かめた決まり）。
contract Helper {
    Lending public lending;
    Token public aRtw;
    address[] public list;
    mapping(address => uint256) public price;
    mapping(address => mapping(address => uint256)) public held;

    constructor(Lending l, Token a) { (lending, aRtw) = (l, a); }

    function add(address t, uint256 p) external { list.push(t); price[t] = p; }

    function give(address u, address t, uint256 x) external { held[u][t] = x; }

    function getAllTokenBalancesOfUser(address u) external view returns (address[] memory, uint256[] memory x) {
        x = new uint256[](list.length);
        for (uint256 i = 0; i < list.length; i++) x[i] = held[u][list[i]];
        return (list, x);
    }

    fallback(bytes calldata d) external returns (bytes memory) {
        if (msg.sig == 0x4aeff5e2) return abi.encode(list);
        if (msg.sig == 0xc59670d7) return abi.encode(price[abi.decode(d[4:], (address))]);
        require(msg.sig == 0x1dfca0e8);
        (address[] memory t, uint256[] memory x, address debt, address user, uint256 cover, bool raw) =
            abi.decode(d[4:], (address[], uint256[], address, address, uint256, bool));
        require(!raw && lending.hf(user) < 1e18, "healthy");
        Token(debt).transferFrom(msg.sender, address(lending), cover);
        uint256 seized = cover * 1e18 / (10 ** dec[debt]) * 11 * lending.getAssetPrice(debt) / 1e9;
        uint256 left = seized;
        for (uint256 i = 0; i < t.length; i++) {
            require(i == 0 || t[i] > t[i - 1], "order");
            uint256 v = x[i] * price[t[i]] / 1e8;
            if (v > left) (v, x[i]) = (left, left * 1e8 / price[t[i]]);
            held[user][t[i]] -= x[i];
            left -= v;
        }
        require(left == 0, "sum");
        aRtw.mint(msg.sender, seized);
        return "";
    }

    mapping(address => uint256) public dec;

    function setDec(address t, uint256 d) external { dec[t] = d; }

    /// 不動産トークンを宛先へ直接送る。預かり証は、残りより多くは引かない。
    function withdraw(address t, uint256 x, address to) external returns (uint256 v) {
        v = x * price[t] / 1e8;
        uint256 b = aRtw.balanceOf(msg.sender);
        require(v <= b + price[t] / 1e8, "too much");
        if (v > b) v = b;
        aRtw.burn(msg.sender, v);
        Token(t).mint(to, x);
    }
}

contract Multicall {
    struct Call { address target; bool allowFailure; bytes callData; }
    struct Result { bool success; bytes returnData; }

    function aggregate3(Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
