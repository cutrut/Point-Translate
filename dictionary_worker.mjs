// GPL-3.0-or-later. JSON-lines host for the ORIGINAL Yomitan lookup engine.
import {createInterface} from 'node:readline';
import {fileURLToPath} from 'node:url';
import {performance} from 'node:perf_hooks';
import {Translator} from './vendor/dictionary_engine/js/language/translator.js';
import {SqliteDictionaryDatabase} from './dictionary_database.mjs';

export function optionsFor(database, language) {
    const enabledDictionaryMap = new Map(database.getDictionaries(language).map((row, index) => [row.title, {
        index, priority: row.priority, allowSecondarySearches: false, useDeinflections: true,
        partsOfSpeechFilter: true, alias: '',
    }]));
    return {
        matchType: 'exact', deinflect: true, mainDictionary: enabledDictionaryMap.keys().next().value || '',
        sortFrequencyDictionary: null, sortFrequencyDictionaryOrder: 'ascending',
        removeNonJapaneseCharacters: true, primaryReading: '', textReplacements: [null],
        enabledDictionaryMap, excludeDictionaryDefinitions: null, searchResolution: 'letter',
        language, useAllFrequencyDictionaries: false,
    };
}

export function createEngine(path) {
    const database = new SqliteDictionaryDatabase(path);
    const translator = new Translator(database);
    translator.prepare();
    const options = new Map(['ja', 'ko', 'zh'].map((language) => [language, optionsFor(database, language)]));
    return {database, translator, options};
}

async function main() {
    const {database, translator, options} = createEngine(process.argv[2]);
    process.stdout.write(JSON.stringify({ready: true, engine: 'Yomitan Translator'}) + '\n');
    const input = createInterface({input: process.stdin, crlfDelay: Infinity});
    for await (const line of input) {
        let request;
        try {
            request = JSON.parse(line);
            let result;
            if (request.action === 'lookup') {
                if (!options.has(request.language)) throw new Error('Unsupported language');
                result = await translator.findTerms('group', request.text, options.get(request.language));
                if (!request.full) {
                    result = {originalTextLength: result.originalTextLength,
                        entries: result.dictionaryEntries.slice(0,32).map((entry) => ({
                            id: entry.definitions[0]?.id || 0,
                            headwords: entry.headwords.map(({term, reading, sources}) => ({term, reading, sources})),
                        }))};
                }
            } else if (request.action === 'kanji') {
                if (!options.has(request.language)) throw new Error('Unsupported language');
                result = await translator.findKanji(request.text, options.get(request.language));
            } else { throw new Error('Unknown worker action'); }
            process.stdout.write(JSON.stringify({id: request.id, result}) + '\n');
        } catch (error) {
            process.stdout.write(JSON.stringify({id: request?.id, error: String(error.stack || error)}) + '\n');
        } finally {
            performance.clearMarks(); performance.clearMeasures();
        }
    }
    database.close();
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
