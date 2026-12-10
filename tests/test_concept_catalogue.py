"""The concept catalogue (docs/concept-catalogue.toml) and its page: the page is always the one the data makes, every
area of the owner's plan is there, and a concept is complete only with every part it needs."""

import pytest

from alankar.own_folder import OWN_FOLDER
from alankar.tools import catalogue

if not (OWN_FOLDER / "docs" / "concept-catalogue.toml").exists():
    pytest.skip("Alankar's source only (a release has no docs/concept-catalogue.toml)", allow_module_level=True)


def test_the_page_is_up_to_date():
    assert catalogue.main(["--check"]) == 0, "run 'python -m alankar.tools.catalogue'"


def test_every_area_of_the_plan_is_there():
    names = {area["name"] for area in catalogue.load()}
    for area in ("Program structures and statecharts", "RTOS and scheduling", "Real-time timing", "Memory and DMA",
                 "Peripherals and buses", "HAL, BSP and bootloaders", "Low power", "Reliability",
                 "Secure boot and A/B OTA", "Control and DSP", "Protocols", "Concurrency", "Debugging and testing",
                 "Hardware design", "Safety-standard checks", "Product lifecycle",
                 "Scaling and load balancing", "Caching", "Replication and sharding", "Consistency models",
                 "Consensus and clocks", "Distributed transactions", "Messaging, event sourcing and CQRS",
                 "Architecture styles", "APIs", "Resilience patterns", "Data structures at scale",
                 "Batch and stream processing", "Storage", "Operations and SLOs",
                 "Multi-region and disaster recovery", "Security", "Classic case studies"):
        assert area in names, area
    cases = next(a for a in catalogue.load() if a["name"] == "Classic case studies")["concepts"]
    assert len(cases) == 10 and all(c.get("template") for c in cases)


def test_the_concepts_the_plan_names_are_there():
    every = " ".join(c["name"] for a in catalogue.load() for c in a["concepts"])
    for named in ("CAP", "PACELC", "Raft", "Paxos", "Two-phase commit", "Sagas", "Transactional outbox", "CQRS",
                  "Event sourcing", "Bloom filters", "HyperLogLog", "CRDTs", "Merkle trees", "FreeRTOS", "Zephyr",
                  "PID", "Kalman", "FOC", "FFT", "Modbus", "CANopen", "MQTT", "CoAP", "BLE", "LoRaWAN", "Matter",
                  "JTAG", "Renode", "QEMU", "Wokwi", "Hardware-in-the-loop", "MISRA", "IEC 61508", "ISO 26262",
                  "DO-178C", "IEC 62304", "Watchdogs", "A/B partitions"):
        assert named in every, named


def test_complete_means_every_part():
    plain = {"name": "x", "done": ["block", "sentences", "example", "simulation", "docs"]}
    assert catalogue.complete(plain)
    assert not catalogue.complete({**plain, "template": True})
    assert catalogue.complete({**plain, "template": True, "done": [*plain["done"], "template"]})
    assert catalogue.state({"name": "y", "done": ["block"]}) == "1 of 5"
    assert catalogue.state({"name": "z"}) == "not started"


def test_a_wrong_part_name_is_refused(tmp_path):
    data = tmp_path / "c.toml"
    data.write_text('[[area]]\nname = "A"\nkind = "embedded"\nconcepts = [{ name = "B", done = ["blok"] }]\n')
    with pytest.raises(ValueError, match="no part called blok"):
        catalogue.load(data)
