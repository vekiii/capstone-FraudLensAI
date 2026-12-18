# CSV quality failure reload reset request

> when i opened web there was this from the last time Processing failed
>
> The CSV headers do not match the supported transaction format.
>
> Job status: failed · attempt 1, so maybe we can fix that so it restras on opening again i have added clean csv and this is what i got [user pasted the successful clean.csv report: 3 accepted, 0 rejected, 0 duplicates from 3 source rows]

Initial requested behavior: keep a recovered failure visible and retryable in the current session, but clear its saved job pointer so reopening the page returns to the upload prompt.

Follow-up user report: “i still see this when i reload it” followed by the successful 3-row clean.csv quality report. Clarified behavior for this implementation: reopening should show a fresh upload prompt instead of restoring either failed or successful job results. The in-memory report remains available until reload.
