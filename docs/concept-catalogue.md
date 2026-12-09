# The concept catalogue

Every well-known system design and embedded design concept, each made part of Alankar. Made from [concept-catalogue.toml](concept-catalogue.toml) by `python -m alankar.tools.catalogue`: change that file, then run it. A living list: a concept found missing is added.

A concept is complete when it has:
- **a building block** built into Alankar;
- **plain-English sentences** for it;
- **a runnable example**, tested (and **a template** where one fits: marked — where it doesn't);
- **a simulation** that shows it working, and failing;
- **a docs page** with its trade-offs.

Embedded concepts are built with roadmap steps 2 and 3, system design with steps 9 and 10 ([plan-roadmap-2027.md](plan-roadmap-2027.md)).

**0 of 265 concepts complete.**

| Area | Kind | Concepts | Complete | Started |
|---|---|---|---|---|
| [Program structures and statecharts](#program-structures-and-statecharts) | Embedded design | 7 | 0 | 0 |
| [RTOS and scheduling](#rtos-and-scheduling) | Embedded design | 8 | 0 | 0 |
| [Real-time timing](#real-time-timing) | Embedded design | 5 | 0 | 0 |
| [Memory and DMA](#memory-and-dma) | Embedded design | 10 | 0 | 0 |
| [Peripherals and buses](#peripherals-and-buses) | Embedded design | 12 | 0 | 6 |
| [HAL, BSP and bootloaders](#hal-bsp-and-bootloaders) | Embedded design | 5 | 0 | 0 |
| [Low power](#low-power) | Embedded design | 7 | 0 | 1 |
| [Reliability](#reliability) | Embedded design | 6 | 0 | 0 |
| [Secure boot and A/B OTA](#secure-boot-and-ab-ota) | Embedded design | 8 | 0 | 0 |
| [Control and DSP](#control-and-dsp) | Embedded design | 7 | 0 | 0 |
| [Protocols](#protocols) | Embedded design | 9 | 0 | 1 |
| [Concurrency](#concurrency) | Embedded design | 6 | 0 | 0 |
| [Debugging and testing](#debugging-and-testing) | Embedded design | 9 | 0 | 2 |
| [Hardware design](#hardware-design) | Embedded design | 8 | 0 | 0 |
| [Safety-standard checks](#safety-standard-checks) | Embedded design | 5 | 0 | 0 |
| [Product lifecycle](#product-lifecycle) | Embedded design | 6 | 0 | 0 |
| [Scaling and load balancing](#scaling-and-load-balancing) | System design | 9 | 0 | 0 |
| [Caching](#caching) | System design | 8 | 0 | 0 |
| [Replication and sharding](#replication-and-sharding) | System design | 8 | 0 | 0 |
| [Consistency models](#consistency-models) | System design | 9 | 0 | 0 |
| [Consensus and clocks](#consensus-and-clocks) | System design | 11 | 0 | 0 |
| [Distributed transactions](#distributed-transactions) | System design | 6 | 0 | 0 |
| [Messaging, event sourcing and CQRS](#messaging-event-sourcing-and-cqrs) | System design | 8 | 0 | 0 |
| [Architecture styles](#architecture-styles) | System design | 8 | 0 | 0 |
| [APIs](#apis) | System design | 9 | 0 | 0 |
| [Resilience patterns](#resilience-patterns) | System design | 7 | 0 | 0 |
| [Data structures at scale](#data-structures-at-scale) | System design | 10 | 0 | 0 |
| [Batch and stream processing](#batch-and-stream-processing) | System design | 8 | 0 | 0 |
| [Storage](#storage) | System design | 10 | 0 | 0 |
| [Operations and SLOs](#operations-and-slos) | System design | 9 | 0 | 0 |
| [Multi-region and disaster recovery](#multi-region-and-disaster-recovery) | System design | 7 | 0 | 0 |
| [Security](#security) | System design | 10 | 0 | 0 |
| [Classic case studies](#classic-case-studies) | System design | 10 | 0 | 0 |

## Embedded design (built with steps 2 and 3)

### Program structures and statecharts

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Superloop |   |   |   | — |   |   | not started |  |
| Interrupt-driven foreground and background |   |   |   | — |   |   | not started |  |
| Finite state machines |   |   |   |   |   |   | not started |  |
| Hierarchical statecharts (Harel, UML) |   |   |   | — |   |   | not started |  |
| Event queues and active objects |   |   |   | — |   |   | not started |  |
| Cooperative schedulers |   |   |   | — |   |   | not started |  |
| Event loops |   |   |   | — |   |   | not started |  |

### RTOS and scheduling

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Tasks, priorities and preemption |   |   |   | — |   |   | not started |  |
| Rate-monotonic and earliest-deadline-first scheduling |   |   |   | — |   |   | not started |  |
| Mutexes, semaphores and message queues |   |   |   | — |   |   | not started |  |
| Priority inversion and priority inheritance |   |   |   | — |   |   | not started |  |
| FreeRTOS |   |   |   |   |   |   | not started |  |
| Zephyr |   |   |   |   |   |   | not started |  |
| Tickless idle |   |   |   | — |   |   | not started |  |
| Deferred interrupt work |   |   |   | — |   |   | not started |  |

### Real-time timing

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Hard and soft real time |   |   |   | — |   |   | not started |  |
| Worst-case execution time (WCET) |   |   |   | — |   |   | not started |  |
| Jitter and interrupt latency |   |   |   | — |   |   | not started |  |
| Hardware timers, input capture and output compare |   |   |   | — |   |   | not started |  |
| Deadline monitoring |   |   |   | — |   |   | not started |  |

### Memory and DMA

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Static, stack and heap memory |   |   |   | — |   |   | not started |  |
| Memory pools |   |   |   | — |   |   | not started |  |
| Linker scripts and memory maps |   |   |   | — |   |   | not started |  |
| Memory protection units (MPU) |   |   |   | — |   |   | not started |  |
| Memory management units (MMU) |   |   |   | — |   |   | not started |  |
| Memory-mapped I/O (MMIO) |   |   |   | — |   |   | not started |  |
| Alignment |   |   |   | — |   |   | not started |  |
| DMA transfers and ring buffers |   |   |   | — |   |   | not started |  |
| Caches and DMA coherency |   |   |   | — |   |   | not started |  |
| Flash wear and EEPROM emulation |   |   |   | — |   |   | not started |  |

### Peripherals and buses

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| GPIO | ✓ | ✓ |   | — |   |   | 2 of 5 | pins on and off, on every board |
| ADC |   |   |   | — |   |   | not started |  |
| DAC | ✓ | ✓ |   | — |   |   | 2 of 5 | 'set pin 25 to 1.5 volts' (boards with a DAC) |
| PWM | ✓ | ✓ |   | — |   |   | 2 of 5 | 'dim the light on pin 5 to 40 percent' |
| UART (serial) | ✓ | ✓ |   | — |   |   | 2 of 5 | 'send ... over serial' |
| I2C | ✓ | ✓ |   | — |   |   | 2 of 5 | reading and writing a device's registers by address |
| SPI | ✓ | ✓ |   | — |   |   | 2 of 5 | 'send 0x9F over SPI and call the answer reply' |
| CAN |   |   |   | — |   |   | not started |  |
| USB |   |   |   | — |   |   | not started |  |
| 1-Wire |   |   |   | — |   |   | not started |  |
| I2S |   |   |   | — |   |   | not started |  |
| Ethernet |   |   |   | — |   |   | not started |  |

### HAL, BSP and bootloaders

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Hardware abstraction layers (HAL) |   |   |   | — |   |   | not started |  |
| Board support packages (BSP) |   |   |   | — |   |   | not started |  |
| Device trees |   |   |   | — |   |   | not started |  |
| Startup code and vector tables |   |   |   | — |   |   | not started |  |
| Bootloaders |   |   |   | — |   |   | not started |  |

### Low power

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Sleep modes |   |   |   | — |   |   | not started |  |
| Deep sleep and wake sources | ✓ | ✓ |   | — |   |   | 2 of 5 | 'sleep deeply for 10 minutes' (ESP32) |
| Duty cycling |   |   |   | — |   |   | not started |  |
| Clock gating and frequency scaling |   |   |   | — |   |   | not started |  |
| Power budgets and battery life |   |   |   | — |   |   | not started |  |
| Battery management |   |   |   | — |   |   | not started |  |
| Energy harvesting |   |   |   | — |   |   | not started |  |

### Reliability

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Watchdogs |   |   |   | — |   |   | not started |  |
| Brown-out detection |   |   |   | — |   |   | not started |  |
| Fault handlers (hard faults) |   |   |   | — |   |   | not started |  |
| Assertions and safe states |   |   |   | — |   |   | not started |  |
| Error-correcting memory |   |   |   | — |   |   | not started |  |
| Redundancy (dual channels, voting) |   |   |   | — |   |   | not started |  |

### Secure boot and A/B OTA

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Chain of trust and secure boot |   |   |   | — |   |   | not started |  |
| Signed firmware |   |   |   | — |   |   | not started |  |
| A/B partitions and rollback |   |   |   |   |   |   | not started |  |
| Delta updates |   |   |   | — |   |   | not started |  |
| Anti-rollback counters |   |   |   | — |   |   | not started |  |
| Secure elements and key storage |   |   |   | — |   |   | not started |  |
| TrustZone |   |   |   | — |   |   | not started |  |
| Device provisioning (keys and identities) |   |   |   | — |   |   | not started |  |

### Control and DSP

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| PID control |   |   |   |   |   |   | not started |  |
| Kalman filters |   |   |   | — |   |   | not started |  |
| Field-oriented control (FOC) |   |   |   | — |   |   | not started |  |
| FFT |   |   |   | — |   |   | not started |  |
| FIR and IIR filters |   |   |   | — |   |   | not started |  |
| Fixed-point arithmetic |   |   |   | — |   |   | not started |  |
| Sensor fusion (complementary filters) |   |   |   | — |   |   | not started |  |

### Protocols

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Modbus |   |   |   | — |   |   | not started |  |
| CANopen |   |   |   | — |   |   | not started |  |
| MQTT |   |   |   |   |   |   | not started |  |
| CoAP |   |   |   | — |   |   | not started |  |
| BLE | ✓ | ✓ |   | — |   |   | 2 of 5 | advertising, and sending to a connected phone (ESP32) |
| LoRaWAN |   |   |   | — |   |   | not started |  |
| Zigbee |   |   |   | — |   |   | not started |  |
| Thread |   |   |   | — |   |   | not started |  |
| Matter |   |   |   | — |   |   | not started |  |

### Concurrency

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Critical sections |   |   |   | — |   |   | not started |  |
| Atomics and memory barriers |   |   |   | — |   |   | not started |  |
| Lock-free ring buffers |   |   |   | — |   |   | not started |  |
| Interrupt-safe queues |   |   |   | — |   |   | not started |  |
| Reentrancy |   |   |   | — |   |   | not started |  |
| Races and deadlocks |   |   |   | — |   |   | not started |  |

### Debugging and testing

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| JTAG and SWD |   |   |   | — |   |   | not started |  |
| GDB |   |   |   | — |   |   | not started |  |
| Renode |   |   |   | — |   |   | not started |  |
| QEMU | ✓ |   |   | — |   |   | 1 of 5 | 'alankar run for bare metal' runs a program in QEMU |
| Wokwi | ✓ |   |   | — |   |   | 1 of 5 | 'alankar simulate' runs a board's program on a simulated board |
| Hardware-in-the-loop |   |   |   | — |   |   | not started |  |
| Unit tests on the host |   |   |   | — |   |   | not started |  |
| Tracing (ITM, SWO) and logic analysers |   |   |   | — |   |   | not started |  |
| Fuzzing |   |   |   | — |   |   | not started |  |

### Hardware design

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Schematics and netlists |   |   |   | — |   |   | not started |  |
| PCB layout |   |   |   | — |   |   | not started |  |
| Power supplies and decoupling |   |   |   | — |   |   | not started |  |
| Signal integrity |   |   |   | — |   |   | not started |  |
| Grounding |   |   |   | — |   |   | not started |  |
| EMC |   |   |   | — |   |   | not started |  |
| Thermal design |   |   |   | — |   |   | not started |  |
| Component choice and the bill of materials |   |   |   | — |   |   | not started |  |

### Safety-standard checks

Alankar checks a program against a standard's rules; certification stays separate (an assessor's work).

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| MISRA-style rules |   |   |   | — |   |   | not started |  |
| IEC 61508 (functional safety) |   |   |   | — |   |   | not started |  |
| ISO 26262 (road vehicles) |   |   |   | — |   |   | not started |  |
| DO-178C (airborne software) |   |   |   | — |   |   | not started |  |
| IEC 62304 (medical device software) |   |   |   | — |   |   | not started |  |

### Product lifecycle

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Requirements and traceability |   |   |   | — |   |   | not started |  |
| Manufacturing tests |   |   |   | — |   |   | not started |  |
| Provisioning and serial numbers |   |   |   | — |   |   | not started |  |
| Field updates and telemetry |   |   |   | — |   |   | not started |  |
| Field diagnostics |   |   |   | — |   |   | not started |  |
| End of life |   |   |   | — |   |   | not started |  |

## System design (built with steps 9 and 10)

### Scaling and load balancing

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Vertical and horizontal scaling |   |   |   | — |   |   | not started |  |
| Stateless services |   |   |   | — |   |   | not started |  |
| Load-balancing algorithms (round robin, least connections, weighted) |   |   |   | — |   |   | not started |  |
| Layer 4 and layer 7 load balancers |   |   |   | — |   |   | not started |  |
| Health checks |   |   |   | — |   |   | not started |  |
| Consistent hashing |   |   |   | — |   |   | not started |  |
| Autoscaling |   |   |   | — |   |   | not started |  |
| Rate limiting (token bucket, leaky bucket, sliding window) |   |   |   | — |   |   | not started |  |
| Back-pressure |   |   |   | — |   |   | not started |  |

### Caching

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Cache-aside |   |   |   | — |   |   | not started |  |
| Read-through and write-through |   |   |   | — |   |   | not started |  |
| Write-behind |   |   |   | — |   |   | not started |  |
| Eviction (LRU, LFU, TTL) |   |   |   | — |   |   | not started |  |
| Cache invalidation |   |   |   | — |   |   | not started |  |
| CDNs and edge caching |   |   |   | — |   |   | not started |  |
| Cache stampedes |   |   |   | — |   |   | not started |  |
| Distributed caches |   |   |   | — |   |   | not started |  |

### Replication and sharding

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Leader-follower replication |   |   |   | — |   |   | not started |  |
| Multi-leader replication |   |   |   | — |   |   | not started |  |
| Leaderless replication (quorums, read repair, hinted handoff) |   |   |   | — |   |   | not started |  |
| Synchronous and asynchronous replication |   |   |   | — |   |   | not started |  |
| Range and hash sharding |   |   |   | — |   |   | not started |  |
| Rebalancing and resharding |   |   |   | — |   |   | not started |  |
| Hot keys |   |   |   | — |   |   | not started |  |
| Secondary indexes across shards |   |   |   | — |   |   | not started |  |

### Consistency models

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| CAP |   |   |   | — |   |   | not started |  |
| PACELC |   |   |   | — |   |   | not started |  |
| Linearizability (strong consistency) |   |   |   | — |   |   | not started |  |
| Sequential and causal consistency |   |   |   | — |   |   | not started |  |
| Session guarantees (read your writes, monotonic reads) |   |   |   | — |   |   | not started |  |
| Eventual consistency |   |   |   | — |   |   | not started |  |
| Isolation levels (read committed, snapshot, serializable) |   |   |   | — |   |   | not started |  |
| ACID and BASE |   |   |   | — |   |   | not started |  |
| Multi-version concurrency control (MVCC) |   |   |   | — |   |   | not started |  |

### Consensus and clocks

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Raft |   |   |   | — |   |   | not started |  |
| Paxos |   |   |   | — |   |   | not started |  |
| Leader election and leases |   |   |   | — |   |   | not started |  |
| Quorums |   |   |   | — |   |   | not started |  |
| Physical clocks and skew (NTP) |   |   |   | — |   |   | not started |  |
| Lamport clocks |   |   |   | — |   |   | not started |  |
| Vector clocks |   |   |   | — |   |   | not started |  |
| Hybrid logical clocks |   |   |   | — |   |   | not started |  |
| Fencing tokens |   |   |   | — |   |   | not started |  |
| Distributed locks |   |   |   | — |   |   | not started |  |
| Unique ID generation (Snowflake IDs) |   |   |   | — |   |   | not started |  |

### Distributed transactions

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Two-phase commit (2PC) |   |   |   | — |   |   | not started |  |
| Three-phase commit |   |   |   | — |   |   | not started |  |
| Sagas (orchestrated and choreographed) |   |   |   | — |   |   | not started |  |
| Transactional outbox |   |   |   | — |   |   | not started |  |
| Idempotency keys |   |   |   | — |   |   | not started |  |
| Compensating actions |   |   |   | — |   |   | not started |  |

### Messaging, event sourcing and CQRS

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Queues |   |   |   | — |   |   | not started |  |
| Publish and subscribe |   |   |   | — |   |   | not started |  |
| Delivery guarantees (at most, at least, exactly once) |   |   |   | — |   |   | not started |  |
| Ordering and partitions |   |   |   | — |   |   | not started |  |
| Dead-letter queues |   |   |   | — |   |   | not started |  |
| Event sourcing |   |   |   | — |   |   | not started |  |
| CQRS |   |   |   | — |   |   | not started |  |
| Change data capture |   |   |   | — |   |   | not started |  |

### Architecture styles

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Monoliths and modular monoliths |   |   |   |   |   |   | not started |  |
| Microservices |   |   |   |   |   |   | not started |  |
| Event-driven architecture |   |   |   | — |   |   | not started |  |
| Serverless |   |   |   | — |   |   | not started |  |
| Layered and hexagonal architecture |   |   |   | — |   |   | not started |  |
| Service meshes and sidecars |   |   |   | — |   |   | not started |  |
| Strangler fig |   |   |   | — |   |   | not started |  |
| Backends for frontends |   |   |   | — |   |   | not started |  |

### APIs

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| REST |   |   |   |   |   |   | not started |  |
| gRPC |   |   |   | — |   |   | not started |  |
| GraphQL |   |   |   | — |   |   | not started |  |
| WebSockets and server-sent events |   |   |   | — |   |   | not started |  |
| Webhooks |   |   |   | — |   |   | not started |  |
| Pagination |   |   |   | — |   |   | not started |  |
| Versioning |   |   |   | — |   |   | not started |  |
| Idempotent APIs |   |   |   | — |   |   | not started |  |
| API gateways |   |   |   | — |   |   | not started |  |

### Resilience patterns

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Timeouts |   |   |   | — |   |   | not started |  |
| Retries with backoff and jitter |   |   |   | — |   |   | not started |  |
| Circuit breakers |   |   |   | — |   |   | not started |  |
| Bulkheads |   |   |   | — |   |   | not started |  |
| Fallbacks and graceful degradation |   |   |   | — |   |   | not started |  |
| Load shedding |   |   |   | — |   |   | not started |  |
| Chaos testing |   |   |   | — |   |   | not started |  |

### Data structures at scale

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Bloom filters |   |   |   | — |   |   | not started |  |
| Cuckoo and counting filters |   |   |   | — |   |   | not started |  |
| HyperLogLog |   |   |   | — |   |   | not started |  |
| Count-min sketches |   |   |   | — |   |   | not started |  |
| CRDTs |   |   |   | — |   |   | not started |  |
| Merkle trees |   |   |   | — |   |   | not started |  |
| Skip lists |   |   |   | — |   |   | not started |  |
| LSM trees |   |   |   | — |   |   | not started |  |
| Geohashes and quadtrees |   |   |   | — |   |   | not started |  |
| Gossip protocols |   |   |   | — |   |   | not started |  |

### Batch and stream processing

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| MapReduce |   |   |   | — |   |   | not started |  |
| Batch pipelines |   |   |   | — |   |   | not started |  |
| Stream processing |   |   |   | — |   |   | not started |  |
| Windows (tumbling, sliding, session) |   |   |   | — |   |   | not started |  |
| Watermarks and late data |   |   |   | — |   |   | not started |  |
| Exactly-once processing |   |   |   | — |   |   | not started |  |
| Lambda and kappa architectures |   |   |   | — |   |   | not started |  |
| Data warehouses, data lakes and lakehouses |   |   |   | — |   |   | not started |  |

### Storage

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Relational, key-value, document, wide-column and graph stores |   |   |   | — |   |   | not started |  |
| B-trees and LSM trees |   |   |   | — |   |   | not started |  |
| Write-ahead logs |   |   |   | — |   |   | not started |  |
| Object storage |   |   |   | — |   |   | not started |  |
| Large files and chunking |   |   |   | — |   |   | not started |  |
| Inverted indexes (search) |   |   |   | — |   |   | not started |  |
| Time-series storage |   |   |   | — |   |   | not started |  |
| Block and file storage |   |   |   | — |   |   | not started |  |
| Erasure coding |   |   |   | — |   |   | not started |  |
| Database indexes |   |   |   | — |   |   | not started |  |

### Operations and SLOs

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| SLIs, SLOs and error budgets |   |   |   | — |   |   | not started |  |
| Metrics, logs and traces |   |   |   | — |   |   | not started |  |
| Alerting |   |   |   | — |   |   | not started |  |
| Blue-green, canary and rolling deployments |   |   |   | — |   |   | not started |  |
| Feature flags |   |   |   | — |   |   | not started |  |
| Capacity planning |   |   |   | — |   |   | not started |  |
| Service discovery |   |   |   | — |   |   | not started |  |
| Configuration management |   |   |   | — |   |   | not started |  |
| Incident response and postmortems |   |   |   | — |   |   | not started |  |

### Multi-region and disaster recovery

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Active-passive |   |   |   | — |   |   | not started |  |
| Active-active |   |   |   | — |   |   | not started |  |
| RPO and RTO |   |   |   | — |   |   | not started |  |
| Backups and restore drills |   |   |   | — |   |   | not started |  |
| Geo-routing |   |   |   | — |   |   | not started |  |
| Failover and failback |   |   |   | — |   |   | not started |  |
| Data residency |   |   |   | — |   |   | not started |  |

### Security

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| Authentication (passwords, OAuth 2 and OpenID Connect, passkeys) |   |   |   | — |   |   | not started |  |
| Authorization (RBAC, ABAC) |   |   |   | — |   |   | not started |  |
| TLS and mutual TLS |   |   |   | — |   |   | not started |  |
| Secrets management |   |   |   | — |   |   | not started |  |
| Encryption at rest |   |   |   | — |   |   | not started |  |
| Input validation and injection |   |   |   | — |   |   | not started |  |
| Abuse and rate limits |   |   |   | — |   |   | not started |  |
| Audit logs |   |   |   | — |   |   | not started |  |
| Zero trust |   |   |   | — |   |   | not started |  |
| DDoS protection |   |   |   | — |   |   | not started |  |

### Classic case studies

Each is a working template. The owner's ten (the master roadmap, 2026-12-08).

| Concept | Block | Sentences | Example | Template | Simulation | Docs | State | Notes |
|---|---|---|---|---|---|---|---|---|
| A URL shortener |   |   |   |   |   |   | not started |  |
| A chat service |   |   |   |   |   |   | not started |  |
| A news feed |   |   |   |   |   |   | not started |  |
| A video streaming service |   |   |   |   |   |   | not started |  |
| A ride-sharing service |   |   |   |   |   |   | not started |  |
| A payment system |   |   |   |   |   |   | not started |  |
| A search engine |   |   |   |   |   |   | not started |  |
| A notification system |   |   |   |   |   |   | not started |  |
| A distributed cache |   |   |   |   |   |   | not started |  |
| A distributed key-value store |   |   |   |   |   |   | not started |  |
