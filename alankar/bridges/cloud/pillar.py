"""The cloud pillar's kinds of value and operations, and the bridge function each becomes (cloud.c).

    a cloud copy of "notes.txt"             the file put in Alankar's cloud storage (Amazon S3), after asking  a cloud file
    the cloud files                         everything in Alankar's cloud storage                    a list of cloud files
    everything Alankar made in the cloud    a line of text for each thing Alankar made there           a list of text

and the sentences:

    save f to "copy.txt"                    the general 'save', given a cloud file: it is fetched
    clean up the cloud                      deletes everything Alankar made in the cloud, after asking

Everything Alankar makes in the cloud is asked about first (with the program's own 'ask'), named alankar-...,
tagged created-by=alankar, in the one region of the AWS profile, and written down in ~/.alankar/cloud/made.txt.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, RecordKind

CLOUD_FILE = RecordKind("cloud file", (("name", Kind.TEXT), ("size", Kind.WHOLE), ("address", Kind.TEXT)))
CLOUD_FUNCTION = RecordKind("cloud function", (("name", Kind.TEXT), ("program", Kind.TEXT), ("address", Kind.TEXT)))
CLOUD_FILES = ListKind(CLOUD_FILE)
TEXTS = ListKind(Kind.TEXT)
RECORDS = (CLOUD_FILE, CLOUD_FUNCTION)


@dataclass(frozen=True)
class Operation:
    symbol: str
    takes: tuple
    gives: object
    words: str


OPERATIONS = {
    "upload": Operation("alk_cloud_upload", (Kind.TEXT, Kind.TEXT), CLOUD_FILE, "a cloud copy of"),
    "upload question": Operation("alk_cloud_upload_question", (Kind.TEXT,), Kind.TEXT, "a cloud copy of"),
    "files": Operation("alk_cloud_files", (), CLOUD_FILES, "the cloud files"),
    "everything": Operation("alk_cloud_everything", (), TEXTS, "everything Alankar made in the cloud"),
    "cleanup question": Operation("alk_cloud_cleanup_question", (), Kind.TEXT, "clean up the cloud"),
    "cleanup": Operation("alk_cloud_cleanup", (Kind.TEXT,), Kind.TEXT, "clean up the cloud"),
    "download": Operation("alk_cloud_download", (CLOUD_FILE, Kind.TEXT), None, "save ... to"),
}


def cloud_nodes(sentences):
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, CloudStep, CloudValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, (CloudValue, CloudStep)) or (isinstance(node, AiStep) and node.op == "cloud save"):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from cloud_nodes(sentence.body)


def uses_cloud(sentences) -> bool:
    return next(cloud_nodes(sentences), None) is not None

