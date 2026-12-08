const test = require('node:test');
const assert = require('node:assert/strict');
const { bearings, caption } = require('../web/camera-symbols.js');

test('compass names and degree values preserve multiple reported directions', () => {
  const values = bearings({directions:[355, 175], direction:'N;S', azimuth:'360°', bearing:'south'});
  assert.deepEqual(values, [0, 180, 355, 175]);
  assert.equal(caption(values),'N (0°), S (180°), N (355°), S (175°)');
  assert.deepEqual(bearings({'camera:direction':'east-northeast'}),[67.5]);
});

test('unknown lens direction and road directions do not imply a bearing', () => {
  assert.deepEqual(bearings({roadDirection:'Northbound', angle:75, heading:-1, direction:'over 360'}),[]);
  assert.equal(caption(bearings({})), 'Unpublished');
});
