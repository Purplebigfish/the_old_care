from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path
from urllib import error, request

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from simulator.scenarios import ANOMALIES, PROFILES, SimulatorEngine


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Band data simulator for phase 1')
    parser.add_argument('--server-url', default='http://127.0.0.1:8000/api/ingest')
    parser.add_argument('--device-id', default='simulator_band_001')
    parser.add_argument('--profile', choices=PROFILES, default='resting')
    parser.add_argument('--anomaly', choices=ANOMALIES, default='none')
    parser.add_argument('--interval', type=float, default=1.0)
    parser.add_argument('--count', type=int, default=0, help='0 means infinite loop')
    parser.add_argument('--interactive', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    return parser.parse_args()


def post_packet(server_url: str, packet: dict) -> None:
    payload = json.dumps(packet).encode('utf-8')
    req = request.Request(
        server_url,
        data=payload,
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    with request.urlopen(req, timeout=5) as response:
        response.read()


def command_loop(engine: SimulatorEngine, stop_event: threading.Event) -> None:
    print('Entering interactive mode. Type help for commands.')
    while not stop_event.is_set():
        try:
            command = input('simulator> ').strip()
        except EOFError:
            stop_event.set()
            break
        if not command:
            continue
        if command == 'quit':
            stop_event.set()
            break
        if command == 'help':
            print('profile resting|walking|sleeping')
            print('anomaly none|low_spo2|bradycardia|tachycardia|fall')
            print('status')
            print('quit')
            continue
        if command == 'status':
            print(f'profile={engine.state.profile}, anomaly={engine.state.anomaly}')
            continue
        parts = command.split(maxsplit=1)
        if len(parts) != 2:
            print('Invalid command format. Type help for examples.')
            continue
        key, value = parts
        try:
            if key == 'profile':
                engine.set_profile(value)
                print(f'Switched profile={value}')
            elif key == 'anomaly':
                engine.set_anomaly(value)
                print(f'Switched anomaly={value}')
            else:
                print('Unknown command. Type help for examples.')
        except ValueError as exc:
            print(str(exc))


def main() -> None:
    args = parse_args()
    engine = SimulatorEngine(device_id=args.device_id)
    engine.set_profile(args.profile)
    engine.set_anomaly(args.anomaly)

    stop_event = threading.Event()
    if args.interactive:
        thread = threading.Thread(target=command_loop, args=(engine, stop_event), daemon=True)
        thread.start()

    sent_count = 0
    try:
        while not stop_event.is_set():
            packet = engine.next_packet()
            print(json.dumps(packet, ensure_ascii=False))
            if not args.dry_run:
                try:
                    post_packet(args.server_url, packet)
                except error.URLError as exc:
                    print(f'Send failed: {exc}')
            sent_count += 1
            if args.count and sent_count >= args.count:
                break
            time.sleep(max(0.1, args.interval))
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
