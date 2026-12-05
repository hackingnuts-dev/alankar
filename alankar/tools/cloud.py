"""alankar cloud: everything Alankar programs have made in the cloud (AWS), and cleaning it up.

    alankar cloud list        each thing: the S3 bucket (with how many files) and the Lambda functions
    alankar cloud cleanup     shows what it would delete, asks, and deletes it all only if the answer is yes

It uses the same C as programs do (alankar/bridges/cloud/cloud.c, built as a library), with the same AWS profile
(ALANKAR_CLOUD_PROFILE, usually "alankar"), the same record (~/.alankar/cloud/made.txt) and the same rule: only what
carries the tag created-by=alankar is listed or deleted."""

from __future__ import annotations


def main(action: str, say=print, ask=input) -> int:
    from ..bridges.cloud import CloudProblem, call, environment_note, text_at, texts_at
    try:
        if action == "list":
            things = texts_at(call("alk_cloud_everything"))
            if not things:
                say(f"Nothing in the cloud was made by Alankar (using {environment_note()}).")
                return 0
            say(f"Alankar made these in the cloud (using {environment_note()}):")
            for thing in things:
                say(f"  {thing}")
            say("'alankar cloud cleanup' deletes them.")
            return 0
        question = text_at(call("alk_cloud_cleanup_question"))
        answer = "yes"  # (nothing to delete: the bridge says so, without asking)
        if question:
            say(question.rstrip(":").rstrip() + ":", end=" ")
            try:
                answer = ask("")
            except EOFError:
                answer = ""
        say(text_at(call("alk_cloud_cleanup", answer)))
        return 0
    except CloudProblem as problem:
        say(f"alankar cloud {action}: {problem}")
        return 1
