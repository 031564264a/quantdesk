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
            if (bytes4(data) == SIMPLE) {
                out = simple(data, take);
            } else {
                (uint256 amount, bytes memory path) = parse(data);
                require(amount <= take, "ERC20: transfer amount exceeds balance");
                out = q.quoteExactInput(path, amount);
            }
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

    bytes4 constant SIMPLE = bytes4(keccak256("simpleSwap((address,address,uint256,uint256,uint256,address[],bytes,uint256[],uint256[],address,address,uint256,bytes,uint256,bytes16))"));

    struct S {
        address a; address b; uint256 fromAmount; uint256 toAmount; uint256 expected; address[] callees; bytes ex; uint256[] idx; uint256[] values; address ben; address partner; uint256 fee; bytes permit; uint256 deadline; bytes16 uuid;
    }

    /// パラスワップの simpleSwap の代わり：渡された呼び出しを順に本当に行い、増えた分を受け取りとする。見込み（expected）を超えた分は、本物と同じく取られる。
    function simple(bytes memory d, uint256 have) internal returns (uint256 out) {
        bytes memory body = new bytes(d.length - 4);
        for (uint256 i; i < body.length; i++) body[i] = d[i + 4];
        S memory x = abi.decode(body, (S));
        require(x.fromAmount <= have, "ERC20: transfer amount exceeds balance");
        Token(x.a).mint(address(this), x.fromAmount);
        uint256 was = Token(x.b).balanceOf(address(this));
        for (uint256 i; i < x.callees.length; i++) {
            bytes memory c = new bytes(x.idx[i + 1] - x.idx[i]);
            for (uint256 j; j < c.length; j++) c[j] = x.ex[x.idx[i] + j];
            (bool ok, bytes memory why) = x.callees[i].call{value: x.values[i]}(c);
            if (!ok) assembly { revert(add(why, 32), mload(why)) }
        }
        require(Token(x.a).balanceOf(address(this)) == 0, "left in augustus");
        out = Token(x.b).balanceOf(address(this)) - was;
        if (out > x.expected) out = x.expected;
    }

    struct D {
        address a; address b; address e; uint256 fromAmount; uint256 toAmount; uint256 expected; uint256 fee; uint256 deadline; address partner; bool ap; address ben; bytes path; bytes permit; bytes16 uuid;
    }
}

struct Key { address currency; uint24 fee; int24 tick; address hooks; bytes data; }
struct V4Q { address currency; Key[] path; uint128 amount; }
struct V4In { address currency; Key[] path; uint128 amount; uint128 min; }

/// v2・v3・v4 の見積もりの代わり。決めた比で計算し、深さがあれば、多く売るほど値段が下がる（v3 は手数料 500 だけ、v4 は native の道だけ置く）。
contract Quoter {
    mapping(bytes32 => uint256) rate;
    mapping(bytes32 => uint256) depth;

    function set(address a, address b, uint256 r) external { rate[keccak256(abi.encodePacked(a, uint24(500), b))] = r; }

    function setPool(bytes32 k, uint256 r, uint256 d) public { (rate[k], depth[k]) = (r, d); }

    function setV3(address a, address b, uint256 r, uint256 d) external { setPool(keccak256(abi.encodePacked(a, uint24(500), b)), r, d); }

    function setV2(address a, address b, uint256 r, uint256 d) external { setPool(keccak256(abi.encode(a, b)), r, d); }

    function setV4(address a, address b, uint256 r, uint256 d) external { setPool(keccak256(abi.encode("v4", a, b)), r, d); }

    function out(bytes32 k, uint256 x) internal view returns (uint256) {
        require(rate[k] > 0, "no pool");
        uint256 y = x * rate[k] / 1e18;
        return depth[k] == 0 ? y : y * depth[k] / (depth[k] + x);
    }

    function quoteExactInput(bytes memory path, uint256 x) external view returns (uint256) { return out(keccak256(path), x); }

    function getAmountsOut(uint256 x, address[] memory p) external view returns (uint256[] memory r) {
        r = new uint256[](p.length);
        r[0] = x;
        for (uint256 i = 1; i < p.length; i++) r[i] = out(keccak256(abi.encode(p[i - 1], p[i])), r[i - 1]);
    }

    function quoteExactInput(V4Q memory q) external view returns (uint256 x, uint256) {
        address c = q.currency;
        x = q.amount;
        for (uint256 i; i < q.path.length; i++) {
            require(q.path[i].hooks == address(0) && q.path[i].fee == 3000 && q.path[i].tick == 60, "no pool");
            x = out(keccak256(abi.encode("v4", c, q.path[i].currency)), x);
            c = q.path[i].currency;
        }
    }
}

/// Universal Router の代わり。自分の手元の通貨だけを使う（payerIsUser は false だけ）。足りなければ残高の引き算で取り消す。
contract URouter {
    Quoter q;
    address weth;
    uint256 native;

    constructor(Quoter q_, address w) { (q, weth) = (q_, w); }

    function burn(address t, uint256 x) internal { Token(t).transfer(address(0xdead), x); }

    function to(address a) internal view returns (address) { return a == address(2) ? address(this) : a; }

    function execute(bytes calldata cmds, bytes[] calldata inputs, uint256 deadline) external payable {
        require(deadline >= block.timestamp && cmds.length == inputs.length, "args");
        for (uint256 i; i < cmds.length; i++) {
            bytes1 c = cmds[i];
            if (c == 0x00) {
                (address r, uint256 x,, bytes memory path, bool user) = abi.decode(inputs[i], (address, uint256, uint256, bytes, bool));
                require(!user);
                (address a, address b) = ends(path);
                if (x == 1 << 255) x = Token(a).balanceOf(address(this));
                burn(a, x);
                Token(b).mint(to(r), q.quoteExactInput(path, x));
            } else if (c == 0x08) {
                (address r, uint256 x,, address[] memory p, bool user) = abi.decode(inputs[i], (address, uint256, uint256, address[], bool));
                require(!user);
                burn(p[0], x);
                Token(p[p.length - 1]).mint(to(r), q.getAmountsOut(x, p)[p.length - 1]);
            } else if (c == 0x10) {
                v4(inputs[i]);
            } else if (c == 0x0b) {
                (address r, uint256 x) = abi.decode(inputs[i], (address, uint256));
                require(x == 1 << 255);
                Token(weth).mint(to(r), native);
                native = 0;
            } else revert("cmd");
        }
    }

    function v4(bytes calldata input) internal {
        (bytes memory acts, bytes[] memory p) = abi.decode(input, (bytes, bytes[]));
        require(keccak256(acts) == keccak256(hex"0b070e"), "acts");
        (address c, uint256 x, bool user) = abi.decode(p[0], (address, uint256, bool));
        V4In memory s = abi.decode(p[1], (V4In));
        (address end, address r, uint256 all) = abi.decode(p[2], (address, address, uint256));
        require(!user && all == 0 && c == s.currency && x == s.amount && end == s.path[s.path.length - 1].currency, "v4");
        burn(c, x);
        (uint256 got,) = q.quoteExactInput(V4Q(s.currency, s.path, s.amount));
        if (end == address(0)) { require(to(r) == address(this)); native += got; } else Token(end).mint(to(r), got);
    }

    function ends(bytes memory p) internal pure returns (address a, address b) {
        uint256 n = p.length;
        assembly {
            a := shr(96, mload(add(p, 32)))
            b := shr(96, mload(add(add(p, 32), sub(n, 20))))
        }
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
