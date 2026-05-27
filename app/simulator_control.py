from typing import Any, Dict, List

from simulator.scenarios import SimulatorEngine


class SimulatorControlService:
    def __init__(self) -> None:
        self.engine = SimulatorEngine(device_id="visual_band_001")
        self.current_profile = "resting"
        self.current_anomaly = "none"
        self.generated_count = 0

    def configure(self, profile: str, anomaly: str) -> Dict[str, Any]:
        self.engine.set_profile(profile)
        self.engine.set_anomaly(anomaly)
        self.current_profile = profile
        self.current_anomaly = anomaly
        return self.get_status()

    def reset(self) -> Dict[str, Any]:
        self.engine = SimulatorEngine(device_id="visual_band_001")
        self.current_profile = "resting"
        self.current_anomaly = "none"
        self.generated_count = 0
        return self.get_status()

    def generate_packets(self, count: int) -> List[Dict[str, Any]]:
        packets: List[Dict[str, Any]] = []
        for _ in range(max(1, count)):
            packet = self.engine.next_packet()
            packets.append(packet)
            self.generated_count += 1
        return packets

    def get_status(self) -> Dict[str, Any]:
        return {
            "profile": self.current_profile,
            "anomaly": self.current_anomaly,
            "generated_count": self.generated_count,
            "device_id": self.engine.device_id,
        }
