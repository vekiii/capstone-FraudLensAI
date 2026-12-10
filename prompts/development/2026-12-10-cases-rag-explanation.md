Original request (2026-12-10), recorded verbatim for the development log.

> Examine the existing Cases page and implement the following improvements:
>
> - Represent each case as an individual transaction or a group of related transactions flagged by the detection model.
> - Display associated transactions, risk scores, flagging reasons, and relevant metadata.
> - Add an expandable **RAG Explanation** section explaining why the case was flagged, with key evidence and relevant statements highlighted and linked to their sources.
> - Clearly distinguish model-generated findings from RAG-supported explanations.
> - Preserve the existing design system, architecture, and functionality.
> - Reuse existing components and APIs where possible. Avoid unrelated changes and fabricated data.
>
> Inspect the existing implementation before making changes, then implement and verify the complete flow. When done, document the changes and commit them to git.

Decisions taken: reuse `/api/cases` and `/api/knowledge/*`; RAG section is lazy and
provider-free; related alerts limited to listed alerts sharing an account; new sections
written in English to match the request, existing Serbian text untouched.
