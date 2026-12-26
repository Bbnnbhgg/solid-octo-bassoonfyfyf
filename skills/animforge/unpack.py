"""The finished moves travel as one file (a saved skill can hold only 200 files). This writes them back into starters/ once."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def run():
    out = os.path.join(HERE, "starters")
    if os.path.isdir(out):
        return
    with open(os.path.join(HERE, "starters.pack.json"), encoding="utf8") as f:
        pack = json.load(f)
    os.makedirs(out + ".part", exist_ok=True)
    for name, text in pack.items():
        with open(os.path.join(out + ".part", os.path.basename(name)), "wb") as f:
            f.write(text.encode("utf8"))
    os.replace(out + ".part", out)


if __name__ == "__main__":
    run()
