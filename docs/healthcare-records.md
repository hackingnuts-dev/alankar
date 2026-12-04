# Patients' records, kept encrypted

Alankar's healthcare pillar is for learning and prototypes only. It is an educational tool, not a medical device.
Even so, a program that remembers people's health details keeps them encrypted, so a copied `.data` file gives
nothing away.

## When records are encrypted

`keep what is remembered` keeps a program's records after it ends. They are kept encrypted when the program:

- says `keep what is remembered, encrypted`; or
- uses the healthcare pillar (heart signals, scans), or remembers a patient, visit, appointment, diagnosis,
  prescription, medication, allergy, admission, symptom, vaccination, consultation or treatment, and doesn't say
  `keep what is remembered, unencrypted`.

A health program that says `, unencrypted` is still built, with a warning.

## How

The sealing is the security pillar's (`alankar/bridges/security/sealed_records.c`), built on libsodium
(`alankar install security`):

- **The password** comes from `ALANKAR_RECORDS_PASSWORD`. If that isn't set, the program asks for it the first time it
  needs the records, without showing what is typed. For a new file it asks twice.
- **The key** is made from the password with Argon2id (`crypto_pwhash`, moderate limits, a random 16-byte salt for
  each file).
- **Each record** (one line of the file) is sealed on its own with XSalsa20-Poly1305 (`crypto_secretbox`, a random
  nonce for each), then written in base64. Adding a record still appends one line.
- **The first line** is a header: the format's version, the salt, the Argon2id limits, and the words
  "alankar records" sealed with the key. A wrong password is found at once, before any record is read.
- **A record that has been changed**, or that was sealed with another password, won't open, and the program stops
  and says so.
- **The key is wiped** from memory when the program ends.

Encrypted records are kept only in a file (the default, or `ALANKAR_DATABASE=file:PATH`). SQLite and PostgreSQL are
refused for them, since those would keep the details readable in the database.

Lose the password and the records can't be read: nothing else can open them.
