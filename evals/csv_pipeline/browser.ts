/** Bounded real Chrome/CDP journey, adapted from evidence/tasks/T019-browser-verification.mjs.
 * Node 24 built-ins only. Start an isolated fixture app/worker first.
 * node evals/csv_pipeline/browser.ts --base http://127.0.0.1:18081 --browser <chrome.exe>
 * No mocks, model paths, labels, browser profile reuse or release mutations.
 */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { parseArgs } from 'node:util';
import { qualityCountsMatch } from './browser-ui.ts';

const { values } = parseArgs({ options: { base: { type: 'string' }, browser: { type: 'string' }, output: { type: 'string' }, 'scenario-json': { type: 'string' } } });
type OriginalScenario = { releaseId: string; retryJobId: string; stableJobId: string; shiftedJobId: string; referenceId: string; recoverySignal: string };
const scenario: OriginalScenario | null = values['scenario-json'] ? JSON.parse(await readFile(values['scenario-json'], 'utf8')) : null;
if (scenario) {
  for (const id of [scenario.retryJobId, scenario.stableJobId, scenario.shiftedJobId, scenario.referenceId]) assert(/^[0-9a-f-]{36}$/.test(id));
  assert(resolve(scenario.recoverySignal).startsWith(resolve('.cache') + (process.platform === 'win32' ? '\\' : '/')));
}
const base = new URL(values.base ?? 'http://127.0.0.1:18081');
assert(base.protocol === 'http:' && base.hostname === '127.0.0.1' && !base.username && !base.password && base.pathname === '/' && !base.search && !base.hash, 'isolated loopback HTTP origin required');
assert(values.browser, '--browser must name an installed Chrome/Chromium executable');
const cache = resolve('.cache');
await mkdir(cache, { recursive: true });
const profile = await mkdtemp(join(cache, 'csv-browser-'));
const report = { scope: 'real browser, synthetic fixture, no actual model or calibration verification', started: new Date().toISOString(), origin: base.origin, browser: '', checks: [] as string[], errors: [] as string[], jobId: '', preparationId: '', status: 'running' };
if (scenario) report.scope = 'original frozen model with invented label-free inputs; score/lineage pagination and controlled data drift, no effectiveness or calibration evaluation';
const delay = (ms: number) => new Promise<void>(r => setTimeout(r, ms));
const deadline = Date.now() + 150_000;
const child = spawn(values.browser, ['--headless=new', '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', 'about:blank'], { windowsHide: true, stdio: 'ignore' });
child.on('error', e => report.errors.push(e.message));
const watchdog = setTimeout(() => { child.kill(); }, 155_000);
let socket: WebSocket | undefined;
let closeBrowser: (() => Promise<unknown>) | undefined;
async function connect(url: string) {
  const ws = new WebSocket(url);
  await new Promise<void>((ok, fail) => { const timer = setTimeout(() => fail(new Error('CDP connect timeout')), 5000); ws.onopen = () => { clearTimeout(timer); ok(); }; ws.onerror = () => { clearTimeout(timer); fail(new Error('CDP connection failed')); }; });
  let sequence = 0;
  const pending = new Map<number, { ok: (value: any) => void; fail: (error: Error) => void; timer: ReturnType<typeof setTimeout> }>();
  ws.onmessage = event => {
    const message = JSON.parse(String(event.data));
    if (message.id) {
      const request = pending.get(message.id);
      if (request) { clearTimeout(request.timer); pending.delete(message.id); message.error ? request.fail(new Error(JSON.stringify(message.error))) : request.ok(message.result); }
    } else if (message.method === 'Runtime.exceptionThrown') report.errors.push('Uncaught browser exception');
  };
  ws.onclose = () => { for (const request of pending.values()) { clearTimeout(request.timer); request.fail(new Error('CDP closed')); } pending.clear(); };
  return { ws, send(method: string, params: object = {}): Promise<any> { return new Promise((ok, fail) => {
    const id = ++sequence;
    const timer = setTimeout(() => { pending.delete(id); fail(new Error(`CDP timeout: ${method}`)); }, 8000);
    pending.set(id, { ok, fail, timer }); ws.send(JSON.stringify({ id, method, params }));
  }); } };
}
try {
  let port = '';
  for (let i = 0; i < 100; i++) {
    try { port = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]; break; } catch { await delay(100); }
  }
  assert(/^\d+$/.test(port), 'Chrome did not expose its temporary CDP endpoint');
  const debug = `http://127.0.0.1:${port}`;
  const version = await (await fetch(`${debug}/json/version`, { signal: AbortSignal.timeout(5000) })).json() as any;
  report.browser = version.Browser;
  const targets = await (await fetch(`${debug}/json/list`, { signal: AbortSignal.timeout(5000) })).json() as any[];
  const tab = await connect(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
  socket = tab.ws;
  closeBrowser = () => tab.send('Browser.close');
  await tab.send('Runtime.enable'); await tab.send('Page.enable'); await tab.send('DOM.enable');
  const evaluate = async (expression: string): Promise<any> => {
    assert(Date.now() < deadline, '150 second overall journey deadline');
    const result = await tab.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    assert(!result.exceptionDetails, JSON.stringify(result.exceptionDetails)); return result.result.value;
  };
  const wait = async (expression: string, timeoutMs = 30_000) => {
    const end = Math.min(deadline, Date.now() + timeoutMs);
    while (Date.now() < end) { if (await evaluate(expression)) return; await delay(150); }
    throw new Error(`Browser condition timed out: ${expression}`);
  };
  const contains = (text: string) => `document.body.innerText.includes(${JSON.stringify(text)})`;
  const counts = (accepted: number, rejected: number, duplicates: number, source: number) =>
    `(${qualityCountsMatch.toString()})(${JSON.stringify({ Accepted: accepted, Rejected: rejected, Duplicates: duplicates, 'Source rows': source })})`;
  const click = (selector: string) => evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  const fill = (selector: string, value: string) => evaluate(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,${JSON.stringify(value)}); el.dispatchEvent(new Event('input',{bubbles:true})); })()`);
  const submit = (selector: string) => evaluate(`document.querySelector(${JSON.stringify(selector)}).closest('form').requestSubmit()`);
  const upload = async (name: string) => {
    const { root } = await tab.send('DOM.getDocument');
    const { nodeId } = await tab.send('DOM.querySelector', { nodeId: root.nodeId, selector: '#csv-quality-upload' });
    await tab.send('DOM.setFileInputFiles', { nodeId, files: [resolve('data/fixtures/csv_pipeline', name)] });
  };
  await tab.send('Page.navigate', { url: new URL('/data', base).href });
  await wait(`!!document.querySelector('#csv-quality-upload')`);
  if (scenario) {
    await fill('#csv-saved-job', scenario.retryJobId); await submit('#csv-saved-job');
    await wait(`!!document.querySelector('[aria-label="Retry CSV processing"]')`);
    await click('[aria-label="Retry CSV processing"]'); await wait(counts(3, 0, 0, 3));
    report.checks.push('failed quality job opens through saved lookup and real Retry processing restores exact counts without reupload');
    const openStored = async (jobId: string) => {
      await tab.send('Page.reload'); await wait(`!!document.querySelector('#csv-saved-job')`);
      await fill('#csv-saved-job', jobId); await submit('#csv-saved-job');
      await wait(counts(1001, 0, 0, 1001));
      await fill('#csv-coverage-start', '2024-01-01T00:00:00Z');
      await fill('#csv-coverage-end', '2024-01-03T00:00:00Z'); await submit('#csv-coverage-start');
      await wait(contains('1001 accepted; 0 rejected; 1001 features; 1 warm-up; 1000 scoreable.'));
    };
    await openStored(scenario.stableJobId);
    await wait(`Array.from(document.querySelectorAll('button')).some(b => b.textContent === 'Request raw model scores' && !b.disabled)`);
    await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.textContent === 'Request raw model scores').click()`);
    await wait(contains('Raw model predictions'));
    const predictionRows = `Array.from(document.querySelectorAll('table')).find(t => t.caption?.textContent === 'Raw model predictions').querySelectorAll('tbody tr')`;
    await wait(`(${predictionRows}).length === 100`);
    const firstEvent = await evaluate(`(${predictionRows})[0].children[1].textContent`);
    await click('[aria-label="Prediction pages"] button:last-child');
    await wait(`(${predictionRows})[0].children[1].textContent !== ${JSON.stringify(firstEvent)}`);
    assert.equal(await evaluate(`(${predictionRows}).length`), 100);
    await click('[aria-label="Prediction pages"] button:first-child');
    await wait(`(${predictionRows})[0].children[1].textContent === ${JSON.stringify(firstEvent)}`);
    await wait(contains('Replay matches stored semantic digest'));
    assert(await evaluate(contains(scenario.releaseId)));
    report.checks.push('original model scores, one warm-up excluded, 100-row forward/back pagination and populated immutable lineage/replay');
    // Data-only monitoring uses the same frozen preparation, independently of scores.
    await openStored(scenario.stableJobId);
    await fill('#csv-reference-id', scenario.referenceId); await submit('#csv-reference-id');
    await wait(contains('Monitoring status: complete')); await wait(contains('No drift warning'));
    assert(await evaluate(contains('Reference sample: 1000; target sample: 1000 eligible records.')));
    report.checks.push('1000-eligible-record identical browser comparison is stable');
    await openStored(scenario.shiftedJobId);
    await writeFile(scenario.recoverySignal + '.stop', 'stop owned worker');
    for (let i = 0; i < 100; i++) {
      try { await readFile(scenario.recoverySignal + '.stopped'); break; } catch { await delay(100); }
      assert(i < 99, 'worker stop acknowledgement missing');
    }
    await fill('#csv-reference-id', scenario.referenceId); await submit('#csv-reference-id');
    await wait(contains('Monitoring status: queued'));
    await writeFile(scenario.recoverySignal + '.resume', 'restart owned worker');
    // Observe real lease expiry within the 120-second stage and 150-second journey.
    await wait(contains('Monitoring status: complete'), 120_000); await wait(contains('Distribution warning'));
    assert(await evaluate(contains('Reference sample: 1000; target sample: 1000 eligible records.')));
    report.checks.push('1000-eligible-record shifted browser comparison warns; stopped-worker job queued then completes after actual process restart');
  } else {
  await upload('mixed.csv');
  await wait(counts(1, 2, 1, 4));
  report.jobId = await evaluate("document.querySelector('.csv-quality-panel code').textContent");
  report.checks.push('mixed upload exact quality counts and accessible row table');
  assert(await evaluate("!!document.querySelector('table caption')"));
  await tab.send('Page.reload');
  await wait(`!!document.querySelector('#csv-saved-job')`);
  assert(!(await evaluate("!!document.querySelector('.csv-quality-result')")), 'fresh page must not silently restore prior selection');
  await fill('#csv-saved-job', report.jobId); await submit('#csv-saved-job');
  await wait(counts(1, 2, 1, 4));
  report.checks.push('reload and explicit stored quality job lookup without reupload');
  await upload('clean.csv'); await wait(counts(3, 0, 0, 3));
  await fill('#csv-coverage-start', '2024-01-01T00:00:00Z');
  await fill('#csv-coverage-end', '2024-01-03T00:00:00Z'); await submit('#csv-coverage-start');
  await wait(`document.querySelectorAll('[aria-label="Scrollable prepared records"] tbody tr').length === 3`);
  assert(await evaluate(contains('3 accepted; 0 rejected; 3 features; 1 warm-up; 2 scoreable.')));
  assert.deepEqual(await evaluate(`Array.from(document.querySelectorAll('[aria-label="Scrollable prepared records"] .csv-outcome-tag'), item => item.textContent)`), ['Warm-up', 'Scoreable', 'Scoreable']);
  await wait(contains('No approved model release is active. No scores were requested.'));
  assert(!(await evaluate(contains('Raw model predictions'))));
  report.checks.push('prepared records and warm-up, actual model explicitly blocked, no substituted scores');
  await wait(contains('Lineage receipts appear after a prediction run is available.'));
  report.checks.push('lineage empty state without fabricated prediction receipt');
  await fill('#csv-evaluation-id', 't054-missing-report'); await submit('#csv-evaluation-id');
  await wait(`!!document.querySelector('[aria-labelledby="csv-calibration-title"] [role="alert"]')`);
  assert(await evaluate(contains('calibration performance is unavailable')));
  report.checks.push('missing evaluation returns calibration unavailable');
  await wait(contains('Model readiness: no_active_release'));
  report.preparationId = await evaluate("document.querySelector('[aria-labelledby=\"csv-monitoring-title\"]').innerText.match(/Preparation: ([0-9a-f-]{36})/)[1]");
  await fill('#csv-reference-id', '00000000-0000-4000-8000-000000000054'); await submit('#csv-reference-id');
  await wait(contains('Monitoring status: unavailable'));
  await wait(contains('Performance unavailable: approved labels unavailable.'));
  report.checks.push('real worker monitoring missing-reference result, bounded operations and unavailable performance');
  }
  assert.equal(report.errors.length, 0, 'uncaught browser exceptions');
  report.status = 'passed';
} catch (error) {
  report.status = 'failed'; report.errors.push(String(error)); process.exitCode = 1;
} finally {
  await closeBrowser?.().catch(() => undefined);
  socket?.close(); child.kill(); clearTimeout(watchdog);
  const output = resolve(values.output ?? '.cache/csv-browser-receipt.json');
  await writeFile(output, JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify({ receipt: output, ...report }, null, 2));
}
