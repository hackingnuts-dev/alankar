#!/bin/bash
# As root: hide (hide) or bring back (show) the system's python3, so building and installing prove the release
# needs none.
mkdir -p /root/hidden-python
if [ "$1" = hide ]; then
    for f in /usr/bin/python3*; do [ -e "$f" ] && mv "$f" /root/hidden-python/; done
else
    mv /root/hidden-python/* /usr/bin/ 2>/dev/null
fi
echo "system python3: $(command -v python3 || echo none)"
