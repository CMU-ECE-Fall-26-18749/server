"""Run the local Milestone 5 demo in four Windows Terminal windows from WSL."""

import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import uuid

from milestone4_tmux import COORDINATOR, REPLICAS, check_ports, health, wait_for


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = Path(__file__).resolve()
PYTHON = ROOT / ".venv/bin/python"
STATE = ROOT / "server/test-results/milestone5-windows"
ROLES = ("RM", "GFD", "LFD1", "LFD2", "LFD3", "S1", "S2", "S3", "C1", "C2", "C3")


def process_identity(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return fields[19] if fields[0] != "Z" else None
    except OSError:
        return None


def running(record):
    return (record["start_time"] is not None
            and process_identity(record["pid"]) == record["start_time"])


def records():
    result = []
    for role in ROLES:
        path = STATE / f"{role}.json"
        if path.exists():
            result.append(json.loads(path.read_text()))
    return result


def stop():
    # Only signal the component processes recorded by this launcher.
    count = 0
    for record in records():
        if running(record):
            try:
                os.kill(record["pid"], signal.SIGKILL)
                count += 1
            except ProcessLookupError:
                pass
    for role in ROLES:
        (STATE / f"{role}.json").unlink(missing_ok=True)
    (STATE / "session.json").unlink(missing_ok=True)
    print(f"Stopped {count} demo components. Their tabs close when they exit.", flush=True)


def component(role, mode):
    gfd_url = f"ws://{COORDINATOR}:9000"
    if role == "RM":
        return ["server/rm.py", "--host", COORDINATOR, "--auto-resume"]
    if role == "GFD":
        return ["server/gfd.py", "--host", COORDINATOR, "--mode", mode,
                "--rm_url", f"ws://{COORDINATOR}:9001"]
    if role.startswith("LFD"):
        replica = "S" + role[-1]
        url = f"ws://{REPLICAS[replica]}:8001"
        return ["LFD/lfd.py", "--lfd_id", role, "--replica_id", replica,
                "--server_url", url, "--advertise_url", url,
                "--gfd_url", gfd_url, "--heartbeat_freq", "1"]
    if role.startswith("S"):
        return ["server/replica.py", "--replica_id", role, "--host", REPLICAS[role],
                "--mode", mode, "--gfd_url", gfd_url]
    return ["client/client.py", "--client_id", role, "--gfd_url", gfd_url]


def run_tab(role, mode):
    command = [str(PYTHON), *component(role, mode)]
    print(f"Milestone 5 {mode} | {role}", flush=True)
    print("Starting: " + " ".join(command), flush=True)
    with (STATE / f"{role}.log").open("w", buffering=1) as log:
        process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, bufsize=1,
                                   env={**os.environ, "PYTHONUNBUFFERED": "1"})
        record = {"role": role, "pid": process.pid,
                  "start_time": process_identity(process.pid)}
        path = STATE / f"{role}.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record))
        temporary.replace(path)
        try:
            for line in process.stdout:
                log.write(line)
                print(line, end="", flush=True)
            process.wait()
        except KeyboardInterrupt:
            process.kill()
            process.wait()
    # A normal wrapper exit lets Windows Terminal close a stopped component tab.


def start(mode, terminal):
    if any(running(record) for record in records()):
        raise RuntimeError("The windows demo is already running. Use --stop first.")
    check_ports()
    STATE.mkdir(parents=True, exist_ok=True)
    for role in ROLES:
        (STATE / f"{role}.json").unlink(missing_ok=True)
    session = uuid.uuid4().hex[:8]
    distro = os.environ["WSL_DISTRO_NAME"]
    (STATE / "session.json").write_text(json.dumps({"mode": mode, "session": session}))

    def launch(machine, role):
        window = f"brds-m5-{session}-{machine}"
        title = f"{machine} | {role} | {mode}"
        subprocess.run([
            terminal, "--window", window, "new-tab", "--title", title,
            "--suppressApplicationTitle", "wsl.exe", "--distribution", distro,
            "--cd", str(ROOT), "--exec", str(PYTHON), str(SCRIPT),
            "--tab", role, "--mode", mode,
        ], check=True)

    try:
        launch("A Coordinator", "RM")
        wait_for("RM", lambda: health(COORDINATOR, 9001)["member_count"] == 0)
        launch("A Coordinator", "GFD")
        wait_for("GFD registered with RM", lambda: health(COORDINATOR, 9001).get("mode") == mode)
        for machine, replica in zip(("B S1", "C S2", "D S3"), REPLICAS):
            lfd = "LFD" + replica[-1]
            launch(machine, lfd)
            wait_for(lfd, lambda lfd=lfd: lfd in health(COORDINATOR, 9000)["lfds"])
        for machine, replica in zip(("B S1", "C S2", "D S3"), REPLICAS):
            launch(machine, replica)
            wait_for(replica, lambda replica=replica: health(REPLICAS[replica], 8001)["i_am_ready"] == 1)
        if mode == "passive":
            wait_for("S1 primary", lambda: health(COORDINATOR, 9000)["primary_id"] == "S1")
        for client in ("C1", "C2", "C3"):
            launch("A Coordinator", client)
        wait_for("all client tabs", lambda: len(records()) == len(ROLES))
    except (OSError, RuntimeError, subprocess.CalledProcessError):
        stop()
        raise
    print("Started four windows: A (5 tabs), B/C/D (2 tabs each).", flush=True)
    print("Suspend a replica using its printed PID from another WSL terminal.", flush=True)
    print("Stop with: python server/milestone5_windows.py --stop", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["active", "passive"], nargs="?")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--tab", choices=ROLES, help=argparse.SUPPRESS)
    parser.add_argument("--mode", dest="tab_mode", choices=["active", "passive"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.tab:
        run_tab(args.tab, args.tab_mode)
        return
    if args.stop:
        stop()
        return
    terminal = shutil.which("wt.exe")
    if not terminal or not os.environ.get("WSL_DISTRO_NAME"):
        parser.error("Run this script in WSL with Windows Terminal (wt.exe) available.")
    if not PYTHON.exists():
        parser.error("Run python server/demo.py setup first.")
    if not args.mode:
        parser.error("Choose active or passive.")
    try:
        start(args.mode, terminal)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\nSee logs in {STATE}\n")


if __name__ == "__main__":
    main()
