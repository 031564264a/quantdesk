// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_qidao_base.py 用の偽物。本番では使わない。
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
    function onMorphoFlashLoan(uint256, bytes calldata) external;
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

contract Morpho {
    function flashLoan(address t, uint256 x, bytes calldata d) external {
        Token(t).transfer(msg.sender, x);
        ICb(msg.sender).onMorphoFlashLoan(x, d);
        Token(t).transferFrom(msg.sender, address(this), x);
    }

    // 誰かが勝手にコールバックを呼ぶ形
    function poke(address bot, bytes calldata d) external { ICb(bot).onMorphoFlashLoan(1, d); }
}

/// 決まった比で替える v3 型のプール。outPerIn は 1e18 が 1 倍（最小単位どうし）。depth を決めると、売るほど値段が下がる。
contract Pool {
    address public token0;
    address public token1;
    mapping(address => uint256) public rate;
    mapping(address => uint256) depth;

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
        uint256 out = quote(i, uint256(x));
        uint256 b0 = Token(i).balanceOf(address(this));
        Token(o).transfer(to, out);
        (int256 a0, int256 a1) = z ? (x, -int256(out)) : (-int256(out), x);
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(Token(i).balanceOf(address(this)) >= b0 + uint256(x), "IIA");
        return (a0, a1);
    }
}

/// Aerodrome の安定プール（USDC 6 桁・MAI 18 桁を 1 対 1、手数料 0.3%）。先に入れてから swap する
contract StablePool {
    address public token0;
    address public token1;
    address usdc;
    mapping(address => uint256) reserve;

    constructor(address u, address m) { usdc = u; (token0, token1) = u < m ? (u, m) : (m, u); }

    function sync() external { (reserve[token0], reserve[token1]) = (Token(token0).balanceOf(address(this)), Token(token1).balanceOf(address(this))); }

    function getAmountOut(uint256 x, address tokenIn) public view returns (uint256) {
        x = x * 997 / 1000;
        return tokenIn == usdc ? x * 1e12 : x / 1e12;
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        (address i, address o, uint256 out) = o0 > 0 ? (token1, token0, o0) : (token0, token1, o1);
        require(out > 0 && (o0 == 0 || o1 == 0), "IOA");
        uint256 paid = Token(i).balanceOf(address(this)) - reserve[i];
        require(getAmountOut(paid, i) >= out, "K");
        Token(o).transfer(to, out);
        (reserve[i], reserve[o]) = (Token(i).balanceOf(address(this)), Token(o).balanceOf(address(this)));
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
        mai.transferFrom(msg.sender, address(this), c);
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
            x = Pool(q).quote(a, x);
            i += 23;
        }
        return x;
    }
}

/// Slipstream の工場：手数料の代わりに tickSpacing（int24）で引く
contract SlipFactory is V3Factory {
    function getPool(address a, address b, int24 t) external view returns (address) { return getPool(a, b, uint24(t)); }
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
