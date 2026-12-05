# The cloud pillar

Alankar programs can keep files in the cloud (Amazon S3), run small Alankar programs there as cloud functions
(AWS Lambda), list everything they made, and clean it all up.

```
notes is a cloud copy of "notes.txt"                 the file, put in Alankar's cloud storage (it asks first)
for each f in the cloud files:                       everything in it: each a cloud file (name, size, address)
save notes to "copy.txt"                             a cloud file, fetched again

counter is a cloud function from "word_count.alk"    an Alankar program, made a cloud function (it asks first)
show the result of counter on notes                  run in the cloud on a cloud file...
show the result of counter on "some words"           ...or on text sent with it

for each thing in everything Alankar made in the cloud:     a line of text for each thing
    show thing
clean up the cloud                                   deletes it all (it shows what, and asks first)
```

From a terminal, `alankar cloud list` shows the same list, and `alankar cloud cleanup` deletes it all (asking first).
[examples/cloud_word_count](../examples/cloud_word_count) does all of it in one program.

## Safety

- **Nothing is made without asking.** A sentence that would make something in the cloud first says what, where and
  what it costs, and asks with the program's own `ask`. Only `yes` goes ahead. Cleaning up asks the same way.
- **One region, one name, one tag.** Everything Alankar makes is in the AWS profile's one region, is named
  `alankar-...`, and is tagged `created-by=alankar`.
- **Everything made is written down** in `~/.alankar/cloud/made.txt` (names only, never a secret). Listing and
  cleaning up use that record and AWS's own list of tagged things, so even something made on another computer is
  found. (An account on AWS's Free plan isn't allowed to use that list: there the record is what counts, and
  something made on another computer is cleaned up from that computer.)
- **Only what carries the tag is deleted.** Something named like Alankar's that lacks the tag is left alone.
- **No long-term key, anywhere.** Alankar asks the AWS CLI for the profile's short-lived credentials (at most an
  hour) each time it needs them. It keeps them in memory only, and never writes them to a file, the screen or the
  program.
- **Only what the pillar needs.** The role Alankar works as (below) can make and change only buckets and functions
  named `alankar-...`, in one region. It can't read, change or delete anything else in the account.

## Setting up AWS (once)

This needs an AWS account and the [AWS CLI](https://aws.amazon.com/cli/) (version 2.32 or later). Every step below
is free and makes nothing that uses credits. Never paste a secret key into a program, a chat or a file in a project.

### 1. Sign in from this computer

```
aws login --profile alankar-owner --region us-east-1
```

This is your own sign-in: a browser window opens, and the CLI keeps short-lived credentials that it renews itself.
Choose the one region Alankar will use here (us-east-1 throughout this page). On a new AWS account (one signed up
with an AWS Builder ID) this is the way to sign in from the CLI. IAM Identity Center isn't needed: on the Free plan,
turning it on upgrades the account and ends its credits.

**On the Free plan, use the account's own region.** Such an account has a region chosen for it (the region the
console opens in, for example us-east-2), and AWS's own rules for the plan
([service control policies](https://docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.html))
deny making buckets and functions anywhere else, us-east-1 included, whatever the account's own policies allow. The
refusal says "with an explicit deny in a service control policy". Use that region instead of us-east-1 everywhere
on this page. To check a region without making anything:

```
aws resourcegroupstaggingapi get-resources --region us-east-2 --profile alankar
```

A list (even an empty one) means the region can be used; "explicit deny in a service control policy" means it
can't.

### 2. Make Alankar's permission list: the policy `AlankarCloudPillar`

In the console: **IAM, Policies, Create policy, JSON**. Paste this, and name it `AlankarCloudPillar`. (For another
region, change `us-east-1` in both places.)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "MakeBucketsInOneRegion", "Effect": "Allow", "Action": "s3:CreateBucket",
     "Resource": "arn:aws:s3:::alankar-*",
     "Condition": {"StringEquals": {"aws:RequestedRegion": "us-east-1"}}},
    {"Sid": "AlankarBuckets", "Effect": "Allow",
     "Action": ["s3:DeleteBucket", "s3:ListBucket", "s3:GetBucketLocation", "s3:GetBucketTagging", "s3:PutBucketTagging"],
     "Resource": "arn:aws:s3:::alankar-*"},
    {"Sid": "AlankarFiles", "Effect": "Allow", "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
     "Resource": "arn:aws:s3:::alankar-*/*"},
    {"Sid": "AlankarFunctions", "Effect": "Allow",
     "Action": ["lambda:CreateFunction", "lambda:DeleteFunction", "lambda:GetFunction", "lambda:InvokeFunction",
                "lambda:UpdateFunctionCode", "lambda:TagResource", "lambda:ListTags"],
     "Resource": "arn:aws:lambda:us-east-1:*:function:alankar-*"},
    {"Sid": "GiveFunctionsTheirRole", "Effect": "Allow", "Action": "iam:PassRole",
     "Resource": "arn:aws:iam::*:role/alankar-function-runner",
     "Condition": {"StringEquals": {"iam:PassedToService": "lambda.amazonaws.com"}}},
    {"Sid": "ListWhatAlankarMade", "Effect": "Allow", "Action": "tag:GetResources", "Resource": "*"}
  ]
}
```

### 3. Make the role Alankar works as: `alankar-cli`

**IAM, Roles, Create role, Custom trust policy**. Paste this, putting in your 12-digit account number (the console
shows it at the top right) and the role your own sign-in uses (`aws sts get-caller-identity --profile alankar-owner`
shows it; on a new account it is `AccountFullAccessRole`). Only your own sign-in may switch into this role.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {"AWS": "arn:aws:iam::ACCOUNT-NUMBER:root"},
      "Action": "sts:AssumeRole",
      "Condition": {"ArnLike": {"aws:PrincipalArn": "arn:aws:iam::ACCOUNT-NUMBER:role/*AccountFullAccessRole"}}
    }
  ]
}
```

Choose **Next**, tick `AlankarCloudPillar` and nothing else, and name the role `alankar-cli`.

### 4. Make the role cloud functions run as: `alankar-function-runner`

**IAM, Roles, Create role, AWS service, Lambda**. Add no permissions, and name it `alankar-function-runner`. Then
open it, choose **Add permissions, Create inline policy, JSON**, paste this, and name it `ReadAlankarFiles`:

```json
{"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::alankar-*/*"}]}
```

A cloud function can then read Alankar's files and nothing else. It has no permission to write logs, so it makes no
CloudWatch logs to pay for or clean up. You make this role yourself, so Alankar never needs permission to make
roles.

### 5. The `alankar` profile on this computer

Add this to `%USERPROFILE%\.aws\config` (a settings file, with no secret in it), with your account number:

```
[profile alankar]
role_arn = arn:aws:iam::ACCOUNT-NUMBER:role/alankar-cli
source_profile = alankar-owner
region = us-east-1
duration_seconds = 3600
```

Check it:

```
aws sts get-caller-identity --profile alankar     shows assumed-role/alankar-cli/...
aws s3 ls --profile alankar                       AccessDenied: it can't even list your other buckets
alankar doctor                                     "The cloud pillar" section: the C, the AWS CLI and the profile
```

When the sign-in ends (after up to 12 hours), a program says so: run `aws login --profile alankar-owner` again.
`ALANKAR_CLOUD_PROFILE` chooses another profile than `alankar`.

## Cloud files

`a cloud copy of "notes.txt"` puts the file in Alankar's storage: one S3 bucket named `alankar-files-` and eight
random letters and digits. It is made the first time it is needed (the question says so), with the file's name as
its key, and at most 100 MB a file. A file with the same name replaces the one there. A cloud file has a `name`, a
`size` in bytes and an `address` (`s3://alankar-files-1a2b3c4d/notes.txt`). `save notes to "copy.txt"` fetches it.

## Cloud functions

A cloud function is an Alankar program, written out as a `.alk` file next to the program that uses it:

```
note: word_count.alk
text is item 1 of the words typed after the program's name
show "words: " joined with the length of split text by spaces
```

It is given the text (of the cloud file, or the text sent with it) as the first of the words typed after its name,
and the name of the cloud file as the second. What it shows is the result. If it stops, its reason is the problem
the program that ran it gets.

When the program that uses it is built, the function's program is built too, for WebAssembly (as
`alankar build for web` does). It is packed beside the program as `word_count.function.zip`, with Alankar's WASI
shim and a small Node.js runner (`alankar/bridges/cloud/function_runner.mjs`). In the cloud it runs on Node.js 22
(arm64, 256 MB, at most 30 seconds a run), named `alankar-word-count-` followed by the first eight characters of its
package's fingerprint. The same program is made in the cloud once; when it changes, a new function is made (and
`clean up the cloud` deletes both).

A cloud function has no computer around it: it can't ask, open files, reach the internet or start programs, as a
web page can't.

## What it costs

Rough sums for the milestone (`examples/cloud_word_count`): one bucket, one small file, one function made and run
once, then everything deleted, at AWS's published us-east-1 prices ([S3](https://aws.amazon.com/s3/pricing/),
[Lambda](https://aws.amazon.com/lambda/pricing/): check them there, as they change):

| What | Used | Price | Cost |
|---|---|---|---|
| S3 requests (PUT, LIST, tagging) | about 10 | $0.005 per 1,000 | $0.00005 |
| S3 requests (GET, HEAD) | about 10 | $0.0004 per 1,000 | $0.000004 |
| S3 storage | 131 bytes for a minute | $0.023 per GB-month | far below $0.000001 |
| Lambda runs | 1 to 2 | $0.20 per million (a million a month are free) | $0 |
| Lambda time | about 0.3 s at 256 MB (arm64) | $0.0000133 per GB-second (400,000 GB-seconds a month are free) | $0 |
| The tagging API, STS | a few | free | $0 |

That is well under a hundredth of a cent. AWS rounds each month's bill, and credits are spent only on what isn't
covered by the free allowances. Billing data takes about a day to appear in the console's **Billing and Cost
Management** page, where the credits left are shown. The `alankar-cli` role can't read billing, on purpose.

## Tests

`tests/test_cloud.py` never reaches AWS. Each test starts a fake AWS of its own (`alankar/bridges/cloud/fake.py`) and points
the bridge at it:

```
ALANKAR_CLOUD_ENDPOINT=http://127.0.0.1:PORT   everything goes there instead (127.0.0.1 only)
ALANKAR_CLOUD_TEST_KEYS=id:secret              made-up keys for it (only with ALANKAR_CLOUD_ENDPOINT)
ALANKAR_CLOUD_REGION=us-east-1
```

The fake checks every request's Signature Version 4 signature, as AWS does, and refuses what the `alankar-cli` role
refuses. It runs cloud functions with Node.js. The bridge's signing is also checked against AWS's own published
example.

## How it works

`alankar/bridges/cloud/cloud.c` does all of it, with Windows' own parts and nothing to install:
- WinHTTP sends the requests over HTTPS.
- CNG gives SHA-256, HMAC and MD5 for Signature Version 4.
- The AWS CLI gives the short-lived credentials (`aws configure export-credentials --profile alankar`). Alankar
  starts it with no input, so it can't take what the person types for the program.

`alankar cloud list` and `alankar cloud cleanup` use the same C, built as a library.
