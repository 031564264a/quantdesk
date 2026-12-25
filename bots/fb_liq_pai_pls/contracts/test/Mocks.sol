// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_liq_pai_pls.py が anvil の、設定に書いてある実際の番地に置く。式は Maker の dss（vat・dog・clip・spot）を写した。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function burn(address from, uint256 a) external {
        balanceOf[from] -= a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

contract Vat {
    struct Ilk {
        uint256 Art;
        uint256 rate;
        uint256 spot;
        uint256 line;
        uint256 dust;
    }

    struct Urn {
        uint256 ink;
        uint256 art;
    }

    mapping(address => mapping(address => uint256)) public can;
    mapping(address => uint256) public dai;
    mapping(bytes32 => Ilk) public ilks; // 本物と同じ 3 番目の表（予行の stateDiff の置き場所）
    mapping(bytes32 => mapping(address => Urn)) public urns;
    mapping(bytes32 => mapping(address => uint256)) public gem;

    event Frob(bytes32 indexed i, address indexed u, address v, address w, int256 dink, int256 dart);

    function setIlk(bytes32 i, uint256 rate, uint256 spot, uint256 dust) external {
        ilks[i] = Ilk(0, rate, spot, 0, dust);
    }

    function file(bytes32 i, uint256 spot) external {
        ilks[i].spot = spot;
    }

    function open(bytes32 i, address u, uint256 ink, uint256 art) external {
        ilks[i].Art = ilks[i].Art + art - urns[i][u].art;
        urns[i][u] = Urn(ink, art);
        emit Frob(i, u, u, u, int256(ink), int256(art));
    }

    function grab(bytes32 i, address u, address clip, uint256 dink, uint256 dart) external {
        urns[i][u].ink -= dink;
        urns[i][u].art -= dart;
        ilks[i].Art -= dart;
        gem[i][clip] += dink;
    }

    function hope(address u) external {
        can[msg.sender][u] = 1;
    }

    function nope(address u) external {
        can[msg.sender][u] = 0;
    }

    function add(address u, uint256 rad) external {
        dai[u] += rad;
    }

    function move(address a, address b, uint256 rad) external {
        require(a == msg.sender || can[a][msg.sender] == 1, "Vat/not-allowed");
        dai[a] -= rad;
        dai[b] += rad;
    }

    function flux(bytes32 i, address a, address b, uint256 w) external {
        require(a == msg.sender || can[a][msg.sender] == 1, "Vat/not-allowed");
        gem[i][a] -= w;
        gem[i][b] += w;
    }

    function slip(bytes32 i, address a, uint256 w) external {
        gem[i][a] -= w;
    }
}

contract Pip {
    uint256 public read;

    function set(uint256 v) external {
        read = v;
    }
}

contract Spotter {
    struct S {
        address pip;
        uint256 mat;
    }

    uint256 public par;
    address public vat;
    mapping(bytes32 => S) public ilks;

    function init(address v) external {
        par = 1e27;
        vat = v;
    }

    function set(bytes32 i, address pip, uint256 mat) external {
        ilks[i] = S(pip, mat);
    }

    function feed(bytes32 i) public view returns (uint256) {
        return Pip(ilks[i].pip).read() * 1e9 * 1e27 / par;
    }

    function poke(bytes32 i) external {
        Vat(vat).file(i, feed(i) * 1e27 / ilks[i].mat);
    }
}

contract Dog {
    struct I {
        address clip;
        uint256 chop;
        uint256 hole;
        uint256 dirt;
    }

    uint256 public Hole;
    uint256 public Dirt;
    address public vat;
    mapping(bytes32 => I) public ilks;

    function init(address v, uint256 h) external {
        vat = v;
        Hole = h;
        Dirt = 0;
    }

    function set(bytes32 i, address clip, uint256 chop, uint256 hole) external {
        ilks[i] = I(clip, chop, hole, 0);
    }

    function bark(bytes32 i, address u, address kpr) external returns (uint256) {
        (, uint256 rate, uint256 spot,, uint256 dust) = Vat(vat).ilks(i);
        (uint256 ink, uint256 art) = Vat(vat).urns(i, u);
        I memory m = ilks[i];
        require(spot > 0 && ink * spot < art * rate, "Dog/not-unsafe");
        uint256 r1 = Hole - Dirt;
        uint256 r2 = m.hole - m.dirt;
        uint256 dart = (r1 < r2 ? r1 : r2) * 1e18 / rate / m.chop;
        if (dart > art) dart = art;
        if (art > dart) {
            if ((art - dart) * rate < dust) dart = art;
            else require(dart * rate >= dust, "Dog/dusty-auction-from-partial-liquidation");
        }
        Vat(vat).grab(i, u, m.clip, ink * dart / art, dart);
        return _kick(i, dart * rate * m.chop / 1e18, ink * dart / art, u, kpr);
    }

    function _kick(bytes32 i, uint256 tab, uint256 lot, address u, address kpr) private returns (uint256) {
        Dirt += tab;
        ilks[i].dirt += tab;
        return Clip(ilks[i].clip).kick(tab, lot, u, kpr);
    }

    function digs(bytes32 i, uint256 rad) external {
        Dirt -= rad;
        ilks[i].dirt -= rad;
    }
}

contract Clip {
    struct Sale {
        uint256 tab;
        uint256 lot;
        address usr;
        uint256 tic;
        uint256 top;
    }

    bytes32 public ilk;
    address public vat;
    address public dog;
    address public spotter;
    uint256 public tip;
    uint256 public chip;
    uint256 public buf;
    uint256 public tail;
    uint256 public chost;
    uint256 public kicks;
    uint256 public stopped;
    uint256 constant TAU = 21600;
    uint256[] active;
    mapping(uint256 => Sale) public sales;

    function init(bytes32 i, address v, address d, address s) external {
        ilk = i;
        vat = v;
        dog = d;
        spotter = s;
    }

    function file(uint256 t, uint256 c, uint256 b, uint256 tl, uint256 ch) external {
        tip = t;
        chip = c;
        buf = b;
        tail = tl;
        chost = ch;
    }

    function list() external view returns (uint256[] memory) {
        return active;
    }

    function kick(uint256 tab, uint256 lot, address usr, address kpr) external returns (uint256 id) {
        id = ++kicks;
        active.push(id);
        sales[id] = Sale(tab, lot, usr, block.timestamp, Spotter(spotter).feed(ilk) * buf / 1e27);
        Vat(vat).add(kpr, tip + tab * chip / 1e18);
    }

    function status(uint256 id) public view returns (bool redo_, uint256 price) {
        Sale memory s = sales[id];
        uint256 dur = block.timestamp - s.tic;
        price = dur >= TAU ? 0 : s.top * (TAU - dur) / TAU;
        redo_ = dur > tail;
    }

    function getStatus(uint256 id) external view returns (bool, uint256, uint256, uint256) {
        (bool r, uint256 p) = status(id);
        return (r, p, sales[id].lot, sales[id].tab);
    }

    function redo(uint256 id, address kpr) external {
        (bool r,) = status(id);
        require(r, "Clipper/cannot-reset");
        sales[id].tic = block.timestamp;
        sales[id].top = Spotter(spotter).feed(ilk) * buf / 1e27;
        if (sales[id].tab >= chost) Vat(vat).add(kpr, tip + sales[id].tab * chip / 1e18);
    }

    function take(uint256 id, uint256 amt, uint256 max, address who, bytes calldata) external {
        (bool r, uint256 price) = status(id);
        require(!r, "Clipper/needs-reset");
        require(max >= price, "Clipper/too-expensive");
        uint256 tab = sales[id].tab;
        uint256 lot = sales[id].lot;
        uint256 slice = lot < amt ? lot : amt;
        uint256 owe = slice * price;
        if (owe > tab) {
            owe = tab;
            slice = owe / price;
        } else if (owe < tab && slice < lot && tab - owe < chost) {
            require(tab > chost, "Clipper/no-partial-purchase");
            owe = tab - chost;
            slice = owe / price;
        }
        sales[id].tab = tab - owe;
        sales[id].lot = lot - slice;
        Vat(vat).flux(ilk, address(this), who, slice);
        Vat(vat).move(msg.sender, address(0xF0), owe);
        Dog(dog).digs(ilk, lot == slice ? tab : owe);
        if (lot == slice || tab == owe) {
            delete sales[id];
            for (uint256 k; k < active.length; ++k) {
                if (active[k] == id) {
                    active[k] = active[active.length - 1];
                    active.pop();
                    break;
                }
            }
        }
    }
}

contract GemJoin {
    address public vat;
    address public gem;
    bytes32 public ilk;
    uint256 public scale;

    function init(address v, address g, bytes32 i, uint256 dec) external {
        vat = v;
        gem = g;
        ilk = i;
        scale = 10 ** (18 - dec);
    }

    function exit(address to, uint256 a) external {
        Vat(vat).slip(ilk, msg.sender, a * scale);
        Token(gem).transfer(to, a);
    }
}

contract PaiJoin {
    address public vat;
    address public dai;

    function init(address v, address d) external {
        vat = v;
        dai = d;
    }

    function join(address u, uint256 w) external {
        Token(dai).transferFrom(msg.sender, address(this), w);
        Vat(vat).add(u, w * 1e27);
    }
}

interface IV2 {
    function uniswapV2Call(address sender, uint256 a0, uint256 a1, bytes calldata data) external;
}

// PulseX の池（手数料 0.29%）。先に渡し、呼び返しの後に積を確かめる
contract Pair {
    address public token0;
    address public token1;
    uint112 r0;
    uint112 r1;

    function init(address a, address b) external {
        token0 = a;
        token1 = b;
        sync();
    }

    function sync() public {
        r0 = uint112(Token(token0).balanceOf(address(this)));
        r1 = uint112(Token(token1).balanceOf(address(this)));
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 0);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata data) external {
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        if (data.length > 0) IV2(to).uniswapV2Call(msg.sender, o0, o1, data);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require(i0 > 0 || i1 > 0, "INSUFFICIENT_INPUT");
        require((b0 * 10000 - i0 * 29) * (b1 * 10000 - i1 * 29) >= uint256(r0) * r1 * 1e8, "K");
        sync();
    }
}

contract Factory {
    mapping(address => mapping(address => address)) public getPair;

    function set(address a, address b, address p) external {
        getPair[a][b] = p;
    }
}

contract Router {
    address public factory;

    function init(address f) external {
        factory = f;
    }

    function swapExactTokensForTokensSupportingFeeOnTransferTokens(uint256 a, uint256 minOut, address[] calldata path, address to, uint256 deadline) external {
        require(deadline >= block.timestamp, "EXPIRED");
        address p = Factory(factory).getPair(path[0], path[1]);
        (uint112 x, uint112 y,) = Pair(p).getReserves();
        Token(path[0]).transferFrom(msg.sender, p, a);
        uint256 out = a * 9971 * y / (uint256(x) * 10000 + a * 9971);
        require(out >= minOut, "MIN");
        Pair(p).swap(0, out, to, "");
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) (out[i].success, out[i].returnData) = calls[i].target.call(calls[i].callData);
    }
}
