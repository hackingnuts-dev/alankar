"""The cloud pillar: files in Amazon S3, small functions in AWS Lambda, and everything Alankar made there, listed and
cleaned up. Nothing here uses AWS: each test runs against a fake AWS of its own (alankar/bridges/cloud/fake.py) that checks every
request's signature and refuses what the real alankar-cli role refuses; cloud functions really run, with Node. The
answers to the programs' questions are typed in."""

import hashlib
import hmac
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

from alankar.bridges.cloud.fake import FakeAws

HERE = Path(__file__).resolve().parent


# (the fake AWS runs a cloud function as AWS Lambda does: with Node.js)
needs_node = pytest.mark.skipif(shutil.which("node") is None,
                                reason="the fake AWS runs cloud functions with Node.js, which isn't installed")


def _keep_mbedtls(monkeypatch):
    """A home of the test's own (for made.txt) still builds programs for Linux with the Mbed TLS already built."""
    from alankar.tools.install import mbedtls_folder
    monkeypatch.setenv("ALANKAR_MBEDTLS", str(mbedtls_folder()))


@pytest.fixture
def aws(tmp_path, monkeypatch):
    fake = FakeAws().start()
    for name, value in fake.environment().items():
        monkeypatch.setenv(name, value)
    _keep_mbedtls(monkeypatch)
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "home"))
    yield fake
    fake.stop()


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def made(name: str, source: str, folder: Path) -> Path:
    program = folder / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    return build(source, folder / f"{name}.exe", path=program).exe


def run(exe: Path, typed="", ok=True) -> list[str]:
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=exe.parent, input=typed.encode("utf-8"),
                          env=os.environ.copy())
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace").replace("\r\n", "\n")
    return output.splitlines()


def record(folder: Path) -> str:
    made_txt = folder / "home" / "cloud" / "made.txt"
    return made_txt.read_text(encoding="utf-8") if made_txt.exists() else ""


# --- signing requests -------------------------------------------------------------------------------------------------

def _signed(method, host, path, query, date, secret, region, service, payload) -> str:
    """Signature Version 4, written out here from AWS's description, to check the bridge's own."""
    payload_hash = hashlib.sha256(payload.encode()).hexdigest()
    canonical = f"{method}\n{path}\n{query}\nhost:{host}\nx-amz-date:{date}\n\nhost;x-amz-date\n{payload_hash}"
    to_sign = (f"AWS4-HMAC-SHA256\n{date}\n{date[:8]}/{region}/{service}/aws4_request\n"
               f"{hashlib.sha256(canonical.encode()).hexdigest()}")
    k = ("AWS4" + secret).encode()
    for part in (date[:8], region, service, "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    return hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()


def _bridge_signature(*values) -> str:
    from alankar.bridges import cloud
    said = cloud.ask_text("alk_cloud_signature_for_test", *values)
    return said.rsplit("Signature=", 1)[1]


def test_requests_are_signed_as_aws_signs_its_own_example():
    # AWS's Signature Version 4 test suite, "get-vanilla": its published signature
    values = ("GET", "example.amazonaws.com", "/", "", "20150830T123600Z", "AKIDEXAMPLE",
              "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", "us-east-1", "service", "")
    assert _bridge_signature(*values) == "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"


def test_requests_with_bodies_and_queries_are_signed_the_same_way():
    for values in [("PUT", "alankar-files-1a2b3c4d.s3.us-east-1.amazonaws.com", "/notes%20one.txt", "", "20261204T101112Z",
                    "AKIDX", "secret/with+symbols", "us-east-1", "s3", "one two three\n"),
                   ("GET", "alankar-files-1a2b3c4d.s3.eu-west-2.amazonaws.com", "/", "continuation-token=abc&list-type=2",
                    "20261204T000000Z", "AKIDY", "another", "eu-west-2", "s3", ""),
                   ("POST", "lambda.us-east-1.amazonaws.com", "/2015-03-31/functions/alankar-x/invocations", "",
                    "20261231T235959Z", "AKIDZ", "z", "us-east-1", "lambda", '{"text":"é 字"}')]:
        assert _bridge_signature(*values) == _signed(*(values[:4] + values[4:5] + values[6:]))


# --- files ------------------------------------------------------------------------------------------------------------

UPLOAD = '''notes is a cloud copy of "notes.txt"
show notes's name
show notes's size
show notes's address
save notes to "copy.txt"
'''


def test_a_file_is_put_in_the_cloud_after_asking_and_fetched_again(aws, tmp_path):
    (tmp_path / "notes.txt").write_bytes(b"one two three\nfour five\n")
    shown = run(made("upload", UPLOAD, tmp_path), typed="yes\n")
    assert "an S3 bucket named alankar-files-" in shown[0] and "Type yes to make it:" in shown[0]
    assert shown[0].endswith(" notes.txt")
    [bucket] = aws.buckets
    assert bucket.startswith("alankar-files-") and len(bucket) == len("alankar-files-") + 8
    assert aws.buckets[bucket]["tags"] == {"created-by": "alankar", "alankar-use": "files"}
    assert aws.buckets[bucket]["files"] == {"notes.txt": b"one two three\nfour five\n"}
    assert shown[1:] == ["24", f"s3://{bucket}/notes.txt"]
    assert (tmp_path / "copy.txt").read_bytes() == b"one two three\nfour five\n"
    assert record(tmp_path) == f"bucket {bucket} us-east-1\n"
    assert aws.refused_signatures == 0


def test_the_same_storage_is_used_again_and_still_asked_about(aws, tmp_path):
    (tmp_path / "notes.txt").write_text("first", encoding="utf-8")
    exe = made("upload", UPLOAD, tmp_path)
    run(exe, typed="yes\n")
    (tmp_path / "notes.txt").write_text("second, longer", encoding="utf-8")
    shown = run(exe, typed="yes\n")
    [bucket] = aws.buckets
    assert shown[0].startswith(f"Put notes.txt (14 bytes) in Alankar's cloud storage (the S3 bucket {bucket}, in "
                               f"us-east-1)?")
    assert aws.buckets[bucket]["files"]["notes.txt"] == b"second, longer"


def test_nothing_is_made_unless_the_answer_is_yes(aws, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    shown = run(made("upload", UPLOAD, tmp_path), typed="no\n", ok=False)
    assert any("Nothing was put in the cloud: the answer wasn't yes." in line for line in shown)
    assert aws.buckets == {} and record(tmp_path) == ""
    assert not any(r.startswith("PUT") for r in aws.requests)


def test_the_cloud_files_are_listed_across_pages(aws, tmp_path):
    for name in ("a.txt", "b.txt", "c.txt"):
        (tmp_path / name).write_text(name * 3, encoding="utf-8")
    source = '''a is a cloud copy of "a.txt"
b is a cloud copy of "b.txt"
c is a cloud copy of "c.txt"
for each f in the cloud files:
    show f's name joined with " " joined with f's size
'''
    shown = run(made("three", source, tmp_path), typed="yes\nyes\nyes\n")
    assert shown[-3].endswith("Type yes to go ahead: a.txt 15")  # (after the last question)
    assert shown[-2:] == ["b.txt 15", "c.txt 15"]  # (the fake gives two a page)


def test_a_file_that_is_not_there_says_so(aws, tmp_path):
    shown = run(made("missing", 'f is a cloud copy of "nowhere.txt"\n', tmp_path), ok=False)
    assert any('There is no file "nowhere.txt" to put in the cloud.' in line for line in shown)
    assert aws.requests == []


def test_a_fetched_file_that_was_cleaned_up_says_so(aws, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    source = UPLOAD.replace('save notes to "copy.txt"\n', '') + 'clean up the cloud\nsave notes to "copy.txt"\n'
    shown = run(made("gone", source, tmp_path), typed="yes\nyes\n", ok=False)
    assert any("isn't there any more (it may have been cleaned up)" in line for line in shown)


def test_an_ended_sign_in_says_how_to_sign_in_again(aws, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    aws.expired = True
    shown = run(made("expired", UPLOAD, tmp_path), ok=False)
    assert any("the sign-in has ended" in line and "aws login" in line for line in shown)


def test_a_profile_that_cannot_sign_in_says_how_without_showing_any_secret(tmp_path, monkeypatch):
    import shutil
    if shutil.which("aws") is None and not Path(os.environ.get("ProgramFiles", ""), "Amazon", "AWSCLIV2",
                                                 "aws.exe").exists():
        pytest.skip("the AWS CLI isn't installed")
    monkeypatch.delenv("ALANKAR_CLOUD_ENDPOINT", raising=False)
    monkeypatch.setenv("ALANKAR_CLOUD_PROFILE", "alankar-test-no-such-profile")
    _keep_mbedtls(monkeypatch)
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "home"))
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    shown = run(made("profile", UPLOAD, tmp_path), ok=False)
    assert any('There is no AWS profile "alankar-test-no-such-profile" on this computer.' in line for line in shown)


# --- cloud functions --------------------------------------------------------------------------------------------------

COUNTER = '''note: given a file's text, shows how many lines and words it has
given is the words typed after the program's name
text is item 1 of given
lines is split text by lines
count is 0
for each line in lines:
    for each word in split line by spaces:
        if the length of word is more than 0:
            count is count plus 1
show "lines: " joined with the length of lines
show "words: " joined with count
'''

RUN = '''notes is a cloud copy of "notes.txt"
counter is a cloud function from "counter.alk"
show counter's name
show the result of counter on notes
show the result of counter on "just a few words"
'''


def _function_folder(tmp_path) -> Path:
    (tmp_path / "counter.alk").write_text(COUNTER, encoding="utf-8")
    (tmp_path / "notes.txt").write_bytes(b"one two three\nfour five")
    return tmp_path


@needs_node
def test_a_program_runs_in_the_cloud_on_a_file_and_on_text(aws, tmp_path):
    exe = made("run", RUN, _function_folder(tmp_path))
    assert (tmp_path / "counter.function.zip").exists()  # (built with the program, beside it)
    shown = run(exe, typed="yes\nyes\n")
    [name] = aws.functions
    assert name.startswith("alankar-counter-") and len(name) == len("alankar-counter-") + 8
    assert any(f"This makes a cloud function, {name}, in AWS Lambda (us-east-1) from counter.alk" in line
               for line in shown)
    assert shown[-5].endswith(name)  # (after the question)
    assert shown[-4:] == ["lines: 2", "words: 5", "lines: 1", "words: 4"]
    f = aws.functions[name]
    assert f["tags"] == {"created-by": "alankar", "alankar-program": "counter.alk"}
    assert (f["runtime"], f["memory"], f["timeout"], f["architectures"], f["handler"]) == (
        "nodejs22.x", 256, 30, ["arm64"], "index.handler")
    assert f["role"] == "arn:aws:iam::123456789012:role/alankar-function-runner"
    assert f["checks"] >= 2  # (it waited while the new function was pending)
    assert f"function {name} us-east-1" in record(tmp_path)
    assert aws.refused_signatures == 0


@needs_node
def test_a_function_is_made_once_and_made_anew_when_its_program_changes(aws, tmp_path):
    exe = made("run", RUN, _function_folder(tmp_path))
    run(exe, typed="yes\nyes\n")
    shown = run(exe, typed="yes\n")  # (only the file is asked about: the function is there already)
    assert not any("This makes a cloud function" in line for line in shown)
    assert len(aws.functions) == 1
    (tmp_path / "counter.alk").write_text(COUNTER + 'show "changed"\n', encoding="utf-8")
    shown = run(made("run", RUN, tmp_path), typed="yes\nyes\n")
    assert len(aws.functions) == 2 and shown[-1] == "changed"


def test_no_function_is_made_unless_the_answer_is_yes(aws, tmp_path):
    shown = run(made("run", RUN, _function_folder(tmp_path)), typed="yes\nno\n", ok=False)
    assert any("No cloud function was made: the answer wasn't yes." in line for line in shown)
    assert aws.functions == {}


@needs_node
def test_a_role_made_a_moment_ago_is_waited_for(aws, tmp_path):
    aws.role_ready_after = 2  # (AWS says the role can't be assumed yet, twice)
    shown = run(made("run", RUN, _function_folder(tmp_path)), typed="yes\nyes\n")
    assert shown[-1] == "words: 4" and len(aws.functions) == 1


@needs_node
def test_a_function_that_stops_says_why(aws, tmp_path):
    (tmp_path / "broken.alk").write_text('x is item 5 of the words typed after the program\'s name\n',
                                         encoding="utf-8")
    source = 'f is a cloud function from "broken.alk"\nshow the result of f on "hi"\n'
    shown = run(made("broken_run", source, tmp_path), typed="yes\n", ok=False)
    assert any("The cloud function alankar-broken-" in line and "stopped:" in line for line in shown)


@needs_node
def test_everything_made_includes_functions_and_cleanup_deletes_them(aws, tmp_path):
    source = RUN + '''for each thing in everything Alankar made in the cloud:
    show thing
clean up the cloud
'''
    shown = run(made("all", source, _function_folder(tmp_path)), typed="yes\nyes\nyes\n")
    assert any(line.startswith("the Lambda function alankar-counter-") for line in shown)
    assert any("Deleted the Lambda function alankar-counter-" in line for line in shown)
    assert aws.functions == {} and aws.buckets == {} and record(tmp_path) == ""


def test_a_function_without_alankars_tag_is_left_alone(aws, tmp_path):
    aws.functions["alankar-theirs-00000000"] = {"zip": b"", "tags": {}, "checks": 5}
    home = tmp_path / "home" / "cloud"
    home.mkdir(parents=True)
    (home / "made.txt").write_text("function alankar-theirs-00000000 us-east-1\n", encoding="utf-8")
    assert run(made("careful", "clean up the cloud\n", tmp_path)) == ["Nothing in the cloud was made by Alankar."]
    assert "alankar-theirs-00000000" in aws.functions


def test_a_cloud_function_needs_its_program_written_out():
    assert "written out here" in problem('p is "counter.alk"\nf is a cloud function from p\n')
    assert "written out here" in problem('f is a cloud function from "counter.txt"\n')


def test_a_cloud_function_runs_on_a_cloud_file_or_text():
    said = problem('f is a cloud function from "counter.alk"\nshow the result of f on 5\n')
    assert "needs text here, but '5' is a whole number" in said
    said = problem('f is 5\nshow the result of f on "hi"\n')
    assert "needs a cloud function here" in said


def test_a_missing_function_program_is_found_when_building(tmp_path):
    from alankar.errors import AlankarError
    with pytest.raises(AlankarError, match='There is no program "nowhere.alk" for the cloud function'):
        made("missing", 'f is a cloud function from "nowhere.alk"\n', tmp_path)


def test_a_function_package_runs_its_program_with_the_text_given():
    # (the package as Lambda gets it, run here with Node directly: the WASI shim gives the program its words)
    import io
    import json
    import shutil
    import tempfile
    import zipfile
    from alankar.bridges.cloud import function_package
    from alankar.bridges.cloud.fake import RUN_HANDLER
    if shutil.which("node") is None:
        pytest.skip("Node.js isn't installed")
    with tempfile.TemporaryDirectory() as work:
        program = Path(work) / "counter.alk"
        program.write_text(COUNTER, encoding="utf-8")
        package = function_package(program)
        assert package == function_package(program)  # (the same program, the same bytes: made once in the cloud)
        unpacked = Path(work) / "unpacked"
        zipfile.ZipFile(io.BytesIO(package)).extractall(unpacked)
        assert sorted(p.name for p in unpacked.iterdir()) == ["alankar.cjs", "index.mjs", "program.wasm"]
        done = subprocess.run(["node", "-e", RUN_HANDLER, str(unpacked)], capture_output=True, timeout=60,
                              input=json.dumps({"text": "é ü 字\nzwei"}).encode())
        assert json.loads(done.stdout) == {"output": "lines: 2\nwords: 4\n", "problem": "", "code": 0}


# --- everything Alankar made, and cleaning it up -----------------------------------------------------------------------

def test_everything_made_is_listed_and_cleaned_up_after_asking(aws, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    source = UPLOAD + '''for each thing in everything Alankar made in the cloud:
    show thing
clean up the cloud
show the length of everything Alankar made in the cloud
'''
    shown = run(made("tidy", source, tmp_path), typed="yes\nyes\n")
    [bucket] = [r.split("/")[2] for r in aws.requests if r.startswith("PUT /s3/") and r.count("/") == 3][:1]
    assert f"the S3 bucket {bucket} in us-east-1, with 1 file (5 bytes)" in shown
    assert "This deletes everything Alankar made in the cloud, for good:" in shown
    assert any(f"Deleted the S3 bucket {bucket} and the 1 file in it." in line for line in shown)
    assert shown[-1] == "0"
    assert aws.buckets == {} and record(tmp_path) == ""


def test_cleaning_up_with_no_deletes_nothing(aws, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    shown = run(made("keep", UPLOAD + "clean up the cloud\n", tmp_path), typed="yes\nno\n")
    assert shown[-1].endswith("Nothing was deleted: the answer wasn't yes.")
    assert len(aws.buckets) == 1


def test_cleaning_up_when_nothing_was_made_asks_nothing(aws, tmp_path):
    shown = run(made("empty", "clean up the cloud\n", tmp_path))
    assert shown == ["Nothing in the cloud was made by Alankar."]


def test_only_what_carries_alankars_tag_is_cleaned_up(aws, tmp_path):
    # a bucket named like Alankar's, written down as Alankar's, but without the tag: someone else's, left alone
    aws.buckets["alankar-files-00000000"] = {"files": {"theirs.txt": b"x"}, "tags": {}, "region": "us-east-1"}
    home = tmp_path / "home" / "cloud"
    home.mkdir(parents=True)
    (home / "made.txt").write_text("bucket alankar-files-00000000 us-east-1\n", encoding="utf-8")
    shown = run(made("careful", "clean up the cloud\n", tmp_path))
    assert shown == ["Nothing in the cloud was made by Alankar."]
    assert "alankar-files-00000000" in aws.buckets


def test_things_made_are_found_from_their_tags_too(aws, tmp_path):
    # made on another computer (not in this one's record): AWS's list of tagged things still finds it
    aws.buckets["alankar-files-12345678"] = {"files": {}, "tags": {"created-by": "alankar"}, "region": "us-east-1"}
    shown = run(made("found", "for each thing in everything Alankar made in the cloud:\n    show thing\n", tmp_path))
    assert shown == ["the S3 bucket alankar-files-12345678 in us-east-1, with 0 files (0 bytes)"]


# --- mistakes ---------------------------------------------------------------------------------------------------------

def test_saving_something_else_is_still_the_general_save():
    assert "cloud" not in problem('x is 5\nsave x to "x.txt"\n').lower()


def test_a_cloud_program_is_not_built_for_the_web(tmp_path):
    from alankar.backend.web import build_for_web
    from alankar.errors import AlankarError
    source = 'f is a cloud copy of "notes.txt"\n'
    with pytest.raises(AlankarError, match="uses the cloud"):
        build_for_web(source, tmp_path / "web.alk", tmp_path / "web")


# --- alankar cloud list and alankar cloud cleanup ---------------------------------------------------------------------

def _alankar(*words, typed="") -> tuple[int, str]:
    done = subprocess.run([sys.executable, "-m", "alankar", *words], capture_output=True, timeout=300,
                          input=typed.encode("utf-8"), env=os.environ.copy())
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace").replace("\r\n", "\n")


def test_alankar_cloud_lists_and_cleans_up_what_programs_made(aws, tmp_path):
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    run(made("upload", UPLOAD, tmp_path), typed="yes\n")
    [bucket] = aws.buckets
    code, said = _alankar("cloud", "list")
    assert code == 0 and f"  the S3 bucket {bucket} in us-east-1, with 1 file (5 bytes)" in said
    code, said = _alankar("cloud", "cleanup", typed="no\n")
    assert code == 0 and "Nothing was deleted: the answer wasn't yes." in said and len(aws.buckets) == 1
    code, said = _alankar("cloud", "cleanup", typed="yes\n")
    assert code == 0 and f"Deleted the S3 bucket {bucket} and the 1 file in it." in said
    assert aws.buckets == {} and record(tmp_path) == ""
    code, said = _alankar("cloud", "list")
    assert code == 0 and "Nothing in the cloud was made by Alankar (using a fake AWS at" in said


def test_alankar_cloud_says_what_went_wrong(aws):
    aws.expired = True
    code, said = _alankar("cloud", "list")
    assert code == 1 and "alankar cloud list: AWS said the sign-in has ended" in said


# --- the milestone ----------------------------------------------------------------------------------------------------

@needs_node
def test_the_milestone_puts_a_file_in_the_cloud_counts_it_there_and_cleans_up(aws, tmp_path):
    import shutil
    from alankar.compiler import read_source
    example = HERE.parent / "examples" / "cloud_word_count"
    shutil.copy(example / "notes.txt", tmp_path)
    exe = build(read_source(example / "cloud_word_count.alk"), tmp_path / "cloud_word_count.exe",
                path=example / "cloud_word_count.alk").exe
    shown = run(exe, typed="yes\nyes\nyes\n")
    said = "\n".join(shown)
    assert "lines: 2\nwords: 22\ncharacters: 131\n" in said
    assert "Alankar made these in the cloud:\n  the S3 bucket alankar-files-" in said
    assert "Deleted the Lambda function alankar-word-count-" in said and shown[-1].startswith("Deleted the S3 bucket")
    assert aws.buckets == {} and aws.functions == {} and record(tmp_path) == ""
    assert aws.refused_signatures == 0


def test_without_the_tagging_api_the_record_still_finds_and_cleans_up_everything(aws, tmp_path):
    # (an AWS Free plan account's own organization denies the tagging API to every role)
    aws.tagging_denied = True
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    source = UPLOAD + '''for each thing in everything Alankar made in the cloud:
    show thing
clean up the cloud
'''
    shown = run(made("denied", source, tmp_path), typed="yes\nyes\n")
    assert any(line.startswith("the S3 bucket alankar-files-") for line in shown)
    assert any("Deleted the S3 bucket alankar-files-" in line for line in shown)
    assert aws.buckets == {} and record(tmp_path) == ""
