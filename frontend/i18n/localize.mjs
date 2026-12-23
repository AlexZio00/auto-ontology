// SPDX-License-Identifier: Apache-2.0

/**
 * Replaces the English text a component shows with another language, at build time.
 *
 * The components stay as upstream wrote them. This module parses one source
 * file, finds text only in places that reach the screen (JSX text, attributes
 * such as `title` and `placeholder`, label tables, error messages), and swaps
 * each one that the dictionary holds. A string anywhere else, such as a value
 * the code compares or sends to the server, is never touched.
 *
 * A message with values in it is one entry: `Delete {0} tables` for
 * `Delete {count} tables`, and for a template literal alike. An element inside
 * a sentence counts as a value too, so the translation can move it.
 */

import ts from 'typescript';

/** JSX attributes and object properties whose string values are shown. */
const TEXT_NAME =
	/^(?:aria-?label|aria-(?:description|valuetext|roledescription|placeholder)|title|alt|label|placeholder|hint|text|heading|subtitle|subheading|description|message|error|detail|tooltip|caption|info|body|note|helper|helperText|emptyText|emptyMessage|noun|singular|plural|prefix|suffix|blurb|summary|copy|reason|warning|cta|action|header|verb|unit|legend|question|prompt|children|cell|group|steps|slotContent|\w+Header|\w+(?:Label|Title|Text|Message|Placeholder|Description|Hint|Tooltip|Heading|Subtitle|Noun|Name|Error|Copy|Reason|Note|Warning))$/;
/** Never text, although the pattern above would take them. */
const NOT_TEXT_NAME =
	/^(?:className|\w+ClassName|displayName|fileName|filename|fieldName|\w*(?:Column|Table|Schema|Database|Token|Header|Cookie|Param|Tag|Event|Icon|Model|Field)Name|iconName|animationName|providerName|clientName|toolName)$/;
/** Variables that hold text or a table of texts. */
const TEXT_VARIABLE =
	/(?:label|title|text|message|heading|description|placeholder|hint|tooltip|subtitle|noun|caption|note|copy|reason|summary|warning|verb|blurb|LABELS?|TITLES?|TEXTS?|MESSAGES?|DESCRIPTIONS?|HINTS?|COPY|PLACEHOLDERS?|TOOLTIPS?|NOUNS?|HEADINGS?|OPTIONS|SUGGESTIONS|UNITS|MONTHS|HEADERS|ERRORS?|NOTES?|REASONS?|VERBS?|\w+_STEP|Labels|Titles|Messages|Descriptions|Error)$/i;
/** Functions whose return value is text. */
const TEXT_FUNCTION =
	/(?:label|title|text|message|heading|description|placeholder|hint|tooltip|noun|summary|reason|note|copy|warning|count|plural|pluralize|ago|error|errorMessage|caption|phrase|sentence)$/i;
/** Calls whose arguments are text: `setError('…')`, `toast.error('…')`, `new Error('…')`. */
const TEXT_CALL =
	/^(?:set\w*(?:Error|Message|Notice|Warning|Status|Toast|Text|Alert|Announcement)|radio|certificationOption|toast|notify|announce|showToast|showError|onError|pluralize|plural|fail|Error|\w+Error|getErrorMessage|errorMessage|extractErrorMessage|messageFrom|toErrorMessage)$/;
const TOAST_METHOD = /^(?:success|error|info|warning|message|loading|show)$/;

/** Route handlers and server code answer programs too: only their error texts are shown. */
const SERVER_FILE = /(?:^|\/)(?:app\/api\/|lib\/server\/|frontend\/auth\/|openapi)|^auth\//;
const SERVER_TEXT_NAME = /^(?:error|message|detail)$/;

const ENTITIES = {
	amp: '&',
	lt: '<',
	gt: '>',
	quot: '"',
	apos: "'",
	nbsp: '\u00a0',
	ldquo: '“',
	rdquo: '”',
	lsquo: '‘',
	rsquo: '’',
	hellip: '…',
	mdash: '—',
	ndash: '–',
	middot: '·',
	larr: '←',
	rarr: '→',
	times: '×',
};

const decode = (text) =>
	text.replace(/&(?:#(\d+)|#x([0-9a-f]+)|(\w+));/gi, (whole, dec, hex, name) => {
		if (dec) return String.fromCodePoint(Number(dec));
		if (hex) return String.fromCodePoint(Number.parseInt(hex, 16));
		return ENTITIES[name] ?? whole;
	});

/** JSX text as React renders it: line breaks and the indentation around them go. */
const jsxText = (raw) => {
	const lines = raw.split(/\r?\n/);
	return decode(
		lines
			.map((line, i) => {
				let out = line.replace(/\t/g, ' ');
				if (i > 0) out = out.replace(/^ +/, '');
				if (i < lines.length - 1) out = out.replace(/ +$/, '');
				return out;
			})
			.filter(Boolean)
			.join(' '),
	);
};

/**
 * Reads as a sentence or a phrase wherever it stands: a capital, then more words
 * ("Failed to save", "Term: {0}"). Values the code works with do not look like this.
 */
const isPhrase = (key) =>
	/^(?:M{3,4}|DD)[ /].*Y{4}/.test(key) ||
	/^\{\d+\} of the /.test(key) ||
	(/^(?:\{\d+\} )?['"“]?[A-Z][\p{L}’']*,?(?::? .*\p{L}{2}|:? \{\d+\})/u.test(key) &&
		!/^(?:SELECT|INSERT|UPDATE|DELETE|CREATE|WITH|PREDICT|FROM) /.test(key));

const hasWord = (key) => /\p{L}{2,}/u.test(key.replace(/\{\d+\}/g, ''));

/** Class lists, colour tokens, CSS and sample hosts or keys, which are not sentences. */
const isCode = (raw) => {
	const key = raw.replace(/\{\d+\}/g, '').trim();
	const tokens = key.split(/\s+/);
	return (
		/^[A-Z]{2,4}$/.test(key) ||
		/[{};]\s*\n|^@/.test(key) ||
		(tokens.every((t) => /^[a-z0-9:\-[\]#.,%/()]+$/.test(t)) &&
			tokens.some((t) => /[a-z\]]-|:|\[/.test(t))) ||
		(tokens.length === 1 &&
			/[a-z\d][._:/=@]+[a-z\d]|^[a-z]+(?:[_-][a-z\d]+)+$|[A-Z\d]_[A-Z\d]/i.test(key))
	);
};

/** Same words, written once in the dictionary whatever the spaces around them. */
const split = (key) => {
	const [, before, core, after] = /^(\s*)([\s\S]*?)(\s*)$/.exec(key);
	return { before, core, after };
};

const nameOf = (node) =>
	node && (ts.isIdentifier(node) || ts.isStringLiteral(node) || ts.isJsxNamespacedName?.(node))
		? node.getText().replace(/^['"]|['"]$/g, '')
		: '';

const isTextName = (name) => TEXT_NAME.test(name) && !NOT_TEXT_NAME.test(name);

const unwrap = (node) => {
	while (
		ts.isParenthesizedExpression(node) ||
		ts.isAsExpression(node) ||
		ts.isSatisfiesExpression(node) ||
		ts.isNonNullExpression(node)
	)
		node = node.expression;
	return node;
};

const isStringNode = (node) => ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node);

/** `'a ' + b + 'c'` as its operands, or null when no operand is a string. */
const concatParts = (node) => {
	if (!ts.isBinaryExpression(node) || node.operatorToken.kind !== ts.SyntaxKind.PlusToken)
		return null;
	const parts = [];
	const add = (n) => {
		const inner = unwrap(n);
		if (ts.isBinaryExpression(inner) && inner.operatorToken.kind === ts.SyntaxKind.PlusToken) {
			add(inner.left);
			add(inner.right);
		} else parts.push(inner);
	};
	add(node);
	return parts.some((p) => isStringNode(p) || ts.isTemplateExpression(p)) ? parts : null;
};

/**
 * @param {string} source
 * @param {string} file path, for the parser and for {@link onText}
 * @param {Readonly<Record<string, string>>} dictionary English text to translation
 * @param {(entry: { key: string, line: number, translated: boolean }) => void} [onText]
 *   called for every shown text found, translated or not
 * @returns {string} the source with every known text translated
 */
export function localize(source, file, dictionary, onText) {
	const sf = ts.createSourceFile(
		file,
		source,
		ts.ScriptTarget.Latest,
		true,
		file.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
	);
	const server = SERVER_FILE.test(file.replace(/\\/g, '/'));
	/** Replacements for the nodes seen so far, by start offset. */
	const edits = new Map();
	const done = new Set();

	const lookup = (key, node) => {
		const { before, core, after } = split(key);
		const known = Object.hasOwn(dictionary, core);
		if (!known && (!hasWord(core) || isCode(core))) return null;
		const hit = known ? dictionary[core] : undefined;
		onText?.({
			key: core,
			line: sf.getLineAndCharacterOfPosition(node.getStart()).line + 1,
			translated: hit !== undefined,
		});
		return hit === undefined ? null : before + hit + after;
	};
	const replace = (node, text) => edits.set(node.getStart(), { end: node.getEnd(), text });

	/** Source of [start, end) with the replacements inside it applied. */
	const render = (start, end) => {
		let out = '';
		let at = start;
		const inside = [...edits.entries()]
			.filter(([from, edit]) => from >= start && edit.end <= end)
			.sort(([a, x], [b, y]) => a - b || y.end - x.end);
		for (const [from, edit] of inside) {
			if (from < at) continue;
			out += source.slice(at, from) + edit.text;
			at = edit.end;
		}
		return out + source.slice(at, end);
	};

	/** A template literal for *text*, its `{n}` replaced by the n-th value. */
	const template = (text, values) =>
		'`' +
		text
			.split(/(\{\d+\})/)
			.map((part) => {
				const slot = /^\{(\d+)\}$/.exec(part);
				if (slot && values[slot[1]] !== undefined) return '${' + values[slot[1]] + '}';
				return part.replace(/[\\`]|\$(?=\{)/g, '\\$&');
			})
			.join('') +
		'`';

	/** Translate an expression whose value is shown. */
	const text = (raw) => {
		const node = unwrap(raw);
		if (done.has(node)) return;
		done.add(node);
		if (isStringNode(node)) {
			const hit = lookup(node.text, node);
			if (hit !== null) {
				const quoted = JSON.stringify(hit);
				replace(node, ts.isJsxAttribute(node.parent) ? `{${quoted}}` : quoted);
			}
			return;
		}
		const parts = ts.isTemplateExpression(node) ? [node] : concatParts(node);
		if (parts) {
			parts.forEach((part) => done.add(part));
			let key = '';
			const holes = [];
			const hole = (expression) => {
				key += `{${holes.length}}`;
				holes.push(expression);
			};
			for (const part of parts) {
				if (isStringNode(part)) key += part.text;
				else if (ts.isTemplateExpression(part)) {
					key += part.head.text;
					for (const span of part.templateSpans) {
						hole(span.expression);
						key += span.literal.text;
					}
				} else hole(part);
			}
			for (const expression of holes) {
				text(expression);
				visit(expression);
			}
			const hit = lookup(key, node);
			if (hit !== null)
				replace(
					node,
					template(
						hit,
						holes.map((h) => render(h.getStart(), h.getEnd())),
					),
				);
			return;
		}
		if (ts.isConditionalExpression(node)) {
			text(node.whenTrue);
			text(node.whenFalse);
		} else if (ts.isBinaryExpression(node)) {
			const op = node.operatorToken.kind;
			if (op === ts.SyntaxKind.BarBarToken || op === ts.SyntaxKind.QuestionQuestionToken) {
				text(node.left);
				text(node.right);
			} else if (op === ts.SyntaxKind.AmpersandAmpersandToken) text(node.right);
		} else if (ts.isArrowFunction(node) || ts.isFunctionExpression(node)) returned(node);
		else if (ts.isArrayLiteralExpression(node)) node.elements.forEach(text);
		else if (
			ts.isElementAccessExpression(node) &&
			ts.isObjectLiteralExpression(unwrap(node.expression))
		)
			table(node.expression);
		else if (
			ts.isCallExpression(node) &&
			ts.isPropertyAccessExpression(node.expression) &&
			node.expression.name.text === 'join'
		)
			text(node.expression.expression);
	};

	/** Translate what a function returns. */
	const returned = (fn) => {
		if (!fn.body) return;
		if (!ts.isBlock(fn.body)) return text(fn.body);
		const walk = (node) => {
			if (ts.isReturnStatement(node) && node.expression) text(node.expression);
			else if (!ts.isFunctionLike(node)) ts.forEachChild(node, walk);
		};
		ts.forEachChild(fn.body, walk);
	};

	/** Translate every string value of an object or array literal. */
	const table = (raw) => {
		const node = unwrap(raw);
		if (ts.isObjectLiteralExpression(node)) {
			for (const property of node.properties)
				if (ts.isPropertyAssignment(property)) {
					const value = unwrap(property.initializer);
					const name = nameOf(property.name);
					if (ts.isObjectLiteralExpression(value)) continue;
					if (
						!/^(?:value|id|key|type|kind|href|path|name|icon|tone|color|className)$/.test(
							name,
						)
					)
						text(value);
				}
		} else if (ts.isArrayLiteralExpression(node)) node.elements.forEach(text);
		else text(node);
	};

	const jsxChildren = (parent) => {
		// Icons at either end stand beside the sentence, not in it.
		const beside = (child) =>
			ts.isJsxSelfClosingElement(child) ||
			(ts.isJsxElement(child) &&
				!child.children.some(
					(c) => ts.isJsxExpression(c) || (hasWord(c.getText()) && ts.isJsxText(c)),
				)) ||
			(ts.isJsxExpression(child) &&
				(!child.expression || /<[A-Za-z]/.test(child.expression.getText())));
		const blank = (child) => ts.isJsxText(child) && !jsxText(child.text).trim();
		let children = [...parent.children];
		while (children.length && (blank(children[0]) || beside(children[0])))
			children = children.slice(1);
		while (children.length && (blank(children.at(-1)) || beside(children.at(-1))))
			children = children.slice(0, -1);
		if (!children.some((c) => ts.isJsxText(c) && hasWord(jsxText(c.text)))) return;
		let key = '';
		const holes = [];
		for (const child of children) {
			if (ts.isJsxText(child)) key += jsxText(child.text);
			else if (ts.isJsxExpression(child) && !child.expression) continue;
			else if (ts.isJsxExpression(child) && isStringNode(child.expression)) {
				key += child.expression.text;
				done.add(child.expression);
			} else {
				key += `{${holes.length}}`;
				holes.push(child);
			}
		}
		const hit = lookup(key, children[0]);
		if (hit === null) return;
		const start = children[0].getFullStart();
		const end = children.at(-1).getEnd();
		return () => {
			const values = holes.map((h) => render(h.getStart(), h.getEnd()));
			const out = hit
				.split(/(\{\d+\})/)
				.filter(Boolean)
				.map((part) => {
					const slot = /^\{(\d+)\}$/.exec(part);
					return slot && values[slot[1]] !== undefined
						? values[slot[1]]
						: `{${JSON.stringify(part)}}`;
				})
				.join('');
			edits.set(start, { end, text: out });
		};
	};

	/** A value the code compares, looks up or logs, whatever it reads like. */
	const isLogic = (node) => {
		const parent = node.parent;
		if (ts.isBinaryExpression(parent)) return /^[!=]==?$/.test(parent.operatorToken.getText());
		if (ts.isCallExpression(parent))
			return (
				/^(?:console|logger|log)\b/.test(parent.expression.getText()) ||
				/\.(?:includes|startsWith|endsWith|indexOf|split|replace|has|get|getItem)$/.test(
					parent.expression.getText(),
				)
			);
		return (
			ts.isCaseClause(parent) ||
			ts.isLiteralTypeNode(parent) ||
			ts.isEnumMember(parent) ||
			ts.isImportDeclaration(parent) ||
			ts.isExportDeclaration(parent) ||
			ts.isExpressionStatement(parent) ||
			ts.isTaggedTemplateExpression(parent) ||
			ts.isElementAccessExpression(parent) ||
			(ts.isPropertyAssignment(parent) && parent.name === node)
		);
	};
	const literalKey = (node) =>
		isStringNode(node)
			? node.text
			: node.head.text + node.templateSpans.map((s, i) => `{${i}}${s.literal.text}`).join('');

	/**
	 * `label.startsWith('Save')` and `title === 'Last Modified'` read a text that is
	 * translated by then. Korean puts the verb last, so a prefix becomes "contains".
	 */
	const comparedText = (node) => {
		const known = (n) => ts.isStringLiteral(n) && Object.hasOwn(dictionary, n.text);
		const isLabel = (n) => /(?:^|\.)(?:label|title)$/.test(n.getText());
		if (ts.isBinaryExpression(node) && /^[!=]==$/.test(node.operatorToken.getText())) {
			if (isLabel(node.left) && known(node.right))
				replace(node.right, JSON.stringify(dictionary[node.right.text]));
		} else if (
			ts.isCallExpression(node) &&
			ts.isPropertyAccessExpression(node.expression) &&
			node.expression.name.text === 'startsWith' &&
			isLabel(node.expression.expression) &&
			known(node.arguments[0])
		) {
			replace(node.expression.name, 'includes');
			replace(node.arguments[0], JSON.stringify(dictionary[node.arguments[0].text]));
		}
	};

	const visit = (node) => {
		let after;
		if (!server) comparedText(node);
		if (ts.isJsxElement(node) || ts.isJsxFragment(node)) {
			if (
				!/^(?:code|pre|style|script|kbd)$/.test(
					node.openingElement?.tagName.getText() ?? '',
				)
			)
				after = jsxChildren(node);
		} else if (ts.isJsxExpression(node) && node.expression) {
			if (!ts.isJsxAttribute(node.parent)) text(node.expression);
		} else if (ts.isJsxAttribute(node) && node.initializer) {
			if (isTextName(nameOf(node.name))) {
				const value = node.initializer;
				if (ts.isStringLiteral(value)) {
					const hit = lookup(decode(value.text), value);
					if (hit !== null) replace(value, `{${JSON.stringify(hit)}}`);
				} else if (ts.isJsxExpression(value) && value.expression) text(value.expression);
			}
		} else if (ts.isPropertyAssignment(node)) {
			const name = nameOf(node.name);
			const value = unwrap(node.initializer);
			// `{ error: 'error' }` maps a state to a value, not to a text.
			const same = ts.isStringLiteral(value) && value.text === name;
			if (!same && (server ? SERVER_TEXT_NAME.test(name) : isTextName(name))) text(value);
		} else if (!server && ts.isBindingElement(node) && node.initializer) {
			if (isTextName(nameOf(node.name))) text(node.initializer);
		} else if (!server && ts.isVariableDeclaration(node) && node.initializer) {
			const name = nameOf(node.name);
			const value = unwrap(node.initializer);
			if (ts.isArrowFunction(value) || ts.isFunctionExpression(value)) {
				if (TEXT_FUNCTION.test(name)) returned(value);
			} else if (TEXT_VARIABLE.test(name)) table(value);
		} else if (!server && ts.isFunctionDeclaration(node)) {
			if (TEXT_FUNCTION.test(nameOf(node.name))) returned(node);
		} else if (!server && (ts.isCallExpression(node) || ts.isNewExpression(node))) {
			const callee = node.expression;
			const method = ts.isPropertyAccessExpression(callee);
			const name = method ? callee.name.text : nameOf(callee);
			if (
				(!method && TEXT_CALL.test(name)) ||
				(method && /toast/i.test(callee.expression.getText()) && TOAST_METHOD.test(name))
			)
				// A lower-case word is a value next to the text: `option('partial', 'Partially Certified')`.
				node.arguments?.forEach((arg) => {
					if (!ts.isStringLiteral(arg) || !/^[a-z_-]+$/.test(arg.text)) text(arg);
				});
		}
		if (
			!server &&
			(isStringNode(node) || ts.isTemplateExpression(node)) &&
			!isLogic(node) &&
			isPhrase(literalKey(node))
		)
			text(node);
		ts.forEachChild(node, visit);
		after?.();
	};
	visit(sf);
	return edits.size ? render(0, source.length) : source;
}
