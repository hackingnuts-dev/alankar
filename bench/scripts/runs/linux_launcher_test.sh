#!/bin/sh
# Try release.INSTALLED_LINUX_LAUNCHER: through its own path, and through a link (as in ~/.local/bin).
set -e
root=$(mktemp -d)
mkdir -p "$root/A/bin" "$root/A/versions/0.1.0/bin" "$root/A/versions/0.2.0/bin" "$root/links"
cp "$1" "$root/A/bin/alankar"
chmod 755 "$root/A/bin/alankar"
printf '#!/bin/sh\necho "version 0.1.0 got: $*"\nexit 3\n' > "$root/A/versions/0.1.0/bin/alankar"
printf '#!/bin/sh\necho "version 0.2.0 got: $*"\n' > "$root/A/versions/0.2.0/bin/alankar"
chmod 755 "$root/A/versions/0.1.0/bin/alankar" "$root/A/versions/0.2.0/bin/alankar"
printf '0.1.0' > "$root/A/current"
ln -s "$root/A/bin/alankar" "$root/links/alankar"
set +e
"$root/A/bin/alankar" build "my file.alk"; echo "exit $?"
printf '0.2.0' > "$root/A/current"
"$root/links/alankar" run x.alk; echo "exit $?"
rm -rf "${root:?}"
