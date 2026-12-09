#!/bin/bash
/usr/bin/python3 -c "
import gi
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi
d = Atspi.get_desktop(0)
print('apps', d.get_child_count())
for i in range(d.get_child_count()):
    print(' ', d.get_child_at_index(i).get_name())
" 2>&1 | tail -5
dpkg -l | grep -E "gir1.2-(atspi|gtk-4)|libpulse-dev|libpulse0|python3-gi " | awk '{print $2, $3}'
