import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';

const monitoring = readFileSync(new URL('../../site/assets/monitoring.js', import.meta.url), 'utf8');
const sponsors = readFileSync(new URL('../../site/assets/sponsors.js', import.meta.url), 'utf8');

async function browser({ privacy = {}, stored = false, brokenStorage = false, policy = true } = {}) {
  const requests = [], observers = [], timers = new Map(), storage = new Map();
  if (stored) storage.set('crackshot-metrics-disabled', 'yes');
  let nextTimer = 0;
  const element = () => ({ dataset: {}, append() {}, addEventListener() {}, cloneNode: element });
  const slot = { ...element(), dataset: { sponsorPlacement: 'home' }, firstElementChild: element(),
    contains: () => false, querySelector: () => true, replaceChildren(card) { this.card = card; } };
  const context = {
    URL, AbortSignal, performance: { now: () => 0 }, navigator: privacy,
    location: { href: 'https://22crackshot.com/hall' },
    localStorage: { getItem(key) { if (brokenStorage) throw Error('denied'); return storage.get(key); } },
    setTimeout(fn, ms) { timers.set(++nextTimer, { fn, ms }); return nextTimer; },
    clearTimeout(id) { timers.delete(id); },
    document: {
      visibilityState: 'visible', documentElement: { classList: { contains: () => false } },
      querySelector: () => null, querySelectorAll: selector => selector === '[data-sponsor-placement]' ? [slot] : [],
      createElement: element, head: { appendChild() {} }, addEventListener() {},
    },
    MutationObserver: class { observe() {} },
    IntersectionObserver: class {
      constructor(fn, options) { observers.push({ fn, options }); }
      observe() {} disconnect() {}
    },
    fetch: async (url, options = {}) => {
      requests.push({ url, method: options.method || 'GET' });
      return { ok: true, json: async () => ({
        campaign: { id: 'test', name: 'Supporter', headline: 'Club support', description: 'Example',
          linkLabel: 'Details', url: 'https://example.org/' }, token: 'test-token',
      }) };
    },
  };
  context.window = context;
  vm.createContext(context);
  if (policy) vm.runInContext(monitoring, context);
  vm.runInContext(sponsors, context);
  for (const observer of observers) observer.fn([{ isIntersecting: true, intersectionRatio: 1 }]);
  await new Promise(resolve => setImmediate(resolve));
  return { requests, storage, slot, context, tick() {
    for (const [id, timer] of timers) if (timer.ms === 1000) { timers.delete(id); timer.fn(); }
  } };
}

test('sponsors display but never count when privacy preferences prevent measurement', async () => {
  for (const options of [
    { privacy: { globalPrivacyControl: true } }, { privacy: { doNotTrack: '1' } },
    { stored: true }, { brokenStorage: true }, { policy: false },
  ]) {
    const b = await browser(options);
    assert.equal(b.slot.card.className, 'sponsor-card sponsor-card--paid');
    b.tick();
    assert.deepEqual(b.requests.map(r => r.method), ['GET'], JSON.stringify(options));
  }
});

test('an allowed visible sponsor counts after the interval, unless preferences change before sending', async () => {
  const allowed = await browser();
  assert.deepEqual(allowed.requests.map(r => r.method), ['GET']);
  allowed.tick();
  assert.deepEqual(allowed.requests.map(r => r.method), ['GET', 'POST']);
  for (const change of [
    b => b.storage.set('crackshot-metrics-disabled', 'yes'),
    b => { b.context.navigator.globalPrivacyControl = true; },
  ]) {
    const b = await browser();
    change(b);
    b.tick();
    assert.deepEqual(b.requests.map(r => r.method), ['GET']);
  }
});
