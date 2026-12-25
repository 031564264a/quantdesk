// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番には置かない）：トークン・PulseX v2 の池（手数料 0.29%、呼び返しつき）・利用者トークンの工場・QING・発行の口・読みのまとめ
contract Token {
  mapping(address => uint256) public balanceOf; mapping(address => mapping(address => uint256)) public allowance; uint256 public totalSupply;
  event Transfer(address indexed from, address indexed to, uint256 v);
  function mint(address a, uint256 v) public { balanceOf[a] += v; totalSupply += v; emit Transfer(address(0), a, v); }
  function approve(address s, uint256 v) external returns (bool) { allowance[msg.sender][s] = v; return true; }
  function transfer(address t, uint256 v) public virtual returns (bool) { balanceOf[msg.sender] -= v; balanceOf[t] += v; emit Transfer(msg.sender, t, v); return true; }
  function transferFrom(address f, address t, uint256 v) external returns (bool) { allowance[f][msg.sender] -= v; balanceOf[f] -= v; balanceOf[t] += v; emit Transfer(f, t, v); return true; }
}
contract TaxToken is Token {      // 送るたびに 5% 減る（池の K の確かめで取り消しになる）
  function transfer(address t, uint256 v) public override returns (bool) { balanceOf[msg.sender] -= v; balanceOf[t] += v * 95 / 100; return true; }
}
interface ICall { function uniswapV2Call(address, uint256, uint256, bytes calldata) external; }
contract Pair {
  Token public token0; Token public token1; uint112 r0; uint112 r1; bool busy;
  constructor(address a, address b) { token0 = Token(a); token1 = Token(b); }
  function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }
  function sync() public { r0 = uint112(token0.balanceOf(address(this))); r1 = uint112(token1.balanceOf(address(this))); }
  function swap(uint256 o0, uint256 o1, address to, bytes calldata d) external {
    require(!busy, "LOCKED"); busy = true; require(o0 < r0 && o1 < r1 && o0 + o1 > 0, "LIQ");
    if (o0 > 0) token0.transfer(to, o0); if (o1 > 0) token1.transfer(to, o1);
    if (d.length > 0) ICall(to).uniswapV2Call(msg.sender, o0, o1, d);
    uint256 b0 = token0.balanceOf(address(this)); uint256 b1 = token1.balanceOf(address(this));
    uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0; uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0; require(i0 + i1 > 0, "IN");
    require((b0 * 10000 - i0 * 29) * (b1 * 10000 - i1 * 29) >= uint256(r0) * r1 * 1e8, "K"); sync(); busy = false;
  }
}
contract Lau {
  address public who; string name_;
  constructor(address w) { who = w; }
  function Username(string calldata s) external { require(tx.origin == who, "OWNER"); name_ = s; }
  function Username() external view returns (string memory) { return name_; }
}
contract Factory { function New(string calldata, string calldata) external returns (address) { return address(new Lau(tx.origin)); } }
contract Door is Token {
  uint256 public maxSupply; mapping(address => uint256) public GetMarketRate; address public reactor;
  constructor(uint256 m, address r) { maxSupply = m; reactor = r; }
  function setRate(address t, uint256 r) external { GetMarketRate[t] = r; }
  function one() internal { if (totalSupply < maxSupply * 1e18) mint(address(this), 1e18); }
  function Purchase(address t, uint256 n) external { uint256 r = GetMarketRate[t]; require(r > 0, "RATE"); Token(t).transferFrom(msg.sender, address(this), n * r / 1e18); this.transfer2(msg.sender, n); }
  function transfer2(address to, uint256 n) external { require(msg.sender == address(this)); balanceOf[address(this)] -= n; balanceOf[to] += n; emit Transfer(address(this), to, n); }
  function react() external { require(msg.sender == reactor, "REACTOR"); one(); }
  // 番号 0x0764c80c（参加の口）
  fallback() external {
    require(msg.sig == 0x0764c80c, "SIG");
    Lau l = Lau(abi.decode(msg.data[4:36], (address)));
    require(l.who() == tx.origin, "NOTYOURS"); require(bytes(l.Username()).length > 0, "NONAME"); one();
  }
}
contract Reactor { fallback() external { require(msg.sig == 0xcb4157bd, "SIG"); Door(abi.decode(msg.data[132:164], (address))).react(); } }
contract Multi { struct C { address t; bytes d; } struct R { bool ok; bytes r; }
  function tryAggregate(bool, C[] calldata c) external returns (R[] memory o) { o = new R[](c.length); for (uint256 i; i < c.length; i++) (o[i].ok, o[i].r) = c[i].t.call(c[i].d); } }
