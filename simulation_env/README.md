# Simulation Environment

This directory contains the **runtime inputs** that the controller pipeline
consumes. The repo is committed with placeholder/sample assets only — real
Packet Tracer topologies and large NSL-KDD / CIC-IDS2017 datasets are
excluded by `.gitignore`.

## Layout

```
simulation_env/
├── README.md                       ← this file
├── sample_syslog.log               ← 10 representative syslog lines
├── syslog_generator.py             ← synthetic syslog producer (no PT needed)
├── test_topology.pkt.placeholder   ← drop your real .pkt here
└── (your_topology.pkt)             ← ignored by git
```

## How it fits in the pipeline

```mermaid
flowchart LR
    subgraph sim["Simulation environment"]
        PT["Packet Tracer<br/>test_topology.pkt"] -->|syslog| LOG[syslog_stream.log]
        GEN[syslog_generator.py] -->|append| LOG
    end
    LOG -->|tail| CTRL[controller.main_loop]
    CTRL -->|POST /decide| ENG[decision_engine]
```

You can run the controller against **either** source of syslog data.

## A. Real Packet Tracer topology

1. Build a small network in Packet Tracer:
   - 1 attacker PC (e.g. `10.0.0.5/24`)
   - 1 victim server (e.g. `192.168.1.10/24`)
   - 1 router (e.g. `192.168.56.10`) running IOS 15+
   - Optional: 1 SIEM host
2. On the router, enable syslog export to your dev machine:
   ```
   conf t
   logging host <dev-ip> transport udp port 514
   logging trap informational
   logging on
   end
   ```
3. The syslog will land in `/var/log/syslog` (Linux) or via a tool like
   `syslog-ng` on Windows.
4. Run the controller against that file:
   ```
   python -m controller.main_loop --syslog /var/log/syslog
   ```

> **Why we ship a placeholder instead of the real `.pkt`:**
> Packet Tracer project files are binary blobs and cannot be diffed. They are
> also subject to Cisco EULA redistribution restrictions. Please add your
> own topology file as `simulation_env/test_topology.pkt` and update the
> router IPs in `controller/config.py` (`DEFAULT_ROUTER_HOST`,
> `DEFAULT_ROUTER_USER`, `DEFAULT_SSH_KEY`).

## B. No Packet Tracer — use the bundled generator

For end-to-end smoke tests, demos, or CI:

```
python -m simulation_env.syslog_generator \
    --output simulation_env/syslog_stream.log \
    --interval 1.5 \
    --max-events 20
```

This appends 20 plausible syslog lines (mix of PortScan / Exploit / DoS /
Exfil / benign) to the file. The controller picks them up via
`controller.syslog_tail.SyslogTail`.

## ACL templates shipped with the controller

`controller/config.py` defines the `DEFAULT_TEMPLATES` dict. Each
defender-action is mapped to a renderable SSH/CLI command. Example for
`block`:

```
ssh -i ~/.ssh/id_rsa admin@192.168.56.10 \
  'conf t ; access-list 100 deny ip host 10.0.0.5 any ; end ; write mem'
```

To customize the commands for your real router model, edit
`controller/config.py` only — no other file needs to change.

## Verification

Run the end-to-end smoke test:

```
make demo
```

It will:
1. Start the decision engine on `:8000`
2. Start the controller
3. Generate ~10 syslog lines
4. Show the dry-run ACL commands the controller would dispatch