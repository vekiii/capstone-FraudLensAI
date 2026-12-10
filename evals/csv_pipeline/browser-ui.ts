/** Standalone DOM predicate, serialized into CDP; no application/API imports. */
export function qualityCountsMatch(expected: Record<string, number>, root: ParentNode = document): boolean {
  const region = root.querySelector('[aria-label="Dataset row counts"]');
  if (!region) return false;
  const cards = [...region.querySelectorAll('.csv-stat-card')];
  return Object.entries(expected).every(([label, count]) => {
    const matching = cards.filter(card => card.querySelector('span')?.textContent?.trim() === label);
    if (matching.length !== 1) return false;
    const text = matching[0].querySelector('strong')?.textContent?.trim().replace(/[\s,]/g, '');
    return !!text && /^\d+$/.test(text) && Number(text) === count;
  });
}
