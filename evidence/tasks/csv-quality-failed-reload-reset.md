# CSV quality failed-job reload reset

Date: 2026-12-09
Branch: `feature/csv-mlops-pipeline`

The reported clean upload is correct: its quality report contains 3 accepted rows and no rejected or duplicate rows. Initially, the fix cleared failed jobs but still restored completed jobs. The user reported that the successful clean report also remained visible after reload and clarified the desired behavior: reopen on a fresh upload prompt.

Added regression tests before the second fix. RED: the focused suite failed when successful and failed job IDs were restored after remount. `QualityPanel` now starts with no prior job and removes the legacy local-storage pointer on mount. It does not persist job IDs on upload/retry. Current reports and retry controls remain available while the page is open; a page reload returns to the upload prompt. This intentionally changes the earlier successful-result reload recovery behavior per the user's latest instruction.

Verification: focused quality UI suite **12 passed**; full web suite **307 passed across 21 files**; TypeScript check and production build passed; `git diff --check` passed. Vite build emitted its large Three.js chunk advisory. Running app remained available at `http://127.0.0.1:5173/data`; API health returned HTTP 200 and CSV operations reported queue size 0. No model or label data was accessed. T016 reload recovery evidence remains open because the latest requested behavior no longer restores the result after reload; interactive confirmation is still pending.
