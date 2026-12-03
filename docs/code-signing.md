# Plan: signing programs with Microsoft's Artifact Signing

**Status:** a plan. Nothing here is built yet.

## Why

On 3 December 2026, Microsoft Defender quarantined an Alankar program built by the system speed test, calling it
`Trojan:Win32/Bearfoos.A!ml`. The `!ml` means it was a machine-learning guess, not a known signature. The program
lists processes, queries drivers and has no publisher, which is the kind of program such a model distrusts. It is
being reported to Microsoft as a false positive.

Two changes to Alankar already help:
- **Version information.** Every built program now carries a product name, company, version and description
  (`backend/version_info.py`).
- **No temporary folder.** Tests and speed tests now build inside the project.

A signature is the larger step. It says who published a program and proves the program hasn't changed since. Both
SmartScreen and Defender take signatures into account. A signature does **not** guarantee a program is never
flagged:
- SmartScreen reputation builds up from download history, even for signed files.
- A false positive is still reported through [Microsoft's file submission page](https://www.microsoft.com/wdsi/filesubmission).

## The service

Microsoft's **Artifact Signing** was called *Trusted Signing* until 2026; the service is the same. It is a managed
code-signing service: the private key stays with Microsoft, and SignTool sends it only the file's digest.

- **Who can use it.** Organizations in the US, Canada, the EU, the UK, Australia, New Zealand, Japan, South Korea,
  Singapore, Switzerland, Norway and Israel. Individual developers only in the US and Canada. Free, trial and
  sponsored Azure subscriptions aren't accepted.
- **Identity check.** Microsoft checks the identity, which takes 1 to 30 business days for an organization. An
  individual's legal name must match a government ID.
- **Certificates last three days.** Every signature must therefore be timestamped, or it stops validating three
  days later.
- **Cost.** The Basic tier has been reported at about $9.99 a month for 5,000 signatures. Check Microsoft's
  pricing page before signing up.
- **Azure setup.** It needs the `Microsoft.CodeSigning` resource provider, an Artifact Signing account and a
  certificate profile. Whoever signs needs the *Artifact Signing Certificate Profile Signer* role.

Signing uses SignTool from the Windows SDK, with Microsoft's signing library (the "dlib"):

    signtool sign /v /fd SHA256 /tr http://timestamp.acs.microsoft.com /td SHA256
        /dlib <client tools>\x64\Azure.CodeSigning.Dlib.dll /dmdf <settings>\metadata.json program.exe

`metadata.json` names the account. Its endpoint must be the account's region, or the request fails with 403:

    { "Endpoint": "https://eus.codesigning.azure.net",
      "CodeSigningAccountName": "<account>", "CertificateProfileName": "<profile>" }

Signing in goes through Azure's `DefaultAzureCredential`: `az login` on a person's computer, or environment
variables or a managed identity on a build server. No password or key is ever stored in a file.

The client tools are installed with `winget install -e --id Microsoft.Azure.ArtifactSigningClientTools`. They need
the .NET 8 runtime and a recent Windows SDK SignTool; Microsoft's page lists the minimum SDK version.

## Who signs what

- **Alankar's own releases** are signed with the Alankar project's Artifact Signing account. These are the files
  Alankar ships: its built helpers, such as `alankar_torch.dll` and `alankar_design.dll`, and any installer.
- **Programs people build with Alankar** are signed with **their own** account or certificate, never Alankar's. A
  signature says who published the program, and Alankar didn't write it. So Alankar provides the means to sign,
  not the identity.

## What to build

1. **`alankar build program.alk --sign`.** It reads the signing settings from `%APPDATA%\Alankar\signing.json`, or
   from `--sign-settings FILE`. That file holds the path to `metadata.json`, or, for someone outside Artifact
   Signing's countries, a certificate from a certificate authority (by thumbprint, in Windows' certificate store).
   After linking, the build signs the program and any DLLs Alankar built next to it, timestamps them, then checks
   the result with `signtool verify /pa`. If anything fails, the build fails with a plain-English reason. Without
   `--sign`, nothing changes.
2. **`alankar doctor`** reports whether SignTool, the dlib and .NET 8 are present when signing settings exist, and
   says how to install whatever is missing.
3. **Release signing** in the project's build pipeline: sign Alankar's own DLLs and installer with the project
   account, using a managed identity or environment credentials, never a stored secret.
4. **Tests:**
   - The settings file is read correctly.
   - A clear mistake for missing tools.
   - The SignTool command line is built correctly, checked without signing anything.
   - One test that really signs, with `signtool verify` checking it, skipped when no account is configured.
5. **Documentation:** a page for Alankar users on getting their own account, or a certificate where Artifact
   Signing isn't available, and on reporting false positives.

## Decisions needed

- Whose identity signs Alankar's releases: an organization, or an individual in the US or Canada. This decides
  whether Artifact Signing is available at all, or whether a certificate authority's certificate is needed instead.
- Who pays for the Azure subscription.

## Sources

- [Set up signing integrations to use Artifact Signing](https://learn.microsoft.com/en-us/azure/artifact-signing/how-to-signing-integrations)
- [Artifact Signing quickstart](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart)
- [Artifact Signing FAQ](https://learn.microsoft.com/en-us/azure/artifact-signing/faq)
- [Code signing options for Windows app developers](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)
