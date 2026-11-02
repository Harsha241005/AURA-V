"""Smoke-test the MCP tool server over HTTP with a temporary fake incident (removed afterwards)."""
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp import Client

from core import config, db

URL = f"http://{config.MCP_HOST}:{config.MCP_PORT}/mcp"


def seed():
    inc = db.execute("INSERT INTO incidents (type, source, opened_ts, first_frame, last_frame, peak_conf, signals) "
                     "VALUES ('fire','test',?,0,9,0.9,'{}')", (time.time(),))
    for f in range(10):
        if f != 3:  # fire missing in one frame -> persistence 9/10
            db.execute("INSERT INTO events (ts, source, frame_idx, cls, conf, track_id, bbox, incident_id) "
                       "VALUES (?,?,?,?,?,?,?,?)", (time.time(), "test", f, "fire", 0.8, 1, json.dumps([10 + f, 10, 50 + f, 60]), inc))
        db.execute("INSERT INTO events (ts, source, frame_idx, cls, conf, track_id, bbox, incident_id) "
                   "VALUES (?,?,?,?,?,?,?,?)", (time.time(), "test", f, "person", 0.7, 2, json.dumps([0, 0, 5, 5]), inc))
    return inc


def cleanup(inc):
    for t in ("events", "alerts"):
        db.execute(f"DELETE FROM {t} WHERE incident_id=?", (inc,))
    db.execute("DELETE FROM incidents WHERE id=?", (inc,))
    db.execute("DELETE FROM tool_calls WHERE args LIKE '%\"incident_id\": " + str(inc) + "%' OR tool='get_policy'")


async def main():
    inc = seed()
    try:
        async with Client(URL) as client:
            tools = await client.list_tools()
            print(f"connected to {URL}: {len(tools.tools)} tools")
            print("  ", ", ".join(t.name for t in tools.tools))
            for name, args in [("check_persistence", {"incident_id": inc, "cls": "fire"}),
                               ("crowd_density", {"incident_id": inc}),
                               ("get_track_history", {"incident_id": inc, "track_id": 1}),
                               ("get_policy", {"incident_type": "fire"})]:
                res = await client.call_tool(name, args)
                text = res.content[0].text if res.content else str(res.structured_content)
                print(f"{name}: {text[:160]}")
    finally:
        cleanup(inc)


if __name__ == "__main__":
    asyncio.run(main())
