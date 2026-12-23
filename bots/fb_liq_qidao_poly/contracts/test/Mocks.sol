// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_qidao_poly.py 用の偽物。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address a, uint256 x) public { balanceOf[a] += x; }

    function approve(address s, uint256 x) external returns (bool) { allowance[msg.sender][s] = x; return true; }

    function transfer(address to, uint256 x) external returns (bool) { balanceOf[msg.sender] -= x; balanceOf[to] += x; return true; }

    function transferFrom(address f, address to, uint256 x) external returns (bool) {
        allowance[f][msg.sender] -= x;
        balanceOf[f] -= x;
        balanceOf[to] += x;
        return true;
    }
}

/// 包まれた担保。leave で中身の 99% が出る（本物の手数料と同じ向き）
contract Wrapped is Token {
    Token public under;

    constructor(Token t) { under = t; }

    function leave(uint256 x) external { balanceOf[msg.sender] -= x; under.transfer(msg.sender, x * 99 / 100); }
}

interface ICb {
    function receiveFlashLoan(address[] calldata, uint256[] calldata, uint256[] calldata, bytes calldata) external;
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
    function algebraSwapCallback(int256, int256, bytes calldata) external;
}

/// Balancer の金庫。返済は送り返した残高で確かめる（承認では引き取らない）
contract Balancer {
    uint256 public fee; // 1 万分のいくつ。本物は 0

    function setFee(uint256 x) external { fee = x; }

    function flashLoan(address to, address[] calldata t, uint256[] calldata x, bytes calldata d) external {
        uint256[] memory f = new uint256[](1);
        f[0] = x[0] * fee / 10000;
        uint256 b0 = Token(t[0]).balanceOf(address(this));
        Token(t[0]).transfer(to, x[0]);
        ICb(to).receiveFlashLoan(t, x, f, d);
        require(Token(t[0]).balanceOf(address(this)) >= b0 + f[0], "BAL#602");
    }

    // 誰かが勝手にコールバックを呼ぶ形
    function poke(address bot, bytes calldata d) external {
        address[] memory t = new address[](1);
        uint256[] memory x = new uint256[](1);
        ICb(bot).receiveFlashLoan(t, x, x, d);
    }
}

/// 決まった比で替える v3 型のプール。outPerIn は 1e18 が 1 倍（最小単位どうし）。depth を決めると、売るほど値段が下がる。
contract Pool {
    address public token0;
    address public token1;
    mapping(address => uint256) public rate;
    mapping(address => uint256) depth;
    mapping(address => uint256) public short; // 見積もりより少なく渡す割合（1 万分のいくつ）
    bool public algebra; // コールバックの名前が Algebra 型
    bool public heavy; // 見積もりがガスを使い切る薄いプール

    function setAlgebra() external { algebra = true; }

    function setHeavy() external { heavy = true; }

    function setShort(address t, uint256 x) external { short[t] = x; }

    function poke(address bot) external { ICb(bot).uniswapV3SwapCallback(1, 0, ""); }

    function pokeAlgebra(address bot) external { ICb(bot).algebraSwapCallback(1, 0, ""); }

    function setDepth(address t, uint256 x) external { depth[t] = x; }

    function quote(address t, uint256 x) public view returns (uint256 out) {
        out = x * rate[t] / 1e18;
        if (depth[t] > 0) out = out * depth[t] / (depth[t] + x);
    }

    constructor(address a, address b, uint256 rateA, uint256 rateB) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rate[a] = rateA;
        rate[b] = rateB;
    }

    function swap(address to, bool z, int256 x, uint160, bytes calldata d) external returns (int256, int256) {
        (address i, address o) = z ? (token0, token1) : (token1, token0);
        uint256 out = quote(i, uint256(x)) * (10000 - short[i]) / 10000;
        uint256 b0 = Token(i).balanceOf(address(this));
        Token(o).transfer(to, out);
        (int256 a0, int256 a1) = z ? (x, -int256(out)) : (-int256(out), x);
        if (algebra) ICb(msg.sender).algebraSwapCallback(a0, a1, d);
        else ICb(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(Token(i).balanceOf(address(this)) >= b0 + uint256(x), "IIA");
        return (a0, a1);
    }
}

/// Uniswap v2 型の USDC.e/MAI（x*y=k、手数料 0.3%）。先に入れてから swap する
contract V2Pair {
    address public token0;
    address public token1;
    uint112 r0;
    uint112 r1;

    constructor(address a, address b) { (token0, token1) = a < b ? (a, b) : (b, a); }

    function sync() public { (r0, r1) = (uint112(Token(token0).balanceOf(address(this))), uint112(Token(token1).balanceOf(address(this)))); }

    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        require(o0 + o1 > 0 && o0 < r0 && o1 < r1, "LIQUIDITY");
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        (uint256 b0, uint256 b1) = (Token(token0).balanceOf(address(this)), Token(token1).balanceOf(address(this)));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - i0 * 3) * (b1 * 1000 - i1 * 3) >= uint256(r0) * r1 * 1e6, "K");
        sync();
    }
}

/// QiDao の金庫。担保率＝担保 × 値段 ÷ 借金。1 回で借金の半分（小さければ全部）、110% ぶんの担保。
contract Vault {
    event LiquidateVault(uint256 vaultID, address owner, address buyer, uint256 debtRepaid, uint256 collateralLiquidated, uint256 closingFee);

    address public collateral;
    Token mai;
    uint8 dec;
    uint256 price; // 担保 1 枚の MAI（1e18）
    uint256 public _minimumCollateralPercentage = 125;
    mapping(uint256 => uint256) debt;
    mapping(uint256 => uint256) col;
    mapping(address => uint256) owed;
    uint256 public vaultCount = 5;
    uint256 less; // 決めた額より少なく引き取る MAI

    function setLess(uint256 x) external { less = x; }

    constructor(address c, Token m, uint8 d) { (collateral, mai, dec) = (c, m, d); }

    function set(uint256 id, uint256 c, uint256 d, uint256 p) external { (col[id], debt[id], price) = (c, d, p); }

    function _live(uint256 id) private view { require(id != 0, "Vault does not exist"); }

    function vaultDebt(uint256 id) external view returns (uint256) { _live(id); return debt[id]; }

    function checkCollateralPercentage(uint256 id) public view returns (uint256) {
        _live(id);
        return debt[id] == 0 ? 0 : col[id] * price / 10 ** dec * 100 / debt[id];
    }

    function checkLiquidation(uint256 id) public view returns (bool) { return debt[id] > 0 && checkCollateralPercentage(id) < _minimumCollateralPercentage; }

    function checkCost(uint256 id) public view returns (uint256) { return !checkLiquidation(id) ? 0 : debt[id] < 20e18 ? debt[id] : debt[id] / 2; }

    function checkExtract(uint256 id) public view returns (uint256 x) {
        x = checkCost(id) * 11 / 10 * 10 ** dec / price;
        if (x > col[id]) x = col[id];
    }

    function liquidateVault(uint256 id, uint256 front) external {
        require(front == 0, "Front end not added");
        require(checkLiquidation(id), "Vault is not below minimum collateral percentage");
        (uint256 c, uint256 x) = (checkCost(id), checkExtract(id));
        require(mai.balanceOf(msg.sender) >= c, "Token balance too low to pay off outstanding debt");
        mai.transferFrom(msg.sender, address(this), c - less);
        debt[id] -= c;
        col[id] -= x;
        owed[msg.sender] += x;
        emit LiquidateVault(id, address(1), msg.sender, c, x, 0);
    }

    function getPaid() external {
        uint256 x = owed[msg.sender];
        require(x > 0, "Don't have anything for you.");
        owed[msg.sender] = 0;
        Token(collateral).transfer(msg.sender, x);
    }
}

contract V3Factory {
    mapping(bytes32 => address) p;

    function set(address a, address b, uint24 f, address x) external { p[keccak256(abi.encode(a, b, f))] = x; p[keccak256(abi.encode(b, a, f))] = x; }

    function getPool(address a, address b, uint24 f) public view returns (address) { return p[keccak256(abi.encode(a, b, f))]; }

    // QuoterV2 の代わり。道をたどって同じ比で計算する
    function quoteExactInput(bytes memory path, uint256 x) external view returns (uint256) {
        uint256 i = 0;
        while (i + 43 <= path.length) {
            address a;
            address b;
            uint24 f;
            assembly {
                a := shr(96, mload(add(add(path, 32), i)))
                f := shr(232, mload(add(add(path, 52), i)))
                b := shr(96, mload(add(add(path, 55), i)))
            }
            address q = getPool(a, b, f);
            require(q != address(0), "no pool");
            while (Pool(q).heavy()) i += 0; // ガスを使い切る
            x = Pool(q).quote(a, x);
            i += 23;
        }
        return x;
    }
}

/// QuickSwap v3（Algebra）の工場と見積もり：組ごとに 1 つ。道に手数料は書かない（20 バイトずつ）
contract AlgFactory {
    mapping(bytes32 => address) p;

    function set(address a, address b, uint24, address x) external { p[keccak256(abi.encode(a, b))] = x; p[keccak256(abi.encode(b, a))] = x; }

    function poolByPair(address a, address b) public view returns (address) { return p[keccak256(abi.encode(a, b))]; }

    function quoteExactInput(bytes memory path, uint256 x) external view returns (uint256) {
        require(path.length == 40, "path");
        address a;
        address b;
        assembly {
            a := shr(96, mload(add(path, 32)))
            b := shr(96, mload(add(path, 52)))
        }
        return Pool(poolByPair(a, b)).quote(a, x);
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
