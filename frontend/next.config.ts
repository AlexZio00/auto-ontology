// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import path from 'node:path';
import dotenv from 'dotenv';
import type { NextConfig } from 'next';

dotenv.config({ path: path.resolve(__dirname, '..', '.env') });

// NOTE: there are intentionally no `rewrites()`. Every /api/* path that used to
// be proxied to the Python backend via a rewrite is now served by a dedicated,
// permission-gated route handler under app/api/** that forwards to the backend
// (see auth/proxy-backend.ts + withPermission). Rewrites bypass route handlers,
// so they can't be access-controlled — hence the move.
/**
 * Screen texts are translated while the app is built: `i18n/loader.mjs` swaps the
 * English texts for the ones in `i18n/<locale>.json`. Without a locale the loader
 * is not installed and the build is the upstream one.
 */
const uiLocale = process.env.NEXT_PUBLIC_UI_LOCALE === 'ko' ? 'ko' : null;
const localizeRule = {
	condition: { not: 'foreign' as const },
	loaders: [
		{
			loader: path.resolve(__dirname, 'i18n/loader.mjs'),
			options: { dictionary: path.resolve(__dirname, `i18n/${uiLocale}.json`) },
		},
	],
};

const nextConfig: NextConfig = {
	output: process.env.NEXT_OUTPUT === 'standalone' ? 'standalone' : undefined,
	outputFileTracingRoot: path.resolve(__dirname, '..'),
	transpilePackages: ['@nvidia/foundations-react-core'],
	turbopack: {
		rules: {
			'*.svg': {
				loaders: [{ loader: '@svgr/webpack', options: { svgo: false } }],
				as: '*.js',
			},
			...(uiLocale === null ? {} : { '*.tsx': localizeRule, '*.ts': localizeRule }),
		},
	},
};

export default nextConfig;
