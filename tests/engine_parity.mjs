// Compare COMPLETE ordered engine results against original Yomitan IndexedDB.
// Fixture rows are selected independently from the original dictionary ZIPs.
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {fileURLToPath} from 'node:url';
import {performance} from 'node:perf_hooks';
import {indexedDB, IDBKeyRange} from 'fake-indexeddb';
import {DictionaryDatabase} from '../vendor/dictionary_engine/js/dictionary/dictionary-database.js';
import {Translator} from '../vendor/dictionary_engine/js/language/translator.js';
import {createEngine, optionsFor} from '../dictionary_worker.mjs';

globalThis.indexedDB = indexedDB;
globalThis.IDBKeyRange = IDBKeyRange;
globalThis.self = {constructor: {name: 'Window'}};
// DictionaryDatabase's media worker is irrelevant to term lookup in Node.
globalThis.Worker = class { addEventListener() {} terminate() {} };
const root = new URL('../', import.meta.url);
const cases = JSON.parse(readFileSync(new URL('cjk-cursor-cases.json', import.meta.url)));

if (process.argv[2] === '--keys') {
    const translator = new Translator({});
    translator.prepare();
    const keys = {ja: new Set(), ko: new Set(), zh: new Set()};
    for (const test of cases) {
        const options = optionsFor({getDictionaries: () => []}, test.language);
        const text = translator._getJapaneseChineseKoreanOnlyText(test.text);
        for (const {deinflectedText} of translator._getAlgorithmDeinflections(text, options)) {
            keys[test.language].add(deinflectedText);
        }
    }
    writeFileSync(process.argv[3], JSON.stringify(Object.fromEntries(Object.entries(keys).map(([key, set]) => [key, [...set]]))));
    console.log('Independent fixture search keys:', Object.fromEntries(Object.entries(keys).map(([key, set]) => [key, set.size])));
    process.exit(0);
}

const fixture = JSON.parse(gunzipSync(readFileSync(new URL('reference-dictionary.json.gz', import.meta.url))));
const reference = new DictionaryDatabase();
await reference.prepare();
for (const name of ['terms', 'tagMeta', 'termMeta', 'dictionaries']) {
    if (fixture[name].length) await reference.bulkAdd(name, fixture[name], 0, fixture[name].length);
}
const original = new Translator(reference);
original.prepare();
const embedded = createEngine(process.env.POINT_TRANSLATE_DICTIONARY || fileURLToPath(new URL('data/cjk.sqlite3', root)));
const times = [];
const report = [];
for (const test of cases) {
    const options = embedded.options.get(test.language);
    const expected = await original.findTerms('group', test.text, options);
    const started = performance.now();
    const actual = await embedded.translator.findTerms('group', test.text, options);
    times.push(performance.now()-started);
    try {
        assert.deepStrictEqual(actual, expected);
    } catch (error) {
        writeFileSync(new URL('parity-mismatch.json', import.meta.url), JSON.stringify({test, actual, expected}, null, 2));
        console.error(`Engine differs at ${test.id}. Full output: tests/parity-mismatch.json`);
        process.exit(1);
    }
    report.push({id: test.id, text: test.text, language: test.language,
        length: actual.originalTextLength, candidates: actual.dictionaryEntries.slice(0,5).map((entry) => ({
            id: entry.definitions[0]?.id, term: entry.headwords[0].term, reading: entry.headwords[0].reading,
            sources: entry.headwords[0].sources,
        }))});
    performance.clearMarks(); performance.clearMeasures();
}
times.sort((a,b) => a-b);
const summary = {cases: cases.length, mismatches: 0, referenceRows: fixture.terms.length,
    engineMs: {median: times[Math.floor(times.length/2)], p95: times[Math.floor(times.length*.95)], max: times.at(-1)},
    scope: 'Complete ordered findTerms(group) output including sources, lengths, tags, definitions and rankings. SQLite adapter versus upstream IndexedDB with independent original-ZIP fixture.',
    results: report};
writeFileSync(new URL('engine-parity-results.json', import.meta.url), JSON.stringify(summary, null, 2)+'\n');
console.log(JSON.stringify({...summary, results: undefined}, null, 2));
embedded.database.close();
reference.close();
