import os

os.environ["PERSONA_DEMO"] = "1"
if __name__ == "__main__":
    from demo.cli import run

    run()
