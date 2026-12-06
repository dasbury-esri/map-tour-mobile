"""The few ArcGIS Online REST calls the publisher makes, with only the standard library.

Calls (all under <portal>/sharing/rest):
- generateToken            sign in with a built-in ArcGIS account (username/password)
- community/self           who the token belongs to
- content/users/<u>/addItem                     create the web map and the story items
- content/users/<u>/items/<id>/addResources     upload photos and draft.json

The draft-story sequence (StoryMap item with `smdraftresourceid:draft.json`,
then a `draft.json` resource, then open the builder) is the one the Classic
Converter app uses in production. Kept small so it can be ported to Kotlin for
in-app upload later (ADR-002).
"""

from __future__ import annotations

import json
import mimetypes
import secrets
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_PORTAL = "https://www.arcgis.com"
USER_AGENT = "map-tour-mobile-publisher/0.1"


class ArcGISError(RuntimeError):
    pass


class ArcGISClient:
    def __init__(self, token: str, portal: str = DEFAULT_PORTAL, referer: str | None = None):
        self.portal = portal.rstrip("/")
        self.rest = self.portal + "/sharing/rest"
        self.token = token
        self.referer = referer or self.portal
        self._username: str | None = None
        self.expires: int | None = None  # ms since epoch, when known (from generateToken)

    # --- sign-in ---------------------------------------------------------------
    @classmethod
    def sign_in(cls, username: str, password: str, portal: str = DEFAULT_PORTAL,
                expiration_minutes: int = 120) -> "ArcGISClient":
        portal = portal.rstrip("/")
        body = {"username": username, "password": password, "client": "referer",
                "referer": portal, "expiration": str(expiration_minutes), "f": "json"}
        res = _request(portal + "/sharing/rest/generateToken", body, referer=portal)
        if "token" not in res:
            raise ArcGISError("sign-in returned no token")
        client = cls(res["token"], portal, referer=portal)
        client.expires = res.get("expires")
        return client

    @property
    def username(self) -> str:
        if self._username is None:
            res = self._call("community/self", {}, method="GET")
            name = res.get("username")
            if not name:
                raise ArcGISError("the token does not belong to a signed-in user")
            self._username = name
        return self._username

    # --- content ---------------------------------------------------------------
    def add_item(self, *, title: str, item_type: str, type_keywords: list[str], tags: list[str],
                 description: str = "", snippet: str = "", text: str | None = None,
                 extent: tuple[float, float, float, float] | None = None) -> str:
        body = {"title": title, "type": item_type, "typeKeywords": ",".join(type_keywords),
                "tags": ",".join(tags), "description": description, "snippet": snippet}
        if text is not None:
            body["text"] = text
        if extent is not None:
            body["extent"] = ",".join(f"{v:.6f}" for v in extent)
        res = self._call(f"content/users/{urllib.parse.quote(self.username)}/addItem", body)
        if not res.get("success") or not res.get("id"):
            raise ArcGISError(f"addItem failed: {res}")
        return res["id"]

    def add_resource(self, item_id: str, file_name: str, content: bytes, content_type: str | None = None,
                     prefix: str | None = None) -> None:
        """Add a resource; `prefix` is a folder in the item's resources (Map Viewer keeps media in "media")."""
        url = f"{self.rest}/content/users/{urllib.parse.quote(self.username)}/items/{item_id}/addResources"
        ctype = content_type or mimetypes.guess_type(file_name)[0] or "application/octet-stream"
        fields = {"f": "json", "token": self.token, "fileName": file_name}
        if prefix:
            fields["resourcesPrefix"] = prefix
        res = _request(url, fields, referer=self.referer, files={"file": (file_name, content, ctype)})
        if not res.get("success"):
            raise ArcGISError(f"addResources failed for {file_name}: {res}")

    def add_resource_file(self, item_id: str, file_name: str, path: Path) -> None:
        self.add_resource(item_id, file_name, Path(path).read_bytes())

    # --- plumbing --------------------------------------------------------------
    # --- reading ---------------------------------------------------------------
    def user_info(self) -> dict:
        return self._call("community/self", {}, method="GET")

    def item_info(self, item_id: str) -> dict:
        return self._call(f"content/items/{item_id}", {}, method="GET")

    def item_data(self, item_id: str) -> bytes:
        return self._get_bytes(f"content/items/{item_id}/data")

    def item_resource_names(self, item_id: str) -> list[str]:
        res = self._call(f"content/items/{item_id}/resources", {"num": "1000"}, method="GET")
        return [r["resource"] for r in res.get("resources", []) if r.get("resource")]

    def item_resource(self, item_id: str, name: str) -> bytes:
        return self._get_bytes(f"content/items/{item_id}/resources/{urllib.parse.quote(name)}")

    def _get_bytes(self, path: str) -> bytes:
        url = f"{self.rest}/{path}?" + urllib.parse.urlencode({"token": self.token})
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Referer": self.referer})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            raise ArcGISError(f"HTTP {e.code} from {self.rest}/{path}") from e
        except urllib.error.URLError as e:
            raise ArcGISError(f"cannot reach {self.rest}/{path}: {e.reason}") from e
        if raw[:10].lstrip().startswith(b'{"error"'):
            try:
                err = json.loads(raw)["error"]
            except (ValueError, KeyError):
                err = {}
            raise ArcGISError(f"{err.get('message', 'error')} (code {err.get('code')})")
        return raw

    def _call(self, path: str, body: dict, method: str = "POST") -> dict:
        body = dict(body, f="json", token=self.token)
        return _request(f"{self.rest}/{path}", body, referer=self.referer, method=method)


def _request(url: str, fields: dict, *, referer: str, method: str = "POST",
             files: dict[str, tuple[str, bytes, str]] | None = None) -> dict:
    headers = {"User-Agent": USER_AGENT, "Referer": referer}
    if method == "GET":
        url = url + "?" + urllib.parse.urlencode(fields)
        data = None
    elif files:
        boundary = "----maptour" + secrets.token_hex(12)
        data = _multipart(fields, files, boundary)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    else:
        data = urllib.parse.urlencode(fields).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raise ArcGISError(f"HTTP {e.code} from {url.split('?')[0]}") from e
    except urllib.error.URLError as e:
        raise ArcGISError(f"cannot reach {url.split('?')[0]}: {e.reason}") from e
    try:
        res = json.loads(raw)
    except ValueError as e:
        raise ArcGISError(f"non-JSON response from {url.split('?')[0]}") from e
    if isinstance(res, dict) and "error" in res:
        err = res["error"]
        details = "; ".join(err.get("details") or [])
        raise ArcGISError(f"{err.get('message', 'error')} (code {err.get('code')}){': ' + details if details else ''}")
    return res


def _multipart(fields: dict, files: dict[str, tuple[str, bytes, str]], boundary: str) -> bytes:
    out = bytearray()
    for k, v in fields.items():
        out += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    for k, (fname, content, ctype) in files.items():
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n").encode()
        out += content + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out)
