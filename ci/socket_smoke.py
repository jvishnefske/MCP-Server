"""CI smoke test: a door client logs an event and checks a badge over its websocket.

Usage: python socket_smoke.py ws://127.0.0.1:8000/clients/socket  (token in DOOR_TOKEN)
"""
import json
import os
import sys

from simple_websocket import Client


def exchange(ws, frame):
    ws.send(json.dumps(frame))
    return json.loads(ws.receive(timeout=10))


def main(url):
    ws = Client.connect(url, headers={"Authorization": f"Bearer {os.environ['DOOR_TOKEN']}"})
    try:
        answers = [
            exchange(ws, {"message": "start"}),
            exchange(ws, {"message": "log", "entry": {"log_level": "INFO", "log_type": "Client",
                                                      "event_type": "Boot"}}),
            exchange(ws, {"message": "log", "entry": {"log_level": "nope"}}),
            exchange(ws, {"message": "verify", "client_id": 1, "nfc_id": "ABC"}),
        ]
    finally:
        ws.close()
    expected = [{"message": "ack"}, {"message": "ack"}, {"error": "invalid message"}, {"authorized": "false"}]
    if answers != expected:
        print(f"unexpected answers: {answers}", file=sys.stderr)
        return 1
    print("socket smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
