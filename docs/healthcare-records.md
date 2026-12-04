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
- **The records' key** is 32 random bytes, made with the file. It is never kept as it is: the header keeps it sealed
  with a key made from the password (Argon2id, `crypto_pwhash`, moderate limits, a random 16-byte salt), and, if
  there is a recovery key, sealed again with a key made from that.
- **Each record** (one line of the file) is sealed on its own with XSalsa20-Poly1305 (`crypto_secretbox`, a random
  nonce for each), then written in base64. Adding a record still appends one line.
- **The first line** is a header: the format's version (2), the salt and Argon2id limits, the records' key sealed
  both ways (`- -` without a recovery key), and the words "alankar records" sealed with the records' key. A wrong
  password is found at once, before any record is read.
- **A record that has been changed**, or that was sealed with another password, won't open, and the program stops
  and says so.
- **The key is wiped** from memory when the program ends.

Encrypted records are kept only in a file (the default, or `ALANKAR_DATABASE=file:PATH`). SQLite and PostgreSQL are
refused for them, since those would keep the details readable in the database.

## The recovery key

When the records' file is first made, the program offers a recovery key:

    Make a recovery key, to open the records if the password is ever lost? (yes or no)

Answered yes, it shows a code of 32 letters and digits in groups of 4, such as `K7QM-...` (no I, O, 0 or 1, so it
is easy to copy by hand), **once**. Print it or write it down, and keep it away from the computer.

- **Never kept by Alankar.** It isn't in the records' file, and isn't written anywhere else. If the program's output
  goes to a file, no recovery key is shown or made, since that file could end up beside the records.
- **Using it.** If the password is lost, type the recovery key when the password is asked for (dashes, spaces and
  small letters are fine), or give it in `ALANKAR_RECORDS_PASSWORD`. The records open, and the program asks for a
  new password (or takes it from `ALANKAR_RECORDS_NEW_PASSWORD`), which replaces the old one in the header.
- **It keeps working.** The records themselves aren't sealed again, so the recovery key still opens them after the
  password changes.
- **Treat it like the password.** Anyone who has it can read the records.
- **Without a terminal.** With the password given in `ALANKAR_RECORDS_PASSWORD`, nothing is asked:
  `ALANKAR_RECORDS_RECOVERY=yes` makes a recovery key (shown in the output), and `=no` answers no.

Lose both the password and the recovery key, and the records can't be read: nothing else can open them. Files made
before the recovery key (format 1) still open with their password, but have no recovery key.
