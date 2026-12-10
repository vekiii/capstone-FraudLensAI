"""Explicit, read-only serving of the built UI after normal API routing."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import Request
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles


def configured_frontend() -> StaticFiles | None:
    value = os.environ.get('CSV_PIPELINE_WEB_ROOT')
    if value is None:
        return None
    root = Path(value).resolve()
    if not root.is_dir() or not (root / 'index.html').is_file():
        raise RuntimeError('Configured frontend build is unavailable')
    return StaticFiles(directory=root, html=False, follow_symlink=False)


async def frontend_response(request: Request, files: StaticFiles | None) -> Response | None:
    """Only handle otherwise-404 GET/HEAD UI paths; never replace API errors."""
    path = request.url.path.lstrip('/')
    if '\\' in path or '\x00' in path:
        return None
    parts = [part for part in path.split('/') if part]
    if any(part == '..' or part.startswith('.') for part in parts):
        return None
    if (files is None or request.method not in {'GET', 'HEAD'}
            or path == 'api' or path.startswith(('api/', 'docs', 'redoc', 'openapi'))):
        return None
    try:
        return await files.get_response(path or 'index.html', request.scope)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
    # Missing JS/JSON/image/source files must remain 404, never HTML pretending
    # to be an asset. Client routes are extensionless.
    if Path(path).suffix or not any(kind in request.headers.get('accept', '*/*')
                                    for kind in ('text/html', '*/*')):
        return None
    response = await files.get_response('index.html', request.scope)
    response.headers['cache-control'] = 'no-cache'
    return response
