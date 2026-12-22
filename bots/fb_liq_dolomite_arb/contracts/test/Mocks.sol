// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_dolomite_arb.py 用の偽物。本番では使わない。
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

interface IQuote { function quoteExactInput(bytes memory path, uint256 x) external view returns (uint256); }

/// 清算の代行の代わり。断り文句と、担保が足りないときに引き受ける借金を減らす形を本物に合わせる。
contract Proxy {
    Margin m;
    IQuote q;
    int256 public tip; // 担保の余りを自分の口座に残す、壊れた動き

    constructor(Margin m_, IQuote q_) { (m, q) = (m_, q_); }

    function setTip(int256 x) external { tip = x; }

    fallback() external {
        require(msg.sig == 0x596e0346, "sel");
        (Info memory me, Info memory bad, uint256 owed, uint256 held,, bytes memory data) = abi.decode(msg.data[4:], (Info, Info, uint256, uint256, uint256, bytes));
        require(me.owner == msg.sender, "Sender not operator");
        (uint256 s, uint256 b) = m.getAdjustedAccountValues(bad);
        require(b > 0 && s * 1e18 < b * m.ratio(), "LiquidateOrVaporizeImpl: Unliquidatable account");
        uint256 debt = m.getAccountWei(bad, owed).value;
        uint256 have = m.getAccountWei(bad, held).value;
        uint256 p = m.getMarketPrice(owed) * (1e18 + m.spread()) / 1e18;
        uint256 take = debt * p / m.getMarketPrice(held);
        if (take > have) (take, debt) = (have, have * m.getMarketPrice(held) / p);
        uint256 out;
        if (data.length > 0) {
            (uint256 amount, bytes memory path) = parse(data);
            require(amount <= take, "ERC20: transfer amount exceeds balance");
            out = q.quoteExactInput(path, amount);
        }
        require(out >= debt, "ParaswapTraderProxyWithBackup: insufficient output amount");
        m.add(bad, owed, int256(debt));
        m.add(bad, held, -int256(take));
        m.add(me, owed, int256(out - debt));
        if (tip != 0) m.add(me, held, tip);
    }

    function parse(bytes memory d) internal pure returns (uint256 amount, bytes memory path) {
        bytes memory body = new bytes(d.length - 4);
        for (uint256 i; i < body.length; i++) body[i] = d[i + 4];
        D memory x = abi.decode(body, (D));
        return (x.fromAmount, x.path);
    }

    struct D {
        address a; address b; address e; uint256 fromAmount; uint256 toAmount; uint256 expected; uint256 fee; uint256 deadline; address partner; bool ap; address ben; bytes path; bytes permit; bytes16 uuid;
    }
}

/// QuoterV2 の代わり。1 段の道だけ、決めた比で計算する（手数料 500 の道だけある）。
contract Quoter {
    mapping(bytes32 => uint256) rate;

    function set(address a, address b, uint256 r) external { rate[keccak256(abi.encodePacked(a, uint24(500), b))] = r; }

    function quoteExactInput(bytes memory path, uint256 x) external view returns (uint256) {
        uint256 r = rate[keccak256(path)];
        require(r > 0, "no pool");
        return x * r / 1e18;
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
