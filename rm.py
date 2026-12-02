"""Coordinate membership and primary selection."""

import argparse

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from utils import log


def create_app(auto_resume=False):
    app = FastAPI(title="Replication Manager")
    membership = {"members": [], "primary_id": None, "candidate": None}

    @app.get("/health")
    async def health():
        return {**membership, "member_count": len(membership["members"])}

    @app.websocket("/ws/gfd")
    async def gfd_endpoint(ws: WebSocket):
        await ws.accept()
        try:
            while True:
                snapshot = await ws.receive_json()
                members = snapshot["members"]
                ready = sorted(member["replica_id"] for member in members
                               if member["ready"])
                candidate = snapshot["candidate"]
                if snapshot["mode"] == "passive" and candidate not in ready:
                    candidate = ready[0] if ready else None
                names = ", ".join(member["replica_id"] for member in members)
                label = "member" if len(members) == 1 else "members"
                if snapshot["version"] != membership.get("version"):
                    log(f"RM: {len(members)} {label}: {names}", "membership")
                if candidate and candidate != membership["candidate"]:
                    log(f"RM: Selected {candidate} as primary", "membership")
                membership.update(snapshot, candidate=candidate)
                # A replacement primary must be established before the old one wakes.
                resume = []
                if auto_resume and ready and (snapshot["mode"] == "active"
                                              or snapshot["primary_id"] in ready):
                    resume = snapshot.get("failed", [])
                    for replica in resume:
                        log(f"RM: Requesting resume and synchronization of "
                            f"{replica['replica_id']}", "membership")
                await ws.send_json({"candidate": candidate, "resume": resume})
        except WebSocketDisconnect:
            pass

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9001)
    parser.add_argument("--auto-resume", action="store_true",
                        help="Automatically recover suspended replicas through their LFDs")
    args = parser.parse_args()
    log("RM: 0 members", "membership")
    uvicorn.run(create_app(args.auto_resume), host=args.host, port=args.port,
                log_level="warning", timeout_graceful_shutdown=1)
