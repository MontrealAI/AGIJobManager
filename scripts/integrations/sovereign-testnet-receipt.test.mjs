// SPDX-License-Identifier: MIT
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import { inspectSovereignTestnetReceipt } from './sovereign-testnet-receipt.mjs';

const id = (digit) => `${digit.repeat(96)}:${digit.repeat(96)}`;
const reportBytes = (report) => Buffer.from(JSON.stringify(report));
const sha = (bytes) => createHash('sha256').update(bytes).digest('hex');

function fixture() {
  function stage(height, pinDigit, escrow) {
    return {
      checkpoint: { chain_id: id('a'), height, block_id: id(pinDigit), state_root: id('c') },
      application: {
        balances: { governor: '0', employer: String(120n - BigInt(escrow)), agent: '0', reviewer1: '0',
          reviewer2: '0', reviewer3: '0', recipient30: '0', recipient10: '0', manager: escrow },
        liabilities: { lockedEscrow: escrow, lockedAgentBonds: '0', lockedValidatorBonds: '0',
          lockedDisputeBonds: '0', lockedClaims: '0' },
        supply: '120',
      },
    };
  }
  return {
    schema: 'sovereign.agijobmanager-transcendence-native-stock.v1',
    verified: true, keyless: true, worker: 'stock', raw_operations_sha256: 'd'.repeat(64),
    funded_jobs: 4, peak_funded_escrow_micro_units: 12, terminal_reconciled: true,
    checkpoints: {
      opening: stage(43, '1', '0'),
      funded: { ...stage(47, '2', '12'), counts: { funded: 4, settled: 0, cancelled: 0 } },
      terminal: { ...stage(69, '3', '0'), observed: { counts: { funded: 0, settled: 3, cancelled: 1 } } },
    },
  };
}

function inspect(report) {
  const bytes = reportBytes(report);
  return inspectSovereignTestnetReceipt(bytes, sha(bytes));
}

test('projects funded and reconciled outcomes in exact valueless units', () => {
  const result = inspect(fixture());
  assert.equal(result.status, 'terminal-reconciled');
  assert.deepEqual(result.jobs, { funded: 4, settled: 3, cancelled: 1 });
  assert.equal(result.mockToken.remainingLiabilities, '0');
  assert.equal(result.checkpoint.height, 69);
});

test('leaves funded-only Job dispositions unknown', () => {
  const report = fixture();
  report.terminal_reconciled = false;
  report.checkpoints.terminal = { ...report.checkpoints.funded, observed: null };
  const result = inspect(report);
  assert.equal(result.status, 'funded-checkpoint');
  assert.deepEqual(result.jobs, { funded: 4, settled: null, cancelled: null });
  assert.equal(result.mockToken.remainingLiabilities, '12');
});

test('refuses a wrong digest, another chain, and incomplete terminal accounting', () => {
  const report = fixture();
  assert.throws(() => inspectSovereignTestnetReceipt(reportBytes(report), '0'.repeat(64)), /trusted pin/);
  report.checkpoints.terminal.checkpoint.chain_id = id('b');
  assert.throws(() => inspect(report), /SOVEREIGN history/);
  report.checkpoints.terminal.checkpoint.chain_id = id('a');
  report.checkpoints.terminal.observed.counts.settled--;
  assert.throws(() => inspect(report), /Terminal outcomes/);
});

test('checks the exact named balances and liabilities at every checkpoint', () => {
  for (const stage of ['opening', 'funded', 'terminal']) {
    const swapped = fixture();
    const balances = swapped.checkpoints[stage].application.balances;
    balances.otherRole = balances.governor;
    delete balances.governor;
    assert.throws(() => inspect(swapped), /named role/);

    const extended = fixture();
    extended.checkpoints[stage].application.liabilities.extraLiability = '1';
    assert.throws(() => inspect(extended), /named Manager liabilities/);
  }
});

test('rejects different checkpoint identities at the same height', () => {
  for (const field of ['block_id', 'state_root']) {
    const report = fixture();
    const funded = report.checkpoints.funded;
    report.terminal_reconciled = false;
    report.checkpoints.terminal = { ...funded, checkpoint: { ...funded.checkpoint, [field]: id('f') }, observed: null };
    assert.throws(() => inspect(report), /one checkpoint/);
  }
});
