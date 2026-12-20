// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface Token {
    function balanceOf(address) external view returns (uint256);
    function approve(address,uint256) external returns (bool);
    function transfer(address,uint256) external returns (bool);
}
interface Market {
    function underlying() external view returns (address);
    function comptroller() external view returns (address);
    function balanceOf(address) external view returns (uint256);
    function liquidateBorrow(address,uint256,address) external returns (uint256);
    function redeem(uint256) external returns (uint256);
}
interface Lender {
    function flashLoan(address,uint256,bytes calldata) external;
}
interface Pool {
    function token0() external view returns(address);
    function token1() external view returns(address);
    function swap(address,bool,int256,uint160,bytes calldata) external returns(int256,int256);
}

contract ArbitrumCompoundDust {
    address public owner;
    address public lender;
    uint256 private phase;
    address private activePool;
    address private activeAsset;
    uint256 private budget;
    bytes32 private pending;
    struct Job {
        address market;
        address collateral;
        address borrower;
        address pool;
        address debt;
        address asset;
        uint256 amount;
    }
    constructor(address owner_, address lender_) {
        require(owner_ != address(0) && lender_ != address(0));
        owner = owner_;
        lender = lender_;
    }
    function cash(address a) private pure returns(bool) {
        return a == address(bytes20(hex"82af49447d8a07e3bd95bd0d56f35241523fbab1")) || a == address(bytes20(hex"af88d065e77c8cc2239327c5edb3a432268e5831")) || a == address(bytes20(hex"fd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9")) || a == address(bytes20(hex"da10009cbd5d07dd0cecc66161fc93d7c9000da1"));
    }
    function approve(address token,address spender,uint256 value) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(Token.approve.selector,spender,value));
        require(ok && (ret.length == 0 || abi.decode(ret,(bool))));
    }
    function run(address market,address collateral,address borrower,address pool,uint256 amount,uint256 minProfit) external returns(uint256 profit) {
        require(msg.sender == owner);
        require(block.chainid == 42161 && phase == 0 && amount > 0 && minProfit > 0);
        require(uint160(market) >> 136 == 0xd9e6c3);
        phase = 1;
        Job memory j = Job(market,collateral,borrower,pool,Market(market).underlying(),Market(collateral).underlying(),amount);
        require(cash(j.debt) && j.asset != j.debt);
        require(Market(market).comptroller() == Market(collateral).comptroller());
        require(Token(j.asset).balanceOf(address(this)) == 0 && Market(collateral).balanceOf(address(this)) == 0);
        uint256 beforeDebt = Token(j.debt).balanceOf(address(this));
        bytes memory payload = abi.encode(j);
        pending = keccak256(payload);
        Lender(lender).flashLoan(j.debt,amount,payload);
        require(phase == 4);
        approve(j.debt,lender,0);
        profit = Token(j.debt).balanceOf(address(this)) - beforeDebt;
        require(profit >= minProfit);
        require(Token(j.asset).balanceOf(address(this)) == 0 && Market(collateral).balanceOf(address(this)) == 0);
        uint256 oldOwner = Token(j.debt).balanceOf(owner);
        (bool ok,bytes memory ret) = j.debt.call(abi.encodeWithSelector(Token.transfer.selector,owner,profit));
        require(ok && (ret.length == 0 || abi.decode(ret,(bool))));
        require(Token(j.debt).balanceOf(owner) == oldOwner + profit);
        require(Token(j.debt).balanceOf(address(this)) == beforeDebt);
        pending = bytes32(0);
        phase = 0;
    }
    function onMorphoFlashLoan(uint256 amount,bytes calldata payload) external {
        require(msg.sender == lender && phase == 1 && keccak256(payload) == pending);
        Job memory j = abi.decode(payload,(Job));
        require(j.amount == amount);
        phase = 2;
        approve(j.debt,j.market,0);
        approve(j.debt,j.market,amount);
        require(Market(j.market).liquidateBorrow(j.borrower,amount,j.collateral) == 0);
        approve(j.debt,j.market,0);
        uint256 seized = Market(j.collateral).balanceOf(address(this));
        require(seized > 0 && Market(j.collateral).redeem(seized) == 0);
        sell(j);
        require(Token(j.asset).balanceOf(address(this)) == 0);
        require(Token(j.debt).balanceOf(address(this)) >= amount);
        approve(j.debt,lender,0);
        approve(j.debt,lender,amount);
        phase = 4;
    }
    function sell(Job memory j) private {
        address a = Pool(j.pool).token0();
        address b = Pool(j.pool).token1();
        bool zero = a == j.asset;
        require((zero && b == j.debt) || (!zero && a == j.debt && b == j.asset));
        uint256 n = Token(j.asset).balanceOf(address(this));
        require(n > 0 && n <= uint256(type(int256).max));
        activePool = j.pool;
        activeAsset = j.asset;
        budget = n;
        phase = 3;
        Pool(j.pool).swap(address(this),zero,int256(n),zero ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723970341),abi.encode(zero));
        require(budget == 0 && phase == 2);
        activePool = address(0);
        activeAsset = address(0);
    }
    function uniswapV3SwapCallback(int256 x,int256 y,bytes calldata data) external {
        require(msg.sender == activePool && phase == 3);
        bool zero = abi.decode(data,(bool));
        require(zero ? (x > 0 && y < 0) : (y > 0 && x < 0));
        uint256 due = uint256(zero ? x : y);
        require(due == budget && due > 0);
        budget = 0;
        phase = 2;
        require(Token(activeAsset).transfer(msg.sender,due));
    }
}
