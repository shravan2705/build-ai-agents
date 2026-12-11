"""A pretend production system for the agent to investigate.

Nothing here touches your real machine: services, logs and restarts are all
in memory, so it's safe to let an agent "restart" things.
"""
from __future__ import annotations

import copy

_INITIAL = {
    "checkout-api": {
        "status": "degraded", "error_rate": 0.31, "p95_ms": 5100,
        "logs": [
            "10:04:40 WARN  db pool: 18/20 connections in use",
            "10:05:12 WARN  db pool: 20/20 connections in use, requests waiting",
            "10:05:13 ERROR POST /orders 503 timeout acquiring db connection after 5000ms",
            "10:06:02 INFO  slow query (4.8s): SELECT * FROM orders WHERE status='pending' -- missing index on status",
        ],
    },
    "payments": {
        "status": "degraded", "error_rate": 0.12, "p95_ms": 3900,
        "logs": [
            "10:05:20 WARN  upstream checkout-api slow (3.8s)",
            "10:05:41 ERROR charge confirm failed: upstream checkout-api returned 503",
        ],
    },
    "search": {"status": "healthy", "error_rate": 0.001, "p95_ms": 120,
               "logs": ["10:05:00 INFO  index refresh ok (2.1s)"]},
    "postgres": {"status": "healthy", "error_rate": 0.0, "p95_ms": 4800,
                 "logs": ["10:06:02 LOG   duration: 4812 ms  statement: SELECT * FROM orders WHERE status='pending'"]},
}


class World:
    def __init__(self):
        self.services = copy.deepcopy(_INITIAL)
        self.restarts = []

    def list_services(self):
        return [{"name": n, "status": s["status"]} for n, s in self.services.items()]

    def get_metrics(self, name):
        s = self.services[name]
        return {"name": name, "status": s["status"], "error_rate": s["error_rate"], "p95_ms": s["p95_ms"]}

    def read_logs(self, name, lines=10):
        return self.services[name]["logs"][-lines:]

    def restart_service(self, name):
        self.restarts.append(name)
        s = self.services[name]
        s["status"], s["error_rate"] = "healthy", 0.02
        s["logs"].append("restart: pool drained, 0/20 connections in use")
        return {"name": name, "status": "healthy",
                "warning": "pool reset; the slow query is unchanged, so it may fill up again"}
