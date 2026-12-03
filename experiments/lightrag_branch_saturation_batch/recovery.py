"""Pure restart choice; only fully validated checkpoints may be selected."""

def restart_point(condition, verified):
    if condition == "B_branch_1":
        return ("S1", 1) if verified("S1") else ("Clean", 0)
    if condition == "C_branch_3":
        if not verified("S1"): raise RuntimeError("C requires a validated immutable B/S1 checkpoint")
        if verified("S3"): return "S3", 3
        if verified("S2"): return "S2", 2
        return "S1", 1
    raise ValueError("Unknown condition")
