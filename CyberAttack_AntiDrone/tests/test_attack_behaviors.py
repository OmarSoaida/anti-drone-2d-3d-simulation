import unittest

from attacks.altitude_spoof_attack import AltitudeSpoofAttack
from attacks.communication_attack import CommunicationAttack
from attacks.gps_attack import GPSAttack
from attacks.jamming_attack import JammingAttack
from attacks.mitm_attack import MITMAttack
from attacks.replay_attack import ReplayAttack
from security.detector import AnomalyDetector


class AttackBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.telemetry = {
            "x": 20.0,
            "y": 30.0,
            "altitude": 50.0,
            "speed": 2.0,
            "progress": 40.0,
            "status": "Flying"
        }

    def test_gps_and_altitude_spoofing_change_only_their_reported_fields(self):
        gps = GPSAttack()
        gps.activate()
        gps_report = gps.apply(self.telemetry)
        self.assertEqual((gps_report["x"], gps_report["y"]), (35.0, 18.0))
        self.assertEqual(gps_report["gps_status"], "SPOOFED")

        altitude = AltitudeSpoofAttack()
        altitude.activate()
        altitude_report = altitude.apply(self.telemetry)
        self.assertEqual(altitude_report["altitude"], 145.0)
        self.assertEqual(altitude_report["altitude_status"], "SPOOFED")
        self.assertEqual(altitude_report["x"], self.telemetry["x"])
        self.assertEqual(self.telemetry["altitude"], 50.0)

    def test_communication_attack_delays_without_dropping_packets(self):
        attack = CommunicationAttack()
        attack.delay = 0.2
        attack.activate()

        outputs = []
        for progress in range(4):
            sample = dict(self.telemetry, progress=float(progress))
            outputs.append(attack.apply(sample))

        self.assertEqual(
            [sample["progress"] for sample in outputs],
            [0.0, 0.0, 0.0, 1.0]
        )
        self.assertTrue(all(sample["communication_status"] == "DELAYED"
                            for sample in outputs))
        self.assertTrue(all(not sample["packet_loss"] for sample in outputs))
        self.assertEqual(
            [sample["communication_delay"] for sample in outputs],
            [0.0, 0.1, 0.2, 0.2]
        )

    def test_replay_cycles_through_captured_frames(self):
        attack = ReplayAttack()
        for progress in (10.0, 20.0, 30.0):
            attack.capture(dict(self.telemetry, progress=progress))
        attack.activate()

        replayed = [attack.apply(self.telemetry)["progress"] for _ in range(4)]
        self.assertEqual(replayed, [10.0, 20.0, 30.0, 10.0])
        self.assertEqual(self.telemetry["progress"], 40.0)

    def test_jamming_drops_packets_and_holds_last_received_sample(self):
        attack = JammingAttack()
        attack.activate()

        outputs = []
        for progress in range(5):
            sample = dict(self.telemetry, progress=float(progress))
            outputs.append(attack.apply(sample))

        self.assertEqual(
            [sample["progress"] for sample in outputs],
            [0.0, 0.0, 0.0, 0.0, 4.0]
        )
        self.assertEqual(
            [sample["packet_loss"] for sample in outputs],
            [False, True, True, True, False]
        )
        self.assertTrue(all(sample["jamming_status"] == "JAMMED"
                            for sample in outputs))

    def test_mitm_tampers_with_position_speed_and_progress(self):
        attack = MITMAttack()
        attack.activate()
        modified = attack.apply(self.telemetry)

        self.assertEqual((modified["x"], modified["y"]), (28.0, 22.0))
        self.assertEqual(modified["speed"], 1.0)
        self.assertEqual(modified["progress"], 25.0)
        self.assertEqual(modified["mitm_status"], "COMPROMISED")
        self.assertEqual(self.telemetry["progress"], 40.0)

    def test_detector_respects_attack_type_and_delay_threshold(self):
        detector = AnomalyDetector()
        actual = dict(self.telemetry)
        delayed = dict(self.telemetry, communication_status="DELAYED",
                       communication_delay=0)
        self.assertEqual(
            detector.detect(delayed, actual),
            ["COMMUNICATION DELAY DETECTED"]
        )

        delayed["communication_delay"] = 5
        self.assertEqual(
            detector.detect(delayed, actual),
            ["COMMUNICATION DELAY DETECTED"]
        )

        mitm = dict(self.telemetry, x=28.0, y=22.0,
                    mitm_status="COMPROMISED")
        self.assertEqual(
            detector.detect(mitm, actual),
            ["MAN-IN-THE-MIDDLE DETECTED"]
        )

        gps_offset = dict(self.telemetry, x=self.telemetry["x"] + 9)
        self.assertEqual(
            detector.detect(gps_offset, actual),
            ["GPS SPOOFING DETECTED"]
        )

        replay = dict(self.telemetry, x=0, replay_status="REPLAYED")
        self.assertEqual(
            detector.detect(replay, actual),
            ["REPLAY ATTACK DETECTED"]
        )

        delayed["x"] = 0
        delayed["communication_delay"] = 5
        self.assertEqual(
            detector.detect(delayed, actual),
            ["COMMUNICATION DELAY DETECTED"]
        )


if __name__ == "__main__":
    unittest.main()
