// SPDX-License-Identifier: MIT
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { closeSync, constants, fstatSync, openSync, readSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const MAX_RECEIPT_BYTES = 2_097_152;
const SHA256 = /^[a-f0-9]{64}$/;
const CHECKPOINT_ID = /^[a-f0-9]{96}:[a-f0-9]{96}$/;
const BALANCES = ['employer', 'agent', 'reviewer1', 'reviewer2', 'reviewer3', 'recipient30', 'recipient10', 'governor', 'manager'];
const LIABILITIES = ['lockedEscrow', 'lockedAgentBonds', 'lockedValidatorBonds', 'lockedDisputeBonds', 'lockedClaims'];

function units(value) {
  assert.ok(typeof value === 'string' && /^(0|[1-9][0-9]{0,77})$/.test(value),
    'Invalid exact micro-unit amount');
  return BigInt(value);
}

function count(value) {
  assert.ok(Number.isSafeInteger(value) && value >= 0, 'Invalid Job count or checkpoint height');
  return value;
}

function exactFields(record, fields, label) {
  assert.ok(record && typeof record === 'object' && !Array.isArray(record)
    && Object.keys(record).length === fields.length && fields.every((field) => Object.hasOwn(record, field)),
  label);
}

function checkpoint(stage, chain) {
  const pin = stage.checkpoint;
  assert.ok(pin.chain_id === chain && CHECKPOINT_ID.test(pin.block_id) && CHECKPOINT_ID.test(pin.state_root),
    'Checkpoint does not bind to the selected SOVEREIGN history');
  exactFields(stage.application.balances, BALANCES, 'Expected nine named role and custody balances');
  exactFields(stage.application.liabilities, LIABILITIES, 'Expected five named Manager liabilities');
  const supply = units(stage.application.supply);
  const liabilities = LIABILITIES.reduce((total, field) => total + units(stage.application.liabilities[field]), 0n);
  const custody = units(stage.application.balances.manager);
  const balances = Object.values(stage.application.balances);
  assert.equal(balances.reduce((total, amount) => total + units(amount), 0n), supply, 'Mock supply does not reconcile');
  assert.equal(custody, liabilities, 'Manager custody does not match all five liabilities');
  return { height: count(pin.height), block: pin.block_id, stateRoot: pin.state_root, supply, liabilities };
}

export function inspectSovereignTestnetReceipt(bytes, expectedSha256) {
  assert.ok(bytes instanceof Uint8Array && bytes.byteLength <= MAX_RECEIPT_BYTES, 'Receipt exceeds its byte limit');
  assert.ok(typeof expectedSha256 === 'string' && SHA256.test(expectedSha256), 'Select a trusted receipt SHA-256');
  assert.equal(createHash('sha256').update(bytes).digest('hex'), expectedSha256, 'Receipt SHA-256 differs from the trusted pin');
  const report = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  assert.ok(report.schema === 'sovereign.agijobmanager-transcendence-native-stock.v1'
    && report.verified === true && report.keyless === true && report.worker === 'stock',
  'An exact keyless stock replay receipt is required');
  assert.ok(SHA256.test(report.raw_operations_sha256), 'Missing certified operation digest');
  const { opening, funded, terminal } = report.checkpoints;
  const chain = opening.checkpoint.chain_id;
  assert.ok(CHECKPOINT_ID.test(chain), 'Invalid SOVEREIGN chain fingerprint');
  const start = checkpoint(opening, chain);
  const peak = checkpoint(funded, chain);
  const last = checkpoint(terminal, chain);
  assert.ok(start.height > 0 && peak.height > start.height && last.height >= peak.height, 'Checkpoint order differs');
  if (last.height === peak.height) {
    assert.ok(last.block === peak.block && last.stateRoot === peak.stateRoot, 'Equal heights must identify one checkpoint');
  }
  assert.ok(start.supply === peak.supply && peak.supply === last.supply, 'Mock supply changed');
  const fundedJobs = count(report.funded_jobs);
  assert.ok(fundedJobs > 0 && fundedJobs <= 1000 && count(funded.counts.funded) === fundedJobs
    && count(funded.counts.cancelled) === 0 && count(funded.counts.settled) === 0, 'Funded Job counts differ');
  const escrow = units(funded.application.liabilities.lockedEscrow);
  assert.ok(escrow > 0n && String(escrow) === String(report.peak_funded_escrow_micro_units), 'Funded escrow differs');

  let settled = null;
  let cancelled = null;
  if (report.terminal_reconciled === true) {
    settled = count(terminal.observed.counts.settled);
    cancelled = count(terminal.observed.counts.cancelled);
    assert.ok(count(terminal.observed.counts.funded) === 0 && settled + cancelled === fundedJobs
      && last.liabilities === 0n, 'Terminal outcomes or liabilities do not reconcile');
  } else {
    assert.ok(report.terminal_reconciled === false && terminal.observed === null, 'Terminal qualification disagrees');
  }
  const { height, block, stateRoot } = last;
  return {
    network: 'sovereign-valueless-v5',
    authority: 'inspection-only',
    receiptSha256: expectedSha256,
    chain,
    status: report.terminal_reconciled ? 'terminal-reconciled' : 'funded-checkpoint',
    jobs: { funded: fundedJobs, settled, cancelled },
    mockToken: { decimals: 6, supply: String(last.supply), peakEscrow: String(escrow), remainingLiabilities: String(last.liabilities) },
    checkpoint: { height, block, stateRoot },
  };
}

function readReceipt(path) {
  const fd = openSync(path, constants.O_RDONLY | constants.O_NONBLOCK);
  try {
    const info = fstatSync(fd);
    assert.ok(info.isFile() && info.size <= MAX_RECEIPT_BYTES, 'Expected a bounded regular receipt file');
    const bytes = Buffer.alloc(info.size + 1);
    let used = 0;
    while (used < bytes.length) {
      const size = readSync(fd, bytes, used, bytes.length - used, null);
      if (size === 0) break;
      used += size;
    }
    assert.equal(used, info.size, 'Receipt changed during reading');
    return bytes.subarray(0, used);
  } finally {
    closeSync(fd);
  }
}

function main([path, sha256, ...rest]) {
  if (path === '--help') {
    console.log('Usage: node scripts/integrations/sovereign-testnet-receipt.mjs native-stock-replay.json TRUSTED_SHA256');
    return;
  }
  if (!path || !sha256 || rest.length) throw new Error('A receipt file and its trusted SHA-256 are required');
  const result = inspectSovereignTestnetReceipt(readReceipt(path), sha256);
  console.log(JSON.stringify(result, null, 2));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    main(process.argv.slice(2));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 2;
  }
}
