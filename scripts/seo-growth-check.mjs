import { spawnSync } from 'node:child_process';
// Dependency-free offline entry point. HTML is parsed, never executed.
const result = spawnSync('python3', ['scripts/seo-growth-check.py', ...process.argv.slice(2)], {
  stdio: 'inherit',
});
if (result.error) throw result.error;
process.exit(result.status ?? 1);
