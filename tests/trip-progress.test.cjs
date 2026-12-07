const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, '../web/trip-progress.js'), 'utf8');
const {measureRoute} = vm.runInNewContext(script + '\n;({measureRoute})');

test('reports progress on a road with unequal segments and duplicate vertices', () => {
  const locate = measureRoute([[0, 0], [0.01, 0], [0.01, 0], [0.03, 0]]);
  const middle = locate(0.015, 0.00005, 10);
  assert.equal(middle.state, 'onRoute');
  assert.ok(Math.abs(middle.fraction - 0.5) < 1e-8);
  assert.equal(locate(0, 0, 10).fraction, 0);
  assert.equal(locate(0.03, 0, 10).fraction, 1);
  assert.equal(locate(0.015, 0.01, 10).state, 'offRoute');
});

test('withholds mileage at ambiguous crossings and on zero-length routes', () => {
  const locate = measureRoute([[-0.01,-0.01], [0.01,0.01], [-0.01,0.01], [0.01,-0.01]]);
  assert.equal(locate(0, 0, 8).state, 'ambiguous');
  assert.equal(measureRoute([[1,2],[1,2]])(1,2,8).state, 'noGeometry');
});

test('uses the short segment across the date line', () => {
  const locate = measureRoute([[179.99,52], [-179.99,52]]);
  assert.ok(Math.abs(locate(180,52,10).fraction - 0.5) < 1e-8);
});
