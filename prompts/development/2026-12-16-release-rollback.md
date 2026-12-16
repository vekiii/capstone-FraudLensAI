# Release and rollback request

Extend the existing disposable staging and verified image delivery with a
manual release workflow. Validate semantic application versions and deploy by
immutable image digest. Record the previous successful version, check health,
and roll back to a previous version only when database schema and model
artifact compatibility are established. Fail safely and document manual
recovery otherwise. Keep execution isolated with synthetic data; do not modify
application behavior, persistent data or the protected ML model activation and
rollback mechanism. Demonstrate two versions and a deliberately failed health
check in a test environment. Explain release management, immutable deployments,
rollback, backward compatibility and recovery. Keep scripts small; stop after
verification, with no commit, push or merge.
