// T050 API/UI wire compatibility supplement. This does not run a browser.
// Usage: node evidence/tasks/csv-mlops-m5-decode-check.mjs .cache/t050-<receipt-root>
import { readFileSync } from 'node:fs';
import { resolve, relative, isAbsolute } from 'node:path';
import { decodeMonitoring, decodeOperations } from '../../web/src/csv-pipeline/monitoring-contracts.ts';

const root = resolve(process.argv[2] ?? '');
const within = relative(resolve('.cache'), root);
if (!within || within.startsWith('..') || isAbsolute(within)) throw Error('Expected ignored .cache receipt directory');
for (const name of ['stable', 'shifted', 'operations']) {
  const value = JSON.parse(readFileSync(resolve(root, `${name}.json`), 'utf8'));
  (name === 'operations' ? decodeOperations : decodeMonitoring)(value);
  console.log(`${name}: production frontend decoder accepted actual API receipt`);
}
