// GPL-3.0-or-later. Storage adapter only: matching, row conversion, filtering,
// deduplication, deinflection and ranking remain in unmodified upstream code.
import {DatabaseSync} from 'node:sqlite';
import {inflateSync} from 'node:zlib';
import {existsSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {DictionaryDatabase} from './vendor/dictionary_engine/js/dictionary/dictionary-database.js';

globalThis.IDBKeyRange ??= {
    only: (value) => ({value}),
    bound: () => { throw new Error('This embedded store supports exact lookup only'); },
};

export class SqliteDictionaryDatabase extends DictionaryDatabase {
    constructor(path) {
        super();
        this.sqlite = new DatabaseSync(path, {readOnly: true});
        this.schema = this.sqlite.prepare('PRAGMA user_version').get().user_version;
        if (![2, 3].includes(this.schema)) {
            throw new Error('Extract the complete updated data directory (dictionary schema 2 or 3 required)');
        }
        this.sqlite.exec('PRAGMA mmap_size=268435456; PRAGMA cache_size=-16384;');
        this.stores = [{sqlite: this.sqlite, schema: this.schema}];
        const customPath = join(dirname(path), 'custom.sqlite3');
        if (existsSync(customPath)) {
            const custom = new DatabaseSync(customPath, {readOnly: true});
            const schema = custom.prepare('PRAGMA user_version').get().user_version;
            if (schema !== 3) {
                custom.close();
                this.sqlite.close();
                throw new Error('Unsupported custom dictionary database version');
            }
            custom.exec('PRAGMA cache_size=-8192; PRAGMA busy_timeout=15000;');
            this.stores.push({sqlite: custom, schema});
        }
        this.statements = new Map();
        this.rowCache = new Map();
        this.rowCacheBytes = 0;
    }

    _rows(table, field, value) {
        const allowed = {terms: ['expression', 'reading', 'sequence'], termMeta: ['expression'], tagMeta: ['name'],
            kanji: ['character'], kanjiMeta: ['character']};
        if (!allowed[table]?.includes(field)) throw new Error(`Unsupported dictionary query ${table}.${field}`);
        const key = table + '.' + field+'.'+(this.language || 'all');
        const cacheKey = key+'\0'+value;
        const cached = this.rowCache.get(cacheKey);
        if (cached) {
            this.rowCache.delete(cacheKey);
            this.rowCache.set(cacheKey, cached);
            return cached.rows;
        }
        const rows = [];
        for (const [storeIndex, store] of this.stores.entries()) {
            if (store.schema === 2 && ['kanji', 'kanjiMeta'].includes(table)) continue;
            const statementKey = storeIndex + ':' + key;
            let statement = this.statements.get(statementKey);
            if (!statement) {
                const filter = this.language ? (table === 'terms' ? ' AND terms.language=?' :
                    ' AND dictionary IN (SELECT title FROM dictionaries WHERE language=?)') : '';
                const sql = table === 'terms' ?
                    `SELECT terms.*, definitions.glossary FROM terms JOIN definitions ON definitions.id=terms.definition_id WHERE terms.${field}=?${filter} ORDER BY terms.id` :
                    `SELECT * FROM ${table} WHERE ${field}=?${filter} ORDER BY id`;
                statement = store.sqlite.prepare(sql);
                this.statements.set(statementKey, statement);
            }
            for (const row of (this.language ? statement.all(value, this.language) : statement.all(value))) rows.push(row);
        }
        // User IDs start above the bundled range, preserving original bank order.
        // A bounded cache of this read-only store avoids repeated SQL/JSON work.
        // Reserve extra space for decoded objects as well as their source text.
        const bytes = rows.reduce((size, row) => size+512+4*(row.glossary?.length || row.data?.length || row.meanings?.length || 64), 0);
        if (bytes < 2**20) {
            this.rowCache.set(cacheKey, {rows, bytes});
            this.rowCacheBytes += bytes;
            while (this.rowCache.size > 512 || this.rowCacheBytes > 16*2**20) {
                const oldest = this.rowCache.keys().next().value;
                this.rowCacheBytes -= this.rowCache.get(oldest).bytes;
                this.rowCache.delete(oldest);
            }
        }
        return rows;
    }

    _decodeRow(table, row) {
        // Filter by the original upstream predicate before decoding glossaries
        // from other languages or disabled dictionaries.
        if (table === 'terms' && !Array.isArray(row.glossary)) {
            row.glossary = JSON.parse(typeof row.glossary === 'string' ? row.glossary : inflateSync(row.glossary).toString('utf8'));
        }
        if ((table === 'termMeta' || table === 'kanjiMeta') && typeof row.data === 'string') row.data = JSON.parse(row.data);
        if (table === 'kanji') {
            if (typeof row.meanings === 'string') row.meanings = JSON.parse(row.meanings);
            if (typeof row.stats === 'string') row.stats = JSON.parse(row.stats);
        }
        return row;
    }

    async _findMultiBulk(table, indexes, items, createQuery, predicate, createResult) {
        const results = [];
        for (let i = 0; i < items.length; ++i) {
            const query = createQuery(items[i]);
            const key = 'value' in query ? query.value : query.lower;
            if (!('value' in query) && (query.lower !== query.upper || query.lowerOpen || query.upperOpen)) {
                throw new Error('Only exact IndexedDB ranges are supported');
            }
            for (let j = 0; j < indexes.length; ++j) {
                for (const row of this._rows(table, indexes[j], key)) {
                    if (predicate(row, items[i])) {
                        results.push(createResult(this._decodeRow(table, row), {item: items[i], itemIndex: i, indexIndex: j}));
                    }
                }
            }
        }
        return results;
    }

    async _findFirstBulk(table, index, items, createQuery, predicate) {
        return items.map((item) => {
            const query = createQuery(item);
            return this._rows(table, index, 'value' in query ? query.value : query.lower).find((row) => predicate(row, item));
        });
    }

    async getDictionaryInfo() {
        return this.stores.flatMap(({sqlite}) => sqlite.prepare('SELECT info FROM dictionaries ORDER BY rowid').all())
            .map(({info}) => JSON.parse(info));
    }

    getDictionaries(language) {
        return this.stores.flatMap(({sqlite}) => sqlite.prepare('SELECT * FROM dictionaries WHERE language=? ORDER BY priority DESC, rowid').all(language))
            .map((row, index) => ({row, index}))
            .sort((a, b) => b.row.priority-a.row.priority || a.index-b.index)
            .map(({row}) => row);
    }

    close() { for (const {sqlite} of this.stores) sqlite.close(); }
}
