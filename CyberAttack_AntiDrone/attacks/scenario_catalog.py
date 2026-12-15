from attacks.altitude_spoof_attack import AltitudeSpoofAttack
from attacks.communication_attack import CommunicationAttack
from attacks.gps_attack import GPSAttack
from attacks.jamming_attack import JammingAttack
from attacks.mitm_attack import MITMAttack
from attacks.replay_attack import ReplayAttack


ATTACK_SCENARIOS = {
    "GPS Spoofing": GPSAttack,
    "Communication Delay": CommunicationAttack,
    "Replay Attack": ReplayAttack,
    "Signal Jamming": JammingAttack,
    "Altitude Spoofing": AltitudeSpoofAttack,
    "Man-in-the-Middle": MITMAttack,
}

ATTACK_INTENDED_EFFECTS = {
    "GPS Spoofing": (
        "Use an offset synthetic position estimate and observe route "
        "diversion."
    ),
    "Communication Delay": (
        "Delay synthetic telemetry and observe safe hold at the delay "
        "threshold."
    ),
    "Replay Attack": (
        "Repeat captured pre-attack telemetry and observe stale-state hold."
    ),
    "Signal Jamming": (
        "Drop synthetic link samples and observe hold-and-resume behavior."
    ),
    "Altitude Spoofing": (
        "Report altitude above the simulated operating limit and observe "
        "safe hold."
    ),
    "Man-in-the-Middle": (
        "Use tampered synthetic navigation at reduced simulated speed and "
        "observe route diversion."
    ),
}

STATEFUL_ATTACK_TYPES = (
    CommunicationAttack,
    ReplayAttack,
    JammingAttack,
)

# Canonical CPS pipeline ordering avoids double-applying position offsets
# when sensor spoofing and stateful link attacks are merged together.
ATTACK_PIPELINE_ORDER = (
    "Replay Attack",
    "GPS Spoofing",
    "Altitude Spoofing",
    "Communication Delay",
    "Signal Jamming",
    "Man-in-the-Middle",
)


def create_attack_scenarios():
    return {
        name: attack_type()
        for name, attack_type in ATTACK_SCENARIOS.items()
    }


def normalize_attack_names(attack_selection):
    """Normalize a single name, 'A + B' label, or iterable into unique names."""
    if not attack_selection:
        return []
    if isinstance(attack_selection, str):
        parts = [part.strip() for part in attack_selection.split("+")]
    else:
        parts = [str(part).strip() for part in attack_selection]

    seen = []
    for name in parts:
        if not name or name in ("None", "Baseline"):
            continue
        if name not in ATTACK_SCENARIOS:
            raise ValueError(f"Unapproved attack scenario: {name}")
        if name not in seen:
            seen.append(name)

    order_index = {name: idx for idx, name in enumerate(ATTACK_PIPELINE_ORDER)}
    return sorted(seen, key=lambda name: order_index.get(name, 999))


def format_attack_label(attack_names):
    """Return None if empty, single name, or 'Attack A + Attack B'."""
    names = normalize_attack_names(attack_names)
    if not names:
        return None
    return " + ".join(names)


def combine_intended_effects(attack_names):
    """Return intended simulated effect string for one or multiple attacks."""
    names = normalize_attack_names(attack_names)
    if not names:
        return ""
    if len(names) == 1:
        return ATTACK_INTENDED_EFFECTS[names[0]]
    return " | ".join(
        f"{name}: {ATTACK_INTENDED_EFFECTS[name]}" for name in names
    )


def compose_attack_telemetry(attacks, attack_names, telemetry, advance=True):
    """Apply one or more active synthetic attacks in canonical CPS order."""
    ordered = normalize_attack_names(attack_names)
    if not ordered:
        return telemetry.copy()

    current = telemetry.copy()
    delayed_status = None
    delayed_age = 0.0

    for name in ordered:
        attack = attacks[name]
        if isinstance(attack, STATEFUL_ATTACK_TYPES):
            current = attack.apply(current, advance=advance)
        else:
            current = attack.apply(current)

        if name == "Communication Delay":
            delayed_status = current.get("communication_status", "DELAYED")
            delayed_age = current.get("communication_delay", 0.0)

    # Preserve Communication Delay status/age if Signal Jamming also ran.
    if "Communication Delay" in ordered and "Signal Jamming" in ordered:
        current["communication_status"] = delayed_status or "DELAYED"
        current["communication_delay"] = max(
            delayed_age, current.get("communication_delay", 0.0)
        )

    return current
