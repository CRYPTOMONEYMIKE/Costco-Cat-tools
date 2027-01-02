import { describe, expect, it } from 'vitest';
import { getDemo } from '../src/lib/demos';
import { buildVerdictModel, formatVerdictLines, verdictDownloadName } from '../src/lib/verdictCard';

describe('verdict card formatting', () => {
  it('formats paper, exit, gap, and the top problem coin for a trapped demo', () => {
    const demo = getDemo('trapped-dead');
    expect(demo).not.toBeNull();
    const model = buildVerdictModel(demo!, 'USD');
    expect(model.title).toBe('Costco Cat Honest Bags');
    expect(model.paperLabel).toMatch(/\$/);
    expect(model.exitLabel).toMatch(/\$/);
    expect(model.gapLabel).toMatch(/\$/);
    expect(model.gapPctLabel).toMatch(/%/);
    expect(model.topCoinLabel).toContain('DEAD');
    expect(model.topCoinLabel).toContain('Trapped');
    expect(model.footer).toContain('costcocat.com');

    const lines = formatVerdictLines(model);
    expect(lines[0]).toBe('Costco Cat Honest Bags');
    expect(lines.some((line) => line.startsWith('Paper Value:'))).toBe(true);
    expect(lines.some((line) => line.startsWith('Real Exit Value:'))).toBe(true);
    expect(lines.some((line) => line.startsWith('Gap:'))).toBe(true);
  });

  it('can format the same verdict in CAD when a CAD price is present', () => {
    const demo = getDemo('clean-blue')!;
    const usd = buildVerdictModel(demo, 'USD');
    const cad = buildVerdictModel(demo, 'CAD');
    expect(cad.paperLabel).not.toBe(usd.paperLabel);
    expect(cad.paperLabel).toMatch(/\$|CA/);
  });

  it('names the download file without leaking a full wallet address', () => {
    expect(verdictDownloadName('demo')).toBe('honest-bags-verdict-demo.png');
    expect(verdictDownloadName('EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v')).toContain('honest-bags-verdict-');
  });

  it('never uses Costco Cat as a trapped example in demo copy', () => {
    const trapped = getDemo('trapped-dead')!;
    const blob = JSON.stringify(trapped).toLowerCase();
    expect(blob).not.toContain('ccat');
    expect(blob).not.toContain('costco cat');
    expect(trapped.holdings.some((row) => row.label === 'Trapped')).toBe(true);
  });
});
