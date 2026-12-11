"""Administration API (/admin/api), used only by the web-server: themes and documents.
Reading is allowed to every user; every change requires the administrator role."""

import datetime
import json
import time

from starlette.concurrency import run_in_threadpool
from starlette.formparsers import MultiPartParser
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .auth import AuthorisationError
from .extraction import CONTENT_TYPES, UnsupportedFormat, detect_format
from .knowledge import Conflict, NotFound


MULTIPART_OVERHEAD_BYTES = 64 * 1024


class UploadTooLarge(Exception):
    pass


async def _limited_stream(stream, maximum_bytes):
    received = 0
    async for chunk in stream:
        received += len(chunk)
        if received > maximum_bytes:
            raise UploadTooLarge()
        yield chunk


class ApiResponse(JSONResponse):
    def render(self, content):
        return json.dumps(content, ensure_ascii=False, default=_json_default).encode("utf-8")


def _json_default(value):
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return str(value)


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _int(value, name):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ApiError(400, name + " must be a number")


class AdminApi:

    def __init__(self, services):
        self._s = services

    def routes(self):
        return [
            Route("/themes", self._endpoint("list_themes", self._list_themes), methods=["GET"]),
            Route("/themes", self._endpoint("create_theme", self._create_theme, admin=True), methods=["POST"]),
            Route("/themes/{id}", self._endpoint("update_theme", self._update_theme, admin=True), methods=["PUT"]),
            Route("/themes/{id}", self._endpoint("delete_theme", self._delete_theme, admin=True), methods=["DELETE"]),
            Route("/documents", self._endpoint("list_documents", self._list_documents), methods=["GET"]),
            Route("/documents", self._endpoint("upload_document", self._upload_document, admin=True), methods=["POST"]),
            Route("/documents/{id}", self._endpoint("get_document", self._get_document), methods=["GET"]),
            Route("/documents/{id}", self._endpoint("delete_document", self._delete_document, admin=True), methods=["DELETE"]),
        ]

    def _endpoint(self, action, handler, admin=False):
        async def endpoint(request):
            started = time.monotonic()
            user = request.state.user
            parameters = dict(request.path_params)
            parameters.update(request.query_params)
            try:
                if admin and not user.is_administrator:
                    raise AuthorisationError("only an administrator can change the knowledge base")
                status, body = await handler(request, user, parameters)
                result = "ok"
            except AuthorisationError as error:
                status, body, result = 403, {"error": str(error)}, "denied: " + str(error)
            except ApiError as error:
                status, body, result = error.status, {"error": str(error)}, "error: " + str(error)
            except NotFound as error:
                status, body, result = 404, {"error": str(error)}, "error: " + str(error)
            except Conflict as error:
                status, body, result = 409, {"error": str(error)}, "error: " + str(error)
            except ValueError as error:
                status, body, result = 400, {"error": str(error)}, "error: " + str(error)
            self._s.audit.record("admin", user.name, action, parameters, "{} {}".format(status, result), int((time.monotonic() - started) * 1000))
            return Response(status_code=204) if status == 204 else ApiResponse(body, status_code=status)
        return endpoint

    async def _json(self, request):
        try:
            body = await request.json()
        except Exception:
            raise ApiError(400, "the request body must be JSON")
        if not isinstance(body, dict):
            raise ApiError(400, "the request body must be a JSON object")
        return body

    async def _list_themes(self, request, user, parameters):
        return 200, await run_in_threadpool(self._s.store.list_themes)

    async def _create_theme(self, request, user, parameters):
        body = await self._json(request)
        parameters.update(name=body.get("name"))
        return 201, await run_in_threadpool(self._s.store.create_theme, body.get("name"), body.get("description"), user.name)

    async def _update_theme(self, request, user, parameters):
        body = await self._json(request)
        parameters.update(name=body.get("name"))
        return 200, await run_in_threadpool(self._s.store.update_theme, _int(parameters["id"], "id"), body.get("name"), body.get("description"))

    async def _delete_theme(self, request, user, parameters):
        await run_in_threadpool(self._s.store.delete_theme, _int(parameters["id"], "id"))
        return 204, None

    async def _list_documents(self, request, user, parameters):
        theme = parameters.get("theme")
        return 200, await run_in_threadpool(self._s.store.list_documents, _int(theme, "theme") if theme else None)

    async def _get_document(self, request, user, parameters):
        return 200, await run_in_threadpool(self._s.store.get_document, _int(parameters["id"], "id"))

    async def _delete_document(self, request, user, parameters):
        await run_in_threadpool(self._s.store.delete_document, _int(parameters["id"], "id"))
        return 204, None

    async def _upload_document(self, request, user, parameters):
        limit = self._s.max_upload_bytes
        body_limit = limit + MULTIPART_OVERHEAD_BYTES
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > body_limit:
            raise ApiError(413, "the file is larger than the maximum upload size ({} MB)".format(limit // (1024 * 1024)))
        try:
            parser = MultiPartParser(request.headers, _limited_stream(request.stream(), body_limit), max_files=1, max_fields=10)
            form = await parser.parse()
        except UploadTooLarge:
            raise ApiError(413, "the file is larger than the maximum upload size ({} MB)".format(limit // (1024 * 1024)))
        except Exception as error:
            raise ApiError(400, "invalid multipart request: " + str(error))
        try:
            upload = form.get("file")
            if upload is None or not hasattr(upload, "read"):
                raise ApiError(400, "the field 'file' is required")
            theme_id = _int(form.get("theme"), "theme")
            data = await upload.read(limit + 1)
            parameters.update(file_name=upload.filename, theme=theme_id, size_bytes=len(data))
            if len(data) > limit:
                raise ApiError(413, "the file is larger than the maximum upload size ({} MB)".format(limit // (1024 * 1024)))
            if not data:
                raise ApiError(400, "the file is empty")
            try:
                fmt = detect_format(upload.filename, data, self._s.formats)
            except UnsupportedFormat as error:
                raise ApiError(415, str(error))
            parameters.update(format=fmt)
            result = await run_in_threadpool(self._s.store.add_document, theme_id, upload.filename, CONTENT_TYPES[fmt], data, user.name)
            parameters.update(document_id=result["id"], sha256=result["sha256"])
            return 202, result
        finally:
            await form.close()
