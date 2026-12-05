"""A fake AWS for the cloud pillar's tests and its speed test ('alankar bench --cloud'): S3, Lambda, the tagging API
and STS, path-style on 127.0.0.1 (the bridge sends everything here when ALANKAR_CLOUD_ENDPOINT is set). It checks every request's Signature Version 4 signature
with the test keys, as AWS does, and refuses what the alankar-cli role's policy refuses (anything not named
alankar-..., another region). Cloud functions really run: the package is unpacked and its index.mjs run with Node,
with the cloud file's text read here (the runner's {bucket, key} becomes {text, name})."""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.sax.saxutils import escape

KEY_ID, SECRET = "AKIDALANKARTEST", "alankar-test-secret-not-a-real-key"
ACCOUNT, REGION = "123456789012", "us-east-1"

# (Node runs the package's handler with the event on standard input, and prints what it gives back)
RUN_HANDLER = """
const chunks = [];
process.stdin.on('data', (c) => chunks.push(c));
process.stdin.on('end', async () => {
  const { handler } = await import(require('node:url').pathToFileURL(process.argv[1] + '/index.mjs'));
  const got = await handler(JSON.parse(Buffer.concat(chunks).toString('utf-8')));
  process.stdout.write(JSON.stringify(got));
});
"""


class FakeAws:
    def __init__(self):
        self.buckets: dict[str, dict] = {}     # name -> {"files": {key: bytes}, "tags": {}, "region": str}
        self.functions: dict[str, dict] = {}   # name -> {"zip", "tags", "role", "checks": int, ...}
        self.requests: list[str] = []          # "METHOD path" of each signed request
        self.refused_signatures = 0
        self.role_ready_after = 0              # (CreateFunction says the role can't be assumed this many times)
        self.work = Path(tempfile.mkdtemp(prefix="alankar-fake-aws-"))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.server.handle_error = lambda request, address: None  # (a connection closed as a program ends)
        self.server.daemon_threads = True
        self.expired = False  # (every request is refused: the sign-in has ended)
        self.tagging_denied = False  # (the tagging API is refused, as an AWS Free plan account's organization does)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self) -> "FakeAws":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.work, ignore_errors=True)

    def environment(self) -> dict:
        return {"ALANKAR_CLOUD_ENDPOINT": self.endpoint, "ALANKAR_CLOUD_TEST_KEYS": f"{KEY_ID}:{SECRET}",
                "ALANKAR_CLOUD_REGION": REGION}

    # --- what one request gets ----------------------------------------------------------------------------------

    def _handler(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _go(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                try:
                    status, headers, out = fake.answer(self.command, self.path, self.headers, body)
                except Exception as e:  # (a mistake in the fake itself shows in the test's output)
                    status, headers, out = 500, {}, f"<Error><Code>FakeAwsBroke</Code><Message>{escape(repr(e))}"\
                                                     f"</Message></Error>".encode()
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(out)

            do_GET = do_PUT = do_POST = do_DELETE = do_HEAD = _go

        return Handler

    def _signature_ok(self, method, raw_path, headers, body) -> bool:
        auth = headers.get("Authorization", "")
        m = re.fullmatch(r"AWS4-HMAC-SHA256 Credential=([^/]+)/(\d{8})/([^/]+)/([^/]+)/aws4_request, "
                         r"SignedHeaders=([a-z0-9;-]+), Signature=([0-9a-f]{64})", auth)
        if not m or m.group(1) != KEY_ID:
            return False
        date, region, service, signed, signature = m.group(2, 3, 4, 5, 6)
        payload = hashlib.sha256(body).hexdigest()
        if headers.get("x-amz-content-sha256") != payload:
            return False
        path, _, query = raw_path.partition("?")
        names = signed.split(";")
        canonical = "\n".join([method, path, query, *(f"{n}:{(headers.get(n) or '').strip()}" for n in names), "",
                               signed, payload])
        amz_date = headers.get("x-amz-date", "")
        to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, f"{date}/{region}/{service}/aws4_request",
                             hashlib.sha256(canonical.encode()).hexdigest()])
        k = ("AWS4" + SECRET).encode()
        for part in (date, region, service, "aws4_request"):
            k = hmac.new(k, part.encode(), hashlib.sha256).digest()
        good = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(good, signature) and region == REGION and "host" in names

    def answer(self, method, raw_path, headers, body):
        if not self._signature_ok(method, raw_path, headers, body):
            self.refused_signatures += 1
            return _s3_error(403, "SignatureDoesNotMatch", "The request signature we calculated does not match.")
        if self.expired:
            return _s3_error(400, "ExpiredToken", "The provided token has expired.")
        self.requests.append(f"{method} {raw_path}")
        path, _, query = raw_path.partition("?")
        parts = path.split("/")  # "", service, ...
        service = parts[1]
        if service == "s3":
            return self._s3(method, urllib.parse.unquote(parts[2]),
                            urllib.parse.unquote("/".join(parts[3:])), urllib.parse.parse_qs(query,
                                                                                            keep_blank_values=True),
                            headers, body)
        if service == "lambda":
            return self._lambda(method, "/" + "/".join(parts[2:]), body)
        if service == "tagging":
            if self.tagging_denied:
                return _lambda_error(400, "AccessDeniedException", "not authorized to perform: tag:GetResources "
                                     "with an explicit deny in a service control policy")
            return self._tagging(json.loads(body or b"{}"))
        if service == "sts":
            return 200, {}, (f"<GetCallerIdentityResponse><GetCallerIdentityResult><Account>{ACCOUNT}</Account>"
                             f"</GetCallerIdentityResult></GetCallerIdentityResponse>").encode()
        return 404, {}, b""

    # --- S3 -------------------------------------------------------------------------------------------------------

    def _s3(self, method, bucket, key, query, headers, body):
        if not bucket.startswith("alankar-"):
            return _s3_error(403, "AccessDenied", "User is not authorized to perform this action")
        b = self.buckets.get(bucket)
        if "tagging" in query:
            if b is None:
                return _s3_error(404, "NoSuchBucket", "The specified bucket does not exist")
            if method == "PUT":
                md5 = base64.b64encode(hashlib.md5(body).digest()).decode()
                if headers.get("Content-MD5") != md5:
                    return _s3_error(400, "InvalidRequest", "Missing required header for this request: Content-MD5")
                b["tags"] = dict(re.findall(r"<Key>(.*?)</Key><Value>(.*?)</Value>", body.decode()))
                return 204, {}, b""
            tags = "".join(f"<Tag><Key>{k}</Key><Value>{v}</Value></Tag>" for k, v in b["tags"].items())
            return 200, {}, f"<Tagging><TagSet>{tags}</TagSet></Tagging>".encode()
        if not key:
            if method == "PUT":
                if b is not None:
                    return _s3_error(409, "BucketAlreadyOwnedByYou", "Your previous request succeeded")
                self.buckets[bucket] = {"files": {}, "tags": {}, "region": REGION}
                return 200, {}, b""
            if b is None:
                return _s3_error(404, "NoSuchBucket", "The specified bucket does not exist")
            if method == "HEAD":
                return 200, {}, b""
            if method == "DELETE":
                if b["files"]:
                    return _s3_error(409, "BucketNotEmpty", "The bucket you tried to delete is not empty")
                del self.buckets[bucket]
                return 204, {}, b""
            if method == "GET" and query.get("list-type") == ["2"]:
                keys = sorted(b["files"])
                after = query.get("continuation-token", [""])[0]
                keys = [k for k in keys if k > after]
                page, more = keys[:2], len(keys) > 2  # (two a page, so the tests see more than one)
                contents = "".join(f"<Contents><Key>{escape(k)}</Key><Size>{len(b['files'][k])}</Size></Contents>"
                                   for k in page)
                token = f"<NextContinuationToken>{escape(page[-1])}</NextContinuationToken>" if more else ""
                return 200, {}, (f"<ListBucketResult><IsTruncated>{'true' if more else 'false'}</IsTruncated>"
                                 f"{contents}{token}</ListBucketResult>").encode()
            return _s3_error(400, "InvalidRequest", "not faked")
        if b is None:
            return _s3_error(404, "NoSuchBucket", "The specified bucket does not exist")
        if method == "PUT":
            b["files"][key] = body
            return 200, {"ETag": '"x"'}, b""
        if method == "GET":
            if key not in b["files"]:
                return _s3_error(404, "NoSuchKey", "The specified key does not exist.")
            return 200, {}, b["files"][key]
        if method == "DELETE":
            b["files"].pop(key, None)
            return 204, {}, b""
        return _s3_error(400, "InvalidRequest", "not faked")

    # --- Lambda -----------------------------------------------------------------------------------------------------

    def _lambda(self, method, path, body):
        m = re.fullmatch(r"/2015-03-31/functions(?:/([^/]+))?(/invocations)?", path)
        if not m:
            return _lambda_error(404, "ResourceNotFoundException", "not faked")
        name, invoking = m.group(1), m.group(2)
        if name is None and method == "POST":
            made = json.loads(body)
            name = made["FunctionName"]
            if not name.startswith("alankar-"):
                return _lambda_error(403, "AccessDeniedException", "not authorized to perform lambda:CreateFunction")
            if not made["Role"].endswith(":role/alankar-function-runner"):
                return _lambda_error(403, "AccessDeniedException", "not authorized to perform iam:PassRole")
            if self.role_ready_after > 0:
                self.role_ready_after -= 1
                return _lambda_error(400, "InvalidParameterValueException",
                                     "The role defined for the function cannot be assumed by Lambda.")
            if name in self.functions:
                return _lambda_error(409, "ResourceConflictException", "Function already exist")
            self.functions[name] = {"zip": base64.b64decode(made["Code"]["ZipFile"]), "tags": made.get("Tags", {}),
                                    "role": made["Role"], "runtime": made["Runtime"], "checks": 0,
                                    "memory": made["MemorySize"], "timeout": made["Timeout"],
                                    "architectures": made.get("Architectures", ["x86_64"]),
                                    "handler": made["Handler"]}
            return 201, {}, json.dumps({"FunctionName": name, "FunctionArn": self._arn(name),
                                        "State": "Pending"}).encode()
        f = self.functions.get(name)
        if f is None:
            return _lambda_error(404, "ResourceNotFoundException", f"Function not found: {self._arn(name)}")
        if method == "GET" and not invoking:
            f["checks"] += 1
            state = "Pending" if f["checks"] == 1 else "Active"  # (pending at first, as a new function is)
            return 200, {}, json.dumps({"Configuration": {"FunctionName": name, "FunctionArn": self._arn(name),
                                                          "State": state}, "Tags": f["tags"]}).encode()
        if method == "DELETE":
            del self.functions[name]
            return 204, {}, b""
        if method == "POST" and invoking:
            return self._invoke(name, f, json.loads(body))
        return _lambda_error(400, "InvalidRequestContentException", "not faked")

    def _arn(self, name):
        return f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{name}"

    def _invoke(self, name, f, event):
        if "bucket" in event:  # (in the cloud the runner reads it with the AWS SDK; here the fake gives it the text)
            b = self.buckets.get(event["bucket"])
            if b is None or event["key"] not in b["files"]:
                return 200, {"X-Amz-Function-Error": "Unhandled"}, json.dumps(
                    {"errorType": "NoSuchKey", "errorMessage": "The specified key does not exist."}).encode()
            event = {"text": b["files"][event["key"]].decode("utf-8"), "name": event["key"]}
        folder = self.work / name
        if not folder.exists():
            folder.mkdir()
            zipfile.ZipFile(io.BytesIO(f["zip"])).extractall(folder)
        done = subprocess.run(["node", "-e", RUN_HANDLER, str(folder)], input=json.dumps(event).encode(),
                              capture_output=True, timeout=60)
        if done.returncode != 0:
            return 200, {"X-Amz-Function-Error": "Unhandled"}, json.dumps(
                {"errorType": "Error", "errorMessage": done.stderr.decode("utf-8", "replace")[-500:]}).encode()
        return 200, {}, done.stdout

    # --- the tagging API --------------------------------------------------------------------------------------------

    def _tagging(self, asked):
        wanted = asked.get("ResourceTypeFilters", [])
        found = []
        if "s3:bucket" in wanted:
            found += [(f"arn:aws:s3:::{n}", b["tags"]) for n, b in self.buckets.items()]
        if "lambda:function" in wanted:
            found += [(self._arn(n), f["tags"]) for n, f in self.functions.items()]
        found = [(arn, tags) for arn, tags in found if tags.get("created-by") == "alankar"]
        return 200, {}, json.dumps({"ResourceTagMappingList": [
            {"ResourceARN": arn, "Tags": [{"Key": k, "Value": v} for k, v in tags.items()]}
            for arn, tags in found]}).encode()


def _s3_error(status, code, message):
    return status, {"Content-Type": "application/xml"}, (f"<Error><Code>{code}</Code><Message>{message}</Message>"
                                                         f"</Error>").encode()


def _lambda_error(status, kind, message):
    return status, {"x-amzn-ErrorType": f"{kind}:http://internal.amazon.com/"}, json.dumps(
        {"Type": "User", "message": message}).encode()
