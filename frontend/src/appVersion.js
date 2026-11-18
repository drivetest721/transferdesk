import version from '../../VERSION?raw';

// Read the single release marker directly; no injected globals are required.
const marker=version.trim();
export const APP_VERSION=marker;
