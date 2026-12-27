// Run after `tsc -p web/tsconfig.json`:  node --test web/tests/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { SseParser, applyOperations, getPointer, resolve, safeLink, setPointer } from '../../server/static/js/core/protocol.js';
import { project } from '../../server/static/js/core/map.js';

test('SSE events survive arbitrary chunk boundaries', () => {
  const stream = 'data: {"type":"A"}\n\ndata: {"type":"B"}\r\n\r\n';
  for (let i = 0; i < stream.length; i++) {
    const p = new SseParser();
    assert.deepEqual([...p.push(stream.slice(0, i)), ...p.push(stream.slice(i))].map(e => e.type), ['A', 'B']);
  }
});

test('A2UI create, update and delete', () => {
  const s = applyOperations(new Map(), [
    { version: '1.0', createSurface: { surfaceId: 'x', components: [{ id: 'root', component: 'Text', text: { '@path': '/a' } }], dataModel: { a: 'one' } } },
    { version: '1.0', updateDataModel: { surfaceId: 'x', path: '/a', value: 'two' } },
  ]);
  assert.equal(resolve(s.get('x'), s.get('x').components.get('root').text), 'two');
  applyOperations(s, [{ version: '1.0', deleteSurface: { surfaceId: 'x' } }]);
  assert.equal(s.size, 0);
  assert.throws(() => applyOperations(s, [{ version: '0.9' }]));
});

test('untrusted paths and links are rejected', () => {
  setPointer({}, '/__proto__/polluted', 1);
  assert.equal({}.polluted, undefined);
  assert.equal(getPointer({}, '/constructor'), undefined);
  assert.equal(safeLink('javascript:alert(1)'), null);
});

test('schematic map draws every feature inside the box', () => {
  const shapes = project({ a: [{ geometry: { type: 'Point', coordinates: [0, 51] }, properties: {} },
    { geometry: { type: 'LineString', coordinates: [[0, 51], [0.01, 51.01]] }, properties: { color: '#d93025' } }] });
  assert.equal(shapes.length, 2);
  assert.ok(shapes.every(s => !s.d.includes('NaN')));
});

test('WAV header matches the data', async () => {
  const { encodeWav } = await import('../../server/static/js/core/wav.js');
  const view = new DataView(encodeWav(new Float32Array(4800).fill(2), 48000));
  assert.equal(view.byteLength, 44 + 1600 * 2);
  assert.equal(view.getUint32(24, true), 16000);
  assert.equal(view.getInt16(44, true), 32767);
});
