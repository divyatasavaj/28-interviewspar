import test from 'node:test';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {createServer} from 'vite';
import {parseResumeMaxMegabytes, resumeMaxBytes, resumeMaxMegabytes} from '../src/utils/uploadLimits.js';

test('resume uploads retain the 10 MB default outside configured builds', () => {
  assert.equal(resumeMaxMegabytes, 10);
  assert.equal(resumeMaxBytes, 10 * 1024 * 1024);
});

test('resume size configuration accepts only whole limits from 1 to 10 MB', () => {
  for (const value of ['1', '4', '10']) assert.equal(parseResumeMaxMegabytes(value), Number(value));
  for (const value of [undefined, null, '', ' ', '0', '-1', '11', '4.5', '4.0', '4e0', '0x4', 'NaN', 'Infinity', '4 MB', true]) {
    assert.equal(parseResumeMaxMegabytes(value), 10, `Invalid setting ${String(value)} must use the default`);
  }
});

for (const configuredLimit of [undefined, '4']) {
  const expectedLimit = configuredLimit === undefined ? 10 : 4;
  test(`${expectedLimit} MB build rejects oversize resumes before fetching and allows the exact limit`, async () => {
    const server = await createServer({
      root: fileURLToPath(new URL('..', import.meta.url)),
      configFile: false,
      appType: 'custom',
      logLevel: 'error',
      server: {middlewareMode: true, ws: false},
      define: {'import.meta.env': JSON.stringify({VITE_RESUME_MAX_MB: configuredLimit})},
    });
    const originalFetch = globalThis.fetch;
    const originalStorage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
    try {
      const limits = await server.ssrLoadModule('/src/utils/uploadLimits.js');
      const {uploadResume} = await server.ssrLoadModule('/src/api/auth.js');
      assert.equal(limits.resumeMaxMegabytes, expectedLimit);
      assert.equal(limits.resumeMaxBytes, expectedLimit * 1024 * 1024);
      let calls = 0;
      globalThis.fetch = async (url, options) => {
        calls += 1;
        assert.equal(url, '/api/resume/upload');
        assert.equal(options.body.get('file').size, limits.resumeMaxBytes);
        return Response.json({id: 'synthetic-resume'});
      };
      await assert.rejects(uploadResume({size: limits.resumeMaxBytes + 1}, true), {
        message: `Resume must be ${expectedLimit} MB or smaller.`,
      });
      assert.equal(calls, 0);
      Object.defineProperty(globalThis, 'localStorage', {configurable: true, value: {getItem: () => null}});
      const file = new Blob([new Uint8Array(limits.resumeMaxBytes)], {type: 'application/pdf'});
      assert.equal((await uploadResume(file, true)).id, 'synthetic-resume');
      assert.equal(calls, 1);
    } finally {
      globalThis.fetch = originalFetch;
      if (originalStorage) Object.defineProperty(globalThis, 'localStorage', originalStorage);
      else delete globalThis.localStorage;
      await server.close();
    }
  });
}
