---
title: "Reference: Security"
order: 19
description: "Encrypting files and keeping keys"
generated: true
---

# Security

Encrypting files and keeping keys.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [encrypting](#encrypting), [keysaving](#keysaving).

## encrypting

Encrypts a file, or decrypts one, with libsodium (the security and encryption pillar; 'alankar install security' gets it). "with the password ..." locks it with a password (Argon2id makes the key, with a new random salt each time, and XChaCha20-Poly1305 encrypts it); "for ..." locks it for someone's public key, so only their private key can open it. The encrypted file is the file's name with .locked added, unless "to ..." gives another; decrypting takes .locked off again (or writes where "to" says). Decrypting checks every part of the file first: a wrong password, a wrong key, or a file that was changed, cut short or added to, is a failure (see "try to"), and nothing is written. Never write the password in the program itself: ask for it, or read it from the environment.

Examples:

```alankar fragment
encrypt the file "notes.txt" with the password secret
decrypt the file "notes.txt.locked" with the password secret to "notes copy.txt"
encrypt the file "report.pdf" for ravi
decrypt the file "report.pdf.locked" with keys's private key
```

Every way to write it (the first is the usual one):

- `encrypt the file {file} with the password {value} to {file}`
- `encrypt the file {file} with the password {value}`
- `encrypt the file {file} for {value} to {file}`
- `encrypt the file {file} for {value}`
- `decrypt the file {file} with the password {value} to {file}`
- `decrypt the file {file} with the password {value}`
- `decrypt the file {file} with {value} to {file}`
- `decrypt the file {file} with {value}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.

## keysaving

Saves a private key in a file, encrypted with a password (as "encrypt the file" does), so a later program can use it again with "the private key from "me.key" with the password ...". A private key is never written to a file as it is, shown, or kept in a record of what happens. The public key is text, and is shared as it is.

Examples:

```alankar fragment
save keys's private key to "me.key" with the password secret
```

Every way to write it (the first is the usual one):

- `save {value} to {file} with the password {value}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{value}` is a value: quoted text, a number, a name, or maths with them.
