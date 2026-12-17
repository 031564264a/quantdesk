// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

interface Token {
    function balanceOf(address who) external view returns (uint256);
    function approve(address spender, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
}

interface Blue {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
    function liquidate(MarketParams calldata p, address borrower, uint256 seizedAssets, uint256 repaidShares, bytes calldata data) external returns (uint256, uint256);
}

interface Pool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data) external returns (int256, int256);
}

contract MorphoEthDustMirror {
    address public owner;
    address public morpho;
    uint256 internal phase;
    bytes32 internal requestHash;
    address internal activePool;
    address internal inputToken;
    uint256 internal maxInput;
    bool internal direction;

    struct Job {
        MarketParams p;
        address borrower;
        uint256 shares;
        uint256 flash;
        address pool;
        uint256 minimum;
        uint256 initial;
    }

    constructor(address owner_, address morpho_) {
        require(owner_ != address(0) && morpho_ != address(0));
        owner = owner_;
        morpho = morpho_;
    }

    function run(MarketParams calldata p, address borrower, uint256 shares, uint256 flash, address pool, uint256 minProfit) external returns (uint256 profit) {
        require(msg.sender == owner);
        require(phase == 0 && borrower != address(0));
        require(shares > 0 && flash > 0 && minProfit > 0);
        require(p.loanToken != p.collateralToken && pool.code.length > 0);
        uint256 initial = Token(p.loanToken).balanceOf(address(this));
        Job memory j = Job(p, borrower, shares, flash, pool, minProfit, initial);
        bytes memory data = abi.encode(j);
        requestHash = keccak256(data);
        phase = 1;
        Blue(morpho).flashLoan(p.loanToken, flash, data);
        require(phase == 4);
        _approve(p.loanToken, morpho, 0);
        profit = Token(p.loanToken).balanceOf(address(this)) - initial;
        require(profit >= minProfit);
        _transfer(p.loanToken, owner, profit);
        require(Token(p.loanToken).balanceOf(address(this)) == initial);
        delete requestHash;
        phase = 0;
    }

    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        require(msg.sender == morpho);
        require(phase == 1 && keccak256(data) == requestHash);
        phase = 2;
        Job memory j = abi.decode(data, (Job));
        require(assets == j.flash);
        require(Token(j.p.loanToken).balanceOf(address(this)) >= j.initial + assets);
        uint256 beforeColl = Token(j.p.collateralToken).balanceOf(address(this));
        _approve(j.p.loanToken, morpho, 0);
        _approve(j.p.loanToken, morpho, assets);
        (uint256 seized, uint256 repaid) = Blue(morpho).liquidate(j.p, j.borrower, 0, j.shares, bytes(''));
        require(repaid > 0 && repaid <= assets && seized > 0);
        require(Token(j.p.collateralToken).balanceOf(address(this)) == beforeColl + seized);
        _sell(j, seized);
        require(Token(j.p.collateralToken).balanceOf(address(this)) == beforeColl);
        require(Token(j.p.loanToken).balanceOf(address(this)) >= j.initial + assets + j.minimum);
        _approve(j.p.loanToken, morpho, 0);
        _approve(j.p.loanToken, morpho, assets);
        phase = 4;
    }

    function _sell(Job memory j, uint256 amount) internal {
        address a = Pool(j.pool).token0();
        address b = Pool(j.pool).token1();
        bool z = a == j.p.collateralToken;
        require(z ? b == j.p.loanToken : (b == j.p.collateralToken && a == j.p.loanToken));
        require(amount <= uint256(type(int256).max));
        activePool = j.pool;
        inputToken = j.p.collateralToken;
        maxInput = amount;
        direction = z;
        phase = 3;
        Pool(j.pool).swap(address(this), z, int256(amount), z ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723970341), abi.encode(requestHash));
        require(phase == 2 && maxInput == 0);
        delete activePool;
        delete inputToken;
        delete direction;
    }

    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        require(msg.sender == activePool);
        require(phase == 3 && abi.decode(data, (bytes32)) == requestHash);
        int256 due = direction ? d0 : d1;
        int256 output = direction ? d1 : d0;
        require(due > 0 && output < 0 && uint256(due) == maxInput);
        maxInput = 0;
        phase = 2;
        _transfer(inputToken, msg.sender, uint256(due));
    }

    function _approve(address token, address spender, uint256 amount) internal {
        (bool ok, bytes memory result) = token.call(abi.encodeWithSelector(Token.approve.selector, spender, amount));
        require(ok && (result.length == 0 || abi.decode(result, (bool))));
    }

    function _transfer(address token, address to, uint256 amount) internal {
        (bool ok, bytes memory result) = token.call(abi.encodeWithSelector(Token.transfer.selector, to, amount));
        require(ok && (result.length == 0 || abi.decode(result, (bool))));
    }
}
