// SPDX-License-Identifier: Apache-2.0

/** Turbopack loader: runs {@link localize} with the dictionary named in its options. */

import { readFileSync } from 'node:fs';
import { localize } from './localize.mjs';

export default function localizeLoader(source) {
	const { dictionary } = this.getOptions();
	this.addDependency(dictionary);
	return localize(source, this.resourcePath, JSON.parse(readFileSync(dictionary, 'utf8')));
}
