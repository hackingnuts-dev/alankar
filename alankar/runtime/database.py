"""Runtime: the database pillar. 'keep what is remembered' sends each record 'remember' keeps to the database bridge
(database_bridge.c: alkd_...), and 'every student ...' and 'forget ...' ask it for them: a local file, SQLite or
PostgreSQL, as ALANKAR_DATABASE says when the program runs. Values go one at a time (alk_db_value_...), never as
part of a query's text."""

from __future__ import annotations

from .emit import BOOL
from .games import _calling
from .helpers import F64, I64, PTR, _helper
from .webserver import _text_back

# the program's own stop, so a database's refusal stops it as any mistake does (or, in a website, that request)
_helper("alk_db_begin", BOOL)(_calling("alkd_begin", BOOL, [], True,
                                       first=lambda rt, b: [b.bitcast(rt.helper("alk_stop"), PTR)]))

# a program whose records are kept encrypted: the security pillar's sealing, given to the database bridge first
_helper("alk_db_seal", BOOL)(_calling("alks_seal_records", BOOL, [], True))

for _tool, _params in (("value_whole", [I64]), ("value_decimal", [F64]), ("value_text", [PTR]),
                       ("value_yes_no", [BOOL]), ("value_date", [I64]), ("where", [PTR, PTR]),
                       ("insert", [PTR, PTR]), ("replace_begin", [PTR, PTR]), ("row", []), ("replace_end", [])):
    _helper(f"alk_db_{_tool}", BOOL, *_params)(_calling(f"alkd_{_tool}", BOOL, _params, True))

_helper("alk_db_select", I64, PTR, PTR)(_calling("alkd_select", I64, [PTR, PTR], False))
for _tool, _gives in (("whole", I64), ("decimal", F64), ("yes_no", BOOL), ("date", I64)):
    _helper(f"alk_db_{_tool}", _gives, I64, I64)(_calling(f"alkd_{_tool}", _gives, [I64, I64], False))
_helper("alk_db_text", PTR, I64, I64)(_text_back("alkd_text", [I64, I64]))  # (the program's own copy)
