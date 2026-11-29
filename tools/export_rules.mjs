// Rebuild the Python rule data from the bundled, unmodified Yomitan descriptors.
// Build time only: end users do not need Node or a browser extension.
import fs from 'node:fs';
import {japaneseTransforms} from '../vendor/dictionary_engine/ja/japanese-transforms.js';
import {koreanTransforms} from '../vendor/dictionary_engine/ko/korean-transforms.js';

const output = {};
for (const descriptor of [japaneseTransforms, koreanTransforms]) {
    const rules = [];
    for (const [name, transform] of Object.entries(descriptor.transforms)) {
        for (const rule of transform.rules) {
            const regex = rule.isInflected.source;
            const suffix = regex.slice(rule.type === 'wholeWord' ? 1 : 0, -1);
            if (!['suffix', 'wholeWord'].includes(rule.type) || /[\\[\]().*+?{}|]/u.test(suffix)) {
                throw new Error(`Cannot export a non-literal rule: ${name} / ${regex}`);
            }
            const replacement = rule.type === 'suffix' ? rule.deinflected : rule.deinflect('');
            // Verify that exporting data does not change the JS replacement function.
            const sample = rule.type === 'suffix' ? `語${suffix}` : suffix;
            const expected = rule.type === 'suffix' && suffix.length > 0 ? `語${replacement}` : replacement;
            if (rule.deinflect(sample) !== expected) throw new Error(`Rule mismatch: ${name}`);
            rules.push({name, type: rule.type, suffix, replacement,
                conditionsIn: rule.conditionsIn, conditionsOut: rule.conditionsOut});
        }
    }
    output[descriptor.language] = {conditions: descriptor.conditions, rules};
}
fs.writeFileSync(new URL('../data/language-rules.json', import.meta.url), JSON.stringify(output));
for (const [lang, data] of Object.entries(output)) console.log(`${lang}: ${data.rules.length} Yomitan rules`);
