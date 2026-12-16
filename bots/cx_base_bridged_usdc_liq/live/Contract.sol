// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface Token {
    function balanceOf(address) external view returns (uint256);
    function approve(address,uint256) external returns (bool);
    function transfer(address,uint256) external returns (bool);
}
interface Market {
    function liquidateBorrow(address,uint256,address) external returns (uint256);
    function redeem(uint256) external returns (uint256);
    function balanceOf(address) external view returns (uint256);
    function underlying() external view returns (address);
}
interface Lender {
    function flashLoan(address,uint256,bytes calldata) external;
}
interface Pool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address,bool,int256,uint160,bytes calldata) external returns (int256,int256);
}

contract BridgedUsdcLiquidator {
    address public owner;
    address private morpho;
    address private debtMarket;
    address private collateralMarket;
    address private usdc;
    address private bridged;
    address private weth;
    address private fundingPool;
    address private salePool;
    uint256 private phase;
    uint256 private inputLimit;
    bytes32 private pending;
    uint160 private constant LIMIT = 4295128740;

    constructor(address owner_,address m,address d,address c,address u,address b,address w,address p,address q) {
        require(owner_ != address(0) && m.code.length > 0);
        require(Market(d).underlying() == b && Market(c).underlying() == w);
        require(Pool(p).token0() == u && Pool(p).token1() == b);
        require(Pool(q).token0() == w && Pool(q).token1() == u);
        owner=owner_; morpho=m; debtMarket=d; collateralMarket=c;
        usdc=u; bridged=b; weth=w; fundingPool=p; salePool=q;
    }

    function run(address borrower,uint256 repay,uint256 maxIn,uint256 minProfit,uint256 expiry) external returns (uint256 profit) {
        require(msg.sender == owner);
        require(phase == 0 && borrower != address(0) && block.number <= expiry);
        require(repay > 0 && repay <= 2098870 && minProfit > 0);
        require(maxIn > 0 && maxIn <= repay * 102 / 100 + 2);
        uint256 beforeUsdc = Token(usdc).balanceOf(address(this));
        bytes memory payload = abi.encode(borrower,repay,maxIn);
        pending = keccak256(payload);
        phase = 1;
        Lender(morpho).flashLoan(usdc,maxIn,payload);
        require(phase == 4);
        require(Token(usdc).approve(morpho,0));
        profit = Token(usdc).balanceOf(address(this)) - beforeUsdc;
        require(profit >= minProfit);
        require(Token(usdc).transfer(owner,profit));
        require(Token(usdc).balanceOf(address(this)) == beforeUsdc);
        pending = bytes32(0);
        phase = 0;
    }

    function onMorphoFlashLoan(uint256 assets,bytes calldata data) external {
        require(msg.sender == morpho);
        require(phase == 1 && pending == keccak256(data));
        (address borrower,uint256 repay,uint256 maxIn) = abi.decode(data,(address,uint256,uint256));
        require(assets == maxIn);
        uint256 initial = Token(bridged).balanceOf(address(this));
        phase = 2;
        inputLimit = maxIn;
        (int256 paid,int256 received) = Pool(fundingPool).swap(address(this),true,-int256(repay),LIMIT,bytes(''));
        require(paid > 0 && uint256(paid) <= maxIn && received == -int256(repay));
        require(inputLimit == 0 && Token(bridged).balanceOf(address(this)) == initial + repay);
        uint256 amount = _liquidate(borrower,repay);
        require(Token(bridged).balanceOf(address(this)) == initial);
        require(amount > 0 && amount <= uint256(type(int256).max));
        phase = 3;
        inputLimit = amount;
        (int256 sold,int256 proceeds) = Pool(salePool).swap(address(this),true,int256(amount),LIMIT,bytes(''));
        require(sold == int256(amount) && proceeds < 0 && inputLimit == 0);
        phase = 4;
        require(Token(usdc).approve(morpho,assets));
    }

    function _liquidate(address borrower,uint256 repay) private returns (uint256) {
        uint256 oldShares = Market(collateralMarket).balanceOf(address(this));
        uint256 oldWeth = Token(weth).balanceOf(address(this));
        require(Token(bridged).approve(debtMarket,repay));
        require(Market(debtMarket).liquidateBorrow(borrower,repay,collateralMarket) == 0);
        require(Token(bridged).approve(debtMarket,0));
        uint256 shares = Market(collateralMarket).balanceOf(address(this)) - oldShares;
        require(shares > 0 && Market(collateralMarket).redeem(shares) == 0);
        require(Market(collateralMarket).balanceOf(address(this)) == oldShares);
        return Token(weth).balanceOf(address(this)) - oldWeth;
    }

    function uniswapV3SwapCallback(int256 delta0,int256 delta1,bytes calldata) external {
        require((phase == 2 && msg.sender == fundingPool) || (phase == 3 && msg.sender == salePool));
        require(delta0 > 0 && delta1 < 0 && uint256(delta0) <= inputLimit);
        address token = phase == 2 ? usdc : weth;
        inputLimit = 0;
        require(Token(token).transfer(msg.sender,uint256(delta0)));
    }
}
