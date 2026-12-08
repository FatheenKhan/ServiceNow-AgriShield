#!/usr/bin/env node
// Build servicenow/background_scripts/create_columns.js from schema.json.
//   node servicenow/tools/generate_create_columns.js
'use strict';
const fs = require('fs');
const path = require('path');

const root = path.join(__dirname, '..');

function build() {
    const schema = JSON.parse(fs.readFileSync(path.join(root, 'tables', 'schema.json'), 'utf8'));
    const spec = {
        tables: schema.tables.map((t) => {
            const table = { suffix: t.suffix, label: t.label, extends: t.extends || '' };
            if (t.number_prefix) table.number_prefix = t.number_prefix;
            table.fields = t.fields.map((f) => {
                const field = { name: f.name, label: f.label, type: f.type };
                for (const key of ['max_length', 'mandatory', 'unique', 'display', 'reference', 'choices', 'default', 'inherited_from']) {
                    if (f[key] !== undefined) field[key] = f[key];
                }
                return field;
            });
            return table;
        }),
    };
    const template = fs.readFileSync(path.join(__dirname, 'create_columns.template.js'), 'utf8');
    const body = JSON.stringify(spec, null, 4).replace(/\n/g, '\n    ');
    return template.replace('/*SPEC*/null/*END SPEC*/', body);
}

module.exports = { build };

if (require.main === module) {
    const out = path.join(root, 'background_scripts', 'create_columns.js');
    fs.writeFileSync(out, build());
    console.log('wrote ' + path.relative(process.cwd(), out));
}
