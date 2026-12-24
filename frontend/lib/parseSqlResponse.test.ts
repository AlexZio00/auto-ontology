// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { parseSqlResponse } from './parseSqlResponse';

const cells = (text: string) => parseSqlResponse(text)?.rows.map((row) => ({ ...row }));

describe('parseSqlResponse', () => {
	it('keeps every digit of a long integer', () => {
		expect(cells('[{"id":9007199254740993},{"id":-9007199254740995}]')).toEqual([
			{ id: '9007199254740993' },
			{ id: '-9007199254740995' },
		]);
		expect(cells('["[{\\"id\\":9007199254740993}]"]')).toEqual([{ id: '9007199254740993' }]);
	});

	it('leaves other numbers and text as they were', () => {
		expect(cells('[{"n":72,"rate":0.1234567890123456,"code":"0012345678901234567"}]')).toEqual([
			{ n: '72', rate: String(0.1234567890123456), code: '0012345678901234567' },
		]);
	});

	it('shows a JSON value as JSON', () => {
		expect(cells('[{"settings":{"a":1},"tags":["x","y"],"none":null}]')).toEqual([
			{ settings: '{"a":1}', tags: '["x","y"]', none: '' },
		]);
	});
});
