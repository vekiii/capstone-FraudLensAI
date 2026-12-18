import { afterEach, describe, expect, it } from 'vitest';
import { qualityCountsMatch } from '../../evals/csv_pipeline/browser-ui';

afterEach(() => document.body.replaceChildren());
const expected = { Accepted: 1, Rejected: 2, Duplicates: 1, 'Source rows': 4 };
function cards(values: Record<string, number>) {
  document.body.innerHTML = '<section aria-label="Dataset row counts">' + Object.entries(values)
    .map(([label, count]) => `<article class="csv-stat-card"><span>${label}</span><strong>${count}</strong></article>`).join('') + '</section>';
}
describe('real browser quality assertions', () => {
  it('matches the structured counts without depending on the retired summary sentence', () => {
    cards(expected); expect(qualityCountsMatch(expected)).toBe(true);
    const injected = new Function('return (' + qualityCountsMatch.toString() + ')')() as typeof qualityCountsMatch;
    expect(injected(expected)).toBe(true);
  });
  it('fails if any individual count is wrong or missing', () => {
    for (const label of Object.keys(expected)) {
      cards({ ...expected, [label]: 999 }); expect(qualityCountsMatch(expected)).toBe(false);
      document.querySelector(`[aria-label="Dataset row counts"]`)!.children[Object.keys(expected).indexOf(label)].remove();
      expect(qualityCountsMatch(expected)).toBe(false);
    }
  });
  it('does not accept stale text or counts outside the accessible quality region', () => {
    cards(expected);
    document.querySelector('section')!.removeAttribute('aria-label');
    document.body.append('1 accepted, 2 rejected, 1 duplicates from 4 source rows.');
    expect(qualityCountsMatch(expected)).toBe(false);
  });
});
