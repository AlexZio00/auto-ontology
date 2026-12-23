// SPDX-License-Identifier: Apache-2.0

/**
 * Compares the dictionary with the texts the app shows now.
 *
 *   pnpm i18n:check            lists texts without a translation, exits 1 if any
 *   pnpm i18n:check --unused   also lists entries no source file uses any more
 *   pnpm i18n:check --types    also type-checks the translated sources, which
 *                              catches a translation that replaced a value the
 *                              code works with
 *
 * Run it after merging upstream: new and reworded texts show in English until
 * `i18n/ko.json` has them. A text that must stay in English goes in the
 * dictionary with itself as the translation.
 */

import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { localize } from './localize.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const dictionary = JSON.parse(readFileSync(path.join(root, 'i18n/ko.json'), 'utf8'));
const SKIP = /^(?:node_modules|\.next|generated|scripts|i18n|public|prisma|types|\..*)$/;

function* sources(dir) {
	for (const entry of readdirSync(dir, { withFileTypes: true })) {
		const full = path.join(dir, entry.name);
		if (entry.isDirectory()) {
			if (!SKIP.test(entry.name)) yield* sources(full);
		} else if (
			/(?<!\.d)\.tsx?$/.test(entry.name) &&
			!/\.(?:test|config)\.tsx?$/.test(entry.name)
		)
			yield full;
	}
}

const seen = new Set();
const missing = new Map();
const broken = [];
const files = [...sources(root)];
for (const file of files) {
	const name = path.relative(root, file);
	localize(readFileSync(file, 'utf8'), name, dictionary, ({ key, line, translated }) => {
		seen.add(key);
		if (!translated && !missing.has(key)) missing.set(key, `${name}:${line}`);
	});
}
// A `{n}` in a translation that the English text does not have would be shown as is.
for (const [key, value] of Object.entries(dictionary))
	for (const slot of value.match(/\{\d+\}/g) ?? []) if (!key.includes(slot)) broken.push(key);

const unused = Object.keys(dictionary).filter((key) => !seen.has(key));
if (process.argv.includes('--json')) {
	console.log(JSON.stringify(Object.fromEntries(missing), null, '\t'));
} else {
	for (const [key, where] of missing) console.log(`missing  ${where}  ${JSON.stringify(key)}`);
	for (const key of broken) console.log(`broken   ${JSON.stringify(key)}`);
	if (process.argv.includes('--unused'))
		for (const key of unused) console.log(`unused   ${JSON.stringify(key)}`);
	console.log(
		`${seen.size} texts, ${missing.size} missing, ${broken.length} broken, ${unused.length} unused`,
	);
}

let typeErrors = 0;
if (process.argv.includes('--types')) {
	const config = ts.getParsedCommandLineOfConfigFile(
		path.join(root, 'tsconfig.json'),
		{ noEmit: true, incremental: false },
		{ ...ts.sys, onUnRecoverableConfigFileDiagnostic: () => {} },
	);
	const host = ts.createCompilerHost(config.options, true);
	const translated = new Set(files);
	const readFile = host.readFile.bind(host);
	host.getSourceFile = (file, options) => {
		const text = readFile(file);
		if (text === undefined) return undefined;
		const own = translated.has(path.normalize(file));
		const shown = own ? localize(text, path.relative(root, file), dictionary) : text;
		return ts.createSourceFile(file, shown, options, true);
	};
	const diagnostics = ts.getPreEmitDiagnostics(
		ts.createProgram(config.fileNames, config.options, host),
	);
	typeErrors = diagnostics.length;
	if (typeErrors)
		console.log(
			ts.formatDiagnostics(diagnostics, {
				getCanonicalFileName: (name) => name,
				getCurrentDirectory: () => root,
				getNewLine: () => '\n',
			}),
		);
	console.log(`${typeErrors} type error(s) in the translated sources`);
}
process.exitCode = missing.size || broken.length || typeErrors ? 1 : 0;
