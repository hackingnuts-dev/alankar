# Cloud word count

The cloud pillar's milestone. It puts a file in the cloud (Amazon S3), makes a small Alankar program into a cloud
function (AWS Lambda), runs it there on the file, shows what it found, lists everything Alankar made in the cloud,
and then cleans it all up.

```
alankar build cloud_word_count.alk       word_count.alk is built too, for the cloud: word_count.function.zip
cloud_word_count                         counts notes.txt
cloud_word_count report.txt              or another file
```

It asks before making anything in the cloud, and asks again before deleting. Type yes each time:

```
This makes Alankar's cloud storage: an S3 bucket named alankar-files-... in us-east-1, tagged created-by=alankar
(only Alankar's files go in it, and 'alankar cloud cleanup' deletes it), then puts notes.txt (131 bytes) in it. It
uses a tiny amount of your AWS credits until it is cleaned up. Type yes to make it: yes
Put in the cloud: s3://alankar-files-1c94c8e8/notes.txt (131 bytes)
This makes a cloud function, alankar-word-count-62d87cbc, in AWS Lambda (us-east-1) from word_count.alk, ...
Type yes to make it: yes
Counted in the cloud by alankar-word-count-62d87cbc:
lines: 2
words: 22
characters: 131

Alankar made these in the cloud:
  the S3 bucket alankar-files-1c94c8e8 in us-east-1, with 1 file (131 bytes)
  the Lambda function alankar-word-count-62d87cbc in us-east-1
This deletes everything Alankar made in the cloud, for good:
  ...
Type yes to delete it all: yes
Deleted the Lambda function alankar-word-count-62d87cbc.
Deleted the S3 bucket alankar-files-1c94c8e8 and the 1 file in it.
```

Before the first run, set up the AWS profile Alankar uses: [docs/cloud.md](../../docs/cloud.md) goes through it step
by step. Alankar never stores a key: it uses the short-lived sign-in from `aws login`. A whole run costs far less than
a cent of AWS credits (see docs/cloud.md for the sums).

`alankar cloud list` shows what Alankar has made in the cloud at any time, and `alankar cloud cleanup` deletes it.
