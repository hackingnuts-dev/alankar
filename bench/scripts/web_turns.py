"""The booking website built three ways, timed in turn by the web speed test's own load generator:
zig (as now), zig_clbridges (Zig links; the web and database bridges' C compiled by Microsoft's compiler), msvc.

    python bench/scripts/web_turns.py ROUNDS SECONDS
"""
import os
import shutil
import sys

from common import empty_libraries, out, run_python

rounds, seconds = int(sys.argv[1]), int(sys.argv[2])
from alankar.tools import bench_web as w  # noqa: E402
from alankar.backend.web import build_for_web  # noqa: E402

work = out("web-turns")
shutil.rmtree(work)
work.mkdir()
for name in ("booking.alk", "booking_page.alk", "all.html"):
    shutil.copy(w.EXAMPLE / name, work / name)
w.build_load(work / "load.exe")
page = work / "booking_page.alk"
build_for_web(page.read_text(encoding="utf-8"), page, work / "booking_page_web")

CL_BRIDGES = ("import alankar.bridges.web as wb, alankar.bridges.database as db, alankar.backend.zig_windows as zw\n"
              "from alankar.tools.bench import microsofts_objects\n"
              "wb.BRIDGE_FLAGS = wb.BRIDGE_FLAGS + ['/Zl']; db.BRIDGE_FLAGS = db.BRIDGE_FLAGS + ['/Zl']\n"
              "wb.bridge_object = microsofts_objects(wb.bridge_object)\n"
              "db.bridge_object = microsofts_objects(db.bridge_object)\n"
              f"zw.LIBRARIES = zw.LIBRARIES + [r'-L{empty_libraries()}']\n")
variants = {"zig": ("zig", False), "zig_clbridges": ("zig", True), "msvc": ("msvc", False)}
servers = {}
env = {k: v for k, v in os.environ.items() if k != "ALANKAR_DATABASE"}
for name, (chain, cl_bridges) in variants.items():
    port = w.free_port()
    site = work / f"{name}.alk"
    site.write_text((w.EXAMPLE / "booking.alk").read_text(encoding="utf-8").replace("port 8000", f"port {port}"),
                    encoding="utf-8")
    run_python((CL_BRIDGES if cl_bridges else "")
               + "from alankar.compiler import build; from alankar.tools.bench import speed_test_about\n"
               f"from pathlib import Path; site = Path(r'{site}')\n"
               f"build(site.read_text(encoding='utf-8'), Path(r'{work / name}.exe'), optimise=3,"
               " about=speed_test_about(), path=site, for_this_computer=True)\n", chain)
    servers[name] = w.Server(name, [str(work / f"{name}.exe")], port,
                             {**env, "ALANKAR_WEB_QUIET": "1", "ALANKAR_DATABASE": f"file:{work / (name + '.data')}"},
                             work)
try:
    for server in servers.values():
        server.start()
    first, *rest = servers.values()
    differ = w.check_the_same(first, rest, w.SCRIPT) or w.check_the_same(
        first, rest, w.filling() + [(a, None) for a, _ in w.ADDRESSES])
    print("same answers" if not differ else f"DIFFERENT: {differ[:3]}")
    for address, _ in w.ADDRESSES:   # (a warm-up second each)
        for server in servers.values():
            w.load(work / "load.exe", server, address, 1, w.CONNECTIONS)
    for _ in range(rounds):
        for address, _ in w.ADDRESSES:
            for server in servers.values():
                server.runs.setdefault(address, []).append(
                    w.load(work / "load.exe", server, address, seconds, w.CONNECTIONS))
finally:
    for server in servers.values():
        server.stop()
for address, _ in w.ADDRESSES:
    best = {name: server.best(address)["per_second"] for name, server in servers.items()}
    print(f"{address:10}", "  ".join(f"{name} {value:9,.0f}/s" for name, value in best.items()),
          f"  zig is {(best['msvc'] / best['zig'] - 1) * 100:+.1f}% slower")
