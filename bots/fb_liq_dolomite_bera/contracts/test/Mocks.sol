// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_dolomite_bera.py 用の偽物。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;

    function mint(address a, uint256 x) external { balanceOf[a] += x; }

    function transfer(address to, uint256 x) external returns (bool) { balanceOf[msg.sender] -= x; balanceOf[to] += x; return true; }
}

struct Info { address owner; uint256 number; }
struct Wei { bool sign; uint256 value; }
struct Par { bool sign; uint128 value; }
struct AssetAmount { bool sign; uint8 denomination; uint8 ref; uint256 value; }
struct ActionArgs {
    uint8 actionType; uint256 accountId; AssetAmount amount; uint256 primaryMarketId; uint256 secondaryMarketId; address otherAddress; uint256 otherAccountId; bytes data;
}

/// DolomiteMargin の代わり。残高は符号つきの整数で持つ。
contract Margin {
    mapping(bytes32 => mapping(uint256 => int256)) bal;
    mapping(address => bool) public operator;
    address[] tokens;
    uint256[] price;
    uint256 public spread = 0.05e18;
    uint256 public ratio = 1.15e18;

    function k(Info memory a) internal pure returns (bytes32) { return keccak256(abi.encode(a.owner, a.number)); }

    function addMarket(address t, uint256 p) external { tokens.push(t); price.push(p); }

    function setPrice(uint256 m, uint256 p) external { price[m] = p; }

    function setOperator(address a) external { operator[a] = true; }

    function setBal(address o, uint256 num, uint256 m, int256 v) external { bal[k(Info(o, num))][m] = v; }

    function add(Info memory a, uint256 m, int256 v) external { require(operator[msg.sender]); bal[k(a)][m] += v; }

    function getMarketTokenAddress(uint256 m) external view returns (address) { return tokens[m]; }

    function getMarketPrice(uint256 m) external view returns (uint256) { return price[m]; }

    function getLiquidationSpreadForPair(uint256, uint256) external view returns (uint256) { return spread; }

    function getAccountWei(Info memory a, uint256 m) public view returns (Wei memory) {
        int256 v = bal[k(a)][m];
        return Wei(v >= 0, uint256(v >= 0 ? v : -v));
    }

    function getAdjustedAccountValues(Info memory a) public view returns (uint256 s, uint256 b) {
        for (uint256 m; m < tokens.length; m++) {
            Wei memory w = getAccountWei(a, m);
            if (w.sign) s += w.value * price[m];
            else b += w.value * price[m];
        }
    }

    function getAccountBalances(Info memory a) external view returns (uint256[] memory ms, address[] memory ts, Par[] memory ps, Wei[] memory ws) {
        uint256 c;
        for (uint256 m; m < tokens.length; m++) if (getAccountWei(a, m).value > 0) c++;
        (ms, ts, ps, ws) = (new uint256[](c), new address[](c), new Par[](c), new Wei[](c));
        c = 0;
        for (uint256 m; m < tokens.length; m++) {
            Wei memory w = getAccountWei(a, m);
            if (w.value > 0) {
                (ms[c], ts[c], ws[c]) = (m, tokens[m], w);
                c++;
            }
        }
    }

    /// 引き出し（残りが 0 になるまで）だけ
    function operate(Info[] memory a, ActionArgs[] memory x) external {
        require(a[0].owner == msg.sender && x[0].actionType == 1 && x[0].amount.ref == 1 && x[0].amount.value == 0 && x[0].amount.denomination == 0, "op");
        int256 v = bal[k(a[0])][x[0].primaryMarketId];
        require(v >= 0, "Undercollateralized account");
        bal[k(a[0])][x[0].primaryMarketId] = 0;
        Token(tokens[x[0].primaryMarketId]).transfer(x[0].otherAddress, uint256(v));
    }
}

struct Trader { uint8 traderType; uint256 makerAccountIndex; address trader; bytes tradeData; }
struct Maker { address owner; uint256 number; uint8 from; uint8 to; }
struct Params {
    Info solid; Info liquid; uint256[] path; uint256 input; uint256 minOutput; Trader[] traders; Maker[] makers; uint256 expiry; bool withdrawAll;
}

interface ISeller { function exchange(address a, address b, address maker, address taker, uint256 x, bytes calldata d) external returns (uint256); }

/// 売り手を呼ぶのは DolomiteMargin 本体なので、その分だけ足した Margin。
contract SellMargin is Margin {
    function moveOut(address t, address to, uint256 x) external { require(operator[msg.sender]); Token(t).transfer(to, x); }

    function sell(address seller, address maker, address taker, uint256 x, bytes calldata d) external returns (uint256 got) {
        require(operator[msg.sender]);
        got = ISeller(seller).exchange(msg.sender, address(this), maker, taker, x, d);
        AToken(maker).transferFrom(seller, address(this), got);
    }
}

/// approve・transferFrom のある通貨。
contract AToken is Token {
    mapping(address => mapping(address => uint256)) public allowance;

    function approve(address to, uint256 x) external returns (bool) { allowance[msg.sender][to] = x; return true; }

    function transferFrom(address a, address b, uint256 x) external returns (bool) {
        allowance[a][msg.sender] -= x;
        balanceOf[a] -= x;
        balanceOf[b] += x;
        return true;
    }
}

/// 代行 0x8564f36e… の代わり。浅く割れた口座の部分清算は許された人だけ、深く割れたら誰でも（本物の断り文句に合わせる）。割引の 1 割は手数料として取る。
contract Proxy {
    SellMargin m;
    uint256 public deep = 1.10e18; // 担保 ÷ 借金がこれより低ければ、誰でも
    int256 public tip; // 担保の余りを自分の口座に残す、壊れた動き

    constructor(SellMargin m_) { m = m_; }

    function setTip(int256 x) external { tip = x; }

    fallback() external {
        require(msg.sig == 0x507a5249, "sel");
        Params memory p = abi.decode(msg.data[4:], (Params));
        require(p.solid.owner == msg.sender && p.path.length == 2 && p.traders.length == 1 && p.traders[0].traderType == 0 && p.makers.length == 0 && p.expiry == 0, "args");
        (uint256 s, uint256 b) = m.getAdjustedAccountValues(p.liquid);
        require(b > 0 && s * 1e18 < b * m.ratio(), "LiquidateOrVaporizeImpl: Unliquidatable account");
        uint256 repay = m.getAccountWei(p.liquid, p.path[1]).value;
        if (p.minOutput < repay) {
            repay = p.minOutput;
            require(s * 1e18 < b * deep, "BaseLiquidatorProxy: Invalid partial liquidator");
        }
        uint256 par = repay * m.getMarketPrice(p.path[1]) / m.getMarketPrice(p.path[0]);
        uint256 bonus = par * m.spread() / 1e18;
        require(par + bonus <= m.getAccountWei(p.liquid, p.path[0]).value && p.input >= par + bonus, "held");
        uint256 got = run(p, par + bonus - bonus / 10, repay);
        m.add(p.liquid, p.path[1], int256(repay));
        m.add(p.liquid, p.path[0], -int256(par + bonus));
        m.add(p.solid, p.path[1], int256(got) - int256(repay));
        if (tip != 0) m.add(p.solid, p.path[0], tip);
    }

    function run(Params memory p, uint256 sold, uint256 repay) internal returns (uint256) {
        (address held, address debt) = (m.getMarketTokenAddress(p.path[0]), m.getMarketTokenAddress(p.path[1]));
        m.moveOut(held, p.traders[0].trader, sold);
        return m.sell(p.traders[0].trader, debt, held, sold, abi.encode(repay, p.traders[0].tradeData));
    }
}

interface ICallback { function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata d) external; }

/// v3 のプールの代わり。決めた比で交換し、深さがあれば、多く売るほど値段が下がる。
contract Pool {
    address public token0;
    address public token1;
    uint256 r01; // token0 の 1e18 → token1
    uint256 r10;
    uint256 d0; // 深さ（売る側の量）
    uint256 d1;
    bool public part; // 売り切れずに終わる、端に当たったプール

    constructor(address a, address b, uint256 rab, uint256 rba, uint256 da, uint256 db) {
        (token0, token1, r01, r10, d0, d1) = a < b ? (a, b, rab, rba, da, db) : (b, a, rba, rab, db, da);
    }

    function setPart(bool x) external { part = x; }

    function quote(address tin, uint256 x) public view returns (uint256 y) {
        (uint256 r, uint256 d) = tin == token0 ? (r01, d0) : (r10, d1);
        y = x * r / 1e18;
        if (d > 0) y = y * d / (d + x);
    }

    function swap(address to, bool zero, int256 amount, uint160 limit, bytes calldata data) external returns (int256 a, int256 b) {
        require(amount > 0 && (zero ? limit == 4295128740 : limit == 1461446703485210103287273052203988822378723970341), "limit");
        uint256 x = part ? uint256(amount) / 2 : uint256(amount);
        (address tin, address tout) = zero ? (token0, token1) : (token1, token0);
        uint256 y = quote(tin, x);
        AToken(tout).mint(to, y);
        uint256 was = AToken(tin).balanceOf(address(this));
        (a, b) = zero ? (int256(x), -int256(y)) : (-int256(y), int256(x));
        ICallback(msg.sender).uniswapV3SwapCallback(a, b, data);
        require(AToken(tin).balanceOf(address(this)) - was == x, "IIA");
    }

    function steal(address who) external { ICallback(who).uniswapV3SwapCallback(1, 0, abi.encode(token0)); }
}

contract Factory {
    mapping(bytes32 => address) p;

    function set(address a, address b, uint24 f, address x) external { p[k(a, b, f)] = x; }

    function k(address a, address b, uint24 f) internal pure returns (bytes32) { return a < b ? keccak256(abi.encode(a, b, f)) : keccak256(abi.encode(b, a, f)); }

    function getPool(address a, address b, uint24 f) external view returns (address) { return p[k(a, b, f)]; }
}

contract Quoter {
    Factory f;

    constructor(Factory f_) { f = f_; }

    function quoteExactInput(bytes memory path, uint256 x) external view returns (uint256) {
        for (uint256 o; o + 43 <= path.length; o += 23) {
            address a;
            address b;
            uint24 fee;
            assembly {
                a := shr(96, mload(add(add(path, 32), o)))
                fee := shr(232, mload(add(add(path, 52), o)))
                b := shr(96, mload(add(add(path, 55), o)))
            }
            address p = f.getPool(a, b, fee);
            require(p != address(0), "no pool");
            x = Pool(p).quote(a, x);
        }
        return x;
    }
}

contract Price {
    uint160 p;

    constructor(uint160 x) { p = x; }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) { return (p, 0, 0, 0, 0, 0, true); }
}

contract Multicall {
    struct Call { address target; bool allowFailure; bytes callData; }

    struct Result { bool success; bytes returnData; }

    function aggregate3(Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
