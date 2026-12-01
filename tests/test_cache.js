const assert = require('assert');
const { ParlezCache } = require('../static/learn-cache.js');

const cache = new ParlezCache({ now: () => 1000, ttl: 100 });
cache.setCourse('A1', { level: 'A1' });
assert.deepStrictEqual(cache.getCourse('A1'), { level: 'A1' });
assert.strictEqual(cache.getCourse('A2'), null);

cache.setProgress({ xp: 5 });
assert.deepStrictEqual(cache.getProgress(), { xp: 5 });
cache.invalidateProgress();
assert.strictEqual(cache.getProgress(), null);

cache.setRewards({ total_xp: 10 });
assert.deepStrictEqual(cache.getRewards(), { total_xp: 10 });
cache.invalidateRewards();
assert.strictEqual(cache.getRewards(), null);

let now = 1000;
const expiring = new ParlezCache({ now: () => now, ttl: 100 });
expiring.setProgress({ xp: 1 });
now = 1101;
assert.strictEqual(expiring.getProgress(), null);
console.log('learn-cache tests passed');
