// SPDX-License-Identifier: Apache-2.0

import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import dictionary from './ko.json';
import { localize } from './localize.mjs';

const ko = {
	Save: '저장',
	Active: '유효',
	'Delete {0} tables?': '테이블 {0}개를 삭제하시겠습니까?',
	'Only {0} of {1} rows': '행 {1}개 중 {0}개만',
	'Failed to save.': '저장하지 못했습니다.',
};
const run = (source: string, file = 'components/A.tsx'): string => localize(source, file, ko);

describe('localize', () => {
	it('translates text, attributes and error messages', () => {
		expect(run('const a = <p>Save</p>;')).toBe('const a = <p>{"저장"}</p>;');
		expect(run('const a = <B title="Save" />;')).toBe('const a = <B title={"저장"} />;');
		expect(run("setError('Failed to save.');")).toBe('setError("저장하지 못했습니다.");');
	});

	it('moves values to where the translation wants them', () => {
		expect(run('const a = <p>Only {x} of <b>{y}</b> rows</p>;')).toBe(
			'const a = <p>{"행 "}<b>{y}</b>{"개 중 "}{x}{"개만"}</p>;',
		);
		expect(run('const title = `Delete ${n} tables?`;')).toBe(
			'const title = `테이블 ${n}개를 삭제하시겠습니까?`;',
		);
	});

	it('leaves values the code works with alone', () => {
		for (const source of [
			"if (status === 'Active') go();",
			"const status = 'Active';",
			"enum S { Active = 'Active' }",
			"send({ status: 'Active' });",
			'const a = <code>Save</code>;',
		])
			expect(run(source)).toBe(source);
	});

	it('follows a translated label into the check that reads it', () => {
		expect(run("const icon = label.startsWith('Save') ? 1 : 2;")).toBe(
			'const icon = label.includes("저장") ? 1 : 2;',
		);
	});

	it('keeps the server message that useChat compares with', () => {
		const file = 'lib/useChat.ts';
		const source = readFileSync(path.join(__dirname, '..', file), 'utf8');
		expect(localize(source, file, dictionary)).toMatch(
			/CONVERSATION_IN_PROGRESS = ['"]Conversation in progress['"]/,
		);
	});

	it('returns a file with nothing to translate unchanged', () => {
		const source = "'use client';\n\nexport const a = 1;\n";
		expect(run(source)).toBe(source);
	});
});
