// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface Token {
    function balanceOf(address a) external view returns (uint256);
    function approve(address a, uint256 n) external returns (bool);
    function transfer(address a, uint256 n) external returns (bool);
}
interface Market {
    function underlying() external view returns (address);
    function balanceOf(address a) external view returns (uint256);
    function liquidateBorrow(address b, uint256 n, address c) external returns (uint256);
    function redeem(uint256 n) external returns (uint256);
}
interface Lender {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}
contract WethSelfDust {
    address public owner;
    address public market;
    address public weth;
    address public morpho;
    bytes32 private active;

    constructor(address owner_, address market_, address weth_, address morpho_) {
        require(owner_ != address(0) && market_ != address(0));
        require(weth_ != address(0) && morpho_ != address(0));
        require(Market(market_).underlying() == weth_);
        owner = owner_;
        market = market_;
        weth = weth_;
        morpho = morpho_;
    }

    function run(address borrower, uint256 amount, uint256 minProfit) external returns (uint256 profit, uint256 gasUsed) {
        uint256 start = gasleft();
        require(msg.sender == owner);
        require(active == bytes32(0) && borrower != address(0));
        require(amount > 0 && amount <= 75792603213084 && minProfit > 0);
        Token token = Token(weth);
        uint256 beforeBalance = token.balanceOf(address(this));
        bytes memory args = abi.encode(borrower, amount, beforeBalance);
        active = keccak256(args);
        Lender(morpho).flashLoan(weth, amount, args);
        require(active == bytes32(0));
        require(token.approve(morpho, 0));
        profit = token.balanceOf(address(this)) - beforeBalance;
        require(profit >= minProfit);
        require(token.transfer(owner, profit));
        require(token.balanceOf(address(this)) == beforeBalance);
        gasUsed = start - gasleft();
    }

    function onMorphoFlashLoan(uint256 assets, bytes calldata args) external {
        require(msg.sender == morpho);
        require(active != bytes32(0) && active == keccak256(args));
        active = bytes32(0);
        (address borrower, uint256 amount, uint256 initial) = abi.decode(args, (address, uint256, uint256));
        require(assets == amount);
        Token token = Token(weth);
        Market m = Market(market);
        require(token.balanceOf(address(this)) >= initial + amount);
        uint256 prior = m.balanceOf(address(this));
        require(token.approve(market, 0));
        require(token.approve(market, amount));
        require(m.liquidateBorrow(borrower, amount, market) == 0);
        require(token.approve(market, 0));
        uint256 seized = m.balanceOf(address(this)) - prior;
        require(seized > 0 && m.redeem(seized) == 0);
        require(m.balanceOf(address(this)) == prior);
        require(token.balanceOf(address(this)) >= initial + amount);
        require(token.approve(morpho, 0));
        require(token.approve(morpho, amount));
    }
}
