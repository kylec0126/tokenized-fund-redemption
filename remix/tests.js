// Remix script: right-click -> Run after compiling RedemptionEscrow.sol (ethers v5 in Remix).
// Deploys fresh MockStable + RedemptionEscrow per scenario and logs TESTRESULT JSON.
(async () => {
  const R = [];
  const ok = (name, cond, detail) => R.push({ name, pass: !!cond, detail });
  try {
    const provider = new ethers.providers.Web3Provider(web3Provider);
    const S = [provider.getSigner(0), provider.getSigner(1), provider.getSigner(2)];
    const A = await Promise.all(S.map(s => s.getAddress()));
    const load = async (n) => JSON.parse(await remix.call('fileManager', 'getFile', 'artifacts/' + n + '.json'));
    const ms = await load('MockStable'); const re = await load('RedemptionEscrow');
    const E = (x) => ethers.utils.parseUnits(String(x), 18);
    const fmt = (x) => ethers.utils.formatUnits(x, 18);
    const reverts = async (f) => { try { await (await f()).wait(); return null; } catch (e) { return String(e.reason || e.message).slice(0, 80); } };
    const deploy = async (h, n, g) => {
      const st = await new ethers.ContractFactory(ms.abi, ms.data.bytecode.object, S[0]).deploy(); await st.deployed();
      const es = await new ethers.ContractFactory(re.abi, re.data.bytecode.object, S[0]).deploy(st.address, h, n, g); await es.deployed();
      await (await st.mint(es.address, E(1000000))).wait();
      return { st, es };
    };
    const settledUnrecovered = (es, rc) => fmt(rc.logs.map(l => { try { return es.interface.parseLog(l); } catch { return null; } })
      .find(x => x && x.name === 'Settled').args[3]);

    // T1 happy path, low state, h = h*, n = 1
    { const { st, es } = await deploy(1112, 1, 500);
      await (await es.mintShares(A[1], E(1000))).wait();
      await (await es.connect(S[1]).requestRedeem(E(40))).wait();
      await (await es.postNav(E(0.9))).wait();
      await (await es.connect(S[1]).claimAdvance(0)).wait();
      const adv = fmt(await st.balanceOf(A[1]));
      await (await es.postNav(E(0.85))).wait();
      await (await es.settle(0)).wait();
      ok('T1 advance = 40*0.9*(1-h)', adv === '31.9968', adv);
      ok('T1 settles at 40*nav[2]', fmt(await st.balanceOf(A[1])) === '34.0');
      ok('T1 totalShares falls by filled', fmt(await es.totalShares()) === '960.0'); }

    // T2 gate binds: requests 60 + 40 of 1000 shares, cap 5% = 50 -> fill 50%
    { const { es } = await deploy(1112, 1, 500);
      await (await es.mintShares(A[1], E(500))).wait(); await (await es.mintShares(A[2], E(500))).wait();
      await (await es.connect(S[1]).requestRedeem(E(60))).wait();
      await (await es.connect(S[2]).requestRedeem(E(40))).wait();
      await (await es.postNav(E(1))).wait();
      await (await es.connect(S[1]).claimAdvance(0)).wait(); await (await es.connect(S[2]).claimAdvance(1)).wait();
      const s1 = fmt(await es.shares(A[1])), s2 = fmt(await es.shares(A[2]));
      ok('T2 pro rata fill 50%: unfilled shares returned', s1 === '470.0' && s2 === '480.0', s1 + ' / ' + s2);
      const held = (await es.shares(A[1])).add(await es.shares(A[2]));
      ok('T2 conservation: holder shares + filled claims = totalShares', (await es.totalShares()).eq(held.add(E(50)))); }

    // T3 insufficient escrow: h = 2% < h_1 = 1 - 0.80/0.90
    { const { es } = await deploy(200, 1, 500);
      await (await es.mintShares(A[1], E(1000))).wait();
      await (await es.connect(S[1]).requestRedeem(E(40))).wait();
      await (await es.postNav(E(0.9))).wait(); await (await es.connect(S[1]).claimAdvance(0)).wait();
      await (await es.postNav(E(0.8))).wait();
      const u = settledUnrecovered(es, await (await es.settle(0)).wait());
      ok('T3 h < h_n leaves unrecoverable overpayment', u === '3.28', u); }

    // T4 access control and state machine
    { const { es } = await deploy(1112, 1, 500);
      await (await es.mintShares(A[1], E(100))).wait();
      ok('T4a non-admin cannot post NAV', await reverts(() => es.connect(S[1]).postNav(E(1))));
      ok('T4b non-admin cannot mint shares', await reverts(() => es.connect(S[1]).mintShares(A[1], E(1))));
      ok('T4c cannot redeem more than held', await reverts(() => es.connect(S[1]).requestRedeem(E(101))));
      await (await es.connect(S[1]).requestRedeem(E(10))).wait();
      ok('T4d cannot claim before pricing strike', await reverts(() => es.connect(S[1]).claimAdvance(0)));
      await (await es.postNav(E(1))).wait();
      ok('T4e only the requester can claim', await reverts(() => es.connect(S[2]).claimAdvance(0)));
      await (await es.connect(S[1]).claimAdvance(0)).wait();
      ok('T4f cannot claim twice', await reverts(() => es.connect(S[1]).claimAdvance(0)));
      ok('T4g cannot settle before horizon', await reverts(() => es.settle(0)));
      await (await es.postNav(E(1))).wait(); await (await es.settle(0)).wait();
      ok('T4h cannot settle twice', await reverts(() => es.settle(0))); }

    // T5 wrong oracle strike: pricing NAV posted at 1.20 instead of 0.90, later 0.85
    { const { es } = await deploy(1112, 1, 500);
      await (await es.mintShares(A[1], E(1000))).wait();
      await (await es.connect(S[1]).requestRedeem(E(40))).wait();
      await (await es.postNav(E(1.2))).wait(); await (await es.connect(S[1]).claimAdvance(0)).wait();
      await (await es.postNav(E(0.85))).wait();
      const u = settledUnrecovered(es, await (await es.settle(0)).wait());
      ok('T5 mispriced strike beyond holdback leaks value', u === '8.6624', u); }

    // T6 high state top-up, n = 2
    { const { st, es } = await deploy(1112, 2, 500);
      await (await es.mintShares(A[1], E(1000))).wait();
      await (await es.connect(S[1]).requestRedeem(E(40))).wait();
      await (await es.postNav(E(1.1))).wait(); await (await es.connect(S[1]).claimAdvance(0)).wait();
      await (await es.postNav(E(1.15))).wait();
      ok('T6 n=2 blocks settlement after one strike', await reverts(() => es.settle(0)));
      await (await es.postNav(E(1.175))).wait(); await (await es.settle(0)).wait();
      ok('T6 top-up pays 40*nav[3] in total', fmt(await st.balanceOf(A[1])) === '47.0'); }
  } catch (e) { R.push({ name: 'FATAL', pass: false, detail: String(e && e.message || e) }); }
  console.log('TESTRESULT ' + JSON.stringify(R));
})();
