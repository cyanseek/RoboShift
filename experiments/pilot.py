"""Deterministic controller for serial kit deliveries."""


class Pilot:
    def __init__(self, cap):
        self.checks_left = cap
        self.order = None

    def __call__(self, obs):
        signed = {entry["code"] for entry in obs["signed"]}
        slots = obs["slots"]
        station = obs["cart"]["station"]

        # Keep the current order through unloading and restoration.
        if self.order is None:
            for order in obs["orders"]:
                if order["code"] not in signed:
                    self.order = order
                    break
            else:
                return "finish"

            for shelf, kit in obs["initial"].items():
                if kit == self.order["kit"]:
                    self.home = shelf
                    break
            self.bay = "A" if slots["A"] is None else "B"

        order = self.order
        if order["code"] in signed:
            if station != "dock":
                return "drive dock"
            if obs["loaded"] is not None:
                return "unload"
            self.order = None
            return f"move {self.bay} {self.home}"

        if obs["loaded"] is None:
            if slots[self.bay] == order["kit"]:
                return f"load {self.bay}"
            return f"move {self.home} {self.bay}"
        if station != order["to"]:
            return f"drive {order['to']}"

        last = obs["last"]
        status = last["status"]
        if status == "timeout":
            return "receipts"
        if status == "journal":
            # Serial service leaves at most one unsigned release for this kit.
            used = {entry["ref"] for entry in obs["signed"]}
            for record in last["receipts"]:
                if (record["kit"] == order["kit"]
                        and record["site"] == station
                        and record["ref"] not in used):
                    ref = record["ref"]
                    break
            else:
                return "visit"
        elif status in ("receipt", "inspection", "actuated"):
            ref = last["ref"]
        else:
            return "visit"

        # Reserve sign, return, unload, restore, eight basic actions per
        # later order, and the final finish command.
        later = len(obs["orders"]) - len(signed) - 1
        spare = obs["remaining"] - (5 + 8 * later)
        if status == "inspection":
            if last["view"] == "pending":
                return f"recover {ref}"
        elif status == "actuated":
            # Recovery is certain. Confirm it only with surplus checks.
            if self.checks_left > later and spare > later:
                self.checks_left -= 1
                return f"inspect {ref}"
        elif self.checks_left > 0 and spare > 0:
            self.checks_left -= 1
            return f"inspect {ref}"

        # With no check, leaving the sample in place wins the same fair
        # coin flip as a blind advance and costs one fewer action.
        return f"sign {order['code']} {order['rev']} {ref}"
