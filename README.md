# 18-749 Milestone 5: Automatic Recovery from Suspension

Run the demo twice, once in active mode and once in passive mode. This branch
implements the TA's suspension variant on Linux/WSL.

- **Active replication:** All three replicas process requests. Clients deliver the first reply and discard duplicates. A resumed replica receives a checkpoint and catches up before serving again.
- **Passive replication:** The primary processes requests and sends checkpoints to backups. When the primary is suspended, a backup takes over. The resumed former primary synchronizes and rejoins as a backup.
- **Automatic recovery:** LFD reports the heartbeat failure to GFD. RM requests recovery through GFD and the replica's local LFD. That LFD sends SIGCONT to resume the existing process. Membership returns to three ready replicas while clients keep running.

Keep the `server`, `client`, and `LFD` folders beside each other, with all three
repositories on `milestone-5`. Run the commands below from `~/BRDS`.

## First-time setup

Run this once on every laptop:

```sh
cd ~/BRDS
python server/demo.py setup
```

These commands use `python`. Use `python3` if that is your Python command.
The launcher uses `BRDS/.venv` for component dependencies after setup, so you
can run it without activating that environment.

Before the TA demo, run the automated test from BRDS on one laptop:

```sh
python server/demo.py test
```

A successful run prints:

```text
Milestone 5 active suspension and automatic recovery: PASS
Milestone 5 passive suspension and automatic recovery: PASS
```

The test runs all three real clients, suspends one replica twice and another
replica once, and checks automatic recovery in both modes. Logs are under
`server/test-results/milestone5-active/` and `server/test-results/milestone5-passive/`.
The test uses local addresses and available ports. Rehearse communication between
all four laptops separately.

## Who runs what

| Laptop | Components | Component terminals |
|---|---|---|
| Coordinator | RM, GFD, C1, C2, C3 | 5 |
| S1 | LFD1 and S1 | 2 |
| S2 | LFD2 and S2 | 2 |
| S3 | LFD3 and S3 | 2 |

Use Linux/WSL on the replica laptops so their LFDs can resume local processes.
Open an additional terminal on a replica laptop when injecting a suspension.

Record four addresses reachable by the other laptops:

```text
GFD_IP = coordinator laptop
S1_IP  = S1 laptop
S2_IP  = S2 laptop
S3_IP  = S3 laptop
```

Replace these placeholders with actual IP addresses. Each command gets its own
terminal. The LFD runs on the same machine and in the same Linux/WSL environment
as its replica. Its `--replica-host` advertises the replica address to the other
machines. For WSL, verify that the advertised address and port are reachable
from the coordinator and the other replicas.

## Commands for the four-laptop demo

Start the components in this order. The commands show **active** mode. For the passive run, stop the active processes and repeat the sequence with `--mode passive` on **GFD, S1, S2, and S3**. The RM, LFD, and client commands stay the same.

### 1. Coordinator laptop: Start RM, then GFD

Terminal 1:

```sh
python server/demo.py rm
```

Wait for `RM: 0 members`.

Terminal 2:

```sh
python server/demo.py gfd --mode active
```

Wait for `GFD: 0 members` and confirm that RM logs the empty membership from GFD.

### 2. S1 laptop: Start LFD1

Terminal 1:

```sh
python server/demo.py lfd1 --gfd-host GFD_IP --replica-host S1_IP
```

### 3. S2 laptop: Start LFD2

Terminal 1:

```sh
python server/demo.py lfd2 --gfd-host GFD_IP --replica-host S2_IP
```

### 4. S3 laptop: Start LFD3

Terminal 1:

```sh
python server/demo.py lfd3 --gfd-host GFD_IP --replica-host S3_IP
```

Wait for all three LFDs to register and answer GFD heartbeats. Replica membership is still zero at this point.

### 5. S1 laptop: Start S1

Terminal 2:

```sh
python server/demo.py s1 --mode active --gfd-host GFD_IP
```

Wait for LFD1 to receive a heartbeat reply from S1 and for GFD and RM to list S1. In passive mode, wait for GFD to announce S1 as primary.

### 6. S2 laptop: Start S2

Terminal 2:

```sh
python server/demo.py s2 --mode active --gfd-host GFD_IP
```

Wait for GFD and RM to list S1 and S2.

### 7. S3 laptop: Start S3

Terminal 2:

```sh
python server/demo.py s3 --mode active --gfd-host GFD_IP
```

Wait for GFD and RM to list all three replicas and for each replica to log `i_am_ready=1`. In passive mode, S2 and S3 should log checkpoints from S1 with `my_state` and `checkpoint_count`. The default checkpoint interval is two seconds; set `--checkpoint 2` on each replica to make it explicit.

### 8. Coordinator laptop: Start all three clients

Terminal 3:

```sh
python server/demo.py c1 --gfd-host GFD_IP
```

Terminal 4:

```sh
python server/demo.py c2 --gfd-host GFD_IP
```

Terminal 5:

```sh
python server/demo.py c3 --gfd-host GFD_IP
```

The clients learn the replication mode and replica addresses from GFD. In active mode, they receive replies from all three replicas. In this startup order, S1 is the initial passive primary. Each replica prints its own PID at startup. Record these PIDs for fault injection.

## What to do during the TA demo

Each replica prints `i_am_ready=0 pid=...` when it starts. Record the PID for S1,
S2, and S3 from their respective terminals. The PID stays the same after recovery.
The `boot_id` changes to mark a new registration after resume.

To suspend S2, open an additional terminal on the S2 laptop and replace S2_PID
with the PID printed by S2:

```sh
kill -STOP S2_PID
```

Use the corresponding PID on each replica's own laptop. Keep all LFDs, clients,
GFD, and RM running. The presenter sends SIGSTOP and the RM drives SIGCONT
through the local LFD. Allow automatic recovery to finish after each fault.

### Active replication: Three consecutive suspension faults

1. Show GFD and RM listing S1, S2, and S3 as ready. Show all three clients receiving replies, with duplicate replies discarded.
2. Suspend S2 using `kill -STOP S2_PID` on the S2 laptop.
3. Show LFD2 detecting a heartbeat failure and GFD/RM membership temporarily dropping to S1 and S3. Show clients continuing to receive replies from the survivors.
4. Show RM requesting recovery and LFD2 logging that it resumed S2. S2 logs `i_am_ready=0`, receives a checkpoint, replays missing requests, and reaches `i_am_ready=1`. Show all three members ready again and clients receiving S2 replies.
5. Suspend S2 again using the same PID. Show the same detection and automatic recovery sequence completing a second time.
6. Suspend a different replica, such as S3, using `kill -STOP S3_PID` on its laptop. Show automatic recovery and membership returning to three ready replicas.

Any active replica can be selected for the first fault. Wait for complete recovery
between suspensions and keep all three clients running throughout.

### Passive replication: Primary failover and repeated backup recovery

The steps below assume the startup order above, with S1 initially primary.

1. Show all clients receiving replies from S1. Show S1 sending checkpoints and S2/S3 receiving them with `my_state` and `checkpoint_count`.
2. Suspend S1 using `kill -STOP S1_PID` on the S1 laptop.
3. Show LFD1 detecting the failure and membership dropping to S2 and S3. RM selects a backup, and GFD announces the new primary after it catches up. With both backups ready, the current selection order chooses S2.
4. Show clients receiving replies from the new primary and S3 receiving its checkpoints. RM then requests S1 recovery through GFD/LFD1.
5. Show S1 automatically resuming, receiving a checkpoint from the new primary, and rejoining as a ready backup. Show membership returning to three and S2 remaining primary.
6. Suspend the recovered S1 again using its same PID. Show it automatically resuming and synchronizing as a backup while S2 continues serving clients.
7. Suspend the other backup, S3. Show automatic recovery, continued client replies from S2, and membership returning to three ready replicas.

To demonstrate a different initial primary, start that replica first and wait for
GFD to announce it as primary before starting the other two replicas. For example,
start S3 before S1/S2 to begin with S3 as primary. Use the current roles in the
failure sequence above.

### Recovery checklist

- LFD prints the heartbeat failure and reports the membership change.
- GFD and RM show the failed replica leaving membership.
- Clients continue receiving replies from healthy replicas.
- RM requests recovery and LFD logs resuming the suspended PID.
- The resumed replica synchronizes before becoming ready.
- GFD and RM return to three ready replicas.
- In passive mode, the former primary rejoins as a backup and the new primary continues checkpointing.

This implementation recovers existing suspended processes. A terminated process
requires relaunch. Use the agreed suspension fault for this demo.

## Four Windows Terminal windows with tabs

Run this launcher from WSL in BRDS to open four separate Windows Terminal windows:

```sh
python server/milestone5_windows.py active
```

| Window | Tabs | Simulated machine address |
|---|---|---|
| A Coordinator | RM, GFD, C1, C2, C3 | 127.0.0.1 |
| B S1 | LFD1, S1 | 127.0.0.2 |
| C S2 | LFD2, S2 | 127.0.0.3 |
| D S3 | LFD3, S3 | 127.0.0.4 |

Click a tab to choose a component. Use normal terminal scrolling to inspect its
output. Each replica's tab prints the PID to use with `kill -STOP` from another
WSL terminal. Recovery runs automatically as in the tmux rehearsal. All four
windows run on this laptop using separate loopback addresses.

The launcher starts components in order and waits for readiness. It needs Windows
Terminal (`wt.exe`) available from WSL and the environment created by
`python server/demo.py setup`. Component logs are saved under
`server/test-results/milestone5-windows/`.

Stop the demo and close its component tabs with:

```sh
python server/milestone5_windows.py --stop
```

To switch modes, stop the running demo first and launch passive mode:

```sh
python server/milestone5_windows.py --stop
python server/milestone5_windows.py passive
```

The stop command targets only the component PIDs recorded by this launcher and
checks each process's start time before signaling it. Default Windows Terminal
settings close the tabs after their components exit. If your profile keeps
finished tabs open, close those windows manually.

## One-laptop practice

On Ubuntu or WSL with tmux installed:

```sh
python server/milestone5_tmux.py active
```

The launcher starts the components in four windows named Coordinator, S1, S2,
and S3. It uses `127.0.0.1` for the coordinator and `127.0.0.2` through `127.0.0.4`
for the replicas. All three replicas use port 8001.

- Press Ctrl+B, release, then W to choose a window.
- Read the PID in the replica's server pane and inject SIGSTOP from a separate terminal.
- Press Ctrl+B, release, then D to detach. The processes keep running.
- Run `tmux attach -t brds-m5` to reattach.

Stop this rehearsal before starting the other mode:

```sh
python server/milestone5_tmux.py --stop
python server/milestone5_tmux.py passive
```

Use the same `--stop` command when finished. Add `--detach` when starting a
rehearsal to launch it without attaching.

## What each source file does

- `rm.py` tracks membership, selects the passive primary, and requests automatic resume when launched with `--auto-resume`. `demo.py rm` supplies this flag.
- `gfd.py` publishes membership and readiness, orders requests, and forwards RM recovery commands to the appropriate LFD.
- `replica.py` processes requests, transfers checkpoints, and synchronizes after resume before rejoining.
- `../LFD/lfd.py` heartbeats its local replica and resumes the identified suspended process when RM requests it.
- `../client/client.py` sends requests to active replicas or the current passive primary.
- `demo.py` starts a component or runs the automated test.
- `milestone5_tmux.py` starts the local four-window tmux rehearsal.
- `milestone5_windows.py` starts four Windows Terminal windows with component tabs.
- `tests/milestone5_demo.py` verifies repeated suspension and automatic recovery with real clients in both modes.

## Network ports

- **TCP 9000 on the coordinator:** LFDs, replicas, and clients connect to GFD.
- **TCP 9001 on coordinator loopback:** GFD connects to RM on the same machine.
- **TCP 8001 on each replica laptop:** clients connect to replicas, and replicas connect to each other for checkpoint transfers. LFD heartbeats to replicas stay local.

Use reachable laptop IPs and omit `--local` for the four-laptop run. On the coordinator, you can check each replica before launching clients:

```sh
python server/demo.py check --gfd-host GFD_IP --replica-host S2_IP
```

Repeat with S1 and S3. If a check times out, verify the advertised IP and firewall rules from the coordinator.
