"""Stage D, L5 attack: now an action of the contract (actions.json "attack", README "Action contract"). This wrapper
keeps the old command line: it runs build_action.py with the spec (default actions/gasp_actions.json) and writes
attack_<N>.json in the old shape for scripts that read it.

python build_attack.py <intake_dir> <skeleton path> --folder /Game/_AnimBuild/<N> --name <N> [--spec <actions.json>]
       [--extra-intake <dir> ...]

The attack spec: standing, the attacker clip that travels least; moving, the one that travels most; clips that end
off their feet, receiving halves of paired interactions and clips with root motion off are excluded by its select
rules. pie_test.py --attack <intake>/actions_<N>.json triggers it through the character's action component.
Prints ATTACK RESULT DONE | NOT DONE.
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("intake")
    ap.add_argument("skeleton")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--spec", default=os.path.join(os.path.dirname(HERE), "actions", "gasp_actions.json"))
    ap.add_argument("--extra-intake", action="append", default=[])
    ap.add_argument("--character")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    a = ap.parse_args()
    cmd = [sys.executable, os.path.join(HERE, "build_action.py"), a.intake, a.skeleton, "--spec", a.spec, "--folder", a.folder,
           "--name", a.name, "--only", "attack", "--url", a.url] + sum([["--extra-intake", x] for x in a.extra_intake], [])
    if a.character:
        cmd += ["--character", a.character]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-2000:])
    path = os.path.join(a.intake, f"actions_{a.name}.json")
    if r.returncode or not os.path.exists(path):
        print("ATTACK RESULT NOT DONE")
        return
    d = json.load(open(path, encoding="utf-8"))
    ms = [m for m in d["montages"] if m["action"] == "attack"]
    json.dump({"montages": ms, "blend_in": ms[0]["blend_in"] if ms else 0.2, "blend_out": ms[0]["blend_out"] if ms else 0.25,
               "action": "attack"}, open(os.path.join(a.intake, f"attack_{a.name}.json"), "w", encoding="utf-8"), indent=1)
    print("ATTACK RESULT", "DONE" if ms and all(m["length"] > 0 for m in ms) else "NOT DONE")


if __name__ == "__main__":
    main()
